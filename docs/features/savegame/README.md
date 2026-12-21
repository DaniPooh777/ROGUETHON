---
title: Guardado y carga
owner: TBD
sources:
  - core/savegame.py
  - core/paths.py
  - core/engine.py
  - core/setup_game.py
  - components/fighter.py
  - main.py
  - ui/input_handlers.py
verified: 9ee2409
status: current
---

# 💾 Guardado y carga

`savegame` persiste el estado completo del `Engine` (jugador, mapa, entidades,
componentes, IA, log de mensajes y flags de debug) en un único archivo
`savegame.sav` situado junto al ejecutable o en la raíz del repositorio
(`core/paths.py:3-11`, `core/paths.py:26-28`). El formato vigente es el **v2**:
una cabecera con marca y checksum más un cuerpo LZMA que contiene JSON con una
tabla de objetos (`core/savegame.py:54-57`, `core/savegame.py:410-423`). No se
usa `pickle` ni al escribir ni al leer, y no se ejecuta código al cargar; las
partidas de formatos anteriores (v1 y el flujo xz previo al versionado) se
rechazan con `SaveError` (`core/savegame.py:429-432`, decisión registrada en
`odd/tasks/savegame-v2.md`, specs S1-S2).

## 👥 Quién lo usa

- **Guardar al cerrar**: el bucle principal, ante un evento `Quit` con el jugador
  vivo, llama a `save_game(handler, paths.save_game_path())`
  (`main.py:78-82`), que delega en `Engine.save_as` si el handler tiene un
  `Engine` activo (`main.py:33-36`).
- **Guardar con Escape**: pulsar ESCAPE en juego (interceptado en el bucle de
  `main.py`) guarda la partida y vuelve al menú principal, salvo en
  `StairsConfirmationHandler`, que procesa su propio Escape
  (`main.py:86-98`); en la pantalla de Game Over, Q cierra el juego sin
  guardar (`ui/input_handlers.py:921-924`).
- **Guardar al cerrar la ventana**: `BaseEventHandler.ev_quit` guarda con
  `Engine.save_as` si el jugador está vivo y luego añade el mensaje "Partida
  guardada antes de salir." (`ui/input_handlers.py:89-96`).
- **Continuar desde el menú**: la tecla C del menú principal llama a
  `load_game(paths.save_game_path(), self.context, self.console)` y entra al
  juego con el `Engine` reconstruido; `FileNotFoundError` muestra el popup
  "No hay una anterior partida guardada." y cualquier otro fallo un popup con el
  detalle (`core/setup_game.py:308-332`).
- **Muerte del jugador**: `Fighter.die` borra `savegame.sav` si existe
  (`components/fighter.py:139-142`); la partida es de un solo slot y la muerte
  la elimina de forma definitiva.

Casos de uso principales (uno por línea):

- **Guardar en curso de partida**: Escape o cierre de la app escribe un archivo
  nuevo de forma atómica sin corromper el anterior
  (`core/savegame.py:657-681`).
- **Continuar una partida**: C en el menú principal decodifica y valida el
  archivo antes de devolver el `Engine` (`core/savegame.py:426-471`).
- **Muerte permanente**: morir elimina el único slot de guardado
  (`components/fighter.py:139-142`).

## 🧩 Componentes (C4 nivel 3)

```mermaid
flowchart TB
    subgraph disparadores["Disparadores"]
        mainloop["Bucle de main.py (Quit y Escape)"]
        evquit["BaseEventHandler.ev_quit"]
        menu["MainMenu.ev_keydown (tecla C)"]
        die["Fighter.die (muerte del jugador)"]
    end
    subgraph modulo["core/savegame.py"]
        saveas["Engine.save_as"]
        dumps["dumps: grafo a JSON a LZMA"]
        write["save: mkstemp + fsync + os.replace"]
        read["load: leer el archivo"]
        loads["loads: cabecera, checksum y validación"]
        build["_build_engine: tabla a grafo"]
    end
    file[("savegame.sav (formato v2)")]
    engine2["Engine reconstruido + context y console"]

    mainloop --> saveas
    evquit --> saveas
    saveas --> dumps
    dumps --> write
    write --> file
    menu --> read
    read --> loads
    loads --> build
    build --> engine2
    die -->|"os.remove si existe"| file
```

