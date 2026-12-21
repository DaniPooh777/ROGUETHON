---
title: Guardado y carga — flujos
owner: TBD
sources:
  - core/savegame.py
  - core/paths.py
  - core/engine.py
  - core/setup_game.py
  - main.py
  - ui/input_handlers.py
verified: 9ee2409
status: current
---

# 💾 Guardado y carga — flujos

Dos flujos críticos, con sus rutas de fallo. El nombre del archivo lo fija
`paths.save_game_path()` (`core/paths.py:26-28`); todos los disparadores pasan
ese path a `save_as`/`load_game`.

## 💾 Guardar partida

`Engine.save_as` delega en `savegame.save` (`core/engine.py:163-165`); la
escritura es atómica: primero se codifica todo (un fallo de serialización no
toca el disco), luego se escribe un temporal en el mismo directorio con
`mkstemp`, se fuerza a disco con `fsync` y por último `os.replace` renombra
sobre el destino (`core/savegame.py:657-677`).

```mermaid
sequenceDiagram
    autonumber
    actor J as Jugador
    participant M as Bucle de main / ev_quit
    participant E as Engine.save_as
    participant D as dumps (codificador)
    participant S as save (E/S)
    participant F as savegame.sav
    J->>M: Quit (jugador vivo) o Escape
    M->>E: save_as(paths.save_game_path())
    E->>D: dumps(engine)
    D->>D: grafo a JSON a LZMA + cabecera
    alt serializacion falla (tipo no serializable o campo ausente)
        D-->>E: SaveError (antes de tocar el disco)
    else serializacion exitosa
        D-->>S: bytes del archivo v2
        S->>S: os.access(path, W_OK) sobre el archivo existente
        alt archivo de solo lectura
            S-->>M: PermissionError (archivo intacto)
        else escribible o inexistente
            S->>S: mkstemp en el mismo directorio
            S->>F: write + flush + fsync en el temporal
            alt fallo de escritura, fsync o replace
                S->>S: os.remove del temporal (best effort)
                S-->>M: la excepcion original, archivo previo intacto
            else todo correcto
                S->>F: os.replace(temporal, destino)
            end
        end
    end
```

Rutas de fallo del guardado, en orden de aparición:

| Fallo | Dónde | Efecto |
|---|---|---|
| `SaveError` por tipo no serializable o atributo faltante | `_encode_object`, `core/savegame.py:334-337`, `core/savegame.py:354-356` | nada se escribe; el archivo previo queda intacto |
| dtype de array no soportado | `_encode_array`, `core/savegame.py:392-395` | nada se escribe; archivo previo intacto |
| archivo existente de solo lectura | `core/savegame.py:660-663` | `PermissionError` sin tocar el archivo (`os.replace` lo habría permitido en silencio) |
| fallo de escritura/`fsync`/`os.replace` | `core/savegame.py:673-681` | se elimina el temporal con `os.remove` (best effort) y se relanza la excepción; archivo previo intacto |

El `os.replace` es el punto de no retorno: hasta que renombra, el archivo
anterior nunca se modifica, por lo que un corte de luz a mitad de escritura
deja o el archivo viejo o el nuevo completo, nunca uno corrupto
(`core/savegame.py:677`).

> Inferred: la garantía de "nunca un archivo corrupto" depende de la
> atomicidad de `os.replace` del sistema de archivos (renombrar sobre un
> destino existente es atómico en POSIX), propiedad que el código aprovecha
> pero no demuestra por sí solo.

## 📂 Cargar partida

`load_game` delega en `savegame.load` (`core/setup_game.py:97-104`), que lee
los bytes y llama a `loads` (`core/savegame.py:684-691`). `loads` valida la
cabecera antes de decodificar y convierte cualquier fallo en `SaveError`
(`core/savegame.py:426-471`); la reconstrucción (`_build_engine`) valida la
forma del payload, los tipos y las shapes de los mapas en dos pasadas
(`core/savegame.py:473-526`). Al final, `load` inyecta el `context` y la
`console` de la sesión actual (`core/savegame.py:688-690`).

