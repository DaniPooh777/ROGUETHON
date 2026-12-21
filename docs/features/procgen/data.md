---
title: Generación procedural — modelo de datos
owner: TBD
sources:
  - systems/procgen.py
  - core/game_map.py
  - core/tile_types.py
  - entities/factories.py
  - entities/entity.py
verified: 9ee2409
status: current
---

# 🗺️ Generación procedural — modelo de datos

La generación procedural no tiene almacenamiento propio: su salida son los campos del `GameMap`
(grid de tiles, conjunto de entidades, lista de salas). El modelo consta de la estructura
destino (`GameMap`), la geometría virtual de las salas (`Room`), los tipos de tile
(`tile_types`), las tablas de aparición por piso y las plantillas de entidad de
`entities/factories.py`.

```mermaid
erDiagram
    GameMap ||--o{ Room : "dungeon.rooms (x1, y1, x2, y2)"
    GameMap ||--o{ EntityInstance : "dungeon.entities (set)"
    GameMap }o--|| TileType : "tiles[x, y]"
    Room }o..o{ EntityInstance : "colocadas por place_entities"
    FloorTable }o--|| EntityTemplate : "pondera plantillas"
    EntityTemplate ||..o{ EntityInstance : "Entity.spawn (deepcopy)"

    GameMap {
        int width
        int height
        ndarray tiles "fill_value=wall, order F"
        ndarray visible
        ndarray explored
        tuple_int_int downstairs_location
        list rooms
        set_int visited_rooms
    }
    Room {
        int x1 "y1, x2, y2"
        string tipo "rectangular | circular | L | T"
        string orientation "NE SE NW SW o up down left right"
    }
    TileType {
        bool walkable
        bool transparent
        int32 ch
        uint8_3 fg "RGB"
        uint8_3 bg "RGB"
    }
    FloorTable {
        int floor_min "piso desde el que aplica"
        int value "maximo por sala"
        int weight "peso relativo"
    }
    EntityTemplate {
        string name
        string char
        tuple_int3 color
        bool blocks_movement
    }
    EntityInstance {
        int x
        int y
        string name
    }
```

## 📋 Diccionario de datos

### `GameMap` (`core/game_map.py:33-56`)

| Campo | Tipo | Significado | Valores válidos | Escrito por |
|---|---|---|---|---|
| `tiles` | `np.ndarray` de `tile_dt` | Grid de tiles del piso; se inicializa todo a `wall` | `tile_types.floor`, `wall`, `down_stairs`, `door` | `generate_dungeon` y helpers al tallar salas/túneles |
| `visible` | `np.ndarray[bool]` | Tiles en el FOV del jugador en este turno | `True`/`False` | `Engine.update_fov` (fuera de esta feature) |
| `explored` | `np.ndarray[bool]` | Tiles vistos alguna vez | `True`/`False` | `Engine.update_fov` (fuera de esta feature) |
| `downstairs_location` | `tuple[int, int]` | Posición de las escaleras hacia abajo | coordenadas dentro del mapa | `generate_dungeon` (`systems/procgen.py:763-766`) |
| `rooms` | `list[tuple[int, int, int, int]]` | Salas como `(x1, y1, x2, y2)`, para el seguimiento de exploración | cajas dentro del mapa | `generate_dungeon` (`systems/procgen.py:758`) |
| `visited_rooms` | `set[int]` | Índices de las salas visitadas por el jugador | índices de `rooms` | fuera de esta feature (`core/game_map.py:55`) |
| `entities` | `set[Entity]` | Todas las entidades del piso (jugador, enemigos, ítems) | instancias de `Entity` | `Entity.__init__`, `Entity.spawn`, `Entity.place` |

### Tiles (`core/tile_types.py:8-75`)

Cada tile es un registro estructurado (`tile_dt`) con `walkable`, `transparent` y dos juegos de
gráficos (`dark` fuera de FOV, `light` dentro de FOV), cada uno con `ch` (carácter Unicode),
`fg` y `bg` (RGB). Los cuatro tipos definidos:

| Tile | `walkable` | `transparent` | `ch` | Escrito en |
|---|---|---|---|---|
| `floor` | sí | sí | `.` | salas y túneles |
| `wall` | no | no | `#` | relleno inicial del mapa (`GameMap.__init__`) |
| `down_stairs` | sí | sí | `>` | centro de la última sala (`systems/procgen.py:760-762`) |
| `door` | sí | no | `&` | boca de cada sala secreta (`systems/procgen.py:650`) |

