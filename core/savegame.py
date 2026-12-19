"""
Este módulo gestiona el formato y la E/S de las partidas guardadas.

Formato v2 del archivo:
    MAGIC + version ("<I") + sha256(cuerpo) + cuerpo
    donde cuerpo = lzma.compress(JSON UTF-8) con separadores compactos.

El JSON usa una tabla de objetos con ids que preserva la identidad y los ciclos del
grafo (cada referencia cruza es {"$ref": id}); los arrays de numpy viajan en base64
con su shape y su dtype; los enums viajan por nombre; las tuplas, conjuntos y
diccionarios planos viajan con marcadores dedicados. `context`, `console` y
`scheduled_tasks` no se serializan: `loads()` deja context/console en None y
scheduled_tasks en [], y `load()` inyecta el contexto y la consola actuales.

Las partidas de formatos anteriores (v1 y el flujo xz previo al versionado) se
rechazan con SaveError. Cualquier problema de lectura se convierte en SaveError
para no filtrar errores crudos de lzma/JSON.
"""

from __future__ import (
    annotations,
)  # Permite la anotación de tipos con clases que aún no están definidas.

import base64  # Para codificar los bytes crudos de los arrays de numpy.
import contextlib  # Para suprimir errores de limpieza best effort.
import hashlib  # Para el checksum sha256 del cuerpo del archivo.
import json  # Para codificar y decodificar el payload del formato v2.
import lzma  # Para comprimir y descomprimir el estado serializado.
import os  # Para operaciones de sistema de archivos (fsync, replace, etc.).
import struct  # Para empaquetar el número de versión.
import tempfile  # Para crear el archivo temporal de la escritura atómica.
from enum import (
    Enum,
)  # Para reconocer los enums que viajan por nombre.
from typing import (
    TYPE_CHECKING,
)  # Importa TYPE_CHECKING para la comprobación de tipos en tiempo de desarrollo.

import numpy as np  # type: ignore  # Arrays del mapa (tiles, visible, explored).

import core.tile_types as tile_types  # dtype estructurado tile_dt de los tiles.
from ui.equipment_types import (
    EquipmentType,
)  # Enum de tipos de equipo (viaja por nombre).
from ui.render_order import (
    RenderOrder,
)  # Enum de orden de renderizado (viaja por nombre).

if TYPE_CHECKING:
    from core.engine import (
        Engine,
    )  # Importa la clase Engine solo para anotaciones (evita circularidad).

MAGIC = b"RTNSAVE\x00"  # Marca del formato versionado (sin cambios desde v1).
SAVE_VERSION = 2  # Versión actual del formato de guardado.

_HEADER_LEN = len(MAGIC) + 4 + 32  # Longitud de la cabecera: magic + versión + checksum.

_OLD_FORMAT_MESSAGE = (
    "El archivo de partida está en un formato antiguo y ya no se puede cargar."
)
_DECODE_ERROR_PREFIX = "No se ha podido decodificar la partida guardada"
_INVALID_ENGINE_MESSAGE = "El archivo de partida no contiene una partida válida."


class SaveError(Exception):
    """Error al guardar o cargar una partida (formato inválido, corrupción, etc.)."""


# --------------------------------------------------------------------------
# Esquema del grafo: campos de instancia de cada clase serializable.
# --------------------------------------------------------------------------

