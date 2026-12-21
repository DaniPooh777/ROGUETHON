---
title: Enemigos — estados
owner: TBD
sources:
  - components/ai.py
  - components/consumable.py
verified: 9ee2409
status: current
---

# 👾 Enemigos — estados

Las clases de IA no tienen un campo `state` explícito: los modos se deducen de las
guardas de `perform()` (`components/ai.py:190-228`, `components/ai.py:296-346`) y de
los campos de la tabla de [data.md](data.md). Los estados siguientes son las ramas de
decisión de cada turno.

## 👾 HostileEnemy (Orco, Rata, Troll, Esqueleto)

```mermaid
stateDiagram-v2
    [*] --> perseguir
    perseguir --> huir: hp_ratio < fear_threshold
    perseguir --> volver: turns_without_target >= search_range
    perseguir --> atacar: distance == 1 y orthogonal
    volver --> perseguir: en posición inicial (resets turns_without_target)
    huir --> perseguir: hp_ratio >= fear_threshold
    atacar --> perseguir: siguiente turno
    perseguir --> esperar: jugador invisible
```

| De | A | Disparador | Guarda | Código |
|---|---|---|---|---|
| cualquiera | esperar (sin acción) | turno del enemigo con jugador invisible | `player.invisible` (`entities/entity.py:161-163`) | `BaseAI._player_invisible` + retorno temprano (`components/ai.py:94-99`, `components/ai.py:193-194`) |
| cualquiera | huir | ratio de HP bajo el umbral | `hp_ratio < 0.5` | `perform` → `_fleeing_from_player` (`components/ai.py:204-205`, `components/ai.py:132-166`) |
| cualquiera | volver | timeout de persecución | `turns_without_target >= 10` | `perform` → `_return_to_initial` (`components/ai.py:209-210`, `components/ai.py:231-239`) |
| cualquiera | atacar | adyacente orthogonal al jugador | `distance == 1` y `_is_orthogonal` | `MeleeAction` (`components/ai.py:218-221`, `systems/actions.py:195-238`) |
| cualquiera | perseguir | ve al jugador o perseguía ya | `sees_player or not path` recalcula camino; si no, sigue el que tiene | `components/ai.py:226-227` |
| volver | perseguir | llegó a `initial_x/y` | reseta `turns_without_target = 0` y espera ese turno | `components/ai.py:232-234` |

> Inferred: el orden de las guardas en `perform` define la prioridad entre modos:
> invisible > huir > volver > atacar > perseguir. La prioridad no está documentada en
> el código; es deducible del orden de los `if` (`components/ai.py:193-228`).

## 👾 ConfusedEnemy (override temporal)

```mermaid
stateDiagram-v2
    [*] --> confundido: ConfusionConsumable reemplaza ai
    confundido --> tambaleo: turns_remaining > 0, BumpAction aleatoria
    tambaleo --> confundido: decrementa turns_remaining
    tambaleo --> restaurada: turns_remaining <= 0
    restaurada --> [*]: entity.ai = previous_ai
```

| De | A | Disparador | Guarda | Código |
|---|---|---|---|---|
| IA previa | confundido | jugador lee el pergamino de confusión sobre el enemigo | objetivo distinto del consumidor y visible (`components/consumable.py:95-102`) | `ConfusionConsumable` crea `ConfusedEnemy(entity, previous_ai, 10)` (`components/consumable.py:106-114`) |
| confundido | tambaleo | turno del enemigo | `turns_remaining > 0` | `BumpAction` en una de 8 direcciones aleatorias y decremento (`components/ai.py:266-275`) |
| tambaleo | restaurada | contador agotado | `turns_remaining <= 0` | mensaje y `self.entity.ai = self.previous_ai` (`components/ai.py:259-264`) |

El enemigo confundido puede atacar por accidente: `BumpAction` deriva a `MeleeAction`
si hay un actor en el destino (`systems/actions.py:261-268`).

## 👾 MimicAI

```mermaid
stateDiagram-v2
    [*] --> dormant
    dormant --> espera: jugador invisible o distancia > 2
    espera --> dormant: siguiente turno
    espera --> activo: distancia <= 2 y jugador visible
    activo --> [*]: entity.ai reemplazado por HostileEnemy
```

| De | A | Disparador | Guarda | Código |
|---|---|---|---|---|
| dormant | espera | turno con jugador lejos o invisible | `distance > 2` o `player.invisible` | `WaitAction` (`components/ai.py:358-379`) |
| dormant | activo | jugador a ≤ 2 casillas y visible | `distance <= 2` y no invisible | mensaje "¡El Mimic cobra vida!", `dormant = False` y reemplazo de la IA (`components/ai.py:359-373`) |

## 👾 RangedEnemy (Goblin) y DragonAI

Comparten con `HostileEnemy` los modos huir / volver / perseguir con los mismos
disparadores (`components/ai.py:311-315` y `components/ai.py:315-316` para el goblin;
`components/ai.py:390-394` para el dragón, que no tiene huida ni retorno). Sus modos
propios se documentan en [flows.md](flows.md).

## 🔎 Hallazgos

- `MimicAI.dormant = False` (`components/ai.py:367`) se fija inmediatamente antes de
  reemplazar `entity.ai` por un `HostileEnemy` (`components/ai.py:367-373`); la rama
  `dormant == False` de `MimicAI.perform` (`components/ai.py:376-380`) queda inalcanzable
  salvo que algo vuelva a asignar un `MimicAI` ya activado. El flag es inerte en la
  práctica.
- `fear_turns` existe en `HostileEnemy` y `RangedEnemy` (`components/ai.py:188,294`)
  pero ningún código lo lee: la huida se ejecuta cada turno sin la cadencia "cada 2
  turnos" que sugiere el comentario.
- En `HostileEnemy`, la rama de persecución exige `distance <= search_range` para
  entrar a calcular/atacar (`components/ai.py:213-215`), pero tras el bloque la IA
  cae siempre en `_step_along_path()` (`components/ai.py:228`): si el jugador está a
  más de `search_range` tiles pero visible, el enemigo espera con el camino viejo sin
  recalcular. El diagrama lo representa como salir de "perseguir" hacia "esperar".
- `ConfusedEnemy` restaura `previous_ai` tal cual (`components/ai.py:264`): si la IA
  previa era un `ConfusedEnemy` (doble pergamino) la nueva instancia conserva su propio
  `previous_ai`, encadenando restauraciones anidadas. `> Inferred: es el comportamiento
  intencionado de apilado; no hay comentario que lo confirme.`
