---
title: Interfaz y controles — estados
owner: TBD
sources:
  - main.py
  - ui/input_handlers.py
  - core/setup_game.py
  - ui/debug_menu.py
verified: 9ee2409
status: current
---

# ⌨️ Interfaz y controles — estados

La "entidad con estado" de la UI es el **handler activo**: una única variable en
el bucle principal (`main.py:66-67`, `main.py:99`) cuyo tipo determina qué se
dibuja y qué teclas responden. Cada evento se pasa por
`handler.handle_events(event)`, que devuelve el siguiente handler
(`ui/input_handlers.py:76-84`) — el cambio de estado es simplemente reasignar la
variable. Es un patrón *state machine* explícito sin máquina formal.

```mermaid
stateDiagram-v2
    [*] --> MainMenu: arranque (main.py:62-63)
    MainMenu --> MainMenu: L / K abre leyenda o controles (setup_game.py:387-514)
    MainMenu --> PopupMessage: C y la carga falla (setup_game.py:317-329)
    MainMenu --> MainGame: N nueva partida (setup_game.py:331-368) / C carga OK (setup_game.py:311-315)
    PopupMessage --> MainMenu: cualquier tecla (input_handlers.py:124-126)
    MainGame --> Inventory: i / f (input_handlers.py:849-856)
    MainGame --> Character: c (input_handlers.py:857-859)
    MainGame --> Look: / (input_handlers.py:861-863)
    MainGame --> History: h (input_handlers.py:841-843)
    MainGame --> StairsConfirm: e sobre escaleras (input_handlers.py:865-870)
    MainGame --> DebugMenu: F1 (input_handlers.py:836-839)
    MainGame --> MainMenu: Escape (input_handlers.py:830-834)
    Inventory --> MainGame: ítem elegido produce Action, o tecla cualquiera sale (input_handlers.py:191-207)
    Character --> MainGame: tecla o clic (input_handlers.py:202)
    Look --> MainGame: Enter o salida (input_handlers.py:649-655)
    History --> MainGame: tecla no cursor (input_handlers.py:990-995)
    StairsConfirm --> MainGame: tecla no Enter (input_handlers.py:784-786)
    StairsConfirm --> MainGame: Enter -> TakeStairsAction (input_handlers.py:782-786)
    Inventory --> MainGame: consumible pide objetivo -> Look / ranged (consumable.py:77-131)
    MainGame --> LevelUp: acción ejecutada y level.requires_level_up (input_handlers.py:147-160)
    MainGame --> GameOver: acción ejecutada y player no is_alive (input_handlers.py:153-158)
    LevelUp --> MainGame: a/b/c elegido (input_handlers.py:385-402)
    GameOver --> MainGame: N nueva partida (input_handlers.py:903-915)
    GameOver --> MainMenu: B (input_handlers.py:917-921)
    GameOver --> [*]: Q -> QuitWithoutSaving (input_handlers.py:923-925)
```

## 📋 Tabla de transiciones