_SCHEMAS: dict[str, tuple[str, ...]] = {
    "Engine": (
        "message_log",
        "player",
        "game_map",
        "game_world",
        "turn_count",
        "last_player_name",
        "mouse_location",
        "debug_mode",
        "debug_god_mode",
        "debug_original_stats",
    ),
    "GameWorld": (
        "engine",
        "map_width",
        "map_height",
        "max_rooms",
        "room_min_size",
        "room_max_size",
        "current_floor",
    ),
    "GameMap": (
        "engine",
        "width",
        "height",
        "entities",
        "tiles",
        "visible",
        "explored",
        "downstairs_location",
        "rooms",
        "visited_rooms",
    ),
    "Entity": (
        "parent",
        "x",
        "y",
        "char",
        "color",
        "name",
        "blocks_movement",
        "render_order",
    ),
    "Actor": (
        "parent",
        "x",
        "y",
        "char",
        "color",
        "name",
        "blocks_movement",
        "render_order",
        "ai",
        "equipment",
        "fighter",
        "inventory",
        "level",
        "invisibility_turns",
        "hunger",
    ),
    "Item": (
        "parent",
        "x",
        "y",
        "char",
        "color",
        "name",
        "blocks_movement",
        "render_order",
        "consumable",
        "equippable",
    ),
    "MessageLog": ("messages",),
    "Message": ("plain_text", "fg", "count"),
    "Fighter": (
        "parent",
        "max_hp",
        "_hp",  # Se asigna directo: el setter de hp dispararía la muerte del actor.
        "base_defense",
        "base_power",
        "defensive_turns",
        "defense_bonus_turns",
        "temp_defense_bonus",
        "temp_power_bonus",
        "power_bonus_turns",
    ),
    "Level": (
        "parent",
        "current_level",
        "current_xp",
        "level_up_base",
        "level_up_factor",
        "xp_given",
    ),
    "Inventory": ("parent", "capacity", "items"),
    "Equipment": ("parent", "weapon", "armor"),
    "Hunger": ("parent", "max_hunger", "current_hunger"),
    "Equippable": ("parent", "equipment_type", "power_bonus", "defense_bonus"),
    "Dagger": ("parent", "equipment_type", "power_bonus", "defense_bonus"),
    "Sword": ("parent", "equipment_type", "power_bonus", "defense_bonus"),
    "LeatherArmor": ("parent", "equipment_type", "power_bonus", "defense_bonus"),
    "ChainMail": ("parent", "equipment_type", "power_bonus", "defense_bonus"),
    "Consumable": ("parent",),
    "ConfusionConsumable": ("parent", "number_of_turns"),
    "FireballDamageConsumable": ("parent", "damage", "radius"),
    "HealingConsumable": ("parent", "amount"),
    "LightningDamageConsumable": ("parent", "damage", "maximum_range"),
    "DefensiveScrollConsumable": ("parent", "defense_bonus", "number_of_turns"),
    "InvisibilityScrollConsumable": ("parent", "number_of_turns"),
    "ImmunityScrollConsumable": ("parent", "number_of_turns"),
    "FoodConsumable": (
        "parent",
        "hunger_restore",
        "defense_bonus",
        "defense_turns",
        "power_bonus",
        "power_turns",
    ),
    "BaseAI": ("entity",),
    "HostileEnemy": (
        "entity",
        "path",
        "initial_x",
        "initial_y",
        "turns_without_target",
        "search_range",
        "fear_threshold",
        "fear_turns",
    ),
    "ConfusedEnemy": ("entity", "previous_ai", "turns_remaining"),
    "RangedEnemy": (
        "entity",
        "turns_to_attack",
        "path",
        "initial_x",
        "initial_y",
        "turns_without_target",
        "search_range",
        "fear_threshold",
        "fear_turns",
    ),
    "MimicAI": ("entity", "dormant"),
    "DragonAI": ("entity", "path"),
}

# Atributos que pueden no existir en una instancia (no se asignan si viajan como None).
_OPTIONAL_FIELDS: dict[str, set[str]] = {"Actor": {"hunger"}}

_ENUMS: dict[str, type[Enum]] = {
    "RenderOrder": RenderOrder,
    "EquipmentType": EquipmentType,
}

_REGISTRY: dict[str, type] | None = None  # Caché perezosa de nombre -> clase exacta.


