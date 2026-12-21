---
title: Combate por turnos
owner: TBD
sources:
  - systems/actions.py
  - core/engine.py
  - components/fighter.py
  - components/level.py
  - entities/entity.py
  - entities/factories.py
  - ui/input_handlers.py
verified: 9ee2409
status: current
---

# ⚔️ Combate por turnos

`combat` es el núcleo del juego por turnos: el jugador actúa (moverse, atacar cuerpo
a cuerpo al "bump", esperar, recoger, bajar escaleras), esa acción dispara un turno
completo en `MainGameEventHandler.handle_action` (`ui/input_handlers.py:790-811`) —
efectos del jugador, turno de todos los enemigos, recalculo de FOV, habitaciones
visitadas y avance del contador global — y la resolución del daño vive en
`Fighter` (`components/fighter.py`) con la fórmula de `MeleeAction.perform`
(`systems/actions.py:198-238`). La recompensa por matar (XP) y la subida de nivel
con menú de mejora viven en `Level` (`components/level.py`).

Casos de uso principales (uno por línea):

- **Ciclo de turno**: el jugador pulsa una tecla de movimiento o espacio; si la acción
  es posible, se ejecutan en orden `fighter.on_turn_end` (jugador), `hunger.on_turn_end`,
  `handle_enemy_turns`, `update_fov`, `update_visited_rooms` e `increment_turn`
  (`ui/input_handlers.py:790-811`).
- **Ataque por embestida**: moverse hacia una casilla ocupada por un actor ejecuta
  `MeleeAction` en vez de moverse (`BumpAction.perform`, `systems/actions.py:264-272`).
- **Daño y muerte**: `damage = atacante.power − objetivo.defense`, mínimo 1 punto;
  el `hp` en 0 mata al actor y, si el muerto es un enemigo, el jugador gana su
  `xp_given` (`systems/actions.py:231-238`, `components/fighter.py:157-159`).
- **Subida de nivel**: al acumular XP suficiente el juego abre el menú
  `LevelUpEventHandler` para elegir +20 HP, +1 fuerza o +1 defensa
  (`ui/input_handlers.py:343-413`).
- **Muerte del jugador**: el manejador vuelve a `GameOverEventHandler`, se borra el
  archivo de partida guardada y el cadáver queda como `%`
  (`ui/input_handlers.py:147-160`, `components/fighter.py:122-160`).

## 👥 Quién lo usa

- `MainGameEventHandler.ev_keydown` (`ui/input_handlers.py:813-827`) — convierte las
  teclas de `MOVE_KEYS` (`ui/input_handlers.py:41-51`) en `BumpAction` y las de
  `WAIT_KEYS` (`ui/input_handlers.py:53-55`) en `WaitAction`; otras teclas abren
  submanejadores (inventario, escaleras, estadísticas) que también devuelven acciones.
- Las IAs de la feature [enemy-ai](../enemy-ai/README.md) devuelven estas mismas
  acciones: `HostileEnemy` ataca con `MeleeAction` y se mueve con `MovementAction`
  (`components/ai.py`, documentado allí).
- `Engine.handle_enemy_turns` (`core/engine.py:85-99`) — ejecuta el turno de cada
  actor con `ai` distinto del jugador y descuenta la invisibilidad del jugador.
- `core/savegame.py` — persiste los campos de `Fighter` y `Level` (incluidos los
  contadores de efectos temporales) en el savegame v2 (`core/savegame.py:149-168`).
- `ui/debug_menu.py` — el modo dios del menú debug reescribe directamente
  `Fighter.max_hp`, `hp`, `base_defense` y `base_power` del jugador
  (`ui/debug_menu.py:54-81`).

## 🧩 Componentes (C4 nivel 3)