| From | To | Trigger | Guard | Code |
|---|---|---|---|---|
| `[*]` | `MainMenu` | Arranque del proceso | — | `main.py:62-63` |
| `MainMenu` | `MainGameEventHandler` | `N` (nueva partida) | — | `core/setup_game.py:331-368` |
| `MainMenu` | `MainGameEventHandler` | `C` (continuar) | carga exitosa | `core/setup_game.py:311-315` |
| `MainMenu` | `PopupMessage` | `C` | `FileNotFoundError` u otra excepción de carga | `core/setup_game.py:316-329` |
| `MainMenu` | `MainMenu` | `L`/`K` abre leyenda o controles (bucle interno propio, no cambia de handler) | — | `core/setup_game.py:369-509` |
| `MainMenu` | fin | `Q`/Escape | — | `core/setup_game.py:305-310` |
| `PopupMessage` | padre (`MainMenu`) | cualquier tecla | — | `ui/input_handlers.py:124-126` |
| `MainGameEventHandler` | `InventoryActivateHandler` | `i` | — | `ui/input_handlers.py:849-851` |
| `MainGameEventHandler` | `InventoryDropHandler` | `f` | — | `ui/input_handlers.py:853-856` |
| `MainGameEventHandler` | `CharacterScreenEventHandler` | `c` | — | `ui/input_handlers.py:857-859` |
| `MainGameEventHandler` | `LookHandler` | `/` | — | `ui/input_handlers.py:861-863` |
| `MainGameEventHandler` | `HistoryViewer` | `h` | — | `ui/input_handlers.py:841-843` |
| `MainGameEventHandler` | `StairsConfirmationHandler` | `e` | jugador sobre `downstairs_location` | `ui/input_handlers.py:865-870` |
| `MainGameEventHandler` | `DebugMenuHandler` | `F1` | — | `ui/input_handlers.py:836-839` |
| `MainGameEventHandler` | `MainMenu` | Escape | — | `ui/input_handlers.py:830-834` |
| `MainGameEventHandler` | `GameOverEventHandler` | acción ejecutada | `not engine.player.is_alive` | `ui/input_handlers.py:152-155` |
| `MainGameEventHandler` | `LevelUpEventHandler` | acción ejecutada | `player.level.requires_level_up` | `ui/input_handlers.py:156-158` |
| `InventoryEventHandler` | `MainGameEventHandler` | tecla de ítem válida produce una `Action` | — | `ui/input_handlers.py:528-541`, `559-571`, `579-582` |
| `InventoryEventHandler` | handler de objetivo | ítem consumible que lo requiere | — | `components/consumable.py:77-131` (ver [consumables](../consumables/README.md)) |
| `SelectIndexHandler` (`LookHandler`) | `MainGameEventHandler` | `CONFIRM_KEYS` o tecla de salida | — | `ui/input_handlers.py:610-643`, `652-655` |
| `HistoryViewer` | `MainGameEventHandler` | tecla que no es de cursor | — | `ui/input_handlers.py:990-995` |
| `StairsConfirmationHandler` | `MainGameEventHandler` (vía acción) | Enter | — | `ui/input_handlers.py:782-786` |
| `GameOverEventHandler` | `MainGameEventHandler` | `N` nueva partida (conserva el nombre) | — | `ui/input_handlers.py:903-915` |
| `GameOverEventHandler` | `MainMenu` | `B` | — | `ui/input_handlers.py:917-921` |
| `GameOverEventHandler` | `[*]` | `Q` lanza `QuitWithoutSaving` | — | `ui/input_handlers.py:923-925` |

Además de las transiciones por tecla, el bucle principal puede forzar un regreso
a `MainMenu` al detectar Escape **antes** de que el evento llegue al handler,
guardando la partida primero — salvo cuando el handler activo es
`StairsConfirmationHandler` (`main.py:92-101`).

## 🔄 Máquina del menú de debug

`DebugMenuHandler` y sus submenús heredan de `AskUserEventHandler`; F1 siempre
vuelve al nivel anterior (`ui/debug_menu.py:40-42`, `121-123`, `167-170`,
`233-236`, `300-303`). La tecla 3 no abre pantalla: activa/desactiva god mode en
el sitio y regresa al juego (`ui/debug_menu.py:50-79`).

