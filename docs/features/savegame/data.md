---
title: Guardado y carga — modelo de datos
owner: TBD
sources:
  - core/savegame.py
  - core/paths.py
  - core/engine.py
  - core/game_map.py
  - core/tile_types.py
  - components/fighter.py
  - ui/debug_menu.py
  - ui/input_handlers.py
  - ui/message_log.py
verified: 9ee2409
status: current
---

# 💾 Guardado y carga — modelo de datos

El guardado es un único archivo binario `savegame.sav` en `game_root()`
(`core/paths.py:26-28`): cabecera de 44 bytes + cuerpo LZMA con JSON. El
diagrama de entidades siguiente describe el grafo de objetos que viaja dentro
del JSON; cada clase viaja con su nombre exacto en `_SCHEMAS`
(`core/savegame.py:74-218`).

```mermaid
erDiagram
    Engine ||--|| GameWorld : game_world
    Engine ||--|| GameMap : game_map
    Engine ||--|| MessageLog : message_log
    MessageLog ||--o{ Message : messages
    GameWorld ||--o| GameMap : engine
    GameMap ||--o{ Actor : entities
    GameMap ||--o{ Item : entities
    Actor ||--|| Fighter : fighter
    Actor ||--|| Level : level
    Actor ||--|| Inventory : inventory
    Actor ||--|| Equipment : equipment
    Actor ||--o| Hunger : hunger
    Actor ||--o| BaseAI : ai
    Inventory ||--o{ Item : items
    Equipment ||--o| Equippable : weapon
    Equipment ||--o| Equippable : armor
    Item ||--o| Consumable : consumable
    Item ||--o| Equippable : equippable
```

> Inferred: el ERD muestra composición; la identidad real la preserva la tabla
> de objetos por `$ref`, de modo que el `Item` equipado es el mismo objeto que
> el slot de `Inventory.items` y `engine.player` es la misma entidad que la del
> mapa (`core/savegame.py:325-361`, garantizado por las pruebas de roundtrip en
> `odd/tasks/savegame-v2.md`, spec S4).

## 🗄️ Layout del archivo (formato v2)

| Sección | Tamaño | Contenido | Código |
|---|---|---|---|
| `MAGIC` | 8 bytes | `b"RTNSAVE\x00"`, marca del formato versionado | `core/savegame.py:54` |
| `version` | 4 bytes | entero little-endian `<I`, valor `SAVE_VERSION = 2` | `core/savegame.py:55`, `core/savegame.py:411-413` |
| `checksum` | 32 bytes | SHA-256 del cuerpo comprimido | `core/savegame.py:411-416`, `core/savegame.py:453-457` |
| `body` | resto | `lzma.compress(JSON UTF-8)` | `core/savegame.py:405-408` |

La cabecera mide 44 bytes (`_HEADER_LEN = len(MAGIC) + 4 + 32`,
`core/savegame.py:57`); un archivo con cabecera más corta se rechaza como
"incompleto o corrupto" (`core/savegame.py:447-450`).

Los formatos antiguos no comparten este layout: un archivo que no empiece por
`MAGIC` (v1 y el flujo xz previo al versionado) se rechaza siempre con
`SaveError` y el mensaje exacto "El archivo de partida está en un formato
antiguo y ya no se puede cargar." (`core/savegame.py:59-61`,
`core/savegame.py:429-432`); una cabecera `MAGIC` con versión distinta de 2
también se rechaza (`core/savegame.py:442-445`).

## 🧭 Estructura del JSON (tabla de objetos)

El cuerpo descomprimido es un objeto `{"objects": [...], "root": <int>}`
(`core/savegame.py:317-323`): `root` es el índice del `Engine` en la tabla y
cada entrada de `objects` es `{"t": <nombre de clase>, "v": {<campo>: <valor>}}`
(`core/savegame.py:325-361`).

| Marcador JSON | Significa | Código de codificación | Código de decodificación |
|---|---|---|---|
| `{"$ref": <id>}` | referencia por identidad a otro objeto de la tabla (ciclos y alias, p. ej. `Actor <-> Fighter`) | `core/savegame.py:327-329` | `core/savegame.py:551-557` |
| `{"$tuple": [...]}` | tupla (p. ej. `mouse_location`) | `core/savegame.py:367-368` | `core/savegame.py:558-561` |
| `{"$set": [...]}` | conjunto | `core/savegame.py:371-372` | `core/savegame.py:562-566` |
| `{"$dict": {...}}` | diccionario plano | `core/savegame.py:373-378` | `core/savegame.py:567-571` |
| `{"$enum": [<clase>, <nombre>]}` | enum por nombre; solo `RenderOrder` y `EquipmentType` están registrados | `core/savegame.py:379-380`, `core/savegame.py:223-226` | `core/savegame.py:577-589` |
| `{"$ndarray": {...}}` | array de numpy en base64 | `core/savegame.py:381-382` | `core/savegame.py:590-591` |

Los primitivos (`None`, `bool`, `int`, `float`, `str`) viajan como JSON nativo y
las listas como arrays JSON (`core/savegame.py:365-366`, `core/savegame.py:369`).

Los arrays viajan como `{"b64": <bytes base64>, "shape": [<w>, <h>],
"dtype": "tile_dt" | "bool", "order": "C" | "F"}`: solo se admiten el dtype
estructurado `tile_dt` de los tiles (`core/tile_types.py:20-33`) y `bool`; el
orden de memoria (`C` o `F`) se preserva y al decodificar se copia porque
`np.frombuffer` devuelve un array de solo lectura
(`core/savegame.py:386-402`, `core/savegame.py:600-633`). La shape de
`tiles`/`visible`/`explored` se valida contra `width`/`height` de cada
`GameMap` (`core/savegame.py:636-648`).

