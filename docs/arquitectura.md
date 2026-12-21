---
title: Arquitectura de ROGUETHON
owner: TBD
sources:
  - main.py
  - core/**
  - components/**
  - entities/**
  - systems/**
  - ui/**
verified: 9ee2409
status: current
---

# 🏗️ Arquitectura de ROGUETHON

Mapa de la estructura del proyecto y del flujo de ejecución, con referencias al código
(`ruta:línea`) verificadas contra el repositorio.

## 🗂️ 1. Estructura y dependencias entre módulos

```mermaid
flowchart TB
    subgraph entrada["Entrada y ciclo de vida"]
        main["main.py<br/>Bucle principal: render, eventos, guardado<br/>main.py:41"]
        setup["setup_game<br/>Menú principal, nueva partida, carga<br/>core/setup_game.py:228"]
    end

    subgraph ui["Interfaz (ui/)"]
        input["input_handlers<br/>Teclas → acciones y pantallas<br/>ui/input_handlers.py:75"]
        debug["debug_menu<br/>Menú F1: pisos, stats, god mode<br/>ui/debug_menu.py:31"]
        log["message_log<br/>Registro de mensajes<br/>ui/message_log.py:53"]
        widgets["widgets<br/>Marco con título sin draw_frame(title)<br/>ui/widgets.py:12"]
    end

    subgraph core["Núcleo (core/)"]
        engine["Engine<br/>Turnos, FOV, enemigos, guardado<br/>core/engine.py:42"]
        world["GameMap / GameWorld<br/>Mapa por piso y generación<br/>core/game_map.py:33"]
    end

    subgraph systems["Sistemas (systems/)"]
        procgen["procgen<br/>Salas, túneles, secretas, spawns<br/>systems/procgen.py:654"]
        actions["actions<br/>Mover, atacar, recoger, equipar<br/>systems/actions.py:30"]
        rendering["rendering<br/>Barras HUD, nivel, efectos, nombres<br/>systems/rendering.py:71"]
    end

    subgraph entities_g["Entidades (entities/)"]
        entity["Entity / Actor / Item<br/>Modelo base con componentes<br/>entities/entity.py:38"]
        factories["factories<br/>Plantillas de enemigos e ítems<br/>entities/factories.py:20"]
    end

    subgraph comps["Componentes (components/)"]
        ai["IA de enemigos<br/>Hostil, confundido, ranged, mimic, dragón<br/>components/ai.py:170"]
        fighter["Fighter<br/>HP, defensa, poder, muerte<br/>components/fighter.py:35"]
        level["Level<br/>Experiencia y nivel<br/>components/level.py:22"]
        inv["Inventory / Equipment<br/>Inventario y ranuras<br/>components/inventory.py:29"]
        consumable["Consumable<br/>Pociones y pergaminos<br/>components/consumable.py:49"]
        hunger["Hunger<br/>Hambre y penalizaciones<br/>components/hunger.py:16"]
    end

    save[("savegame.sav<br/>formato v2: cabecera + sha256 + JSON/LZMA")]

    main -->|"Abre el menú principal"| setup
    main -->|"Despacha eventos de teclado"| input
    main -->|"Renderiza y procesa tareas por frame"| engine
    setup -->|"Crea o carga el Engine"| engine
    setup -->|"Construye el GameWorld"| world
    setup -->|"Copia jugador e ítems iniciales"| factories
    setup -->|"Abre MainGameEventHandler"| input
    input -->|"Convierte teclas en Action"| actions
    input -->|"Ejecuta turnos y recalcula FOV"| engine
    input -->|"Abre el menú de debug"| debug
    input -->|"Agrega mensajes al log"| log
    debug -->|"Modifica piso y estadísticas"| engine
    input -->|"Dibuja marcos con título"| widgets
    debug -->|"Dibuja marcos con título"| widgets
    rendering -->|"Dibuja marcos con título"| widgets
    setup -->|"Dibuja marcos con título"| widgets
    engine -->|"Ejecuta el turno de cada enemigo"| ai
    engine -->|"Delega el dibujo del HUD"| rendering
    engine -->|"Lee mapa y campo de visión"| world
    engine -->|"Serializa el estado al guardar"| save
    ai -->|"Usa acciones para moverse y atacar"| actions
    actions -->|"Mueve actores y cambia de piso"| world
    actions -->|"Aplica daño y muerte"| fighter
    actions -->|"Recoge, suelta y equipa ítems"| inv
    actions -->|"Activa pociones y pergaminos"| consumable
    actions -->|"Suma experiencia al matar"| level
    world -->|"Genera cada piso nuevo"| procgen
    procgen -->|"Instancia enemigos e ítems"| factories
    procgen -->|"Construye el GameMap"| world
    world -->|"Contiene actores e ítems"| entity
    entity -->|"Cada Actor hospeda su IA"| ai
    entity -->|"Expone components como Fighter"| fighter
    entity -->|"Expone components como Inventory"| inv
```

## 🔄 2. Ciclo de un turno

```mermaid
sequenceDiagram
    autonumber
    participant U as Jugador
    participant M as main.py
    participant H as MainGameEventHandler
    participant A as Action (systems/actions.py)
    participant E as Engine
    participant IA as IA de enemigos
    participant R as Rendering

    U->>M: Tecla (KeyDown)
    M->>H: handle_events(event)
    H->>H: ev_keydown → elige Action o handler
    H->>A: action.perform()
    alt Acción imposible
        A-->>H: raise Impossible
        H->>H: registra en el log y no pasa turno
    else Acción válida
        A->>E: muta el estado (mapa, componentes)
        H->>H: player.fighter.on_turn_end() + hunger.on_turn_end()
        H->>E: handle_enemy_turns()
        E->>IA: ai.perform() por cada enemigo
        H->>E: update_fov() + update_visited_rooms()
    end
    M->>E: on_render(console)
    E->>R: barras, nivel, efectos, nombres bajo el cursor
    M->>U: context.present(console)
```

Flujo resumido: **tecla → `Action.perform()` → `on_turn_end()` → turnos enemigos →
FOV → salas visitadas → render**.

## 🧭 3. Tour paso a paso

1. **Arranque y bucle principal** (`main.py:41`) — Carga el tileset, abre el contexto
   `tcod` 80×50 y cicla `on_render` → `context.present` → `process_scheduled_tasks` →
   espera de eventos y delega cada evento en el handler. `Quit` guarda si el jugador
   vive; `ESC` lo resuelve cada handler (en partida guarda y vuelve al menú; en menús
   modales cierra la ventana; en el menú principal sale sin guardar).
2. **Menú y partida** (`core/setup_game.py:228`) — `MainMenu`: `N` nueva partida,
   `C` continuar (`load_game`), `L` leyenda, `K` controles, `Q`/`ESC` salir.
   `new_game` (línea 49) arma `Engine` + `GameWorld` 80×43 con salas de 6–10, genera
   piso, calcula FOV y equipa daga y armadura de cuero.
3. **El Engine** (`core/engine.py:42`) — Estado completo del juego (jugador, mapa,
   mundo, log, turno) y coordinación de turnos enemigos, FOV, render y guardado.
4. **Generación procedural** (`systems/procgen.py:654`) — Salas rectangulares,
   circulares, en L y en T (25 % cada tipo), túneles en L con Bresenham, salas secretas
   (0–1, desde el piso 5 hasta 2) y spawns por tablas de piso. Escaleras en el centro de
   la última sala.
5. **La tecla se vuelve Action** (`ui/input_handlers.py:813`) — Mapeo de teclas:
   movimiento `BumpAction`, `G` recoger, `I` inventario, `F` soltar, `C` personaje,
   `H` historial, `/` examinar, `E` escaleras, `F1` debug.
6. **Ciclo de un turno** (`ui/input_handlers.py:790`) — `perform()` →
   `on_turn_end()` (Fighter, Hunger) → `handle_enemy_turns()` → `update_fov()` →
   `update_visited_rooms()`. Si la acción es imposible no pasa el turno.
7. **Acciones** (`systems/actions.py:30`) — `BumpAction` decide `MeleeAction` o
   `MovementAction`; `PickupAction`, `ItemAction`/`DropItem`, `EquipAction`,
   `WaitAction`, `TakeStairsAction`.
8. **Entidades y componentes** (`entities/entity.py:38`) — `Entity` → `Actor`/`Item`
   armados con `Fighter`, `Level`, `Inventory`/`Equipment`, `Consumable`, `Hunger` e IA.
9. **IA** (`components/ai.py:170`) — `HostileEnemy` (pathfinding, huida al 50 % de vida,
   retorno tras 10 turnos sin ver al jugador), `ConfusedEnemy`, `RangedEnemy`,
   `MimicAI`, `DragonAI`.
10. **Render** (`core/engine.py:126`) — `Engine.render` delega en `GameMap.render` +
    `message_log` + helpers de `systems/rendering.py`: nombres bajo el cursor (`:55`),
    barras de vida/XP (`:71`, `:95`), nivel (`:117`) y efectos activos (`:131`).
11. **Guardado y muerte** (`core/engine.py:163`) — `save_as` delega en
    `core/savegame.py` (formato v2: `RTNSAVE\0` + versión 2 + sha256 + JSON con tabla
    de objetos comprimido con `LZMA` en `savegame.sav`, escritura atómica con
    `os.replace`, sin `pickle`); `setup_game.load_game` inyecta `context`/`console` y
    rechaza los `.sav` v1/legacy con `SaveError`; `Fighter.die` borra el archivo
    resuelto por `core/paths.py` al morir el jugador.

## 🔎 4. Hallazgos del análisis

Estado al día (423 tests, ruff limpio):

- `Engine.increment_turn()` (`core/engine.py:81`) lo llaman los dos `handle_action`
  (`ui/input_handlers.py:162` y `:790`), así que `turn_count` avanza y
  `schedule_task`/`process_scheduled_tasks` tienen efecto; las acciones imposibles no
  consumen turno. `PlayerDied` ya no existe: la muerte se detecta por `is_alive` y lleva
  a `GameOverEventHandler`.
- El guardado vive en `core/savegame.py` y la ruta en `core/paths.py`. El formato v2
  usa JSON + LZMA con tabla de objetos (identidad y ciclos preservados) y no usa
  `pickle`; las partidas v1/legacy se rechazan con `SaveError`. El decoder valida
  cabecera/versión/checksum, descomprime LZMA multi-stream acotado (16 MiB, memlimit
  64 MiB), exige tipos/rangos por campo, dtypes exactos de arrays e invariantes de
  grafo (backrefs, dimensiones mundo/mapa y ownership de IAs).
- Deduplicación hecha: `BaseAI` concentra los helpers compartidos (`components/ai.py:41`)
  que usan `HostileEnemy` (`:170`), `RangedEnemy` (`:277`), `MimicAI` y `DragonAI`; las
  salas comparten `BaseRoom` (`systems/procgen.py:206`) y `_add_rect_tiles` (`:199`).
- Cobertura: `MainMenu`, `get_player_name`, `fade_to_black` y la rama `N` de
  `GameOverEventHandler` quedaron cubiertos en `tests/test_setup_game.py`; sin herencia de
  `EventDispatch` (despacho propio `dispatch_event`) y la imagen del menú vía
  `tcod.image.Image.from_file`, sin warnings de deprecación de tcod 21.