def _get_registry() -> dict[str, type]:
    """Construye (una sola vez) el mapa nombre -> clase exacta de todo el grafo.

    La construcción es perezosa porque core.engine importa este módulo y las clases
    del grafo no pueden importarse al nivel del módulo sin dependencia circular.
    """
    global _REGISTRY
    if _REGISTRY is None:
        from components.ai import (
            BaseAI,
            ConfusedEnemy,
            DragonAI,
            HostileEnemy,
            MimicAI,
            RangedEnemy,
        )
        from components.consumable import (
            ConfusionConsumable,
            Consumable,
            DefensiveScrollConsumable,
            FireballDamageConsumable,
            FoodConsumable,
            HealingConsumable,
            ImmunityScrollConsumable,
            InvisibilityScrollConsumable,
            LightningDamageConsumable,
        )
        from components.equipment import Equipment
        from components.equippable import ChainMail, Dagger, Equippable, LeatherArmor, Sword
        from components.fighter import Fighter
        from components.hunger import Hunger
        from components.inventory import Inventory
        from components.level import Level
        from core.engine import Engine
        from core.game_map import GameMap, GameWorld
        from entities.entity import Actor, Entity, Item
        from ui.message_log import Message, MessageLog

        classes = [
            Engine,
            GameWorld,
            GameMap,
            Entity,
            Actor,
            Item,
            MessageLog,
            Message,
            Fighter,
            Level,
            Inventory,
            Equipment,
            Hunger,
            Equippable,
            Dagger,
            Sword,
            LeatherArmor,
            ChainMail,
            Consumable,
            ConfusionConsumable,
            FireballDamageConsumable,
            HealingConsumable,
            LightningDamageConsumable,
            DefensiveScrollConsumable,
            InvisibilityScrollConsumable,
            ImmunityScrollConsumable,
            FoodConsumable,
            BaseAI,
            HostileEnemy,
            ConfusedEnemy,
            RangedEnemy,
            MimicAI,
            DragonAI,
        ]
        _REGISTRY = {cls.__name__: cls for cls in classes}
    return _REGISTRY


# --------------------------------------------------------------------------
# Codificación: grafo -> tabla de objetos -> JSON -> LZMA
# --------------------------------------------------------------------------


def _engine_to_json(engine: Engine) -> str:
    """Codifica el motor (sin contexto ni consola) como el JSON del formato v2."""
    table: list = []  # Tabla de objetos: cada entrada es {"t": tipo, "v": atributos}.
    ids: dict[int, int] = {}  # id(objeto) -> índice en la tabla (identidad compartida).
    root = _encode_object(engine, table, ids)["$ref"]  # El raíz viaja como id entero.
    return json.dumps(
        {"objects": table, "root": root},
        separators=(",", ":"),  # Separadores compactos.
        ensure_ascii=False,
    )


def _encode_object(obj, table: list, ids: dict[int, int]) -> dict:
    """Registra `obj` en la tabla (una sola vez) y devuelve su referencia por id."""
    seen = ids.get(id(obj))
    if seen is not None:  # Ya está en la tabla: referencia compartida (ciclo o alias).
        return {"$ref": seen}

    cls = type(obj)
    registry = _get_registry()
    schema = _SCHEMAS.get(cls.__name__)
    if registry.get(cls.__name__) is not cls or schema is None:
        raise SaveError(
            f"No se ha podido serializar la partida: {cls.__name__} no es un tipo serializable."
        )

    # Reserva el hueco antes de codificar los atributos para que los ciclos
    # (Actor <-> componente <-> AI, Engine <-> GameMap) resuelvan por id.
    index = len(table)
    ids[id(obj)] = index
    table.append(None)

    value: dict = {}
    optional = _OPTIONAL_FIELDS.get(cls.__name__, ())
    for name in schema:
        try:
            attr = getattr(obj, name)
        except AttributeError:
            if name in optional:
                attr = None  # El atributo opcional no existe: viaja como None.
            else:
                raise SaveError(
                    f"No se ha podido serializar la partida: falta el atributo {name} de {cls.__name__}."
                ) from None
        value[name] = _encode_value(attr, table, ids)

    table[index] = {"t": cls.__name__, "v": value}
    return {"$ref": index}


