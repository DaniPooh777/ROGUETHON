"""
Este módulo gestiona el formato y la E/S de las partidas guardadas.

Formato v1 del archivo:
    MAGIC + version ("<I") + sha256(body) + body
    donde body = lzma.compress(pickle.dumps(engine)) con context/console en None.

Los archivos antiguos (previos al versionado) son flujos xz crudos y se siguen
cargando por compatibilidad. Cualquier problema de lectura se convierte en
SaveError para no filtrar errores crudos de lzma/pickle.
"""

from __future__ import (
    annotations,
)  # Permite la anotación de tipos con clases que aún no están definidas.

import contextlib  # Para suprimir errores de limpieza best effort.
import hashlib  # Para el checksum sha256 del cuerpo del archivo.
import lzma  # Para comprimir y descomprimir el estado serializado.
import os  # Para operaciones de sistema de archivos (fsync, replace, etc.).
import pickle  # Para serializar y deserializar el motor.
import struct  # Para empaquetar el número de versión.
import tempfile  # Para crear el archivo temporal de la escritura atómica.
from typing import (
    TYPE_CHECKING,
)  # Importa TYPE_CHECKING para la comprobación de tipos en tiempo de desarrollo.

if TYPE_CHECKING:
    from core.engine import (
        Engine,
    )  # Importa la clase Engine solo para anotaciones (evita circularidad).

MAGIC = b"RTNSAVE\x00"  # Marca del formato versionado.
SAVE_VERSION = 1  # Versión actual del formato de guardado.

_HEADER_LEN = len(MAGIC) + 4 + 32  # Longitud de la cabecera: magic + versión + checksum.


class SaveError(Exception):
    """Error al guardar o cargar una partida (formato inválido, corrupción, etc.)."""


def _body(engine: Engine) -> bytes:
    """Serializa y comprime el motor sin su contexto ni consola (se restauran al final)."""
    context = engine.context  # Guarda el contexto original.
    console = engine.console  # Guarda la consola original.

    engine.context = None  # Excluye el contexto del volcado.
    engine.console = None  # Excluye la consola del volcado.

    try:
        return lzma.compress(
            pickle.dumps(engine)
        )  # Serializa y comprime el estado del motor.
    finally:
        engine.context = context  # Restaura el contexto.
        engine.console = console  # Restaura la consola.


def dumps(engine: Engine) -> bytes:
    """Construye el contenido completo del archivo de guardado (formato v1)."""
    body = _body(engine)  # Serializa y comprime el estado del motor.
    header = (
        MAGIC  # Marca del formato.
        + struct.pack("<I", SAVE_VERSION)  # Versión del formato.
        + hashlib.sha256(body).digest()  # Checksum del cuerpo.
    )
    return header + body  # Cabecera + cuerpo.


def _decode_engine(body: bytes, decode_error_prefix: str, invalid_message: str) -> Engine:
    """Descomprime y deserializa `body` y valida que sea un motor.

    `decode_error_prefix` completa el mensaje ante fallos de lzma/pickle y
    `invalid_message` es el mensaje exacto cuando el objeto no es un Engine.
    """
    from core.engine import (
        Engine,
    )  # Importación tardía para evitar la dependencia circular con core.engine.

    try:
        engine = pickle.loads(lzma.decompress(body))  # Descomprime y deserializa el objeto.
    except Exception as exc:
        raise SaveError(f"{decode_error_prefix}: {exc}") from exc
    if not isinstance(
        engine, Engine
    ):  # Asegura que el objeto cargado es una instancia de Engine.
        raise SaveError(invalid_message)
    return engine  # Devuelve el motor cargado.


def loads(data: bytes) -> Engine:
    """Decodifica bytes de una partida y devuelve el motor; lanza SaveError ante cualquier problema."""

    if not data.startswith(MAGIC):
        # Formato antiguo (previo al versionado): flujo xz crudo.
        return _decode_engine(
            data,
            "No se ha podido leer la partida guardada (formato antiguo)",
            "El archivo de partida antiguo no contiene una partida válida.",
        )

    try:
        (version,) = struct.unpack_from(
            "<I", data, len(MAGIC)
        )  # Lee la versión del formato.
    except struct.error as exc:
        raise SaveError(
            f"El archivo de partida está incompleto o corrupto: {exc}"
        ) from exc

    if version != SAVE_VERSION:
        raise SaveError(
            f"La partida usa la versión {version}, pero este juego soporta la versión {SAVE_VERSION}."
        )

    digest = data[len(MAGIC) + 4 : _HEADER_LEN]  # Checksum almacenado en el archivo.
    body = data[_HEADER_LEN:]  # Cuerpo comprimido del guardado.
    if hashlib.sha256(body).digest() != digest:
        raise SaveError(
            "El archivo de partida está corrupto (el checksum no coincide)."
        )

    return _decode_engine(
        body,
        "No se ha podido decodificar la partida guardada",
        "El archivo de partida no contiene una partida válida.",
    )


def save(engine: Engine, path: str) -> None:
    """Guarda la partida de forma atómica: escribe en un archivo temporal y luego lo renombra."""
    data = dumps(engine)  # Codifica el estado del motor.
    if os.path.exists(path) and not os.access(path, os.W_OK):
        # Un archivo existente de solo lectura no debe sobrescribirse en silencio
        # (os.replace lo permitiría, igual que antes open(path, "wb") lo rechazaba).
        raise PermissionError(
            f"No se puede guardar la partida: el archivo {path} es de solo lectura."
        )
    directory = os.path.dirname(
        os.path.abspath(path)
    )  # Mismo directorio que el archivo destino.
    fd, tmp_path = tempfile.mkstemp(
        dir=directory, suffix=".tmp"
    )  # Archivo temporal en el mismo directorio.
    try:
        with os.fdopen(fd, "wb") as f:  # Abre el temporal en modo escritura binaria.
            f.write(data)  # Escribe los bytes del guardado.
            f.flush()  # Vuelca los búferes de Python.
            os.fsync(f.fileno())  # Fuerza la escritura física en disco.
        os.replace(tmp_path, path)  # Renombra atómicamente sobre el destino.
    except BaseException:
        with contextlib.suppress(OSError):  # Limpieza best effort del archivo temporal.
            os.remove(tmp_path)  # Nada más que limpiar si el temporal ya no existe.
        raise


def load(path: str, context, console) -> Engine:
    """Carga la partida desde `path` y le reasigna el contexto y la consola actuales."""
    with open(path, "rb") as f:  # Un archivo inexistente lanza el FileNotFoundError original.
        data = f.read()  # Lee todos los bytes del archivo.
    engine = loads(data)  # Decodifica y valida el contenido.
    engine.context = context  # Restaura el contexto actual.
    engine.console = console  # Restaura la consola actual.
    return engine  # Devuelve el motor cargado.
