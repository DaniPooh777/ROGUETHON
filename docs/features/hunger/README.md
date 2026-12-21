---
title: Sistema de hambre
owner: TBD
sources:
  - components/hunger.py
  - components/consumable.py
  - components/fighter.py
  - systems/actions.py
  - ui/input_handlers.py
  - systems/rendering.py
  - entities/factories.py
  - entities/entity.py
  - systems/procgen.py
  - core/savegame.py
verified: 9ee2409
status: current
---

# 🍖 Sistema de hambre

Sistema de presión a plazo que hace que el hambre del jugador disminuya un punto por turno y degrade sus capacidades de combate a medida que baja; si llega a 0, el jugador muere de hambre (`components/hunger.py:Hunger.on_turn_end`, `components/fighter.py:Fighter.die`). Los enemigos no tienen hambre: solo el `Actor` creado como `player` recibe el componente `Hunger` en `entities/factories.py:31`.

Quién lo usa:

- **El jugador** sufre el decremento por turno y consume comida (`FoodConsumable`) para restaurarlo.
- **El combate** consulta `Fighter.hit_chance`, `Fighter.power` y `Fighter.defense`, que aplican penalizaciones según el estado de hambre (`components/fighter.py:67-98`).
- **La interfaz** muestra el estado y penalizaciones en el panel de efectos y la pantalla de personaje (`systems/rendering.py:159-171`, `ui/input_handlers.py:243-332`).
- **El guardado** persiste `Hunger` y `FoodConsumable` (`core/savegame.py:171,185-187`).

Casos de uso principales:

- Cada acción exitosa del jugador (mover, atacar, esperar, comer, recoger) resta 1 de hambre.
- Comer un ítem de comida restaura hambre y algunos ítems otorgan buffs temporales de defensa o poder.
- Si el hambre llega a 0 al final de un turno, el jugador muere ("Has muerto de hambre") y se elimina el archivo de guardado.

## 🧩 Componentes (C4 nivel 3)

```mermaid
flowchart TB
    subgraph entrada["Entrada / ciclo de turnos"]
        main["MainGameEventHandler.handle_action"]
        itemact["ItemAction"]
    end
    subgraph hambre["Sistema de hambre"]
        hunger["Hunger<br/>(state, hit_chance, eat, on_turn_end)"]
        food["FoodConsumable.activate"]
    end
    subgraph combate["Combate"]
        melee["MeleeAction.perform"]
        fighter["Fighter<br/>(defense, power, hit_chance)"]
        die["Fighter.die"]
    end
    subgraph presentacion["Presentación y persistencia"]
        ui["render_status_effects + CharacterScreen"]
        save["core/savegame"]
    end

    main -->|"acción del jugador"| itemact
    main -->|"turno terminado"| hunger
    itemact -->|"comida"| food
    food -->|"eat(amount)"| hunger
    hunger -->|"hit_chance"| fighter
    fighter -->|"consulta en MeleeAction"| melee
    main -->|"enemy_turns"| melee
    hunger -->|"current_hunger <= 0"| die
    hunger -->|"estado y valor"| ui
    hunger -->|"serializa max_hunger/current_hunger"| save
```

| Componente | Responsabilidad | Código |
|---|---|---|
| `Hunger` | Guarda `max_hunger`/`current_hunger`, expone `state` y `hit_chance`, come (`eat`) y decrementa por turno (`on_turn_end`), disparando muerte a 0 | `components/hunger.py:16` |
| `FoodConsumable` | Al activarse restaura hambre y aplica buffs opcionales de defensa/poder; requiere que el actor tenga `hunger` | `components/consumable.py:302` |
| `Fighter` | Aplica penalizaciones de defensa y poder según `hunger.state` y expone `hit_chance` del hambre | `components/fighter.py:67-98` |
| `MeleeAction` | Tira `random.randint(1, 100)` contra `Fighter.hit_chance` para decidir si el golpe falla | `systems/actions.py:206-214` |
| `MainGameEventHandler` | Ejecuta la acción del jugador y llama a `fighter.on_turn_end()` y `hunger.on_turn_end()` por turno | `ui/input_handlers.py:790-814` |
| `Fighter.die` | Muerte del jugador: mensaje "Has muerto de hambre", el actor se vuelve cadáver y se borra el guardado | `components/fighter.py:122-140` |
| Generación de comida | Coloca 1-2 ítems de comida por habitación según `food_chances` por piso | `systems/procgen.py:417-421`, `systems/procgen.py:123` |

## 🌐 Dependencias externas / internas

- Depende de: [`combat`](../combat/README.md) (`Fighter`, `MeleeAction`), [`inventory`](../inventory/README.md) (los ítems de comida viven en el inventario), [`consumables`](../consumables/README.md) (`FoodConsumable` hereda de `Consumable`), [`procgen`](../procgen/README.md) (aparición de comida), [`savegame`](../savegame/README.md) (serialización de `Hunger` y `FoodConsumable`).
- Usado por: el ciclo de turnos de la UI, la renderización de efectos de estado y la pantalla de estadísticas.

## 🔗 Véase también

[Datos](data.md) · [Estados](states.md) · [Flujos](flows.md)

## 📚 Subdocumentos

- [data.md](data.md) — existe: campos de `Hunger`, umbrales, penalizaciones y catálogo de comida.
- [states.md](states.md) — existe: máquina de estados satisfied → hungry → weak → moribund → muerte.
- [flows.md](flows.md) — existe: decremento por turno y flujo de comer, con la ruta de muerte por inanición.

## ❓ Preguntas abiertas

- El dueño de esta documentación no está definido. `owner: TBD (owner: TBD)`.
- El docstring de `Hunger` dice que en `moribund` el actor "no puede actuar" (`components/hunger.py:43`), pero el código no bloquea ninguna acción en ese estado: el efecto real es `hit_chance` 50% y penalizaciones del 50% en defensa y poder. `TBD (owner: TBD)`.
