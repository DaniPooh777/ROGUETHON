---
title: Enemigos — modelo de datos
owner: TBD
sources:
  - components/ai.py
  - entities/entity.py
verified: 9ee2409
status: current
---

# 👾 Enemigos — modelo de datos

La IA no tiene persistencia propia: cada `Actor` guarda una instancia viva de su IA en
`Actor.ai` (`entities/entity.py:140`) y el estado es el conjunto de atributos de esa
instancia. El único campo compartido con el resto del juego es
`Actor.invisibility_turns` (`entities/entity.py:153`), que decrementa en
`Engine.handle_enemy_turns` (`core/engine.py:88-94`) y que la IA lee vía
`Actor.invisible` (`entities/entity.py:161-163`).

```mermaid
erDiagram
    ACTOR ||--o| BASEAI : "ai (entities/entity.py:140)"
    BASEAI {
        Actor entity
    }
    HOSTILEENEMY {
        list path
        int initial_x
        int initial_y
        int turns_without_target
        int search_range
        float fear_threshold
        int fear_turns
    }
    RANGEDENEMY {
        int turns_to_attack
        list path
        int initial_x
        int initial_y
        int turns_without_target
        int search_range
        float fear_threshold
        int fear_turns
    }
    CONFUSEDENEMY {
        BaseAI previous_ai
        int turns_remaining
    }
    MIMICAI {
        bool dormant
    }
    DRAGONAI {
        list path
    }
    BASEAI ||--o| HOSTILEENEMY : extends
    BASEAI ||--o| RANGEDENEMY : extends
    BASEAI ||--o| CONFUSEDENEMY : extends
    BASEAI ||--o| MIMICAI : extends
    BASEAI ||--o| DRAGONAI : extends
```

> Inferred: el diagrama modela la relación de herencia en forma ERD porque el estado
> de la feature vive en atributos de instancias Python, no en un almacén estructurado;
> cada fila de entidad es la inicialización en el `__init__` de la clase.

## 📋 Diccionario de datos

| Clase.campo | Tipo | Significado | Valores válidos | Unidades | Escrito por |
|---|---|---|---|---|---|
| `HostileEnemy.path` | `list[tuple[int, int]]` | Camino pendiente desde la posición actual, cabezas de tile | tiles en el mapa (`components/ai.py:54-80`) | tiles | `get_path_to` (`components/ai.py:227,237`), consumido por `_step_along_path` (`components/ai.py:116-130`) |
| `HostileEnemy.initial_x` / `initial_y` | `int` | Posición de aparición, destino del retorno | coordenadas del mapa | tiles | `__init__` (`components/ai.py:179-180`), nunca se reescribe |
| `HostileEnemy.turns_without_target` | `int` | Turnos consecutivos sin ver al jugador (o con jugador invisible) | ≥ 0 | turnos | `_sees_player` (`components/ai.py:105-107`) y `_player_invisible` (`components/ai.py:97`); se resetea en `_return_to_initial` (`components/ai.py:233`) |
| `HostileEnemy.search_range` | `int` | Umbral de timeout de persecución y radio de "vista a ciegas" | 10 (fijo) | turnos / tiles | `__init__` (`components/ai.py:184`) |
| `HostileEnemy.fear_threshold` | `float` | Ratio de HP por debajo del cual huye siempre | 0.5 (fijo) | ratio HP | `__init__` (`components/ai.py:186`), leído en `perform` (`components/ai.py:204`) |
| `HostileEnemy.fear_turns` | `int` | Declarado como contador de huida; el código no lo lee ni lo incrementa | 0 | turnos | `__init__` (`components/ai.py:188`) |
| `RangedEnemy.turns_to_attack` | `int` | Turnos que faltan para el siguiente disparo | 3 (tras disparar) → cuenta atrás hasta 0 | turnos | `__init__` (`components/ai.py:282`), decremento y reinicio en `perform` (`components/ai.py:322-332`) |
| `RangedEnemy.path` | `list[tuple[int, int]]` | Camino hacia el jugador; se recalcula cada turno de persecución | tiles del mapa | tiles | `perform` (`components/ai.py:338`) |
| `RangedEnemy.initial_x` / `initial_y` | `int` | Posición de aparición para el retorno | coordenadas del mapa | tiles | `__init__` (`components/ai.py:285-286`) |
| `RangedEnemy.turns_without_target` | `int` | Turnos sin ver al jugador | ≥ 0 | turnos | `_sees_player` / `_player_invisible` (`components/ai.py:97,105-107`) |
| `RangedEnemy.search_range` | `int` | Umbral de timeout y rango de persecución a ciegas | 8 (fijo) | turnos / tiles | `__init__` (`components/ai.py:290`) |
| `RangedEnemy.fear_threshold` | `float` | Umbral de HP para huir | 0.5 (fijo) | ratio HP | `__init__` (`components/ai.py:292`), leído en `perform` (`components/ai.py:311`) |
| `RangedEnemy.fear_turns` | `int` | Declarado como contador de huida; el código no lo lee ni lo incrementa | 0 | turnos | `__init__` (`components/ai.py:294`) |
| `ConfusedEnemy.previous_ai` | `BaseAI \| None` | IA a restaurar al terminar la confusión | instancia viva o `None` | — | constructor llamado desde `ConfusionConsumable` (`components/consumable.py:106-114`) |
| `ConfusedEnemy.turns_remaining` | `int` | Turnos restantes de confusión | 10 al aplicar (`entities/factories.py:134-135`), cuenta atrás | turnos | constructor (`components/ai.py:253`) y decremento (`components/ai.py:271`) |
| `MimicAI.dormant` | `bool` | `True` mientras el Mimic finge ser cofre; al activarse la IA se reemplaza | `True` inicial (`components/ai.py:354`); pasa a `False` justo antes de sustituir la IA (`components/ai.py:367`) | — | `perform` (`components/ai.py:356-380`) |
| `DragonAI.path` | `list[tuple[int, int]]` | Camino hacia el jugador para el avance | tiles del mapa | tiles | `perform` (`components/ai.py:405,427`) |
| `Actor.invisibility_turns` | `int` | Turnos restantes de invisibilidad del jugador (0 = visible) | 0-30 (30 al leer el pergamino, `entities/factories.py:186-189`) | turnos | `InvisibilityScrollConsumable.activate` (`components/consumable.py:272-274`), decremento en `core/engine.py:88-94` |

> Inferred: los valores `search_range=10`/`8`, `fear_threshold=0.5` y
> `turns_to_attack=3` están codificados en los constructores y no hay configuración
> externa; su equilibrio de juego (por qué 10 y 8) es una decisión de diseño no
> documentada en el código.

## ❓ Preguntas abiertas

- ¿Cuál es el propósito previsto de `fear_turns`? El comentario dice "huir lento cada
  2 turnos" (`components/ai.py:188`) pero `_fleeing_from_player` corre cada turno y
  nada lee el campo. `TBD (owner: TBD)`
- ¿Por qué `HostileEnemy.search_range` es 10 y `RangedEnemy.search_range` es 8?
  `TBD (owner: TBD)`

## 🗄️ Retención

La IA no se serializa: los campos viven solo mientras el `Actor` existe en memoria.
`TBD (owner: TBD)` — cómo sobrevive el estado de la IA (p. ej. `turns_to_attack`
parcial o la confusión restante) a un guardado/carga no está confirmado en el código
abierto para esta feature; ver la feature savegame.
