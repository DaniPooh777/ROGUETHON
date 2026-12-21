---
title: Combate por turnos — modelo de datos
owner: TBD
sources:
  - components/fighter.py
  - components/level.py
  - components/equippable.py
  - components/hunger.py
  - entities/entity.py
  - entities/factories.py
  - core/savegame.py
verified: 9ee2409
status: current
---

# ⚔️ Combate por turnos — modelo de datos

El combate no tiene su propia base de datos: todo el estado vive como componentes de
`Actor` (`entities/entity.py:113-167`). `Fighter` guarda la salud y los bonos,
`Level` la experiencia y las mejoras, `Equipment` aporta bonos permanentes de
poder/defensa y `Hunger` (solo del jugador) define la probabilidad de golpe que
`MeleeAction` consulta.

```mermaid
erDiagram
    ACTOR ||--|| FIGHTER : "stats de combate"
    ACTOR ||--|| LEVEL : "XP y nivel"
    ACTOR ||--o| EQUIPMENT : "bonos permanentes"
    ACTOR ||--o| HUNGER : "hit_chance"
    FIGHTER ||--|| FIGHTER : "recibe take_damage"
    ACTOR {
        string name
        bool blocks_movement
        bool is_alive "true si ai no es None"
        int invisibility_turns
    }
    FIGHTER {
        int max_hp
        int _hp "0..max_hp"
        int base_defense
        int base_power
        int defensive_turns "inmunidad restante"
        int temp_defense_bonus
        int defense_bonus_turns
        int temp_power_bonus
        int power_bonus_turns
    }
    LEVEL {
        int current_level
        int current_xp
        int level_up_base
        int level_up_factor
        int xp_given
    }
    EQUIPMENT {
        int power_bonus
        int defense_bonus
    }
    HUNGER {
        int max_hunger
        int current_hunger
        int hit_chance "50..100"
    }
```

## 📋 Diccionario de datos

| Entity.field | Tipo | Significado | Valores válidos | Unidades / precisión | Escrito por |
|---|---|---|---|---|---|
| fighter.max_hp | int | Salud máxima del actor | ≥ 1 | puntos de vida | `Fighter.__init__` (`components/fighter.py:39-50`), `Level.increase_max_hp` (+20, `components/level.py:77-84`), menú debug (`ui/debug_menu.py:76,176-177`) |
| fighter._hp | int | Salud actual, recortada a `[0, max_hp]` por el setter | 0..max_hp | puntos de vida | `take_damage` vía setter (`components/fighter.py:58-63,180-193`), `heal` (`components/fighter.py:163-173`) |
| fighter.base_defense | int | Defensa base del actor | ≥ 0 | puntos | `Fighter.__init__`, `Level.increase_defense` (+1, `components/level.py:96-104`) |
| fighter.base_power | int | Poder de ataque base | ≥ 0 | puntos | `Fighter.__init__`, `Level.increase_power` (+1, `components/level.py:86-94`) |
| fighter.defensive_turns | int | Turnos restantes de inmunidad total al daño | ≥ 0 | turnos | `activate_defensive_mode` (`components/fighter.py:195-196`), `on_turn_end` (`components/fighter.py:204-218`) |
| fighter.temp_defense_bonus / defense_bonus_turns | int | Bono de defensa temporal y sus turnos restantes | ≥ 0 | puntos / turnos | `activate_defense_bonus` (`components/fighter.py:199-201`) |
| fighter.temp_power_bonus / power_bonus_turns | int | Bono de poder temporal y sus turnos restantes | ≥ 0 | puntos / turnos | consumibles: `FoodConsumable` escribe `temp_power_bonus`/`power_bonus_turns` (`components/consumable.py:333-334`) y los pergaminos defensivos/inmunidad los demás contadores (`components/consumable.py:246,294`) (`components/fighter.py:44-50`) |
| level.current_level | int | Nivel actual del actor | ≥ 1 | nivel | `Level.__init__`, `increase_level` (`components/level.py:69-74`) |
| level.current_xp | int | XP acumulada sin gastar | ≥ 0 | puntos de XP | `add_xp` (`components/level.py:52-67`), `increase_level` |
| level.level_up_base | int | Base del umbral de XP para subir de nivel | 0 desactiva el sistema de niveles | puntos de XP | plantilla del jugador: `200` (`entities/factories.py:26-30`) |
| level.level_up_factor | int | Incremento del umbral por nivel | 150 (default) | puntos de XP por nivel | default del constructor (`components/level.py:29-31`) |
| level.xp_given | int | XP que entrega el actor al morir | ≥ 0 | puntos de XP | plantillas de enemigos (`entities/factories.py:45,58,71,84,99,112,125`) |
| hunger.hit_chance | int | Probabilidad de golpe del actor, derivada del hambre | 50/75/90/100 | porcentaje | propiedad solo-lectura de `Hunger.state` (`components/hunger.py:55-73`) |
| engine.turn_count | int | Contador global de turnos | ≥ 0 | turnos | `Engine.increment_turn` tras cada acción válida (`core/engine.py:81-83`, `ui/input_handlers.py:809-810`) |

