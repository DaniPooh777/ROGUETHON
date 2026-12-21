---
title: Objetos consumibles — flujos
owner: TBD
sources:
  - components/consumable.py
  - systems/actions.py
  - ui/input_handlers.py
  - components/fighter.py
  - components/ai.py
  - core/engine.py
verified: 9ee2409
status: current
---

# 🧪 Objetos consumibles — flujos

Todos los consumibles comparten el mismo esqueleto: la tecla `I` abre el menú de inventario (`ui/input_handlers.py:849-851`), `InventoryActivateHandler.on_item_selected` pide a `consumable.get_action()` la acción o el manejador de objetivo (`ui/input_handlers.py:554-571`), y el resultado llega a `MainGameEventHandler.handle_action`, que ejecuta la acción, aplica el fin de turno del jugador, corre los turnos enemigos y sube el contador (`ui/input_handlers.py:790-800`). `ItemAction.perform` delega en `consumable.activate(self)` y captura `Impossible` mostrando el mensaje en el log (`systems/actions.py:100-111`).

## 🧪 1. Poción de curación (sin objetivo)

```mermaid
sequenceDiagram
    autonumber
    actor P as Jugador
    participant UI as InventoryActivateHandler
    participant C as HealingConsumable
    participant A as ItemAction
    participant F as Fighter
    P->>UI: pulsa letra del ítem en menú (I)
    UI->>C: get_action(player)
    C-->>UI: ItemAction(consumer, item) sin target
    UI->>A: handle_action -> perform()
    A->>C: activate(action)
    alt hp == max_hp
        C-->>A: raise Impossible("Tienes la vida al maximo.")
        A->>UI: captura Impossible, mensaje en log
        Note over UI: el turno igualmente avanza (ver states.md, findings)
    else hp < max_hp
        C->>F: heal(amount)
        F-->>C: amount_recovered (limitado por max_hp, fighter.py:163-178)
        C->>C: consume(): quita el ítem del inventario
        C->>UI: mensaje "Recuperaste N puntos de vida."
    end
    UI->>UI: on_turn_end del jugador, handle_enemy_turns, increment_turn
```

Nota: si `heal()` devuelve 0 pese a estar bajo el máximo, el consumible solo imprime «No puedes recuperar más salud.» y consume el ítem (`components/consumable.py:179-186`); no existe ruta que devuelva el ítem.

## 🧪 2. Pergamino de fuego (área) con `AreaRangedAttackHandler`

```mermaid
sequenceDiagram
    autonumber
    actor P as Jugador
    participant UI as InventoryActivateHandler
    participant T as AreaRangedAttackHandler
    participant A as ItemAction
    participant C as FireballDamageConsumable
    participant M as GameMap
    P->>UI: selecciona el pergamino
    UI->>T: get_action(player) devuelve handler con radius
    T->>P: pide un tile (MOVE_KEYS mueven el cursor, CONFIRM_KEYS confirman)
    T->>A: callback(target_xy) construye ItemAction
    A->>C: activate(action)
    alt tile no visible
        C-->>A: raise Impossible("No puedes disparar a un lugar que no puedes ver.")
    else tile visible y sin actores en el radio
        C-->>A: raise Impossible("No hay objetivos en el radio.")
    else hay actores en el radio
        C->>M: recorre game_map.actors, Actor.distance(xy) <= radius
        C->>C: por cada actor: take_damage(damage) (incluye aliados y al propio jugador)
        C->>C: consume()
    end
```

El marco del radio se dibuja alrededor del cursor con `draw_frame` (`ui/input_handlers.py:692-707`); el daño usa distancia Chebyshev vía `Actor.distance` (`entities/entity.py:98`). El rayo de la explosión también daña al propio consumidor si está dentro del radio, porque el bucle no excluye al consumidor (`components/consumable.py:145-155`).

## 🧪 3. Pergamino de confusión (un objetivo) con `SingleRangedAttackHandler`

