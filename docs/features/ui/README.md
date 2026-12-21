---
title: Interfaz y controles
owner: TBD
sources:
  - main.py
  - ui/**
  - core/setup_game.py
  - core/engine.py
  - core/game_map.py
  - systems/rendering.py
verified: 9ee2409
status: current
---

# ⌨️ Interfaz y controles

`ui` es la capa de presentación e interacción del juego: es la única parte que el
jugador ve. Incluye el bucle principal que consume eventos de `tcod` y presenta
frames (`main.py:62-107`), la jerarquía de *handlers* de entrada que decide qué
tecla produce qué acción o cambio de pantalla (`ui/input_handlers.py`), el menú
principal con pantalla de nombre, leyenda y controles (`core/setup_game.py:224-514`),
el menú de debug para desarrollo (`ui/debug_menu.py`), el registro de mensajes
(`ui/message_log.py`), los widgets reutilizables (`ui/widgets.py`) y el dibujado
del HUD sobre la consola (`systems/rendering.py`, `core/engine.py:126-161`).

Casos de uso principales (uno por línea):

- **Jugar una partida**: el jugador pulsa teclas; `MainGameEventHandler.ev_keydown`
  (`ui/input_handlers.py:813-875`) las convierte en `Action` o en otro handler.
- **Consultar información**: inventario (`i`), estadísticas (`c`), historial de
  mensajes (`h`), mirar el mapa (`/`), nombres bajo el cursor del ratón
  (`systems/rendering.py:55-68`).
- **Pantallas del menú**: nueva partida, continuar, leyenda y controles
  (`core/setup_game.py:302-514`).
- **Muerte y reinicio**: pantalla de *Game Over* con nueva partida, volver al menú
  o salir (`ui/input_handlers.py:878-927`).
- **Desarrollo**: menú de debug con F1 — ir a piso, editar stats, god mode,
  agregar ítems y spawn de enemigos (`ui/debug_menu.py`).

## 🧩 Componentes (C4 nivel 3)

```mermaid
flowchart TB
    subgraph bucle["Bucle principal (main.py)"]
        mainloop["main() — event loop + present"]
    end
    subgraph handlers["Handlers de entrada (ui/input_handlers.py)"]
        base["BaseEventHandler"]
        eh["EventHandler"]
        maingame["MainGameEventHandler"]
        ask["AskUserEventHandler (pantallas modales)"]
        gameover["GameOverEventHandler"]
        history["HistoryViewer"]
        popup["PopupMessage"]
    end
    subgraph menus["Pantallas y menús (core/setup_game.py, ui/debug_menu.py)"]
        mainmenu["MainMenu"]
        nameentry["get_player_name"]
        debug["DebugMenuHandler (+4 submenús)"]
    end
    subgraph render["Renderizado"]
        enginerender["Engine.render (core/engine.py)"]
        maprender["GameMap.render (core/game_map.py)"]
        hud["systems/rendering.py (barras, HUD)"]
        widgets["ui/widgets.py (draw_frame_with_title)"]
    end
    subgraph datosui["Datos de UI"]
        msglog["ui/message_log.py"]
        colors["ui/colors.py"]
        renderorder["ui/render_order.py"]
        eqtypes["ui/equipment_types.py"]
    end
    mainloop -->|"eventos tcod"| base
    base --> eh
    eh --> maingame
    eh --> ask
    eh --> gameover
    maingame -->|"h"| history
    mainloop --> popup
    mainloop --> mainmenu
    mainmenu --> nameentry
    maingame -->|"F1"| debug
    eh --> enginerender
    enginerender --> maprender
    enginerender --> hud
    enginerender --> msglog
    maprender --> renderorder
    ask --> widgets
    hud --> colors
    mainmenu --> colors
    msglog --> colors
```

> Inferred: `ui/equipment_types.py` se agrupa aquí porque define el tipo de
> equipo (`EquipmentType`) que la UI muestra como "(Equipado)" en el inventario
> (`ui/input_handlers.py:478-483`), aunque lo consumen principalmente las
> entidades y el equipamiento.

| Componente | Responsabilidad | Código |
|---|---|---|
| `main()` | Crea contexto tcod (80x50) y consola raíz, reparte eventos, presenta frames, guarda al salir | `main.py:41-107` |
| `save_game()` | Guarda solo si el handler activo es un `EventHandler` con motor activo | `main.py:33-37` |
| `BaseEventHandler` | Base de despacho de eventos; define el tipo de retorno `ActionOrHandler` | `ui/input_handlers.py:64-103` |
| `EventHandler` | Handlers con motor: ejecuta acciones, decide transición a Game Over o subida de nivel | `ui/input_handlers.py:135-173` |
| `AskUserEventHandler` | Pantallas modales; cualquier tecla/clic sale por defecto | `ui/input_handlers.py:176-207` |
| `MainGameEventHandler` | Mapa de teclas del juego a acciones o pantallas; ejecuta el turno completo | `ui/input_handlers.py:789-875` |
| Pantallas modales | Inventario (usar/soltar, paginado), stats, subida de nivel, mirar, historial, escaleras, ataques con objetivo | `ui/input_handlers.py:209-786` |
| `GameOverEventHandler` | Menú de fin de partida (N/B/Q) | `ui/input_handlers.py:878-927` |
| `HistoryViewer` | Historial de mensajes navegable en ventana grande | `ui/input_handlers.py:938-998` |
| `PopupMessage` | Mensaje emergente sobre la pantalla actual; cualquier tecla vuelve | `ui/input_handlers.py:106-133` |
| `MainMenu` | Menú principal con imagen de fondo, nueva partida, continuar, leyenda, controles | `core/setup_game.py:224-514` |
| `get_player_name` | Entrada de texto del nombre con cursor parpadeante | `core/setup_game.py:107-205` |
| `fade_to_black` | Transición de desvanecimiento entre pantallas | `core/setup_game.py:208-221` |
| Menú de debug | F1: ir a piso, editar stats, god mode, agregar ítem, spawn enemigo | `ui/debug_menu.py:31-340` |
| `Engine.render` | Compone el frame: mapa, log, barras, piso, estados, nombres | `core/engine.py:126-161` |
| `GameMap.render` | Dibuja tiles (visible/explorado/SHROUD) y entidades ordenadas | `core/game_map.py:111-136` |
| `systems/rendering.py` | Widgets del HUD: barras HP/XP, piso, panel de estados, nombres | `systems/rendering.py:37-180` |
| `MessageLog` | Registro de mensajes apilables y su renderizado | `ui/message_log.py:53-148` |
| `colors` | Paleta RGB central para mensajes, barras y menús | `ui/colors.py:1-39` |
| `RenderOrder` | Orden Z de entidades (cadáver < ítem < actor) | `ui/render_order.py:6-13` |

## ⌨️ Handlers de entrada (inventario completo)

| Handler | Acceso / trigger | Efecto al cerrar | Código |
|---|---|---|---|
| `MainMenu` | Estado inicial; Q o Escape sale | — | `core/setup_game.py:224` |
| `MainGameEventHandler` | Teclas de juego | — | `ui/input_handlers.py:789` |
| `InventoryActivateHandler` | `i` | Vuelve tras elegir ítem (acción de usar/equipar) | `ui/input_handlers.py:554` |
| `InventoryDropHandler` | `f` | Vuelve tras elegir ítem (acción de soltar) | `ui/input_handlers.py:574` |
| `CharacterScreenEventHandler` | `c` | Cualquier tecla o clic | `ui/input_handlers.py:209` |
| `LevelUpEventHandler` | Subida de nivel automática | Elegir a/b/c; clic deshabilitado | `ui/input_handlers.py:343` |
| `LookHandler` | `/` | Enter o cualquier tecla | `ui/input_handlers.py:649` |
| `SingleRangedAttackHandler` | Consumibles (confusión) | Enter confirma objetivo | `ui/input_handlers.py:658` |
| `AreaRangedAttackHandler` | Consumibles (bola de fuego) | Enter confirma objetivo | `ui/input_handlers.py:677` |
| `StairsConfirmationHandler` | `e` sobre escaleras | Enter baja; otra tecla cancela | `ui/input_handlers.py:715` |
| `HistoryViewer` | `h` | Cualquier tecla no cursor | `ui/input_handlers.py:938` |
| `GameOverEventHandler` | Muerte del jugador | N/B/Q | `ui/input_handlers.py:878` |
| `PopupMessage` | Errores de carga en el menú | Cualquier tecla | `ui/input_handlers.py:106` |
| `DebugMenuHandler` (+4 submenús) | `F1` | F1 vuelve al juego | `ui/debug_menu.py:31` |

## 🌐 Dependencias externas

- **tcod**: contexto y ventanas (`tcod.context.new`, `main.py:46-55`), consolas
  (`tcod.console.Console`, `main.py:56`), eventos (`tcod.event.wait`, `main.py:81`),
  tilesheet (`tcod.tileset.load_tilesheet`, `main.py:44-48`), cursor SDL
  (`tcod.sdl.mouse.show`, `main.py:59`) y `libtcodpy` para alineación de texto
  (`ui/input_handlers.py:22`).
- **Recursos embebidos**: tilesheet `assets/fonts/dejavu10x10_gs_tc.png`
  (`main.py:38-40`) e imagen de fondo del menú `assets/images/menu_background.png`
  (`core/setup_game.py:36-41`), resueltos vía `sys._MEIPASS` en el ejecutable.
- Consumo del motor: `Engine.render`, `Engine.handle_enemy_turns`,
  `Engine.update_fov` (`core/engine.py:85-161`) y `systems.actions`
  (`ui/input_handlers.py:12-21`).

## 🔗 Consume y consumido por

- Consume: `core.engine` (turnos, FOV, render del motor), `systems.actions`
  (acciones), `core.savegame` (guardado y carga), `components.consumable`
  (los consumibles crean los handlers de objetivo, ver
  [consumables](../consumables/README.md)), `entities.factories` (debug menu).
- Consumido por: es el punto de entrada del juego; ninguna otra feature consume
  la UI salvo las que le envían mensajes (`message_log.add_message`) y las que
  instancian handlers (consumables, inventario — ver
  [inventory](../inventory/README.md)).

## 📚 Subdocumentos

- [data.md](data.md) — estructuras del log de mensajes, `RenderOrder`,
  `EquipmentType`, paleta de colores y constantes de pantalla. **Escrito.**
- [states.md](states.md) — máquina de estados de handlers y menú de debug. **Escrito.**
- [flows.md](flows.md) — turno, frame de render, menú principal, muerte. **Escrito.**

## ❓ Preguntas abiertas

- El atributo `last_player_name` de `MainMenu` (`core/setup_game.py:231-233`) se
  usa para reutilizar el nombre sin volver a pedirlo, pero `MainMenu` se
  instancia nuevo en cada regreso al menú (`main.py:62-63`), así que casi siempre
  vale `None`. TBD (owner: TBD) — ¿es intencional reusarlo solo dentro de la
  misma instancia de menú?
- La tecla "esperar" está definida solo como espacio (`WAIT_KEYS`,
  `ui/input_handlers.py:53-56`); no hay tecla alternativa documentada en la
  pantalla de controles. TBD (owner: TBD).

## 🔗 Véase también

[Data](data.md) · [States](states.md) · [Flows](flows.md) ·
[savegame](../savegame/README.md) · [combat](../combat/README.md) ·
[inventory](../inventory/README.md) · [consumables](../consumables/README.md) ·
[enemy-ai](../enemy-ai/README.md) · [hunger](../hunger/README.md) ·
[procgen](../procgen/README.md)
