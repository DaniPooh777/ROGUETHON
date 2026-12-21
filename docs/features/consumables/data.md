---
title: Objetos consumibles — modelo de datos
owner: TBD
sources:
  - components/consumable.py
  - entities/factories.py
  - systems/procgen.py
  - core/savegame.py
verified: 9ee2409
status: current
---

# 🧪 Objetos consumibles — modelo de datos

No hay esquema persistente propio: cada consumible es un objeto Python colgado de `Item.consumable` (`entities/entity.py:172`, campo declarado en `core/savegame.py:144`) que se serializa por tipo con sus campos declarados en `core/savegame.py:178-188`. El diagrama siguiente muestra la jerarquía de clases, no una base de datos.

```mermaid
classDiagram
    class Consumable {
        +get_action(consumer) ActionOrHandler
        +activate(action)*
        +consume()
    }
    class ConfusionConsumable {
        +number_of_turns: int
    }
    class FireballDamageConsumable {
        +damage: int
        +radius: int
    }
    class HealingConsumable {
        +amount: int
    }
    class LightningDamageConsumable {
        +damage: int
        +maximum_range: int
    }
    class DefensiveScrollConsumable {
        +defense_bonus: int
        +number_of_turns: int
    }
    class InvisibilityScrollConsumable {
        +number_of_turns: int
    }
    class ImmunityScrollConsumable {
        +number_of_turns: int
    }
    class FoodConsumable {
        +hunger_restore: int
        +defense_bonus: int
        +defense_turns: int
        +power_bonus: int
        +power_turns: int
    }
    Consumable <|-- ConfusionConsumable
    Consumable <|-- FireballDamageConsumable
    Consumable <|-- HealingConsumable
    Consumable <|-- LightningDamageConsumable
    Consumable <|-- DefensiveScrollConsumable
    Consumable <|-- InvisibilityScrollConsumable
    Consumable <|-- ImmunityScrollConsumable
    Consumable <|-- FoodConsumable
```

## 📋 Diccionario de datos — clases de consumible (`components/consumable.py`)

| Clase | Campo | Tipo | Significado | Valores válidos / unidades | Escrito por |
|---|---|---|---|---|---|
| `ConfusionConsumable` (línea 70) | `number_of_turns` | int | Turnos que el objetivo queda con IA `ConfusedEnemy` | turnos; instancia de fábrica: 10 (`entities/factories.py:133`) | constructor; serializado en `core/savegame.py:178` |
| `FireballDamageConsumable` (línea 115) | `damage` | int | Daño fijo aplicado a cada actor en el radio | puntos de vida; fábrica: 12 (`entities/factories.py:142`) | constructor (`core/savegame.py:179`) |
| `FireballDamageConsumable` | `radius` | int | Radio de la explosión medido con `Actor.distance` | casillas (distancia Chebyshev, `entities/entity.py:98`); fábrica: 3 (`entities/factories.py:142`) | constructor (`core/savegame.py:179`) |
| `HealingConsumable` (línea 160) | `amount` | int | Puntos de vida a recuperar (limitado por `max_hp`) | puntos de vida; fábricas: 5 y 10 (`entities/factories.py:151`, `:160`) | constructor (`core/savegame.py:180`) |
| `LightningDamageConsumable` (línea 189) | `damage` | int | Daño al enemigo visible más cercano | puntos de vida; fábrica: 20 (`entities/factories.py:169`) | constructor (`core/savegame.py:181`) |
| `LightningDamageConsumable` | `maximum_range` | int | Alcance máximo de búsqueda del objetivo | casillas (distancia Chebyshev, `entities/entity.py:98`); fábrica: 7 (`entities/factories.py:169`) | constructor (`core/savegame.py:181`) |
| `DefensiveScrollConsumable` (línea 227) | `defense_bonus` | int | Suma temporal a `Fighter.defense` | puntos de defensa; fábrica: 5 (`entities/factories.py:178`) | constructor (`core/savegame.py:182`) |
| `DefensiveScrollConsumable` | `number_of_turns` | int | Turnos del bonus de defensa | turnos; fábrica: 10 (`entities/factories.py:178`) | constructor (`core/savegame.py:182`) |
| `InvisibilityScrollConsumable` (línea 258) | `number_of_turns` | int | Turnos de invisibilidad (`Actor.invisibility_turns`) | turnos; fábrica: 30 (`entities/factories.py:187`) | constructor (`core/savegame.py:183`) |
| `ImmunityScrollConsumable` (línea 283) | `number_of_turns` | int | Turnos de inmunidad total (`Fighter.defensive_turns`) | turnos; fábrica: 15 (`entities/factories.py:196`) | constructor (`core/savegame.py:184`) |
| `FoodConsumable` (línea 302) | `hunger_restore` | int | Hambre restaurada (techo `Hunger.max_hunger`) | puntos de hambre; fábricas: 80/120/180/100/250/150 (`entities/factories.py:237-273`) | constructor (`core/savegame.py:185-188`) |
| `FoodConsumable` | `defense_bonus` | int | Bonus de defensa opcional del alimento | puntos de defensa; 0 si no hay buff; fábricas: 1 y 2 (`entities/factories.py:258`, `:272`) | constructor (`core/savegame.py:185-188`) |
| `FoodConsumable` | `defense_turns` | int | Turnos del bonus de defensa | turnos; 0 si no hay buff | constructor (`core/savegame.py:185-188`) |
| `FoodConsumable` | `power_bonus` | int | Bonus de poder opcional del alimento | puntos de poder; 0 si no hay buff; fábrica: 2 (`entities/factories.py:265`) | constructor (`core/savegame.py:185-188`) |
| `FoodConsumable` | `power_turns` | int | Turnos del bonus de poder | turnos; 0 si no hay buff | constructor (`core/savegame.py:185-188`) |

