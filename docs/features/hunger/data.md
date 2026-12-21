---
title: Sistema de hambre — modelo de datos
owner: TBD
sources:
  - components/hunger.py
  - components/consumable.py
  - components/fighter.py
  - entities/factories.py
  - entities/entity.py
  - systems/procgen.py
  - core/savegame.py
verified: 9ee2409
status: current
---

# 🍖 Sistema de hambre — modelo de datos

```mermaid
erDiagram
    ACTOR ||--o| HUNGER : "tiene (opcional)"
    ITEM ||--|| FOODCONSUMABLE : "consumable"
    HUNGER {
        int max_hunger "techo, default 1000"
        int current_hunger "0..max_hunger"
    }
    FOODCONSUMABLE {
        int hunger_restore "puntos restaurados"
        int defense_bonus "default 0"
        int defense_turns "default 0"
        int power_bonus "default 0"
        int power_turns "default 0"
    }
```

El componente `Hunger` es opcional en `Actor` (`entities/entity.py:127,156-158`); solo el jugador lo recibe con `max_hunger=1000` (`entities/factories.py:31`). Los enemigos no tienen hambre ni comen.

## 📋 Diccionario de datos

| Entidad.campo | Tipo | Significado | Valores válidos | Unidades | Escrito por |
|---|---|---|---|---|---|
| `Hunger.max_hunger` | `int` | Techo de hambre; valor inicial de `current_hunger` | > 0 (default 1000) | puntos de hambre | constructor `Hunger.__init__` (`components/hunger.py:24-32`) |
| `Hunger.current_hunger` | `int` | Hambre actual; determina el estado | 0..`max_hunger` | puntos de hambre | `Hunger.eat` (`components/hunger.py:79-86`), `Hunger.on_turn_end` (`components/hunger.py:88-94`) |
| `Hunger.state` | `str` (propiedad) | Estado derivado, ver [states](states.md) | `satisfied`, `hungry`, `weak`, `moribund` | — | derivado de `current_hunger` (`components/hunger.py:35-52`) |
| `Hunger.hit_chance` | `int` (propiedad) | Probabilidad de golpe en % | 100, 90, 75, 50 | % | derivado de `state` (`components/hunger.py:55-71`) |
| `FoodConsumable.hunger_restore` | `int` | Puntos de hambre restaurados al comer | > 0 en los ítems existentes (80-250) | puntos de hambre | definición del ítem (`entities/factories.py:233-273`) |
| `FoodConsumable.defense_bonus` / `defense_turns` | `int` | Bono de defensa temporal (default 0) | >= 0 | puntos / turnos | `FoodConsumable.activate` → `Fighter.activate_defense_bonus` (`components/consumable.py:326-330`) |
| `FoodConsumable.power_bonus` / `power_turns` | `int` | Bono de poder temporal (default 0) | >= 0 | puntos / turnos | `FoodConsumable.activate` → `Fighter.temp_power_bonus` (`components/consumable.py:332-337`) |

## 📊 Umbrales de estado y penalizaciones

El corte es por umbral sobre `current_hunger` (`components/hunger.py:45-52`); `hit_chance` se deriva del estado (`components/hunger.py:55-71`) y `Fighter` lo consulta directamente (`components/fighter.py:96-98`).

| Estado | Rango de `current_hunger` | `hit_chance` | Defensa | Poder |
|---|---|---|---|---|
| `satisfied` | 800-1000 | 100% (nunca falla) | sin penalización | sin penalización |
| `hungry` | 500-799 | 90% | sin penalización | sin penalización |
| `weak` | 200-499 | 75% | -25% (`int(total * 0.75)`) | -25% (`int(total * 0.75)`) |
| `moribund` | 0-199 | 50% | -50% (`int(total * 0.50)`) | -50% (`int(total * 0.50)`) |

Las penalizaciones de defensa y poder se aplican en `Fighter.defense` y `Fighter.power` sobre el total (base + equipo + temporal) (`components/fighter.py:67-79,81-91`). La pantalla de personaje recalcula los mismos porcentajes para mostrarlos con el penalizador visible (`ui/input_handlers.py:255-299`).

Nota: el docstring de `Hunger.state` solo documenta las penalizaciones de precisión y poder (`components/hunger.py:38-43`); la penalización de defensa en `weak`/`moribund` existe en el código pero no está descrita ahí (hallazgo, ver abajo).

## 🍖 Comida: ítems y efectos

Todos los ítems son `Item` con un `FoodConsumable` (`entities/factories.py:233-273`):

| Ítem | Símbolo | `hunger_restore` | Efectos extra | Definición |
|---|---|---|---|---|
| `apple` ("Manzana") | `*` | 80 | — | `entities/factories.py:233-237` |
| `bread` ("Pan") | `-` | 120 | — | `entities/factories.py:240-244` |
| `meat` ("Carne") | `&` | 180 | — | `entities/factories.py:247-251` |
| `cheese` ("Queso") | `=` | 100 | defensa +1 durante 3 turnos | `entities/factories.py:254-258` |
| `roasted_meat` ("Carne asada") | `%` | 250 | poder +2 durante 5 turnos | `entities/factories.py:261-265` |
| `soup` ("Sopa caliente") | `~` | 150 | defensa +2 durante 3 turnos | `entities/factories.py:268-272` |

Comer no puede superar el techo: `Hunger.eat` aplica `min(max_hunger, current_hunger + amount)` (`components/hunger.py:86`). Los buffs extra los aplica `FoodConsumable.activate` vía `Fighter.activate_defense_bonus` y `Fighter.temp_power_bonus` / `Fighter.power_bonus_turns`, y decaen en `Fighter.on_turn_end` (`components/consumable.py:319-337`, `components/fighter.py:204-221`).

## 🎲 Aparición de comida en el mapa

La generación coloca 1-2 ítems de comida por habitación, elegidos por probabilidad ponderada según el piso (`systems/procgen.py:417-421`); las tablas `food_chances` van de piso 1 (manzana 45%, pan 35%, queso 20%) a piso 5, donde entran carne asada y sopa (`systems/procgen.py:123-152`).

## 💾 Persistencia

- `Hunger` se serializa con los campos `parent`, `max_hunger`, `current_hunger` (`core/savegame.py:171`) y es campo opcional de `Actor` (`core/savegame.py:221`).
- `FoodConsumable` se serializa con `hunger_restore`, `defense_bonus`, `defense_turns`, `power_bonus`, `power_turns` (`core/savegame.py:185-191`).

## 🗄️ Retención

No aplica: `current_hunger` vive y muere con la partida. Al morir el jugador (incluida muerte por hambre) el archivo de guardado se elimina (`components/fighter.py:137-140`), ver [`savegame`](../savegame/README.md).

## 🔎 Hallazgos

- El docstring de `Hunger.state` describe `moribund` como "no puede actuar" (`components/hunger.py:43`), pero ningún código bloquea acciones en ese estado: los efectos reales son `hit_chance` 50% y penalizaciones del 50% en defensa y poder (`components/hunger.py:71`, `components/fighter.py:75-77,89-91`). La propiedad `Hunger.is_moribund` (`components/hunger.py:75-77`) existe pero no se usa fuera de los tests. Documentar o implementar la intención original es una decisión pendiente. `TBD (owner: TBD)`.
