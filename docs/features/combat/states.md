---
title: Combate por turnos — estados
owner: TBD
sources:
  - components/fighter.py
  - components/level.py
  - entities/entity.py
  - ui/input_handlers.py
verified: 9ee2409
status: current
---

# ⚔️ Combate por turnos — estados

Dos entidades tienen ciclo de vida con transiciones: el actor (vivo/muerto) y el
componente `Level` del jugador (normal / pendiente de subir / mejorando). No hay un
campo `state` explícito: el estado vivo se deriva de `Actor.is_alive` (`bool(self.ai)`,
`entities/entity.py:165-167`) y el estado de nivel se deriva de
`Level.requires_level_up` (`components/level.py:47-49`).

## 🔄 Actor — vida y muerte

```mermaid
stateDiagram-v2
    [*] --> vivo: Actor construido con ai_cls
    vivo --> vivo: accion valida / recibe dano sin morir
    vivo --> muerto: hp llega a 0 y parent.ai no es None
    muerto --> [*]: cadaver hasta regenerar el piso
```

| De | A | Disparador | Guarda | Código |
|---|---|---|---|---|
| vivo | muerto | `Fighter.hp` setter ve `_hp == 0` | `self.parent.ai` no es `None` (excluye al jugador, `components/fighter.py:58-63`) | `Fighter.die` (`components/fighter.py:122-160`) |
| muerto | (fuera del juego) | si el muerto es el jugador | — | `EventHandler.handle_events` cambia a `GameOverEventHandler` (`ui/input_handlers.py:147-160`) |

Efectos de `Fighter.die` (`components/fighter.py:122-160`):

- `char = "%"`, color rojo, `blocks_movement = False`, `ai = None`,
  `render_order = RenderOrder.CORPSE`: el actor queda como cadáver atravesable
  (`components/fighter.py:141-153`).
- Si muere el jugador: se guarda su nombre en `engine.last_player_name` y se elimina
  el archivo de partida (`paths.save_game_path()`) si existe
  (`components/fighter.py:126-137`); el mensaje distingue muerte por hambre
  (`components/fighter.py:128-133`).
- Si muere un enemigo: `engine.player.level.add_xp(parent.level.xp_given)`
  (`components/fighter.py:157-159`).
- La muerte del jugador solo se dispara si tiene `ai`; el jugador la lleva "para que
  `is_alive` funcione" (`entities/factories.py:23-24`).

## ⬆️ Level — acumulación de XP y subida

```mermaid
stateDiagram-v2
    [*] --> normal
    normal --> normal: add_xp por muerte de enemigo [current_xp < umbral]
    normal --> pendiente: add_xp [current_xp >= umbral]
    pendiente --> normal: elegir +20 HP / +1 fuerza / +1 defensa
```

| De | A | Disparador | Guarda | Código |
|---|---|---|---|---|
| normal | normal | `player.level.add_xp(xp_given)` | `xp > 0` y `level_up_base > 0` | `components/level.py:52-60` |
| normal | pendiente | `add_xp` cruza el umbral `level_up_base + current_level * level_up_factor` | — | `requires_level_up` (`components/level.py:42-50`) y mensaje "Has subido al nivel N!" (`components/level.py:61-67`) |
| pendiente | normal | tecla `a`/`b`/`c` en `LevelUpEventHandler` | — | `increase_max_hp` / `increase_power` / `increase_defense` → `increase_level` resta el umbral y suma un nivel (`ui/input_handlers.py:385-413`, `components/level.py:69-104`) |

La transición pendiente→normal está forzada por el manejador de eventos: tras cada
acción, `EventHandler.handle_events` redirige a `LevelUpEventHandler` mientras
`requires_level_up` sea verdadero y su `ev_mousebuttondown` devuelve `None` para
impedir cerrar el menú con clic (`ui/input_handlers.py:155-158`,
`ui/input_handlers.py:410-417`).

## 🔎 Hallazgos

- **Muerte sin XP de jugador definida**: `Fighter.die` suma
  `self.parent.level.xp_given` de cualquier muerto que no sea el jugador; el actor
  `player` de la plantilla no define `xp_given` (`entities/factories.py:20-34`), así
  que hoy solo los enemigos aportan XP, pero si algún día el jugador tuviera
  `ai`/muriera como objetivo, el gano-XP usaria su `xp_given` vacío (0).
  Ver Open questions de [data.md](data.md).
- **Efectos temporales sin estado derivado**: `defensive_turns`,
  `temp_defense_bonus` y `temp_power_bonus` son contadores con transición
  "expirar en `on_turn_end`" (`components/fighter.py:204-218`); no se modelan como
  estados porque el código no usa un campo de estado, solo contadores.
