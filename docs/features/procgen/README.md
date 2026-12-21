---
title: Generación procedural
owner: TBD
sources:
  - systems/procgen.py
  - core/game_map.py
  - core/tile_types.py
  - entities/factories.py
  - entities/entity.py
  - core/setup_game.py
  - systems/actions.py
  - ui/debug_menu.py
verified: 9ee2409
status: current
---

# 🗺️ Generación procedural

`procgen` genera proceduralmente cada piso de la mazmorra: crea salas de cuatro formas
distintas, las conecta con túneles en L, añade habitaciones secretas y coloca enemigos y
objetos según tablas de probabilidad ponderadas por piso. El punto de entrada es
`generate_dungeon` (`systems/procgen.py:generate_dungeon`), invocado por
`GameWorld.generate_floor` (`core/game_map.py:GameWorld.generate_floor`).

## 👥 Quién lo usa

- `core/setup_game.py:setup_game` — genera el primer piso al iniciar una partida y fija los
  parámetros del mapa: 80×43 tiles, `max_rooms=15`, salas de 6 a 10 tiles (`core/setup_game.py:51-57`).
- `TakeStairsAction.perform` (`systems/actions.py:TakeStairsAction.perform`) — al pisar las
  escaleras (`>`), llama a `generate_floor()` para crear el siguiente piso.
- `DebugGoToFloorHandler` (`ui/debug_menu.py:DebugGoToFloorHandler`) — salto de debug a un piso
  arbitrario: fija `current_floor` y llama a `generate_floor()` (`ui/debug_menu.py:127-128`).

Casos de uso principales (uno por línea):

- **Nuevo piso**: el jugador baja por las escaleras y se genera un mapa completo nuevo.
- **Inicio de partida**: se genera el piso 1 con el jugador colocado en el centro de la primera sala.
- **Debug**: salto directo a cualquier piso para pruebas.

## 🧩 Componentes (C4 nivel 3)

```mermaid
flowchart TB
    subgraph orch["Orquestación"]
        gw["GameWorld.generate_floor"]
        gen["generate_dungeon"]
    end
    subgraph rooms["Salas (Room)"]
        rect["RectangularRoom"]
        circ["CircularRoom"]
        lshape["LShapedRoom"]
        tshape["TShapedRoom"]
        conn["get_room_connection_point"]
    end
    subgraph tunnels["Túneles y salas secretas"]
        tunnel["tunnel_between"]
        secrets["generate_secret_rooms"]
        connect["connect_secret_room"]
    end
    subgraph pop["Poblado de entidades"]
        place["place_entities"]
        maxv["get_max_value_for_floor"]
        rand["get_entities_at_random"]
    end
    subgraph tables["Tablas por piso"]
        tmon["max_monsters_by_floor / max_items_by_floor"]
        tchances["enemy_chances / item_chances / food_chances"]
    end
    subgraph support["Soporte"]
        gm["GameMap"]
        tiles["tile_types (floor, wall, down_stairs, door)"]
        factories["entity_factories (plantillas Actor/Item)"]
        spawn["Entity.spawn"]
        rng["random (stdlib) + tcod.los.bresenham"]
    end

    gw --> gen
    gen --> rect
    gen --> circ
    gen --> lshape
    gen --> tshape
    gen --> conn
    conn --> tunnel
    gen --> secrets
    secrets --> connect
    gen --> place
    place --> maxv
    maxv --> tmon
    place --> rand
    rand --> tchances
    place --> spawn
    spawn --> factories
    rect --> gm
    tunnel --> tiles
    connect --> tiles
    gen --> gm
    rng --> tunnel
```

| Componente | Responsabilidad | Código |
|---|---|---|
| `GameWorld.generate_floor` | Incrementa `current_floor` y delega la creación del mapa a `generate_dungeon` | `core/game_map.py:167-182` |
| `generate_dungeon` | Orquesta todo: salas, túneles, secretas, poblado y escaleras | `systems/procgen.py:654-766` |
| `RectangularRoom` / `CircularRoom` / `LShapedRoom` / `TShapedRoom` | Geometría de cada sala (límites, centro, tiles internos, test de solape) | `systems/procgen.py:206-396` |
| `get_room_connection_point` | Punto de conexión en el borde de una sala, a 2 tiles de la pared, hacia el destino | `systems/procgen.py:451-473` |
| `tunnel_between` | Túnel en L entre dos puntos con `tcod.los.bresenham`; intenta dos esquinas y evita cruzar salas prohibidas | `systems/procgen.py:476-524` |
| `generate_secret_rooms` / `connect_secret_room` | Salas secretas fijas de 6×6 adyacentes a una sala existente, con pergamino en el centro y puerta | `systems/procgen.py:527-650` |
| `place_entities` | Decide cuántos monstruos/objetos/comida por sala y los coloca en tiles libres | `systems/procgen.py:400-448` |
| `get_max_value_for_floor` / `get_entities_at_random` | Lectura de las tablas por piso y sorteo ponderado | `systems/procgen.py:154-193` |
| `GameMap` | Estructura destino: grid de tiles, conjunto de entidades, límites, ubicación de escaleras | `core/game_map.py:33-139` |
| `tile_types` | Definiciones de tile: `floor`, `wall`, `down_stairs`, `door`, `SHROUD` | `core/tile_types.py:44-75` |
| `entity_factories` | Plantillas de `Actor` e `Item` (jugador, 7 enemigos, pergaminos, pociones, armas, comida) | `entities/factories.py:20-273` |
| `Entity.spawn` | Clona una plantilla (`copy.deepcopy`) y la añade al conjunto de entidades del mapa | `entities/entity.py:78-85` |

> Inferred: la separación entre `GameWorld` (configuración y ciclo de pisos) y `systems/procgen.py`
> (algoritmos) existe para poder regenerar pisos con la misma configuración sin duplicar lógica;
> el propio código no lo explica.

## 🌐 Dependencias externas

- **`tcod`** — `tcod.los.bresenham` para trazar los túneles y `tcod.console.Console` para renderizar
  el mapa (`systems/procgen.py:476-524`, `core/game_map.py:111-139`).
- **`random` (stdlib)** — todo el azar del generador: posiciones, tipos de sala, sorteo ponderado
  (`random.choices`) y rangos (`random.randint`) (`systems/procgen.py:677-700`, `systems/procgen.py:193`).
- **`numpy`** — el grid de tiles y las máscaras `visible`/`explored` son arrays de NumPy
  (`core/game_map.py:40-51`, `core/tile_types.py:8-27`).

## 📚 Subdocumentos

| Documento | Estado |
|---|---|
| [data.md](data.md) | Existe: entidades (`GameMap`, `Room`, tiles, tablas por piso, plantillas) y diccionario de datos. |
| `states.md` | **No existe (omitido).** El material de `procgen` (tiles, límites de sala, tablas) se crea una vez por piso y no tiene campos de estado con transiciones de ciclo de vida. Las máscaras `visible`/`explored` y `visited_rooms` se actualizan fuera de esta feature (FOV y exploración, `core/game_map.py:46-55`). |
| [flows.md](flows.md) | Existe: flujo crítico `generate_dungeon` con rutas de fallo, en tres diagramas (salas/túneles, poblado, salas secretas). |

## 🔗 Véase también

- [Arquitectura general](../../arquitectura.md)
- [Glosario](../../glossary.md)