def _encode_value(value, table: list, ids: dict[int, int]):
    """Codifica un valor del grafo: primitivos nativos, marcadores para el resto."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, tuple):
        return {"$tuple": [_encode_value(item, table, ids) for item in value]}
    if isinstance(value, list):
        return [_encode_value(item, table, ids) for item in value]
    if isinstance(value, set):
        return {"$set": [_encode_value(item, table, ids) for item in value]}
    if isinstance(value, dict):
        return {
            "$dict": {
                key: _encode_value(item, table, ids) for key, item in value.items()
            }
        }
    if isinstance(value, Enum):
        return {"$enum": [type(value).__name__, value.name]}  # Los enums viajan por nombre.
    if isinstance(value, np.ndarray):
        return {"$ndarray": _encode_array(value)}
    return _encode_object(value, table, ids)  # Cualquier otra instancia va a la tabla.


def _encode_array(array: np.ndarray) -> dict:
    """Codifica un array de numpy como base64 de sus bytes crudos, con shape y dtype."""
    if array.dtype == tile_types.tile_dt:
        dtype_name = "tile_dt"
    elif array.dtype == np.dtype(bool):
        dtype_name = "bool"
    else:
        raise SaveError(
            f"No se ha podido serializar la partida: dtype de array no soportado ({array.dtype})."
        )
    order = "C" if array.flags.c_contiguous else "F"  # Preserva la disposición en memoria.
    return {
        "b64": base64.b64encode(array.tobytes(order=order)).decode("ascii"),
        "shape": list(array.shape),
        "dtype": dtype_name,
        "order": order,
    }


def _body(engine: Engine) -> bytes:
    """Serializa el motor a JSON y lo comprime (contexto y consola nunca viajan)."""
    return lzma.compress(_engine_to_json(engine).encode("utf-8"))


def dumps(engine: Engine) -> bytes:
    """Construye el contenido completo del archivo de guardado (formato v2)."""
    body = _body(engine)  # Serializa y comprime el estado del motor.
    header = (
        MAGIC  # Marca del formato.
        + struct.pack("<I", SAVE_VERSION)  # Versión del formato.
        + hashlib.sha256(body).digest()  # Checksum del cuerpo comprimido.
    )
    return header + body  # Cabecera + cuerpo.


# --------------------------------------------------------------------------
# Decodificación: LZMA -> JSON -> tabla de objetos -> grafo
# --------------------------------------------------------------------------


def loads(data: bytes) -> Engine:
    """Decodifica bytes de una partida y devuelve el motor; lanza SaveError ante cualquier problema."""

    if not data.startswith(MAGIC):
        # Formato antiguo (v1 y flujo xz previo al versionado): se descarta siempre.
        raise SaveError(_OLD_FORMAT_MESSAGE)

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

    if len(data) < _HEADER_LEN:
        # Cabe la versión pero no el checksum completo: cabecera truncada.
        raise SaveError(
            f"El archivo de partida está incompleto o corrupto: la cabecera mide {len(data)} de {_HEADER_LEN} bytes."
        )

    digest = data[len(MAGIC) + 4 : _HEADER_LEN]  # Checksum almacenado en el archivo.
    body = data[_HEADER_LEN:]  # Cuerpo comprimido del guardado.
    if hashlib.sha256(body).digest() != digest:
        raise SaveError(
            "El archivo de partida está corrupto (el checksum no coincide)."
        )

    try:
        payload = json.loads(lzma.decompress(body).decode("utf-8"))
    except Exception as exc:
        raise SaveError(f"{_DECODE_ERROR_PREFIX}: {exc}") from exc

    try:
        return _build_engine(payload)
    except SaveError:
        raise
    except Exception as exc:  # Cualquier fallo de decodificación es un SaveError.
        raise SaveError(f"{_DECODE_ERROR_PREFIX}: {exc}") from exc


def _build_engine(payload) -> Engine:
    """Valida el payload, aloja los objetos y rellena sus atributos en dos pasadas."""
    registry = _get_registry()

    if not isinstance(payload, dict) or set(payload) != {"objects", "root"}:
        raise SaveError(f"{_DECODE_ERROR_PREFIX}: el payload no tiene la forma esperada.")
    entries = payload["objects"]
    root = payload["root"]
    if not isinstance(entries, list):
        raise SaveError(f"{_DECODE_ERROR_PREFIX}: la tabla de objetos no es una lista.")
    if isinstance(root, bool) or not isinstance(root, int):
        raise SaveError(f"{_DECODE_ERROR_PREFIX}: el id raíz no es un entero.")

    records = []  # (clase, esquema, atributos codificados) por cada entrada.
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict) or set(entry) != {"t", "v"}:
            raise SaveError(
                f"{_DECODE_ERROR_PREFIX}: el objeto {index} no tiene la forma esperada."
            )
        type_name = entry["t"]
        value = entry["v"]
        schema = _SCHEMAS.get(type_name) if isinstance(type_name, str) else None
        cls = registry.get(type_name) if isinstance(type_name, str) else None
        if cls is None or schema is None:
            raise SaveError(f"{_DECODE_ERROR_PREFIX}: tipo desconocido ({type_name!r}).")
        if not isinstance(value, dict):
            raise SaveError(
                f"{_DECODE_ERROR_PREFIX}: los atributos de {type_name} no son un objeto."
            )
        expected, found = set(schema), set(value)
        if found != expected:
            missing, extra = sorted(expected - found), sorted(found - expected)
            raise SaveError(
                f"{_DECODE_ERROR_PREFIX}: {type_name} tiene campos faltantes {missing} y sobrantes {extra}."
            )
        records.append((cls, schema, value))

    # Primera pasada: aloja todas las instancias sin tocar sus __init__ (sin efectos
    # secundarios) para que las referencias por id resuelvan ciclos en la segunda.
    objects = [cls.__new__(cls) for cls, _, _ in records]

    if not 0 <= root < len(objects):
        raise SaveError(
            f"{_DECODE_ERROR_PREFIX}: el id raíz {root} está fuera de rango (0..{len(objects) - 1})."
        )
    if not isinstance(objects[root], registry["Engine"]):
        raise SaveError(_INVALID_ENGINE_MESSAGE)

    for obj, (cls, schema, value) in zip(objects, records, strict=True):
        _fill_object(obj, cls, schema, value, objects)

    _validate_maps(objects, registry)
    return objects[root]


def _fill_object(obj, cls: type, schema: tuple[str, ...], value: dict, objects: list) -> None:
    """Segunda pasada: asigna cada atributo decodificando sus referencias por id."""
    optional = _OPTIONAL_FIELDS.get(cls.__name__, ())
    for name in schema:
        raw = value[name]
        if name in optional and raw is None:
            continue  # El atributo opcional no existía: no se asigna.
        setattr(obj, name, _decode_value(raw, objects))

    if cls.__name__ == "Engine":
        obj.context = None  # `load()` los inyecta; `loads()` los deja en None.
        obj.console = None
        obj.scheduled_tasks = []  # Las tareas programadas nunca viajan en el guardado.


def _decode_value(raw, objects: list):
    """Decodifica un valor: primitivos nativos, marcadores y referencias por id."""
    if raw is None or isinstance(raw, (bool, int, float, str)):
        return raw
    if isinstance(raw, list):
        return [_decode_value(item, objects) for item in raw]
    if isinstance(raw, dict):
        keys = set(raw)
        if keys == {"$ref"}:
            ref = raw["$ref"]
            if isinstance(ref, bool) or not isinstance(ref, int) or not 0 <= ref < len(objects):
                raise SaveError(
                    f"{_DECODE_ERROR_PREFIX}: id de referencia fuera de rango ({ref!r})."
                )
            return objects[ref]
        if keys == {"$tuple"}:
            items = raw["$tuple"]
            if not isinstance(items, list):
                raise SaveError(f"{_DECODE_ERROR_PREFIX}: $tuple no contiene una lista.")
            return tuple(_decode_value(item, objects) for item in items)
        if keys == {"$set"}:
            items = raw["$set"]
            if not isinstance(items, list):
                raise SaveError(f"{_DECODE_ERROR_PREFIX}: $set no contiene una lista.")
            return {_decode_value(item, objects) for item in items}
        if keys == {"$dict"}:
            items = raw["$dict"]
            if not isinstance(items, dict):
                raise SaveError(f"{_DECODE_ERROR_PREFIX}: $dict no contiene un objeto.")
            return {key: _decode_value(item, objects) for key, item in items.items()}
        if keys == {"$enum"}:
            members = raw["$enum"]
            if not (
                isinstance(members, list)
                and len(members) == 2
                and all(isinstance(member, str) for member in members)
            ):
                raise SaveError(f"{_DECODE_ERROR_PREFIX}: enum malformado ({members!r}).")
            enum_cls = _ENUMS.get(members[0])
            if enum_cls is None:
                raise SaveError(f"{_DECODE_ERROR_PREFIX}: enum desconocido ({members[0]}).")
            try:
                return enum_cls[members[1]]
            except KeyError as exc:
                raise SaveError(
                    f"{_DECODE_ERROR_PREFIX}: valor desconocido del enum {members[0]} ({members[1]})."
                ) from exc
        if keys == {"$ndarray"}:
            return _decode_array(raw["$ndarray"])
        raise SaveError(
            f"{_DECODE_ERROR_PREFIX}: marcador desconocido ({sorted(str(key) for key in keys)})."
        )
    raise SaveError(
        f"{_DECODE_ERROR_PREFIX}: valor no serializable ({type(raw).__name__})."
    )


def _decode_array(raw) -> np.ndarray:
    """Decodifica un array de numpy: valida dtype, shape, orden y tamaño de los bytes."""
    if not isinstance(raw, dict) or set(raw) != {"b64", "shape", "dtype", "order"}:
        raise SaveError(f"{_DECODE_ERROR_PREFIX}: el array no tiene la forma esperada.")
    dtype_name, order = raw["dtype"], raw["order"]
    if dtype_name == "tile_dt":
        dtype = tile_types.tile_dt
    elif dtype_name == "bool":
        dtype = np.dtype(bool)
    else:
        raise SaveError(f"{_DECODE_ERROR_PREFIX}: dtype de array no soportado ({dtype_name!r}).")
    if order not in ("C", "F"):
        raise SaveError(f"{_DECODE_ERROR_PREFIX}: orden de memoria no soportado ({order!r}).")

    shape = raw["shape"]
    if (
        not isinstance(shape, list)
        or len(shape) != 2
        or any(isinstance(dim, bool) or not isinstance(dim, int) or dim < 0 for dim in shape)
    ):
        raise SaveError(f"{_DECODE_ERROR_PREFIX}: shape de array inválida ({shape!r}).")

    try:
        data = base64.b64decode(raw["b64"], validate=True)
    except (ValueError, TypeError) as exc:
        raise SaveError(f"{_DECODE_ERROR_PREFIX}: base64 inválido ({exc}).") from exc
    if len(data) != int(np.prod(shape)) * dtype.itemsize:
        raise SaveError(
            f"{_DECODE_ERROR_PREFIX}: los bytes del array no coinciden con su shape {shape}."
        )

    # frombuffer devuelve un array de solo lectura: se copia para que el juego pueda
    # escribir en tiles/visible/explored.
    return np.frombuffer(data, dtype=dtype).reshape(tuple(shape), order=order).copy(order=order)


def _validate_maps(objects: list, registry: dict[str, type]) -> None:
    """Valida que tiles/visible/explored de cada mapa tengan la shape del mapa."""
    game_map_cls = registry["GameMap"]
    for obj in objects:
        if type(obj) is not game_map_cls:
            continue
        expected = (obj.width, obj.height)
        for name in ("tiles", "visible", "explored"):
            array = getattr(obj, name, None)
            if not isinstance(array, np.ndarray) or array.shape != expected:
                raise SaveError(
                    f"{_DECODE_ERROR_PREFIX}: el array {name} del mapa tiene la shape "
                    f"{getattr(array, 'shape', None)!r} y se esperaba {expected}."
                )


# --------------------------------------------------------------------------
# E/S de archivos
# --------------------------------------------------------------------------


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