```mermaid
stateDiagram-v2
    MainGame --> DebugMenu: F1 (input_handlers.py:836-839)
    DebugMenu --> MainGame: F1 (debug_menu.py:40-42)
    DebugMenu --> DebugGoToFloor: 1 (debug_menu.py:47-48)
    DebugMenu --> DebugEditStats: 2 (debug_menu.py:48)
    DebugMenu --> MainGame: 3 god mode ON/OFF (debug_menu.py:49)
    DebugMenu --> DebugAddItem: 4 (debug_menu.py:51-52)
    DebugMenu --> DebugSpawnEnemy: 5 (debug_menu.py:53)
    DebugGoToFloor --> DebugMenu: F1 (debug_menu.py:121-123)
    DebugEditStats --> DebugMenu: F1 (debug_menu.py:167-170)
    DebugAddItem --> DebugMenu: F1 (debug_menu.py:233-236)
    DebugSpawnEnemy --> MainGame: spawn OK (debug_menu.py:310-317)
    DebugGoToFloor --> MainGame: 1-9 salta de piso (debug_menu.py:126-137)
    DebugEditStats --> DebugEditStats: H / M / P / D (debug_menu.py:172-190)
    DebugAddItem --> DebugAddItem: 1-9 agrega ítem (debug_menu.py:244-260)
```

| From | To | Trigger | Effect | Code |
|---|---|---|---|---|
| juego | `DebugMenuHandler` | F1 | abre menú | `ui/debug_menu.py:40-42` (vía `MainGameEventHandler.ev_keydown`, `ui/input_handlers.py:836-839`) |
| `DebugGoToFloorHandler` | juego | dígito 1-9 | `game_world.current_floor = n-1` + `generate_floor()` + `update_fov()` | `ui/debug_menu.py:126-137` |
| `DebugEditStatsHandler` | se mantiene | `H`/`M`/`P`/`D` | curar, +10 max HP, +2 poder, +2 defensa | `ui/debug_menu.py:172-190` |
| `DebugMenuHandler` | juego | `3` | god mode: guarda stats en `engine.debug_original_stats` y fija 9999/99, o los restaura | `ui/debug_menu.py:50-79` |
| `DebugAddItemHandler` | se mantiene | dígito 1-9 | agrega copia de fábrica al inventario | `ui/debug_menu.py:244-260` |
| `DebugSpawnEnemyHandler` | juego | dígito 1-7 | `factory.spawn()` en la posición del jugador | `ui/debug_menu.py:310-317` |

## 🔎 Hallazgos

- **Dos rutas de Escape divergen.** El bucle principal intercepta Escape antes
  del handler y guarda antes de volver al menú (`main.py:92-101`), pero
  `MainGameEventHandler.ev_keydown` también traduce Escape en un regreso a
  `MainMenu` sin guardar (`ui/input_handlers.py:830-834`). La ruta que se ejecuta
  depende de que el evento sea `KeyDown` interceptado primero en `main.py`; el
  atajo del handler queda como segunda vía sin guardado.
- **`ev_quit` guarda desde cualquier handler.** Cerrar la ventana desde el menú
  principal llama `BaseEventHandler.ev_quit`, que referencia `self.engine` si
  existe (`ui/input_handlers.py:88-96`) — pero `MainMenu` sobrescribe `ev_quit`
  y solo lanza `SystemExit` (`core/setup_game.py:510-514`), así que el guardado
  general solo aplica a handlers con motor.
- **`LookHandler` y los handlers de objetivo comparten cursor.**
  `SingleRangedAttackHandler` y `AreaRangedAttackHandler` reutilizan
  `SelectIndexHandler` y no regresan a `MainGameEventHandler` directamente:
  devuelven la `Action` del callback, y el ciclo del handler decide la siguiente
  pantalla (`ui/input_handlers.py:669-674`, `708-713`).
- **`AskUserEventHandler` y paginación.** En `InventoryEventHandler`, las teclas
  `,` y `.` navegan páginas y devuelven `None` (no cierran el menú),
  `ui/input_handlers.py:517-524`; cualquier otra tecla no válida sale por
  `AskUserEventHandler.on_exit` (`ui/input_handlers.py:191-207`).

## ❓ Preguntas abiertas

- `PopupMessage` puede anidarse (su `parent` es otro `BaseEventHandler`,
  `ui/input_handlers.py:111-113`), pero el código actual solo lo instancia con
  padre `MainMenu` (`core/setup_game.py:316-329`). TBD (owner: TBD) — ¿hay uso
  previsto anidado?
