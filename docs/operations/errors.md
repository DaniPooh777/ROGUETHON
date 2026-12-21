---
title: Catálogo de errores
owner: TBD
sources:
  - core/exceptions.py
  - core/savegame.py
  - main.py
  - core/setup_game.py
verified: 9ee2409
status: current
---

# ❗ Catálogo de errores

Excepciones y mensajes de error del juego: causa, qué ve el jugador y si conviene
reintentar. Los números de línea de `core/savegame.py` corresponden al formato v2
del commit verificado (3786d37).

## ❗ Excepciones del juego

| Excepción | Causa | Qué ve el usuario | ¿Reintentable? | Dónde se define / se lanza |
|---|---|---|---|---|
| `Impossible` | Una acción del juego no puede realizarse; el motivo viaja en el mensaje | Texto `Error capturado: <motivo>` en consola y espera de Enter (`main.py`, bloque `__main__`) | Sí, con otra acción | `core/exceptions.py:2`; captura en `main.py:121-124` |
| `QuitWithoutSaving` | El jugador eligió salir del menú principal (`Q` o `Esc`) sin guardar | Ninguno: el bucle termina sin mensaje (`main.py:108-109`) | — | `core/exceptions.py:11`; se lanza en `core/setup_game.py` (`MainMenu.ev_keydown`) |
| `SaveError` | Cualquier problema al guardar o cargar una partida (formato inválido, corrupción) | Popup del menú: `No se ha podido cargar el archivo guardado:\n<detalle>` (`core/setup_game.py:331`) | Solo si la causa es transitoria (ver tabla de abajo) | `core/savegame.py:66` (`class SaveError`) |

Los errores inesperados dentro del bucle de juego no cierran el proceso: se imprime el
traceback en consola y se añade el mismo texto al registro de mensajes de la partida
(`main.py:100-105`).

## 💬 Mensajes de guardado y carga (`SaveError` y afines)

| Mensaje | Causa | Qué ve el usuario | ¿Reintentable? | Dónde se produce |
|---|---|---|---|---|
| `No hay una anterior partida guardada.` | Elegir Continuar sin archivo en `save_game_path()` | Popup en el menú principal | No (no hay partida; jugar una nueva) | `core/savegame.py:load` abre el archivo y el `FileNotFoundError` sube sin envolver (684-691); el popup se muestra en `core/setup_game.py:326` |
| `El archivo de partida está en un formato antiguo y ya no se puede cargar.` | El `.sav` no lleva la cabecera `MAGIC` `b"RTNSAVE\x00"`: es v1 (pickle) o el flujo xz previo al versionado | Popup en el menú principal | No (el formato está descartado; iniciar partida nueva) | Constante `_OLD_FORMAT_MESSAGE` (`core/savegame.py:59-61`), lanzada en `loads` (429-431) |
| `El archivo de partida está incompleto o corrupto: <detalle>` (fallo de `struct.unpack_from`) | Cabe el `MAGIC` pero no la versión completa: cabecera truncada | Popup en el menú principal | No (el archivo está dañado) | `core/savegame.py:437-440` |
| `La partida usa la versión <N>, pero este juego soporta la versión 2.` | El `.sav` tiene `MAGIC` pero `SAVE_VERSION` distinto de 2 (creado por otra versión del juego) | Popup en el menú principal | No (salvo usar la versión del juego que creó el archivo) | `core/savegame.py:442-445` |
| `El archivo de partida está incompleto o corrupto: la cabecera mide <N> de 44 bytes.` | Cabe la versión pero no el checksum: cabecera truncada (`_HEADER_LEN = len(MAGIC) + 4 + 32`, línea 57) | Popup en el menú principal | No (el archivo está dañado) | `core/savegame.py:449-451` |
| `El archivo de partida está corrupto (el checksum no coincide).` | El sha256 del cuerpo no coincide con el checksum de la cabecera: bytes modificados o copia incompleta | Popup en el menú principal | No (el archivo está dañado) | `core/savegame.py:456-458` |
| `No se ha podido decodificar la partida guardada: <detalle>` | Fallo de lzma o JSON al descomprimir/parsear el cuerpo; también malformación estructural del payload (tabla, raíz, tipos, campos, marcadores o arrays: ver tabla de validaciones) | Popup en el menú principal | No (el archivo está dañado o no es este formato) | Prefijo `_DECODE_ERROR_PREFIX` (`core/savegame.py:62`); lzma/JSON en `loads` (460-463), estructura en `_build_engine` (473-523) y `_decode_value`/`_decode_array` (543-634) |
| `El archivo de partida no contiene una partida válida.` | El payload decodificó pero el objeto raíz de la tabla no es un `Engine` | Popup en el menú principal | No | Constante `_INVALID_ENGINE_MESSAGE` (`core/savegame.py:63`), lanzada en `_build_engine` (518-519) |
| `No se ha podido serializar la partida: <detalle>` (al guardar) | Durante el guardado: clase del grafo no serializable, atributo faltante de un objeto (`_encode_object`, 325-370) o dtype de array no soportado (`_encode_array`, 386-403) | Popup de excepción en el bucle de juego (traceback en consola y mensaje en el log, `main.py:100-105`); con escritura atómica, el `.sav` previo queda intacto (`save`, 657-677) | No (es un defecto de datos del juego, no del archivo) | `core/savegame.py:335-337`, 354-356, 393-395 |
| `No se puede guardar la partida: el archivo <path> es de solo lectura.` (`PermissionError`, no `SaveError`) | El `.sav` existente tiene atributo de solo lectura; `save` lo detecta antes de escribir para no sobrescribirlo en silencio | Popup de excepción en el bucle de juego (traceback en consola y mensaje en el log, `main.py:100-105`) | Sí, tras quitar el atributo de solo lectura | `core/savegame.py:662-665` |