| Componente | Responsabilidad | Código |
|---|---|---|
| `Engine.save_as` | Punto de entrada del guardado; delega toda la E/S en `core.savegame` | `core/engine.py:163-165` |
| `savegame.dumps` | Codifica el grafo en JSON con tabla de objetos y lo comprime; nunca incluye `context` ni `console` | `core/savegame.py:313-323`, `core/savegame.py:405-423` |
| `savegame.save` | Escritura atómica: temporal en el mismo directorio, `flush` + `fsync` y `os.replace`; limpia el temporal si algo falla | `core/savegame.py:657-681` |
| `savegame.loads` | Valida MAGIC, versión, checksum; decodifica LZMA + JSON y reconstruye el `Engine`; convierte cualquier fallo en `SaveError` | `core/savegame.py:426-471` |
| `savegame.load` | Lee el archivo (el inexistente lanza el `FileNotFoundError` original) e inyecta el `context` y la `console` actuales | `core/savegame.py:684-691` |
| `_build_engine` | Valida el payload, aloja los objetos en dos pasadas (ciclos) y comprueba las shapes de los mapas | `core/savegame.py:473-526` |
| `core.paths` | Único lugar que conoce el nombre y la ruta de `savegame.sav` | `core/paths.py:3-28` |

> Inferred: `dumps` escribe el `Engine` raíz como un id entero (`root`) en lugar
> de duplicarlo, de modo que cualquier sistema externo que lea el JSON pueda
> navegar el grafo completo desde ese id (`core/savegame.py:317-323`).

## 🌐 Dependencias externas

- **`json`** — codifica y decodifica el payload de la tabla de objetos
  (`core/savegame.py:27`, `core/savegame.py:317-323`, `core/savegame.py:461`).
- **`lzma`** — comprime y descomprime el cuerpo del archivo
  (`core/savegame.py:28`, `core/savegame.py:405-408`).
- **`hashlib`** — checksum SHA-256 del cuerpo comprimido, escrito en la cabecera
  y verificado al cargar (`core/savegame.py:26`, `core/savegame.py:411-416`,
  `core/savegame.py:453-457`).
- **`struct`** — empaqueta y lee el número de versión como `<I`
  (`core/savegame.py:30`, `core/savegame.py:411-413`, `core/savegame.py:433-438`).
- **`base64`** — codifica los bytes crudos de los arrays de numpy
  (`core/savegame.py:24`, `core/savegame.py:386-402`).
- **`numpy`** — arrays del mapa (`tiles`, `visible`, `explored`) con el dtype
  estructurado `tile_dt` (`core/savegame.py:39`, `core/tile_types.py:20-33`).
- **`tempfile` + `os` + `contextlib`** — archivo temporal del mismo directorio,
  `fsync`, `os.replace` y limpieza best effort del temporal
  (`core/savegame.py:25`, `core/savegame.py:29`, `core/savegame.py:31`,
  `core/savegame.py:669-681`).

## 💾 No serializado

`context` y `console` (objetos de sesión de tcod) y `scheduled_tasks` (lista de
callables programados) no viajan en el archivo: `loads()` los deja en `None` /
`[]` y `load()` inyecta el contexto y la consola de la sesión actual
(`core/savegame.py:538-540`, `core/savegame.py:688-690`). Véase
[data.md](data.md) para el detalle.

## 📚 Subdocumentos

| Documento | Estado |
|---|---|
| [data.md](data.md) | Existe: layout binario del archivo, estructura del JSON (marcadores y `_SCHEMAS`), diccionario del estado persistido y qué no se serializa. |
| [states.md](states.md) | Existe: ciclo de vida del archivo `savegame.sav` (ausente, v2 válido, formato antiguo). |
| [flows.md](flows.md) | Existe: flujo de guardado y de carga con todas sus rutas de fallo (`SaveError`, `PermissionError`, `FileNotFoundError`) y la atomicidad de la escritura. |

## 🔗 Véase también

- [Arquitectura general](../../arquitectura.md)
- [Glosario](../../glossary.md)
- [combat](../combat/README.md) — aporta los campos de `Fighter`, `Level` y
  `Equipment` que se serializan; la muerte del jugador dispara el borrado del
  save (`components/fighter.py:139-142`).
- [procgen](../procgen/README.md) — `GameMap` y `GameWorld` aportan `tiles`,
  `visible`, `explored`, `rooms` y `visited_rooms` al guardado.
- [inventory](../inventory/README.md) — `Inventory` y `Equipment` serializan sus
  slots compartiendo identidad por `$ref` (un `Item` equipado es el mismo
  objeto que el del inventario).
- [enemy-ai](../enemy-ai/README.md) — las clases de IA (`HostileEnemy`,
  `ConfusedEnemy`, `RangedEnemy`, `MimicAI`, `DragonAI`) viajan con su estado
  completo.
- [hunger](../hunger/README.md) — `Hunger` (campo opcional de `Actor`) y
  `FoodConsumable` viajan en el grafo.
- `odd/tasks/savegame-v2.md` — contrato del formato v2 (sin pickle, partidas
  viejas descartadas) que este módulo implementa.