Unidades de distancia: la comparación de radio y alcance usa `Actor.distance(x, y)` (`entities/entity.py:98`), que es la norma infinita `max(|dx|, |dy|)`; por eso el radio de la bola de fuego y el alcance del rayo cuentan casillas en cuadrado alrededor del objetivo, no en círculo.

## 🏭 Plantillas de fábrica (`entities/factories.py`)

Cada ítem es una instancia global de `Item` con `char`, `color`, `name` y el componente consumible ya parametrizado:

| Ítem | Apariencia | Efecto | Código |
|---|---|---|---|
| `confusion_scroll` | `~` morado | confusión 10 turnos | `entities/factories.py:131-138` |
| `fireball_scroll` | `~` rojo | 12 de daño, radio 3 | `entities/factories.py:140-147` |
| `health_potion` | `!` púrpura | cura 5 | `entities/factories.py:149-156` |
| `greater_health_potion` | `!` rojo | cura 10 | `entities/factories.py:158-165` |
| `lightning_scroll` | `~` amarillo | 20 de daño, alcance 7 | `entities/factories.py:167-174` |
| `defensive_scroll` | `~` azul claro | +5 defensa, 10 turnos | `entities/factories.py:176-183` |
| `invisibility_scroll` | `~` azul | invisible 30 turnos | `entities/factories.py:185-192` |
| `immunity_scroll` | `~` naranja | inmune 15 turnos | `entities/factories.py:194-201` |
| `apple` / `bread` / `meat` | `*` / `-` / `&` | hambre 80 / 120 / 180 | `entities/factories.py:237-251` |
| `cheese` / `soup` | `=` / `~` | hambre 100/150 + defensa 1/2 por 3 turnos | `entities/factories.py:258-273` |
| `roasted_meat` | `%` | hambre 250 + poder 2 por 5 turnos | `entities/factories.py:265-269` |

Aparición por piso: `item_chances` (`systems/procgen.py:63-93`) pone `health_potion` (35%) desde el piso 0, `confusion_scroll` (10%) desde el piso 2, `lightning_scroll` (25%) y `defensive_scroll` (20%) desde el piso 4, y `fireball_scroll` (25%) y `greater_health_potion` (35%) desde el piso 6 (el `health_potion` se fija a 0% en ese piso). La comida usa `food_chances` por pisos 1, 2, 3 y 5 (`systems/procgen.py:123-148`).

## ❓ Preguntas abiertas

- ¿Quién es el propietario de esta documentación? `owner: TBD (owner: TBD)`.
- `render_status_effects` dibuja algunos efectos activos (`systems/rendering.py:131`), pero no se verificó en este documento si todos los buffs de `FoodConsumable` aparecen en pantalla: `TBD (owner: TBD)`.