`SHROUD` (`core/tile_types.py:41`) no es un tile del mapa: es el gráfico con el que se dibuja lo
no explorado (`core/game_map.py:119-125`).

### Tablas de aparición por piso (`systems/procgen.py:47-143`)

Los pesos son relativos: `get_entities_at_random` los pasa tal cual a `random.choices`, que los
normaliza; un piso acumula los pesos de todas sus entradas con `floor >= clave`
(`systems/procgen.py:177-183`).

| Tabla | Tipo de valor | Contenido |
|---|---|---|
| `max_monsters_by_floor` | `(piso_min, maximo)` | máx. monstruos por sala: `(1,1)`, `(2,2)`, `(4,3)`, `(6,5)` (`systems/procgen.py:54-59`) |
| `max_items_by_floor` | `(piso_min, maximo)` | máx. ítems por sala: `(1,1)`, `(3,2)`, `(7,3)` (`systems/procgen.py:47-52`) |
| `enemy_chances` | `(piso_min, [(plantilla, peso)])` | `rata` (peso 100 desde piso 1), `orc` (40 desde 2), `goblin` y `esqueleto` (30 desde 3), `troll` (15 desde 4, 30 desde 5, 60 desde 7), `mimic` (10 desde 5), `dragon` (5 desde 7) (`systems/procgen.py:98-120`) |
| `item_chances` | `(piso_min, [(plantilla, peso)])` | `health_potion` (35 desde 0), `confusion_scroll` (10 desde 2), `lightning_scroll` (25), `defensive_scroll` (20), `sword` (10) desde 4, `fireball_scroll` (25), `chain_mail` (15), `greater_health_potion` (35) desde 6 (`systems/procgen.py:62-95`) |
| `food_chances` | `(piso_min, [(plantilla, peso)])` | `apple`, `bread`, `cheese` desde 1; `meat` desde 2; `roasted_meat` desde 3; `soup` desde 5; los pesos bajan con la profundidad (`systems/procgen.py:123-143`) |

La comida no usa máximo por piso: cada sala recibe siempre 1–2 ítems de comida
(`systems/procgen.py:415-421`).

### Plantillas de entidad (`entities/factories.py`)

Plantillas singleton de `Actor` e `Item` que `Entity.spawn` clona con `copy.deepcopy`
(`entities/entity.py:78-85`); cada clon recibe su propia posición y se añade a
`GameMap.entities`. Enumeradas por `systems/procgen.py` o por `setup_game`:

- Actores: `player` (`entities/factories.py:20`), `orc` (:35), `rata` (:48), `troll` (:61),
  `goblin` (:74), `esqueleto` (:89), `mimic` (:102), `dragon` (:115).
- Ítems: pergaminos `confusion_scroll` (:129), `fireball_scroll` (:138), `lightning_scroll` (:165),
  `defensive_scroll` (:174), `invisibility_scroll` (:183), `immunity_scroll` (:192);
  pociones `health_potion` (:147), `greater_health_potion` (:156); equipo `dagger` (:202),
  `sword` (:209), `leather_armor` (:217), `chain_mail` (:224).
- Comida: `apple` (:233), `bread` (:240), `meat` (:247), `cheese` (:254), `roasted_meat` (:261),
  `soup` (:268).

Nota: `item_chances` no incluye `invisibility_scroll` ni `immunity_scroll`; estos solo aparecen en
salas secretas (`systems/procgen.py:606-612`).

## 📏 Reglas de redondeo

No aplica: `procgen` no maneja dinero.

## 🗄️ Retención

Las entidades y tiles de un piso viven solo en memoria mientras ese piso es el actual; al bajar,
`GameWorld.generate_floor` reemplaza `engine.game_map` por un `GameMap` nuevo
(`core/game_map.py:174-182`) y el piso anterior queda fuera de alcance. La persistencia entre
sesiones es la feature `savegame` (`core/savegame.py`), fuera de este documento.

## ❓ Preguntas abiertas

- ¿El guardado serializa el mapa completo del piso actual o lo regenera? `TBD (owner: TBD)`
- `max_secrets` distingue pisos 1–4 (máx. 1) y 5+ (máx. 2), pero `generate_secret_rooms` recibe
  `num_secrets` ya sorteado; el comentario del código («sin probabilidad extra», `systems/procgen.py:745-748`)
  sugiere un diseño previo con probabilidad por secret — confirmar la intención. `TBD (owner: TBD)`
