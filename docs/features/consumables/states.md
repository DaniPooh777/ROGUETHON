---
title: Objetos consumibles — estados
owner: TBD
sources:
  - components/consumable.py
  - components/fighter.py
  - components/ai.py
  - entities/entity.py
  - core/engine.py
  - ui/input_handlers.py
verified: 9ee2409
status: current
---

# 🧪 Objetos consumibles — estados

Los consumibles no tienen estados propios: su vida útil es una lista de inventario y desaparecen al consumirse (`components/consumable.py:62-67`). El material de estados está en los **efectos temporales** que aplican, implementados como campos con contador de turnos:

- `Actor.invisibility_turns` (`entities/entity.py:153`), expuesto como `Actor.invisible` (`entities/entity.py:160-163`).
- `Fighter.defensive_turns` — inmunidad total (`components/fighter.py:47`, `:195-197`).
- `Fighter.temp_defense_bonus` + `Fighter.defense_bonus_turns` — bonus de defensa (`components/fighter.py:48-49`, `:199-202`).
- `Fighter.temp_power_bonus` + `Fighter.power_bonus_turns` — bonus de poder (`components/fighter.py:50`, usado por `FoodConsumable` en `components/consumable.py:330-332`).
- `ConfusedEnemy.turns_remaining` — IA de confusión sobre el objetivo (`components/ai.py:253-254`).

Los cuatro diagramas usan el mismo patrón: [*] → aplicado → activo → expirado → [*].

## ✨ Invisibilidad (`Actor.invisibility_turns`)

```mermaid
stateDiagram-v2
    [*] --> invisible: InvisibilityScrollConsumable.activate() fija invisibility_turns = N
    invisible --> invisible: turno enemigo, Engine.handle_enemy_turns() decrementa
    invisible --> [*]: contador llega a 0, mensaje "vuelve a ser visible"
```

| De | A | Disparador | Guarda | Código |
|---|---|---|---|---|
| — | invisible | uso del pergamino | consumidor es `Actor` | `components/consumable.py:265-280` |
| invisible | invisible | turno enemigo | `invisibility_turns > 0` | `core/engine.py:87-91` |
| invisible | expirado | turno enemigo | `invisibility_turns == 0` tras decrementar | `core/engine.py:89-96` |

Mientras está invisible, `HostileAI._player_invisible()` hace que el enemigo pierda el turno (`components/ai.py:94-101`, aplicado en `:191-192`, `:299-300`, `:359-360`) y `render_status_effects` muestra «Invisibilidad N» (`systems/rendering.py:172-174`).

## ✨ Inmunidad (`Fighter.defensive_turns`)

```mermaid
stateDiagram-v2
    [*] --> inmune: ImmunityScrollConsumable.activate() llama activate_defensive_mode(turns)
    inmune --> inmune: on_turn_end() decrementa si defensive_turns > 0
    inmune --> [*]: defensive_turns == 0, el daño vuelve a aplicarse
```

| De | A | Disparador | Guarda | Código |
|---|---|---|---|---|
| — | inmune | uso del pergamino | — | `components/consumable.py:292-300` → `components/fighter.py:195-197` |
| inmune | inmune | turno | `defensive_turns > 0` | `components/fighter.py:205-206` |
| inmune | expirado | turno | decremento deja `defensive_turns == 0` | `components/fighter.py:205-206` |

Efecto activo: `take_damage()` ignora todo el daño y emite mensaje mientras `defensive_turns > 0` (`components/fighter.py:180-193`).

## ✨ Bonus de defensa / poder (`temp_defense_bonus`, `temp_power_bonus`)

```mermaid
stateDiagram-v2
    [*] --> activo: activate_defense_bonus(bonus, turns) o FoodConsumable con power_bonus
    activo --> activo: on_turn_end() decrementa el contador
    activo --> [*]: contador == 0, el bonus temporal se pone a 0
```

| De | A | Disparador | Guarda | Código |
|---|---|---|---|---|
| — | activo (defensa) | pergamino defensivo o comida con `defense_bonus > 0` | — | `components/consumable.py:243`, `:324-328` → `components/fighter.py:199-202` |
| — | activo (poder) | comida con `power_bonus > 0` | — | `components/consumable.py:330-332` |
| activo | activo | fin del turno del jugador | contador `> 0` | `components/fighter.py:208-215`, `:216-223` |
| activo | expirado | fin del turno | contador llega a `0` | `components/fighter.py:210-215`, `:218-223` |

Ambos bonus se suman en las propiedades `Fighter.defense` y `Fighter.power` (`components/fighter.py:68-80`, `:82-93`). Al expirar se emite el mensaje «...vuelve a la normalidad» (`components/fighter.py:211-215`, `:219-223`).

> Inferred: `activate_defense_bonus` acumula con `+=` (`components/fighter.py:201`) pero fija el contador por asignación (`components/fighter.py:202`); usar dos pergaminos defensivos seguidos suma el bonus pero **reinicia** la duración al valor del último, no la extiende. Intento leído del código, pendiente de confirmación por el propietario del juego.

## ✨ Confusión (`ConfusedEnemy.turns_remaining`)

```mermaid
stateDiagram-v2
    [*] --> confundido: ConfusionConsumable.activate() reemplaza target.ai
    confundido --> confundido: perform() mueve aleatorio y decrementa
    confundido --> [*]: turns_remaining <= 0, restaura previous_ai
```

| De | A | Disparador | Guarda | Código |
|---|---|---|---|---|
| IA previa | confundido | uso del pergamino sobre un enemigo visible ajeno | objetivo visible, existe y no es el consumidor | `components/consumable.py:89-112` |
| confundido | confundido | turno propio (`Engine.handle_enemy_turns` → `entity.ai.perform()`) | `turns_remaining > 0` | `core/engine.py:99`, `components/ai.py:258-275` |
| confundido | IA previa | turno propio | `turns_remaining <= 0` | `components/ai.py:259-265` |

## 🔎 Hallazgos

- **Los buffs de `Fighter` solo caducan en los turnos del jugador.** `fighter.on_turn_end()` se llama desde `MainGameEventHandler.handle_action` solo para `engine.player.fighter` (`ui/input_handlers.py:800-802`); las acciones enemigas (`core/engine.py:99`) no lo invocan. Si un consumible con efecto temporal se usara en un enemigo (no ocurre con las fábricas actuales, pero el código de `activate()` no lo impide salvo en los pergaminos con chequeo `isinstance(consumer, Actor)` en `components/consumable.py:241-243`, `:269-271`), sus turnos contarían al ritmo del jugador, no del portador.
- **Fallar el consumo consume el turno.** `ItemAction.perform()` captura `Impossible` internamente (`systems/actions.py:107-111`), así que `MainGameEventHandler.handle_action` no ve la excepción y procede con `on_turn_end`, turno enemigo y `increment_turn` (`ui/input_handlers.py:789-800`): una poción rechazada («Tienes la vida al maximo», `components/consumable.py:172-173`) también pasa turno. Las demás acciones dejan que `Impossible` llegue a `handle_action` y ahí el turno no avanza (`ui/input_handlers.py:790-797`).
- **La confusión decae un turno más tarde de lo aparente:** en `ConfusedEnemy.perform()` primero se comprueba `turns_remaining <= 0` y solo luego se decrementa (`components/ai.py:259`, `:271`), por lo que un pergamino de 10 turnos produce 11 turnos de comportamiento confundido (el turno en el que expira restaura la IA sin mover al azar).
