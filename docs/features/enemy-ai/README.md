---
title: Enemigos
owner: TBD
sources:
  - components/ai.py
  - core/engine.py
  - systems/actions.py
  - entities/entity.py
  - entities/factories.py
  - components/consumable.py
verified: 9ee2409
status: current
---

# 👾 Enemigos

`enemy-ai` decide lo que hace cada enemigo en su turno: perseguir y atacar cuerpo a
cuerpo, atacar a distancia cada N turnos, huir con poca vida, volver a su posición
inicial si pierde al jugador, confundirse moviéndose al azar, fingir ser un cofre
(Mimic) o atacar en tres rangos (Dragón). El punto de entrada es
`BaseAI.perform` (`components/ai.py:47-50`), un método abstracto que cada subclase
implementa; el motor lo invoca por cada actor no jugador en
`Engine.handle_enemy_turns` (`core/engine.py:85-99`).

## 👥 Quién lo usa

- `MainGameEventHandler` (`ui/input_handlers.py:807-810`) — tras cada acción del
  jugador llama `handle_enemy_turns()` y luego `increment_turn()`: cada turno del
  jugador ejecuta el turno de todos los enemigos con `ai` asignado.
- `Actor.__init__` (`entities/entity.py:140`) — instancia la IA de cada actor a partir
  de `ai_cls`; cada plantilla de `entities/factories.py` elige su clase (Orco, Rata,
  Troll y Esqueleto usan `HostileEnemy` en `entities/factories.py:39,52,65,93`,
  Goblin usa `RangedEnemy` en `entities/factories.py:78`, Mimic usa `MimicAI` en
  `entities/factories.py:106` y Dragón usa `DragonAI` en `entities/factories.py:119`).
- `ConfusionConsumable` (`components/consumable.py:106-114`) — al leer el pergamino de
  la confusión reemplaza `target.ai` por un `ConfusedEnemy` que guarda la IA anterior
  (`previous_ai`) para restaurarla al expirar.
- `InvisibilityScrollConsumable` (`components/consumable.py:259-277`) — hace al jugador
  invisible 30 turnos (`entities/factories.py:183-189`); todas las IAs lo comprueban y
  dejan de actuar contra un objetivo invisible.

Casos de uso principales (uno por línea):

- **Persecución**: un Orco ve al jugador, recalcula el camino cada turno y ataca
  cuerpo a cuerpo a distancia 1 orthogonal (`components/ai.py:213-228`).
- **Huida**: cualquier enemigo por debajo del 50 % de HP huye en dirección opuesta al
  jugador (`components/ai.py:204-205`).
- **Regreso**: tras `search_range` turnos sin ver al jugador, vuelve a su posición
  inicial (`components/ai.py:209-210`, `components/ai.py:231-239`).
- **Ataque a distancia**: el Goblin dispara cada 3 turnos si el jugador está a ≤ 5
  casillas en línea orthogonal (`components/ai.py:320-334`).
- **Embolso**: el Mimic espera dormido hasta que el jugador está a ≤ 2 casillas y se
  convierte en un `HostileEnemy` (`components/ai.py:356-380`).

## 🧩 Componentes (C4 nivel 3)

```mermaid
flowchart TB
    subgraph engine["Motor"]
        loop["MainGameEventHandler.handle_action"]
        het["Engine.handle_enemy_turns"]
    end
    subgraph ai["IA (components/ai.py)"]
        base["BaseAI (get_path_to, perception helpers)"]
        hostile["HostileEnemy"]
        ranged["RangedEnemy"]
        confused["ConfusedEnemy"]
        mimic["MimicAI"]
        dragon["DragonAI"]
    end
    subgraph actions["Acciones (systems/actions.py)"]
        melee["MeleeAction"]
        move["MovementAction"]
        bump["BumpAction"]
        wait["WaitAction"]
    end
    subgraph world["Mundo"]
        gmap["GameMap (visible, walkable, blocking)"]
        player["Engine.player (invisibility_turns)"]
    end

    loop --> het
    het -->|"ai.perform() por actor"| base
    base --> hostile
    base --> ranged
    base --> confused
    base --> mimic
    base --> dragon
    hostile --> melee
    hostile --> move
    ranged --> wait
    ranged --> move
    confused --> bump
    mimic --> wait
    dragon --> melee
    dragon --> move
    base -->|"coste de tiles + entidades bloqueantes"| gmap
    base -->|"_player_invisible / FOV propio"| gmap
    hostile --> player
    dragon --> player
```

| Componente | Responsabilidad | Código |
|---|---|---|
| `BaseAI` | Camino con costes (`get_path_to`), percepción (`_sees_player`, `_player_invisible`), delta al jugador, HP ratio, seguir camino, huir | `components/ai.py:41-166` |
| `HostileEnemy` | Persecución cuerpo a cuerpo, huida por miedo, retorno a posición inicial | `components/ai.py:170-239` |
| `RangedEnemy` | Disparo cada 3 turnos a ≤ 5 tiles orthogonal, persecución si no ve, huida y retorno | `components/ai.py:277-346` |
| `ConfusedEnemy` | Movimiento aleatorio durante `turns_remaining` turnos y restauración de la IA previa | `components/ai.py:242-275` |
| `MimicAI` | Latente (`dormant`) hasta distancia ≤ 2; se reemplaza por un `HostileEnemy` | `components/ai.py:349-380` |
| `DragonAI` | Ataque híbrido en 3 rangos: melee ≤ 1, bola de fuego 2-5, avance > 5 | `components/ai.py:383-428` |
| `Engine.handle_enemy_turns` | Descuenta la invisibilidad del jugador y ejecuta `ai.perform()` de cada enemigo | `core/engine.py:85-99` |

> Inferred: `BaseAI` hereda de `Action` (`components/ai.py:41`) para poder devolver el
> resultado de `perform()` de las acciones de `systems/actions.py` como su propia
> acción; así cada turno de IA es exactamente una acción del juego y el motor no
> necesita un tipo aparte.

## 🌐 Dependencias externas

- **`tcod`** — `tcod.path.SimpleGraph` y `tcod.path.Pathfinder` calculan el camino con
  costes (cardinal 2, diagonal 3) desde la posición del enemigo al destino
  (`components/ai.py:62-73`).
- **`numpy`** — la matriz de costes se construye desde `game_map.tiles["walkable"]`
  como `np.array` de `int8`, sumando +10 por entidad bloqueante
  (`components/ai.py:55-61`).
- **`random` (stdlib)** — elección de dirección aleatoria de `ConfusedEnemy`
  (`components/ai.py:268-270`) y direcciones alternativas de huida en
  `_fleeing_from_player` (`components/ai.py:150-160`).

## 📚 Subdocumentos

| Documento | Estado |
|---|---|
| [data.md](data.md) | Existe: campos de estado por clase de IA y diccionario de datos. |
| [states.md](states.md) | Existe: ciclo de vida de `HostileEnemy` (perseguir/huir/volver), override temporal de `ConfusedEnemy`, latencia de `MimicAI`. |
| [flows.md](flows.md) | Existe: turno hostil, turno a distancia, Dragón y Mimic, con rutas de fallo. |

## 🔗 Véase también

- [Arquitectura general](../../arquitectura.md)
- [Glosario](../../glossary.md)
- [Combat](../combat/README.md) — las acciones de ataque (`MeleeAction`,
  `RangedEnemy` con `take_damage`) y sus reglas de daño pertenecen a la feature combat.
