"""Determinism tests (Fase 1).

Pins two latent determinism defects found by the characterization suite:

  - systems/actions.py MeleeAction.perform: the hit roll must be reproducible
    under a fixed random seed (same seed -> same hit/miss and damage sequence).
  - core/game_map.py GameMap.actors: the iteration order must be deterministic
    (render_order, then y, then x), independent of hash-based set iteration.

Both tests go through the public interface (MeleeAction.perform, the
GameMap.actors property) with a real Engine/GameMap and a tcod context stub
(context=None, console=None), the same pattern as tests/test_actions.py.
"""

import random

import core.tile_types as tile_types
from components.ai import BaseAI
from components.equipment import Equipment
from components.fighter import Fighter
from components.hunger import Hunger
from components.inventory import Inventory
from components.level import Level
from core.engine import Engine
from core.game_map import GameMap
from entities.entity import Actor
from systems.actions import MeleeAction
from ui.render_order import RenderOrder


def make_actor(
    x,
    y,
    *,
    name="Actor",
    hp=10,
    defense=0,
    power=2,
    hunger=None,
):
    """Build a real Actor wired to real components (no map yet)."""
    return Actor(
        x=x,
        y=y,
        name=name,
        ai_cls=BaseAI,
        equipment=Equipment(),
        fighter=Fighter(hp=hp, base_defense=defense, base_power=power),
        inventory=Inventory(capacity=0),
        level=Level(xp_given=0, level_up_base=0),
        hunger=hunger,
    )


def make_world(*entities, size=20):
    """Real Engine + real GameMap with a rectangular floor room at its center."""
    first = entities[0] if entities else None
    engine = Engine(first, None, None)
    game_map = GameMap(engine, size, size, entities=entities)
    engine.game_map = game_map
    for e in entities:
        e.place(e.x, e.y, game_map)
    game_map.tiles[2:18, 2:18] = tile_types.floor
    return engine, game_map


# ---------------------------------------------------------------------------
# MeleeAction outcome determinism
# ---------------------------------------------------------------------------


def run_melee_sequence(seed):
    """Perform 12 melee attacks from a moribund attacker (hit_chance 50).

    Returns (final target hp, tuple of message texts) so a full run can be
    compared against another run with the same seed.
    """
    random.seed(seed)
    attacker = make_actor(
        5, 5, name="Goblin", power=4, hunger=Hunger(max_hunger=1000)
    )
    attacker.hunger.current_hunger = 100  # -> state "moribund", hit_chance 50
    engine, game_map = make_world(attacker)
    target = make_actor(6, 5, name="Player", hp=1000, defense=0)
    game_map.entities.add(target)
    target.place(6, 5, game_map)

    for _ in range(12):
        MeleeAction(attacker, 1, 0).perform()

    hp = target.fighter.hp
    texts = tuple(m.plain_text for m in engine.message_log.messages)
    return hp, texts


def test_melee_outcome_sequence_is_reproducible_under_same_seed():
    assert run_melee_sequence(7) == run_melee_sequence(7)


def test_melee_sequence_seed_7_pins_exact_hits_misses_and_damage():
    # Characterization of the deterministic sequence produced by seed(7).
    # A moribund attacker rolls hit_chance 50 and reduced power 2, and the
    # message log stacks consecutive identical messages with a count.
    hp, texts = run_melee_sequence(7)
    misses = [t for t in texts if "Falla el ataque." in t]
    hits = [t for t in texts if "Hace" in t]
    # The sequence must actually mix outcomes, not be all-one-kind.
    assert misses and hits
    # 7 hits (counts 2+2+2+1) at power 2 - defense 0 = 2 damage each.
    assert hp == 986
    # Full pinned sequence of stacked message entries (8 entries, 12 attacks).
    assert texts == (
        "Goblin ataca a Player. Hace 2 puntos de dano.",
        "Goblin ataca a Player. Falla el ataque.",
        "Goblin ataca a Player. Hace 2 puntos de dano.",
        "Goblin ataca a Player. Falla el ataque.",
        "Goblin ataca a Player. Hace 2 puntos de dano.",
        "Goblin ataca a Player. Falla el ataque.",
        "Goblin ataca a Player. Hace 2 puntos de dano.",
        "Goblin ataca a Player. Falla el ataque.",
    )


# ---------------------------------------------------------------------------
# GameMap.actors deterministic ordering
# ---------------------------------------------------------------------------


def make_shared_actors(coords):
    """Create one live Actor per (x, y) coord, not yet bound to a map."""
    return [make_actor(x, y, name=f"Actor({x},{y})") for x, y in coords]


def attach_actors(actors, build_coords):
    """Bind the shared actors to a fresh map, registering them in build_coords order.

    Uses the GameMap(entities=...) constructor directly: place() would move
    each actor out of the previously built map, and the actors property only
    needs the entities container.
    """
    by_coord = {(a.x, a.y): a for a in actors}
    ordered = [by_coord[c] for c in build_coords]
    engine = Engine(ordered[0], None, None)
    game_map = GameMap(engine, 20, 20, entities=ordered)
    engine.game_map = game_map
    return game_map


def test_actors_yields_same_order_for_same_entities_regardless_of_build_order():
    coords = [(9, 12), (3, 4), (15, 4), (7, 8), (2, 18), (11, 5)]
    actors = make_shared_actors(coords)

    # Two maps that share the very same entity objects, but register them in
    # opposite insertion orders.
    map_a = attach_actors(actors, coords)
    map_b = attach_actors(actors, list(reversed(coords)))

    sequence_a = list(map_a.actors)
    sequence_b = list(map_b.actors)
    assert sequence_a == sequence_b

    # The order is exactly the documented key: render_order, then y, then x.
    live = [a for a in map_a.entities if isinstance(a, Actor)]
    assert sequence_a == sorted(
        live, key=lambda a: (a.render_order.value, a.y, a.x)
    )


def test_actors_orders_by_render_order_before_position():
    game_map = attach_actors(
        make_shared_actors([(3, 3), (8, 2), (5, 9)]), [(3, 3), (8, 2), (5, 9)]
    )

    # Give one live actor a lower render_order than the rest (ACTOR); it must
    # come first regardless of its position.
    low_order = next(a for a in game_map.actors if (a.x, a.y) == (8, 2))
    low_order.render_order = RenderOrder.CORPSE

    sequence = list(game_map.actors)
    assert sequence[0] is low_order
    rest = sequence[1:]
    assert rest == sorted(rest, key=lambda a: (a.render_order.value, a.y, a.x))
