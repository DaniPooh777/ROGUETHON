---
title: Enemigos — flujos
owner: TBD
sources:
  - components/ai.py
  - systems/actions.py
  - core/engine.py
verified: 9ee2409
status: current
---

# 👾 Enemigos — flujos

Todos los flujos arrancan en el mismo punto: tras la acción del jugador,
`MainGameEventHandler` llama `Engine.handle_enemy_turns()`
(`ui/input_handlers.py:807`), que ejecuta `ai.perform()` de cada actor distinto del
jugador (`core/engine.py:96-99`).

## 👾 Turno de un enemigo hostil (HostileEnemy)

```mermaid
sequenceDiagram
    autonumber
    participant E as Engine.handle_enemy_turns
    participant H as HostileEnemy
    participant P as percepción (BaseAI)
    participant PF as get_path_to (tcod)
    participant A as Acción

    E->>H: perform()
    H->>P: _player_invisible()
    alt jugador invisible
        P-->>H: True (turns_without_target++)
        H-->>E: fin de turno sin acción
    else visible
        H->>P: _sees_player / _hp_ratio
        alt hp_ratio < fear_threshold
            H->>A: _fleeing_from_player()
            A->>A: MovementAction opuesta o alternativa
            A-->>E: movimiento / WaitAction si todo bloqueado
        else turns_without_target >= search_range
            H->>PF: get_path_to(initial_x, initial_y)
            H->>A: _step_along_path()
            A-->>E: MovementAction o WaitAction en el origen
        else distance == 1 y orthogonal
            H->>A: MeleeAction
            alt hit_roll > hit_chance
                A-->>E: mensaje "Falla el ataque"
            else golpe
                A-->>E: take_damage(power - defense)
            end
        else persigue
            H->>PF: recalcula si ve al jugador o no hay path
            H->>A: _step_along_path()
            A-->>E: MovementAction; si tile invalido, WaitAction
        end
    end
```

Puntos de fallo observados en el código:

- **Camino inválido**: `get_path_to` filtra los tiles fuera de bounds o no caminables
  (`components/ai.py:74-80`); si el camino queda vacío, `_step_along_path` devuelve
  `WaitAction` (`components/ai.py:118-130`).
- **Persecución a ciegas**: si no ve al jugador pero `turns_without_target` está bajo
  el umbral, solo recalcula cuando `path` está vacío; el camino viejo puede quedar
  estancado (`components/ai.py:226-227`).
- **Ataque fallido**: `MeleeAction` tira `random.randint(1, 100)` contra
  `fighter.hit_chance` (100 salvo hambre, `components/fighter.py:96-102`) y falla sin
  daño (`systems/actions.py:205-215`).
- **Bloqueo de movimiento**: `MovementAction` no se ejecuta si hay entidad bloqueante
  en el destino y no emite mensaje (`systems/actions.py:241-258`).

## 👾 Turno de ataque a distancia (RangedEnemy / Goblin)

```mermaid
sequenceDiagram
    autonumber
    participant E as Engine
    participant R as RangedEnemy
    participant A as Acción

    E->>R: perform()
    R->>R: _player_invisible -> WaitAction si invisible
    R->>R: _sees_player / _hp_ratio
    alt hp_ratio < fear_threshold
        R->>A: _fleeing_from_player()
    else turns_without_target >= search_range (8)
        R->>A: _return_to_initial()
    else ve al jugador, distance <= 5 y orthogonal
        alt turns_to_attack <= 0
            R->>A: take_damage(4) + mensaje de flecha
            R->>R: turns_to_attack = 3
        else
            R->>R: turns_to_attack -= 1 (turno de recarga)
        end
        R-->>E: fin (no se mueve en rango)
    else no ve al jugador y turns_without_target < 8
        R->>A: get_path_to(player) y primer paso
        A-->>E: MovementAction o WaitAction si sin camino
    else otro caso
        R->>A: WaitAction
    end
```

Notas del código: el disparo hace daño fijo 4 sin tirada de golpe ni defensa
(`components/ai.py:322-330`), a diferencia de `MeleeAction`. Si el jugador está a
≤ 5 tiles pero en diagonal, el goblin no dispara ni avanza: cae al `WaitAction`
final (`components/ai.py:346`), porque la rama de persecución exige `not sees_player`
(`components/ai.py:336`).

## 👾 Dragón (DragonAI)

```mermaid
sequenceDiagram
    autonumber
    participant E as Engine
    participant D as DragonAI
    participant A as Acción

    E->>D: perform()
    alt jugador invisible
        D-->>E: WaitAction
    else distance <= 1
        alt orthogonal
            D->>A: MeleeAction (tirada de hit_chance)
        else diagonal
            D->>A: get_path_to + primer paso (acercarse)
        end
    else distance <= 5 y orthogonal
        D->>A: bola de fuego: take_damage(8) fijo + mensaje
        D-->>E: fin (no se mueve)
    else lejos o diagonal en rango 2
        D->>A: get_path_to(player) + _step_along_path()
        A-->>E: MovementAction o WaitAction
    end
```

El daño de la bola de fuego es 8 fijo sin tirada ni defensa
(`components/ai.py:410-419`); el dragón no tiene miedo ni timeout de retorno: si no
puede acercarse espera (`components/ai.py:409,427-428`).

## 👾 Mimic (MimicAI)

```mermaid
sequenceDiagram
    autonumber
    participant E as Engine
    participant M as MimicAI
    participant H as HostileEnemy

    E->>M: perform()
    alt dormant y jugador invisible
        M-->>E: WaitAction (no se activa)
    else dormant y distance <= 2
        M->>M: dormant = False + mensaje "¡El Mimic cobra vida!"
        M->>H: entity.ai = HostileEnemy(entity)
        M->>H: ai.perform() (misma llamada, turno consumido)
        H-->>E: acción hostil (melee, persecución o espera)
    else dormant y distance > 2
        M-->>E: WaitAction (sigue fingiendo cofre)
    end
```

Fallo lateral: la activación consume el turno del Mimic en la acción que el nuevo
`HostileEnemy` elige inmediatamente (`components/ai.py:369-373`), y a partir del
siguiente turno el motor invoca al `HostileEnemy` directamente
(`core/engine.py:96-99`); `MimicAI.perform` no vuelve a ejecutarse.

## ✨ Confusión (override temporal)

El flujo de confusión se dispara desde el jugador, no desde el turno enemigo: el
pergamino reemplaza `target.ai` por `ConfusedEnemy` con `previous_ai` y
`turns_remaining = 10` (`components/consumable.py:106-114`, `entities/factories.py:134-135`);
los siguientes turnos son `BumpAction` aleatoria que puede derivar en `MeleeAction`
contra cualquier actor adyacente, incluidos otros enemigos
(`components/ai.py:266-275`, `systems/actions.py:261-268`); al agotarse restaura
`previous_ai` y anuncia "ya no esta confundido" (`components/ai.py:259-264`).

## ❓ Preguntas abiertas

- ¿Debería el Goblin disparar o reposicionarse cuando el jugador está a ≤ 5 tiles en
  diagonal? Hoy espera indefinidamente (`components/ai.py:336-346`).
  `TBD (owner: TBD)`