```mermaid
sequenceDiagram
    autonumber
    actor P as Jugador
    participant UI as InventoryActivateHandler
    participant T as SingleRangedAttackHandler
    participant A as ItemAction
    participant C as ConfusionConsumable
    participant AI as ConfusedEnemy
    P->>UI: selecciona el pergamino
    UI->>C: get_action(player)
    C->>C: mensaje "Seleccione un objetivo." (needs_target)
    C-->>UI: SingleRangedAttackHandler con callback
    T->>P: pide un tile en el mapa
    T->>A: callback(target_xy) construye ItemAction con target_xy
    A->>C: activate(action)
    alt tile no visible / sin actor / actor es el propio consumidor
        C-->>A: raise Impossible (mensaje correspondiente)
    else enemigo válido
        C->>AI: target.ai = ConfusedEnemy(previous_ai, turns_remaining)
        C->>C: consume()
        C->>UI: mensaje de confusión
    end
```

Validaciones leídas: visibilidad del tile (`components/consumable.py:92-93`), existencia de `target_actor` (`:94-95`) y prohibición de auto-confundirse (`:96-97`). Mientras dura, `ConfusedEnemy.perform()` mueve al azar con `BumpAction` y al expirar restaura `previous_ai` (`components/ai.py:258-275`).

## 🧪 4. Pergaminos defensivo, de invisibilidad y de inmunidad

```mermaid
sequenceDiagram
    autonumber
    actor P as Jugador
    participant UI as InventoryActivateHandler
    participant A as ItemAction
    participant C as DefensiveScrollConsumable / InvisibilityScrollConsumable / ImmunityScrollConsumable
    participant F as Fighter
    P->>UI: selecciona el pergamino
    UI->>A: get_action devuelve ItemAction directa (sin handler de objetivo)
    A->>C: activate(action)
    alt consumidor no es Actor (defensivo e invisibilidad; el de inmunidad no valida)
        C-->>A: raise Impossible("Solo el jugador puede usar este pergamino.")
    else consumidor válido
        C->>F: activate_defense_bonus(bonus, turns) / invisibility_turns = N / activate_defensive_mode(turns)
        C->>C: consume()
        C->>UI: mensaje del efecto aplicado
    end
```

- Defensa: `Fighter.activate_defense_bonus` suma el bonus y fija el contador (`components/fighter.py:199-202`); se aplica a `Fighter.defense` (`:68-80`).
- Invisibilidad: el contador vive en el `Actor` (`components/consumable.py:272-274`) y `Engine.handle_enemy_turns` lo decrementa cada turno enemigo (`core/engine.py:87-96`).
- Inmunidad: `Fighter.activate_defensive_mode` fija `defensive_turns` (`components/fighter.py:195-197`) y `take_damage` ignora el daño mientras esté activo (`:180-193`).

- Defensa e invisibilidad validan `isinstance(consumer, Actor)` (`components/consumable.py:241-243`, `:269-271`); el pergamino de inmunidad **no** valida nada (`components/consumable.py:292-300`), solo asume `consumer.fighter`.

## 🔎 Hallazgos

- **Rutas de fallo:** todas las validaciones de `activate()` comunican el fallo lanzando `core.exceptions.Impossible` (`components/consumable.py` en cada clase), que `ItemAction.perform` convierte en mensaje del log (`systems/actions.py:107-111`). No hay reintento ni devolución del ítem: en los flujos con éxito el ítem se elimina con `consume()` antes de terminar `activate()`.
- **Fallo igual consume turno:** documentado con detalle en `states.md` (findings): `ItemAction` captura `Impossible` antes de que `handle_action` pueda abortar el turno (`ui/input_handlers.py:790-800`).
- La comida (`FoodConsumable`) sigue el mismo flujo que la poción de curación (sin handler de objetivo), con la validación adicional `hasattr(consumer, 'hunger')` → `Impossible("No puedes comer esto.")` (`components/consumable.py:316-317`); solo el jugador tiene `Hunger` (`entities/entity.py:156-160`).