```mermaid
sequenceDiagram
    autonumber
    actor J as Jugador
    participant V as MainMenu (tecla C)
    participant LG as load_game
    participant S as savegame.load
    participant L as loads (validador)
    participant B as _build_engine
    J->>V: pulsa C
    V->>LG: load_game(paths.save_game_path(), context, console)
    LG->>S: load(path, context, console)
    S->>S: open(path, rb)
    alt archivo inexistente
        S-->>V: FileNotFoundError
        V-->>J: popup "No hay una anterior partida guardada."
    else archivo existe
        S->>L: loads(bytes)
        L->>L: MAGIC, version, tamano y checksum
        alt no empieza por MAGIC
            L-->>S: SaveError formato antiguo
        else version distinta de 2 o cabecera corta
            L-->>S: SaveError version o cabecera incompleta
        else checksum no coincide
            L-->>S: SaveError cuerpo corrupto
        else LZMA o JSON invalidos
            L-->>S: SaveError decodificacion
        else payload valido
            L->>B: _build_engine(payload)
            alt tipo desconocido, campos faltantes/sobrantes, id fuera de rango, enum desconocido, root no es Engine, shape de mapa invalida
                B-->>L: SaveError
                L-->>S: SaveError
            else grafo valido
                B-->>L: Engine (context/console = None, scheduled_tasks = [])
                L-->>S: Engine
                S->>S: engine.context y engine.console de la sesion
                S-->>V: Engine listo
                V->>J: MainGameEventHandler(engine)
            end
        end
    end
```

Rutas de fallo de la carga:

| Fallo | Dónde | Mensaje / efecto |
|---|---|---|
| archivo inexistente | `core/savegame.py:686` | `FileNotFoundError` sin envolver; el menú muestra el popup "No hay una anterior partida guardada." (`core/setup_game.py:324-326`) |
| formato antiguo (sin `MAGIC`) | `core/savegame.py:429-432` | `SaveError` "El archivo de partida está en un formato antiguo y ya no se puede cargar." |
| versión distinta de 2 | `core/savegame.py:442-445` | `SaveError` "La partida usa la versión {version}, pero este juego soporta la versión 2." |
| cabecera truncada | `core/savegame.py:433-438`, `core/savegame.py:447-450` | `SaveError` con prefijo "El archivo de partida está incompleto o corrupto: " |
| checksum no coincide | `core/savegame.py:453-457` | `SaveError` "El archivo de partida está corrupto (el checksum no coincide)." |
| LZMA o JSON inválidos | `core/savegame.py:459-463` | `SaveError` con prefijo "No se ha podido decodificar la partida guardada" |
| payload malformado (tipo, campos, ids, enums, root, shapes de mapa) | `core/savegame.py:473-526`, `core/savegame.py:636-648` | `SaveError` con prefijo "No se ha podido decodificar la partida guardada" o "El archivo de partida no contiene una partida válida." |
| cualquier otro fallo de decodificación | `core/savegame.py:465-471` | convertido a `SaveError`; el menú imprime el traceback y muestra el popup con el detalle (`core/setup_game.py:327-332`) |

En todos los fallos de carga el archivo no se modifica: la lectura es de solo
lectura y el popup del menú devuelve el control al menú principal
(`core/setup_game.py:317-332`). Nunca se ejecuta código propio del juego al
cargar: los objetos se alojan con `cls.__new__` sin tocar sus `__init__`
(`core/savegame.py:510-512`).

> Inferred: la decisión de que cualquier problema de lectura sea un `SaveError`
> (y no la excepción cruda de `lzma`/`json`) responde a que el menú pueda
> mostrar un popup uniforme con `str(exc)` (`core/setup_game.py:327-332`,
> docstring del módulo en `core/savegame.py:1-35`).
