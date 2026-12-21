---
title: Combate por turnos — flujos
owner: TBD
sources:
  - ui/input_handlers.py
  - systems/actions.py
  - core/engine.py
  - components/fighter.py
  - components/level.py
verified: 9ee2409
status: current
---

# ⚔️ Combate por turnos — flujos

## 🔄 Ciclo de turno (acción del jugador → enemigos → FOV → habitaciones)

Todo pasa por `MainGameEventHandler.handle_action` (`ui/input_handlers.py:790-811`):
una acción que no falle por `Impossible` ejecuta el pipeline completo; el
`increment_turn` es lo último, de modo que las tareas programadas de turnos futuros
(`Engine.schedule_task`, `core/engine.py:66-79`) ven el turno ya consumido.

```mermaid
sequenceDiagram
    autonumber
    actor J as Jugador (teclado)
    participant M as MainGameEventHandler
    participant A as Accion (Bump/Melee/Move/Wait/...)
    participant E as Engine
    participant IA as IAs de enemigos

    J->>M: tecla (MOVE_KEYS / WAIT_KEYS)
    M->>A: action.perform()
    alt Impossible (pared, nada que atacar, inventario lleno)
        A-->>M: raise Impossible
        M->>M: message_log + return False (NO avanza el turno)
    else accion valida
        M->>A: (la accion modifica el mundo o al actor)
        M->>M: player.fighter.on_turn_end() (efectos temporales -1)
        M->>M: player.hunger.on_turn_end()
        M->>E: handle_enemy_turns()
        E->>IA: ai.perform() por cada actor con ai (sin jugador)
        E->>E: descontar invisibilidad del jugador
        M->>E: update_fov() (compute_fov radio 8)
        M->>E: update_visited_rooms()
        M->>E: increment_turn() (turn_count += 1)
        M-->>J: True
    end
```

Después del pipeline, `EventHandler.handle_events` (`ui/input_handlers.py:147-160`)
elige la siguiente pantalla: `GameOverEventHandler` si `player.is_alive` es falso,
`LevelUpEventHandler` si `player.level.requires_level_up`, y en otro caso vuelve a
`MainGameEventHandler`.

> Inferred: el orden "efectos del jugador → enemigos → FOV → contador" hace que los
> enemigos del mismo turno actúen con la visibilidad e invisibilidad ya actualizada
> del paso anterior, y que el FOV solo se recalcula una vez por turno, después de
> moverse el jugador y los enemigos.

## ⚔️ Resolución cuerpo a cuerpo (`MeleeAction`)

Se llega por `BumpAction` (tecla de movimiento hacia un actor, jugador o IA hostil;
`systems/actions.py:264-272`). El fallo "sin objetivo" es un `Impossible` que
**no** consume turno; el fallo por tirada de golpe **sí** lo consume.

```mermaid
sequenceDiagram
    autonumber
    participant A as Atacante (Actor)
    participant ME as MeleeAction.perform
    participant F as Fighter del objetivo
    participant ML as MessageLog

    A->>ME: MeleeAction(entity, dx, dy)
    alt target_actor es None
        ME-->>A: raise Impossible("Nada a lo que atacar.")
        Note over ME: handle_action no avanza el turno
    else hay objetivo
        ME->>ME: hit_roll = random.randint(1, 100)
        alt hit_roll > atacante.fighter.hit_chance
            ME->>ML: "Falla el ataque." (turno consumido)
        else golpe
            ME->>ME: damage = atacante.power - objetivo.defense
            alt damage > 0
                ME->>ML: "Hace N puntos de dano."
                ME->>F: take_damage(damage)
            else damage <= 0
                ME->>ML: "Hace 1 punto de dano."
                ME->>F: take_damage(1)
            end
            alt defensive_turns > 0 (objetivo)
                F->>ML: "ignora el dano gracias al efecto defensivo."
            else sin inmunidad
                F->>F: hp -= amount (setter limita a [0, max_hp])
            end
            alt hp llega a 0 y parent.ai no es None
                F->>F: die(): cadáver "%", ai = None
                alt el muerto no es el jugador
                    F->>F: player.level.add_xp(muerto.level.xp_given)
                else el muerto es el jugador
                    F->>F: borra savegame y handler cambia a GameOver
                end
            end
        end
    end
```

Detalles de la resolución (`systems/actions.py:198-238`,
`components/fighter.py:58-63,122-160,180-193`):

- `hit_chance` depende del hambre del atacante: 100/90/75/50 según
  `satisfied`/`hungry`/`weak`/`moribund` (`components/hunger.py:55-73`); actores sin
  `Hunger` usan 100 (`components/fighter.py:96-99`).
- `power` y `defense` ya incluyen bonos de equipo y bonos temporales menos las
  penalizaciones de hambre (0.75 en `weak`, 0.50 en `moribund`
  (`components/fighter.py:67-94`)).
- Un actor ya muerto (`hp <= 0`) no recibe más daño (`components/fighter.py:180-183`).

## ⬆️ Subida de nivel

El menú solo aparece cuando el jugador sigue vivo tras la acción que cruzó el
umbral; mientras `requires_level_up` siga en verdadero, el juego no vuelve al
manejador principal.

```mermaid
sequenceDiagram
    autonumber
    participant E as Enemigo muerto
    participant L as Level del jugador
    participant ML as MessageLog
    actor J as Jugador
    participant H as EventHandler / LevelUpEventHandler

    E->>L: add_xp(xp_given) (desde Fighter.die)
    L->>ML: "Has ganado N puntos de experiencia."
    alt xp == 0 o level_up_base == 0
        L-->>L: no hace nada (add_xp sale temprano)
    else current_xp >= level_up_base + current_level * level_up_factor
        L->>ML: "Has subido al nivel N!"
        H->>H: handle_events devuelve LevelUpEventHandler
        J->>H: tecla
        alt a) Salud
            H->>L: increase_max_hp() (+20, hp = max_hp)
        else b) Fuerza
            H->>L: increase_power() (+1 base_power)
        else c) Defensa
            H->>L: increase_defense() (+1 base_defense)
        else otra tecla
            H->>ML: "Tecla no valida." (el menu no se cierra)
        end
        L->>L: increase_level(): current_xp -= umbral, current_level += 1
        H-->>J: vuelve a MainGameEventHandler
    end
```

Notas del flujo (`components/level.py:52-104`, `ui/input_handlers.py:385-417`):

- `add_xp` ignora XP 0 y actores con `level_up_base == 0` (los enemigos tienen
  `level_up_base` 0, así que su propia XP nunca sube su nivel
  (`components/level.py:53-55`)).
- La mejora de salud no solo suma 20 a `max_hp`: también restaura el `hp` al nuevo
  máximo (`components/level.py:77-84`); las mejoras de poder y defensa solo tocan
  los valores base.
- `increase_level` resta el umbral actual, no la XP completa: si el jugador acumula
  más de un nivel de XP, vuelve a quedar `pendiente` y el menú reaparece
  (`components/level.py:69-74`, `components/level.py:48-50`).
- Un clic de ratón no cierra el menú: `ev_mousebuttondown` devuelve `None`
  (`ui/input_handlers.py:410-417`).
