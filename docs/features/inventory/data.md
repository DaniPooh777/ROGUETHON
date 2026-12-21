---
title: Inventario y equipo — modelo de datos
owner: TBD
sources:
  - components/inventory.py
  - components/equipment.py
  - components/equippable.py
  - ui/equipment_types.py
  - entities/entity.py
  - entities/factories.py
  - core/savegame.py
verified: 9ee2409
status: current
---

# 🎒 Inventario y equipo — modelo de datos

No hay esquema de base de datos: el estado vive en objetos Python conectados por `parent`
(`components/base_component.py:48`) y se persiste por nombre de clase y lista de
atributos en el formato v2 del guardado (`core/savegame.py:169-176`).

```mermaid
erDiagram
    ACTOR ||--o| INVENTORY : "tiene"
    ACTOR ||--o| EQUIPMENT : "lleva"
    INVENTORY ||--o{ ITEM : "items"
    EQUIPMENT }o--o| ITEM : weapon
    EQUIPMENT }o--o| ITEM : armor
    ITEM ||--o| EQUIPPABLE : "puede tener"
    EQUIPPABLE }o--|| EQUIPMENTTYPE : equipment_type

    ACTOR {
        string name
        int x
        int y
    }
    INVENTORY {
        Actor parent
        int capacity
        list_items items
    }
    EQUIPMENT {
        Actor parent
        Item weapon
        Item armor
    }
    ITEM {
        Entity parent
        string name
        str char
        tuple_color color
        Consumable consumable
        Equippable equippable
    }
    EQUIPPABLE {
        Item parent
        EquipmentType equipment_type
        int power_bonus
        int defense_bonus
    }
    EQUIPMENTTYPE {
        enum value "WEAPON | ARMOR"
    }
```

- `ACTOR`, `ITEM`, `INVENTORY`, `EQUIPMENT`, `EQUIPPABLE` y `EQUIPMENTTYPE` son clases,
  no tablas: `Actor` (`entities/entity.py:113`), `Item` (`entities/entity.py:172`),
  `Inventory` (`components/inventory.py:29`), `Equipment` (`components/equipment.py:33`),
  `Equippable` (`components/equippable.py:32`) y `EquipmentType`
  (`ui/equipment_types.py:6`).
- `weapon` y `armor` son opcional-uno a cero-uno: una ranura vacía es `None`
  (`components/equipment.py:41-42`).
- Un ítem equipado es el **mismo objeto** que está en `inventory.items` (identidad
  compartida; ver [README](README.md#detalle-de-diseño-identidad-compartida)), por eso
  `Item` apunta a `Inventory` a través de su `parent` y `Equipment` lo referencia a la vez.
- La plantilla `Item` con `equippable` se instancia por copia profunda al aparecer en el
  mapa (`entities/entity.py:78-85`, `Entity.spawn`); hay cuatro plantillas equipables:
  `dagger`, `sword`, `leather_armor`, `chain_mail` (`entities/factories.py:202-225`).

## 📋 Diccionario de datos

| Entidad.campo | Tipo | Significado | Valores válidos | Unidades / precisión | Escrito por |
|---|---|---|---|---|---|
| `Inventory.capacity` | `int` | Tope de la lista `items` | ≥ 0; jugador 26 (`entities/factories.py:29`), enemigos 0 (`entities/factories.py:44`) | número de ítems | `Inventory.__init__` (`components/inventory.py:40`) |
| `Inventory.items` | `list[Item]` | Ítems en poder del actor (incluye los equipados) | — | — | `Inventory.add` (`components/inventory.py:45-59`), `Inventory.drop` (`components/inventory.py:61-74`) |
| `Equipment.weapon` | `Item \| None` | Ítem en la ranura de arma | `None` o un `Item` con `equippable` de tipo `WEAPON` | — | `Equipment.equip_to_slot` / `unequip_from_slot` (`components/equipment.py:129-174`) |
| `Equipment.armor` | `Item \| None` | Ítem en la ranura de armadura | `None` o un `Item` con `equippable` de tipo `ARMOR` | — | mismas funciones |
| `Equippable.equipment_type` | `EquipmentType` | Ranura a la que pertenece | `WEAPON`, `ARMOR` (`ui/equipment_types.py:8-9`) | — | constructor (`components/equippable.py:47-48`) |
| `Equippable.power_bonus` | `int` | Bono de poder de ataque del ítem | ≥ 0 en las plantillas | puntos de poder | constructor |
| `Equippable.defense_bonus` | `int` | Bono de defensa del ítem | ≥ 0 en las plantillas | puntos de defensa | constructor |
| `Item.equippable` | `Equippable \| None` | Hace al ítem equipable; `None` si no lo es | — | — | `Item.__init__` (`entities/entity.py:198-201`) |
| `Item.parent` | `GameMap \| Inventory` | Dónde está el ítem (ver [states](states.md)) | — | — | `Inventory.add`, `Inventory.drop`, `Entity.place` (`entities/entity.py:87-96`) |

Plantillas equipables y sus valores (`components/equippable.py:56-87`):

| Plantilla (`entities/factories.py`) | `equipment_type` | `power_bonus` | `defense_bonus` |
|---|---|---|---|
| `dagger` — "Daga" (`entities/factories.py:202-207`) | `WEAPON` | 2 | 0 |
| `sword` — "Espada" (`entities/factories.py:209-214`) | `WEAPON` | 4 | 0 |
| `leather_armor` — "Armadura de cuero" (`entities/factories.py:216-221`) | `ARMOR` | 0 | 1 |
| `chain_mail` — "Armadura de hierro" (`entities/factories.py:223-225`) | `ARMOR` | 0 | 3 |

## 🎲 Aparición en el suelo

El inventario no genera ítems; depende de procgen: `item_chances` pone `sword` con peso 10
desde el piso 4 y `chain_mail` con peso 15 desde el piso 6 (`systems/procgen.py:74`,
`systems/procgen.py:89`); la daga y la armadura de cuero no aparecen por sorteo: el
jugador las empieza ya equipadas (`core/setup_game.py:79-91`).

## 📏 Reglas de redondeo y retención

No aplica: no hay dinero, ni unidades decimales, ni caducidad. Los bonos son enteros y se
suman sin redondeo (`components/equipment.py:49-93`, `components/fighter.py:69`,
`components/fighter.py:84`). La persistencia de estos objetos la cubre
[savegame](../savegame/README.md); el guardado v2 serializa `Inventory` con
`(parent, capacity, items)`, `Equipment` con `(parent, weapon, armor)` y las subclases de
`Equippable` con `(parent, equipment_type, power_bonus, defense_bonus)`
(`core/savegame.py:169-176`).
