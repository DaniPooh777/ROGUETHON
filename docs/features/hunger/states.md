---
title: Sistema de hambre — estados
owner: TBD
sources:
  - components/hunger.py
  - components/fighter.py
  - components/consumable.py
verified: 9ee2409
status: current
---

# 🍖 Sistema de hambre — estados

## 🍖 Entidad: `Hunger` del jugador

La máquina de estados no tiene campo propio: `state` es una propiedad derivada de `current_hunger` con umbrales fijos (`components/hunger.py:35-52`). El decremento es 1 punto por turno; comer sube `current_hunger` y puede devolver a un estado mejor. Al llegar a 0 el jugador muere y no hay regreso.

```mermaid
stateDiagram-v2
    [*] --> satisfied: partida nueva, current_hunger = max_hunger = 1000
    satisfied --> hungry: current_hunger < 800<br/>Hunger.on_turn_end (-1 por turno)
    hungry --> weak: current_hunger < 500
    weak --> moribund: current_hunger < 200
    moribund --> muerto: current_hunger llega a 0<br/>Fighter.die()
    hungry --> hungry: comer (+hunger_restore, techo 1000)
    weak --> hungry: comer lo lleva a >= 500
    moribund --> weak: comer lo lleva a >= 200
    satisfied --> satisfied: comer techo en 1000
    muerto --> [*]
```

| De | A | Disparador | Guarda | Código |
|---|---|---|---|---|
| (inicio) | `satisfied` | creación del jugador | `Hunger(max_hunger=1000)`; `current_hunger = max_hunger` | `components/hunger.py:24-32`, `entities/factories.py:31` |
| cualquiera | mismo estado (hambre baja) | fin de turno del jugador | acción del jugador se ejecutó sin `Impossible`; `current_hunger > 0` | `Hunger.on_turn_end` (`components/hunger.py:88-91`), llamado desde `MainGameEventHandler.handle_action` (`ui/input_handlers.py:804-809`) |
| cualquiera | mejor estado | `Hunger.eat(amount)` al comer comida | el ítem tiene `FoodConsumable`; el actor tiene `hunger` | `components/hunger.py:79-86`, `FoodConsumable.activate` (`components/consumable.py:313-341`) |
| `moribund` (current_hunger = 0) | muerto | `current_hunger` llega a 0 al fin de turno | `current_hunger <= 0` | `Hunger.on_turn_end` → `parent.fighter.die()` (`components/hunger.py:93-94`), `Fighter.die` (`components/fighter.py:122-140`) |

Umbrales exactos (comparación con `current_hunger`, `components/hunger.py:45-52`): `satisfied` ≥ 800, `hungry` ≥ 500, `weak` ≥ 200, `moribund` < 200. En el diagrama, el paso a un estado peor ocurre cuando el decremento cruza el umbral del estado actual (p. ej. bajar de 801 a 800 sigue en `satisfied`; 799 ya es `hungry`).

Los efectos de cada estado (`hit_chance`, penalización de defensa y poder) están tabulados en [data.md](data.md).

## 💀 Muerte del jugador (estado terminal)

`Fighter.die` convierte al actor en cadáver (`char = "%"`, `ai = None`, `RenderOrder.CORPSE`), escribe "Has muerto de hambre" si `hunger.current_hunger <= 0` (en lugar de "Has muerto"), elimina el archivo de guardado y el manejador devuelve `GameOverEventHandler` (`components/fighter.py:133-141,145-151`, `ui/input_handlers.py:153-154`). El ciclo de turnos sigue ese mismo turno con `handle_enemy_turns` y `increment_turn` aunque el jugador ya esté muerto (`ui/input_handlers.py:810-814`).

> Inferred: la muerte por hambre comparte todo el camino de `Fighter.die` con la muerte en combate; la única diferencia observable es el texto del mensaje. El diseño parece reutilizar la muerte a propósito en lugar de tener un flujo separado.

## 🔎 Hallazgos

- El docstring de `Hunger.state` declara que en `moribund` el actor "no puede actuar" (`components/hunger.py:43`), pero el diagrama (y el código) muestran que sí puede: moverse, atacar, esperar y comer funcionan con `hit_chance` 50% y penalizaciones del 50% en defensa y poder (`components/hunger.py:71`, `components/fighter.py:75-77,89-91`). El diagrama refleja el código, no el docstring.
- No existe transición automática de regreso distinta a comer: nada restaura hambre pasivamente; `current_hunger` solo baja por turnos o sube por `Hunger.eat`.
