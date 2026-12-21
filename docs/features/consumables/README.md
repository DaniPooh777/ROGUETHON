---
title: Objetos consumibles
owner: TBD
sources:
  - components/consumable.py
  - entities/factories.py
  - systems/actions.py
  - ui/input_handlers.py
  - components/fighter.py
  - components/ai.py
  - components/hunger.py
  - entities/entity.py
  - core/engine.py
  - core/savegame.py
  - systems/procgen.py
verified: 9ee2409
status: current
---

# 🧪 Objetos consumibles

Los consumibles son objetos de un solo uso (`Item` con componente `consumable`, `entities/entity.py:172`) que el jugador activa desde el inventario. Al usarlos aplican un efecto inmediato (curarse, lanzar un rayo, una bola de fuego) o un efecto temporal por turnos (confusión, defensa extra, invisibilidad, inmunidad al daño, buff de comida) y después se eliminan del inventario (`components/consumable.py:Consumable.consume`, líneas 62-67).

Quién lo usa: el jugador, vía el menú de inventario con la tecla `I` (`ui/input_handlers.py:849-851`). Los enemigos no usan consumibles: la generación de niveles solo los coloca en el suelo y el jugador los recoge (`systems/procgen.py:63-148`).

## 🧩 Componentes (C4 nivel 3)

```mermaid
flowchart TB
    subgraph ui["ui/input_handlers.py"]
        inv["InventoryActivateHandler"]
        single["SingleRangedAttackHandler"]
        area["AreaRangedAttackHandler"]
    end
    subgraph consumables["components/consumable.py"]
        base["Consumable (base)"]
        conf["ConfusionConsumable"]
        fire["FireballDamageConsumable"]
        heal["HealingConsumable"]
        light["LightningDamageConsumable"]
        def["DefensiveScrollConsumable"]
        invis["InvisibilityScrollConsumable"]
        imm["ImmunityScrollConsumable"]
        food["FoodConsumable"]
    end
    subgraph systems["systems/actions.py"]
        itemact["ItemAction"]
    end
    subgraph effects["Componentes que reciben el efecto"]
        fighter["Fighter"]
        actor["Actor"]
        hunger["Hunger"]
        ai["ConfusedEnemy"]
    end

    inv -->|"consumable.get_action()"| base
    single --> base
    area --> base
    base --> itemact
    itemact -->|"activate()"| conf
    itemact -->|"activate()"| fire
    itemact -->|"activate()"| heal
    itemact -->|"activate()"| light
    itemact -->|"activate()"| def
    itemact -->|"activate()"| invis
    itemact -->|"activate()"| imm
    itemact -->|"activate()"| food
    conf --> ai
    fire --> fighter
    heal --> fighter
    light --> fighter
    def --> fighter
    invis --> actor
    imm --> fighter
    food --> hunger
    food --> fighter
```

| Componente | Responsabilidad | Código |
|---|---|---|
| `Consumable` | Clase base: devuelve la acción a realizar, define `activate` (abstracto) y `consume` (quita el ítem del inventario) | `components/consumable.py:49-67` |
| `ConfusionConsumable` | Confunde a un enemigo objetivo durante N turnos | `components/consumable.py:70-112` |
| `FireballDamageConsumable` | Daño en área alrededor de un punto elegido | `components/consumable.py:115-157` |
| `HealingConsumable` | Cura al consumidor hasta su vida máxima | `components/consumable.py:160-186` |
| `LightningDamageConsumable` | Daño al enemigo visible más cercano | `components/consumable.py:189-224` |
| `DefensiveScrollConsumable` | Bonus temporal de defensa | `components/consumable.py:227-255` |
| `InvisibilityScrollConsumable` | Invisibilidad temporal del actor | `components/consumable.py:258-280` |
| `ImmunityScrollConsumable` | Inmunidad total al daño temporal | `components/consumable.py:283-300` |
| `FoodConsumable` | Restaura hambre y opcionalmente aplica buffs de defensa/poder | `components/consumable.py:302-341` |
| `ItemAction` | Acción que dispara `consumable.activate()` y captura `Impossible` | `systems/actions.py:78-111` |
| `InventoryActivateHandler` | Menú de inventario (`I`): resuelve qué acción/handler produce el ítem | `ui/input_handlers.py:554-571` |
| `SingleRangedAttackHandler` | Selección de un tile objetivo en el mapa (confusión) | `ui/input_handlers.py:658-674` |
| `AreaRangedAttackHandler` | Selección de tile con marco de radio visible (bola de fuego) | `ui/input_handlers.py:677-710` |

## 🌐 Dependencias externas / usados por

- Usa:
  - `systems/actions.ItemAction` (`systems/actions.py:78`) para encapsular consumidor, ítem y objetivo.
  - `ui/input_handlers.SingleRangedAttackHandler` / `AreaRangedAttackHandler` (`ui/input_handlers.py:658`, `:677`) como fase interactiva de objetivo.
  - `components.ai.ConfusedEnemy` (`components/ai.py:242`) como efecto de la confusión.
  - `Fighter.heal/take_damage/activate_defense_bonus/activate_defensive_mode` (`components/fighter.py:163`, `:180`, `:199`, `:195`).
  - `Actor.invisibility_turns` / `Actor.invisible` (`entities/entity.py:153`, `:160-163`).
  - `Hunger.eat` (`components/hunger.py:79-86`) para la comida.
- Es usado por:
  - `entities/factories.py` define las instancias concretas de ítems (`entities/factories.py:131-201` pergaminos y pociones, `:237-273` comida).
  - `systems/procgen.py` coloca los ítems en los niveles según pesos por piso (`systems/procgen.py:63-93`, `:123-148`).
  - `core/savegame.py` registra las 8 clases de consumibles y sus campos serializables (`core/savegame.py:178-188`, importaciones en `:247-257`).
  - `systems/rendering.py` muestra los efectos activos («Invisibilidad N», etc.) vía `render_status_effects` (`systems/rendering.py:131`, `:172-174`).

> Inferred: `FoodConsumable` vive en `components/consumable.py` junto a las pociones, pero su dominio real es hambre; la coordinación con el sistema de hambre se documenta en `../hunger/` y la generación en `../procgen/`.

## 📚 Subdocumentos

- [data.md](data.md) — catálogo de consumibles y campos por clase.
- [states.md](states.md) — efectos temporales: campos con vida por turnos y sus transiciones.
- [flows.md](flows.md) — secuencia de uso: poción de curación, bola de fuego (área), confusión (un objetivo) y pergaminos defensivo/invisibilidad/inmunidad, con rutas de fallo.

## 🔗 Véase también

[../inventory/README.md](../inventory/README.md) (inventario y menú) · [../combat/README.md](../combat/README.md) (daño y defensa) · [../enemy-ai/README.md](../enemy-ai/README.md) (IA confundida e invisibilidad) · [../hunger/README.md](../hunger/README.md) (hambre) · [../procgen/README.md](../procgen/README.md) (aparición de ítems) · [../savegame/README.md](../savegame/README.md) (serialización)