## ✅ Validaciones de la tabla de objetos (v2, todas terminan en `SaveError`)

| Validación | Mensaje (con el prefijo `No se ha podido decodificar la partida guardada:`) | Líneas |
|---|---|---|
| Payload con claves distintas de `objects`/`root` | `el payload no tiene la forma esperada.` | 477-478 |
| Tabla que no es lista | `la tabla de objetos no es una lista.` | 481-482 |
| Raíz que no es entero | `el id raíz no es un entero.` | 483-484 |
| Entrada sin las claves `t`/`v` | `el objeto <i> no tiene la forma esperada.` | 488-490 |
| Tipo de objeto no registrado en el esquema | `tipo desconocido (<t>).` | 497 |
| Atributos que no son objeto | `los atributos de <tipo> no son un objeto.` | 499-500 |
| Campos de más o de menos frente al esquema | `<tipo> tiene campos faltantes [...] y sobrantes [...].` | 505-506 |
| Id de raíz fuera de rango | `el id raíz <n> está fuera de rango (0..N).` | 515-516 |
| Referencia `$ref` fuera de rango | `id de referencia fuera de rango (<ref>).` | 555 |
| Marcadores `$tuple`/`$set`/`$dict`/`$enum` malformados | `<marcador> no contiene una lista/un objeto.`, `enum malformado`, `enum desconocido`, `valor desconocido del enum` | 561-588 |
| Marcador desconocido o valor no serializable | `marcador desconocido [...]`, `valor no serializable (<tipo>)` | 593-596 |
| Array con dtype u orden de memoria no soportado | `dtype de array no soportado`, `orden de memoria no soportado` | 609-612 |
| Shape de array inválida o bytes inconsistentes con la shape | `shape de array inválida`, `los bytes del array no coinciden con su shape`, `base64 inválido` | 618-628 |
| `tiles`/`visible`/`explored` con otra shape que el mapa | `el array <name> del mapa tiene la shape [...] y se esperaba [...]` | 645-647 |

La decodificación v2 no ejecuta código: no hay `pickle`, `subprocess` ni `eval` en
`core/savegame.py` (verificado por grep sobre el archivo en 3786d37); todos los valores
se reconstruyen desde primitivos JSON y marcadores validados.

## 🔀 Flujo de carga desde el menú

```mermaid
stateDiagram-v2
    [*] --> Leyendo: C en MainMenu\n(core/setup_game.py:318)
    Leyendo --> PopupFormatoViejo: sin MAGIC\n(SaveError, savegame.py:431)
    Leyendo --> PartidaCargada: version 2 y payload valido
    Leyendo --> PopupError: resto de SaveError\n(core/setup_game.py:331)
    PopupFormatoViejo --> [*]
    PopupError --> [*]
    PartidaCargada --> [*]: MainGameEventHandler
```

## ⚠️ Errores de guardado automático

El juego guarda automáticamente en dos momentos, ambos contra
`paths.save_game_path()`: al cerrar la ventana con el jugador vivo (`main.py:82`) y al
salir al menú con `Esc` desde la partida (`main.py:96`). Si ese guardado lanza
(`PermissionError` u otro), la excepción sube por el bucle de `main()`: los errores
inesesperados se imprimen con traceback (`main.py:100-105`) y la partida sigue abierta;
no se pierde el estado en memoria.