El diccionario `_SCHEMAS` (`core/savegame.py:74-218`) es la fuente de verdad de
los campos que viaja cada clase: `Engine`, `GameWorld`, `GameMap`, `Entity`,
`Actor`, `Item`, `MessageLog`, `Message`, `Fighter`, `Level`, `Inventory`,
`Equipment`, `Hunger`, `Equippable` (+ `Dagger`, `Sword`, `LeatherArmor`,
`ChainMail`), los 9 consumibles (`Consumable`, `ConfusionConsumable`,
`FireballDamageConsumable`, `HealingConsumable`,
`LightningDamageConsumable`, `DefensiveScrollConsumable`,
`InvisibilityScrollConsumable`, `ImmunityScrollConsumable`,
`FoodConsumable`) y las 6 clases de IA (`BaseAI`, `HostileEnemy`, `ConfusedEnemy`,
`RangedEnemy`, `MimicAI`, `DragonAI`). Un tipo fuera de `_SCHEMAS` o con un
campo faltante/sobrante hace fallar el guardado o la carga
(`core/savegame.py:334-337`, `core/savegame.py:494-506`). El único campo
opcional es `Actor.hunger`, que si no existe viaja como `None` y no se asigna
(`core/savegame.py:221`, `core/savegame.py:346-353`).

## 📋 Diccionario del estado persistido

Campos del `Engine` (raíz del grafo, `core/savegame.py:75-86`):

| Campo | Tipo | Significado | Valores válidos | Origen del valor |
|---|---|---|---|---|
| `message_log` | `MessageLog` | Log de mensajes de la partida (viaja con sus `Message`: `plain_text`, `fg`, `count`) | — | `MessageLog.add_message` (`ui/message_log.py`) |
| `player` | `Actor` | Referencia al actor del jugador (misma identidad que en `game_map.entities`) | — | `Engine.__init__` (`core/engine.py:46-64`) |
| `game_map` | `GameMap` | Mapa actual: `entities`, `tiles`, `visible`, `explored`, `downstairs_location`, `rooms`, `visited_rooms` | — | generación de piso (`core/game_map.py`) |
| `game_world` | `GameWorld` | Mundo: `map_width/height`, `max_rooms`, `room_min/max_size`, `current_floor` | `current_floor` ≥ 1 | generación de piso |
| `turn_count` | `int` | Turno global de la partida | ≥ 0 | `Engine.increment_turn` (`core/engine.py:81-83`) |
| `last_player_name` | `str` | Nombre del último jugador (lo usa el menú para la siguiente partida) | — | `Fighter.die` y el flujo de partida nueva (`components/fighter.py:127-129`, `core/setup_game.py`) |
| `mouse_location` | `(int, int)` | Posición del ratón, viaja como `$tuple` | — | `ev_mousemotion` (`ui/input_handlers.py:145`) |
| `debug_mode` | `bool` | Menú de debug activado (F1) | `True`/`False` | `ui/debug_menu.py` |
| `debug_god_mode` | `bool` | Modo dios activo | `True`/`False` | `ui/debug_menu.py` |
| `debug_original_stats` | `Fighter` snapshot u `None` | Stats originales del jugador antes del modo dios | — | `ui/debug_menu.py` |

Campos que **no** se serializan:

| Campo | Por qué | Qué pasa al cargar | Código |
|---|---|---|---|
| `context` | objeto de sesión de tcod, no serializable | `loads()` lo deja en `None`; `load()` inyecta el `context` de la sesión actual | `core/savegame.py:538`, `core/savegame.py:689` |
| `console` | objeto de sesión de tcod, no serializable | `loads()` lo deja en `None`; `load()` inyecta la `console` de la sesión actual | `core/savegame.py:539`, `core/savegame.py:690` |
| `scheduled_tasks` | contiene callables que no pueden viajar en JSON | siempre se decodifica como `[]` (las tareas pendientes se pierden al guardar) | `core/savegame.py:540`, `core/engine.py:66-73` |

> Inferred: `scheduled_tasks` se descarta porque sus entradas son pares
> `(turno, callback)` con callables (`Engine.schedule_task`,
> `core/engine.py:66-73`), que el formato JSON no puede representar; el
> contrato del v2 lo registra como "siempre vacío en partidas reales"
> (`odd/tasks/savegame-v2.md`, Log L3).

Detalle notable de `Fighter`: se guarda el atributo privado `_hp`
directamente en lugar de la propiedad `hp`, porque el setter de `hp` dispara
`die()` cuando llega a 0 y la decodificación no debe matar actores
(`core/savegame.py:149-160`, `components/fighter.py:52-64`).

## 🗄️ Retención

- Un solo slot: el archivo siempre se escribe y se lee en
  `paths.save_game_path()` (`core/paths.py:26-28`); cada guardado reemplaza el
  archivo anterior de forma atómica (`core/savegame.py:657-677`).
- El archivo vive hasta que el jugador muere: `Fighter.die` lo elimina con
  `os.remove` si existe (`components/fighter.py:139-142`).
- No hay rotación ni respaldos: la escritura atómica preserva el archivo
  anterior si la nueva escritura falla, pero nunca coexisten dos partidas.

## 💰 Reglas de dinero

No aplica: el juego no maneja dinero (no hay moneda ni precios en
`core/savegame.py`, `core/engine.py` ni los componentes serializados).