```mermaid
flowchart TB
    subgraph entrada["Entrada (ui/input_handlers.py)"]
        main_h["MainGameEventHandler"]
        levelup_h["LevelUpEventHandler"]
        gameover_h["GameOverEventHandler"]
    end
    subgraph acciones["Acciones (systems/actions.py)"]
        bump["BumpAction"]
        melee["MeleeAction"]
        move["MovementAction"]
        wait["WaitAction"]
        pickup["PickupAction"]
        stairs["TakeStairsAction"]
    end
    subgraph motor["Motor (core/engine.py)"]
        turn["handle_action: pipeline de turno"]
        enemies["Engine.handle_enemy_turns"]
        fov["Engine.update_fov"]
        rooms["Engine.update_visited_rooms"]
        count["Engine.increment_turn"]
    end
    subgraph stats["Estadisticas de actor (components/)"]
        fighter["Fighter (hp, power, defense, efectos)"]
        level["Level (XP y subidas)"]
        equip["Equipment (bonos)"]
        hunger["Hunger (hit_chance, penalizaciones)"]
    end

    main_h --> bump
    bump -->|"actor en destino"| melee
    bump -->|"destino libre"| move
    main_h --> wait
    main_h --> pickup
    main_h --> stairs
    main_h -->|"accion valida"| turn
    turn --> fighter
    turn --> hunger
    turn --> enemies
    turn --> fov
    turn --> rooms
    turn --> count
    melee -->|"take_damage"| fighter
    fighter -->|"hp == 0"| level
    level -->|"requires_level_up"| levelup_h
    fighter -->|"hp == 0 (jugador)"| gameover_h
    fighter -->|"bonos"| equip
    melee -->|"hit_chance"| hunger
```

| Componente | Responsabilidad | Código |
|---|---|---|
| `MainGameEventHandler.handle_action` | Pipeline de turno: ejecutar la acción, manejar `Impossible`, efectos de fin de turno, enemigos, FOV, habitaciones, contador | `ui/input_handlers.py:790-811` |
| `BumpAction` | Decide atacar (actor en destino) o moverse | `systems/actions.py:261-272` |
| `MeleeAction` | Tirada de golpe, cálculo de daño, mensajes y muerte del objetivo | `systems/actions.py:195-238` |
| `MovementAction` | Validación de límites, tiles caminables y entidades bloqueantes | `systems/actions.py:241-258` |
| `WaitAction` / `PickupAction` / `TakeStairsAction` | Pasar turno, recoger objeto, bajar escaleras | `systems/actions.py:138-158`, `systems/actions.py:49-76` |
| `Fighter` | Salud, defensa, poder, chance de golpe, efectos temporales, daño y muerte | `components/fighter.py:35-218` |
| `Level` | XP acumulada, umbral por nivel y las tres mejoras al subir | `components/level.py:22-104` |
| `Engine` | Contador global `turn_count`, turnos de enemigos, FOV, habitaciones visitadas | `core/engine.py:56-121` |

> Inferred: el "turno" de este juego no es por velocidad ni por INITIATIVE: una
> acción del jugador que no falle por `Impossible` equivale a exactamente un turno
> completo de todos los actores; `WaitAction` es la forma explícita de gastar un
> turno sin hacer nada (`systems/actions.py:138-143`).

## 🌐 Dependencias externas

- **`tcod`** — `compute_fov` recalcula el campo de visión con radio 8 desde los tiles
  transparentes (`core/engine.py:115-121`); el despacho de teclado/mouse usa el
  despachador propio `dispatch_event` (`ui/input_handlers.py:1001-1010`).
- **`random` (stdlib)** — la tirada de golpe cuerpo a cuerpo, `random.randint(1, 100)`
  contra `hit_chance` (`systems/actions.py:206-207`).
- **`numpy`** — las matrices `tiles`, `visible` y `explored` del mapa que el pipeline
  de turno actualiza (`core/game_map.py:33-49`).

## 📚 Subdocumentos

| Documento | Estado |
|---|---|
| [data.md](data.md) | Existe: entidades `Actor`/`Fighter`/`Level`/`Equipment`/`Hunger`, diccionario de datos y números de daño/XP de las plantillas. |
| [states.md](states.md) | Existe: ciclo de vida vivo/muerto del actor y ciclo de subida de nivel. |
| [flows.md](flows.md) | Existe: ciclo de turno, resolución cuerpo a cuerpo y subida de nivel, con rutas de fallo (`Impossible`). |

## 🔗 Véase también

- [Arquitectura general](../../arquitectura.md)
- [Glosario](../../glossary.md)
- [enemy-ai](../enemy-ai/README.md) — quién ejecuta `MeleeAction` y `MovementAction`
  en el turno enemigo y con qué heurísticas decide.
