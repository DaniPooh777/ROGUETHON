---
title: Sistema de hambre — flujos
owner: TBD
sources:
  - ui/input_handlers.py
  - components/hunger.py
  - components/consumable.py
  - components/fighter.py
  - systems/actions.py
  - core/engine.py
verified: 9ee2409
status: current
---

# 🍖 Sistema de hambre — flujos

## 🔀 Flujo 1: decremento por turno dentro del ciclo de turnos

Cada tecla de acción del jugador dispara una acción; si se ejecuta sin `Impossible`, se cobra el turno: efectos temporales (`Fighter.on_turn_end`), hambre (`Hunger.on_turn_end`), turno de enemigos, FOV y el contador (`ui/input_handlers.py:790-814`, `core/engine.py:Engine.increment_turn`). Una acción imposible no cobra turno: no hay decremento (`ui/input_handlers.py:796-800`).

```mermaid
sequenceDiagram
    autonumber
    participant J as Jugador (tecla)
    participant H as MainGameEventHandler
    participant A as Action (mover/atacar/esperar/comer)
    participant F as Fighter
    participant Hu as Hunger
    participant E as Engine

    J->>H: ev_keydown -> accion
    H->>A: perform()
    alt Impossible (pared, nada que atacar...)
        A-->>H: excepcion -> mensaje, sin cobrar turno
    else accion valida
        A-->>H: ok
        H->>F: on_turn_end() (decae buffs)
        H->>Hu: on_turn_end()
        Hu->>Hu: current_hunger -= 1
        alt current_hunger <= 0
            Hu->>F: die()
            F->>F: "Has muerto de hambre", cadaver, borra guardado
        end
        H->>E: handle_enemy_turns()
        H->>E: update_fov() + update_visited_rooms()
        H->>E: increment_turn()
        H-->>J: nuevo manejador (Game Over si murio)
    end
```

Detalles:

- El decremento es incondicional de 1 punto mientras `current_hunger > 0` (`components/hunger.py:90-91`); la protección `> 0` impide llegar a negativo, y el disparador de muerte es `current_hunger <= 0` (`components/hunger.py:93-94`). Con `current_hunger = 1`, tras el decremento muere.
- `Hunger.on_turn_end` corre después de `Fighter.on_turn_end` y antes de los turnos de enemigos (`ui/input_handlers.py:804-810`): los enemigos actúan ese mismo turno aunque el jugador ya esté muerto.
- El orden de muerte es detectado por `EventHandler.handle_events` al comienzo del siguiente evento: si `player.is_alive` es falso, retorna `GameOverEventHandler` (`ui/input_handlers.py:153-154`).
- Abrir inventario, mirar o el menú de personaje no cobra turno: son manejadores, no acciones (`ui/input_handlers.py:817-861`).

## 🔀 Flujo 2: comer comida (con ruta de muerte por inanición)

Comer es una acción más: cobra turno y por tanto también decrementa hambre ese turno (ganancia neta = `hunger_restore - 1`).

```mermaid
sequenceDiagram
    autonumber
    actor J as Jugador
    participant Inv as InventoryActivateHandler
    participant FC as FoodConsumable
    participant Hu as Hunger
    participant F as Fighter
    participant ML as MessageLog

    J->>Inv: tecla i, elige comida
    Inv->>FC: get_action(player) -> ItemAction
    Inv->>FC: ItemAction.perform()
    FC->>FC: actor tiene hunger?
    alt sin hunger
        FC-->>Inv: Impossible("No puedes comer esto.")
    else con hunger
        FC->>Hu: eat(hunger_restore)
        Hu->>Hu: min(max_hunger, current + amount)
        opt defense_bonus > 0
            FC->>F: activate_defense_bonus(bonus, turns)
            FC->>ML: "Ganas N puntos de defensa..."
        end
        opt power_bonus > 0
            FC->>F: temp_power_bonus += bonus
            FC->>ML: "Ganas N puntos de poder..."
        end
        FC->>ML: "Has comido <nombre>."
        FC->>FC: consume() (saca el item del inventario)
    end
```

Detalles:

- La verificación de `hunger` evita que un actor sin el componente coma (`components/consumable.py:315-318`).
- `Hunger.eat` tiene techo en `max_hunger` (`components/hunger.py:86`): comer con hambre alta desperdicia puntos.
- Los buffs usan los mismos contadores que los pergaminos defensivos y decaen por turno en `Fighter.on_turn_end` (`components/fighter.py:204-221`).
- Si el ítem no es consumible ni equipable, la selección no hace nada (`ui/input_handlers.py:554-573`).
- La muerte por inanición durante este mismo flujo se aplica al final del turno, en el paso 8 del flujo 1: si el neto (`hunger_restore - 1`) aún deja `current_hunger` en 0 (imposible con los ítems actuales, todos restauran ≥ 80) o si `current_hunger` ya era 0 y el jugador no come, `Hunger.on_turn_end` llama a `Fighter.die` (`components/hunger.py:93-94`).

> Inferred: la muerte es inmediata: en cuanto el decremento deja `current_hunger` en 0, `Hunger.on_turn_end` llama a `Fighter.die` en la misma llamada (`components/hunger.py:90-94`), de modo que no hay una ventana donde el jugador esté en 0 y todavía pueda comer. La única forma de evitar la muerte es comer antes de que `current_hunger` llegue a 1 (porque 1 - 1 = 0 mata).