### Números concretos de las plantillas (`entities/factories.py`)

| Actor | hp | defense | power | xp_given | IA |
|---|---|---|---|---|---|
| Player | 30 | 1 | 2 | — (no se define) | `HostileEnemy` solo para que `is_alive` funcione (`entities/factories.py:20-34`) |
| Rata | 5 | 0 | 2 | 15 | `HostileEnemy` |
| Esqueleto | 8 | 0 | 3 | 20 | `HostileEnemy` |
| Goblin | 8 | 0 | 4 | 25 | `RangedEnemy` |
| Orco | 10 | 0 | 4 | 40 | `HostileEnemy` |
| Mimic | 12 | 1 | 6 | 50 | `MimicAI` |
| Troll | 16 | 1 | 5 | 100 | `HostileEnemy` |
| Dragón | 25 | 3 | 6 | 200 | `DragonAI` |

Bonos de equipo que alimentan `Fighter.defense_bonus` / `power_bonus`
(`components/equippable.py:56-89`): Daga +2 poder, Espada +4 poder, Armadura de
cuero +1 defensa, Cota de malla +3 defensa. El jugador empieza con daga y armadura
de cuero equipadas (`core/setup_game.py:80-91`).

## 📏 Reglas de daño

- Daño de un golpe: `atacante.fighter.power − objetivo.fighter.defense`; si el
  resultado es 0 o negativo se aplica 1 punto (`systems/actions.py:214-238`).
- Golpe o fallo: `random.randint(1, 100) > hit_chance` falla; `hit_chance` es 100
  saciado, 90 hambriento, 75 débil y 50 moribundo (`systems/actions.py:206-207`,
  `components/hunger.py:55-73`).
- Penalización de hambre en defensión: `defense` y `power` se multiplican por 0.75
  en estado `weak` y 0.50 en `moribund`, con truncado a entero
  (`components/fighter.py:67-94`).
- Curación: `heal` devuelve los puntos efectivamente recuperados y no supera
  `max_hp` (`components/fighter.py:163-173`).

## 💾 Persistencia

`Fighter` y `Level` se serializan campo a campo en el savegame v2 (JSON + LZMA),
incluidos `defensive_turns` y los bonos temporales; `_hp` se guarda directamente
porque el setter de `hp` dispararía la muerte (`core/savegame.py:149-168`).

## 🗄️ Retención

TBD (owner: TBD) — no hay política documentada de retención de savegames ni de
cadáveres en el código (los cadáveres viven en `GameMap.entities` hasta regenerar
el piso en `GameWorld.generate_floor`).

## ❓ Preguntas abiertas

- ¿El jugador define `xp_given` en su plantilla? No aparece en
  `entities/factories.py:20-34`; si un aliado matara al jugador el código intentaría
  sumar `player.level.xp_given` (`components/fighter.py:157-159`). TBD (owner: TBD)
- `level_up_base=200` con `level_up_factor=150` hace que el nivel 2 requiera 350 XP
  (`200 + 1*150`); no hay fuente que confirme que el desequilibrio (Dragón da
  exactamente 200, casi un nivel entero) sea intencional. TBD (owner: TBD)
