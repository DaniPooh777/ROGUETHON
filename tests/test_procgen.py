"""Characterization tests for systems/procgen.py room geometry and generation.

Pins today's observable behavior of the room geometry classes (rectangular,
circular, L, T), the pure floor-level helpers, and — with a fixed global random
seed — stable invariants of generate_dungeon/place_entities (never exact
coordinates for an unfixed seed; the seed used here IS fixed).

No tcod display/context is initialized: generate_dungeon only uses tcod's
algorithmic pieces (bresenham) and the Engine is constructed with
context=None/console=None (documented stub).
"""

import copy
import random

import numpy as np
import tcod

import core.tile_types as tile_types
from core.engine import Engine
from core.game_map import GameMap, GameWorld
from entities import factories as entity_factories
from entities.entity import Actor, Item
from systems import procgen
from systems.procgen import (
    CircularRoom,
    LShapedRoom,
    RectangularRoom,
    TShapedRoom,
    generate_dungeon,
    generate_secret_rooms,
    get_entities_at_random,
    get_max_value_for_floor,
    place_entities,
)


class Box:
    """Minimal room-like object with bounding-box attributes for intersects()."""

    def __init__(self, x1, y1, x2, y2):
        self.x1, self.y1, self.x2, self.y2 = x1, y1, x2, y2


def make_engine_and_map(size=30):
    """Real Engine (context=None/console=None stub) plus an empty GameMap."""
    player = copy.deepcopy(entity_factories.player)
    engine = Engine(player, None, None)
    game_map = GameMap(engine, size, size, entities=[player])
    engine.game_map = game_map
    player.place(player.x, player.y, game_map)  # sets parent, like the game does
    return engine, game_map, player


# ---------------------------------------------------------------------------
# RectangularRoom
# ---------------------------------------------------------------------------


def test_rectangular_room_bounds_center_and_inner():
    room = RectangularRoom(2, 3, 5, 4)

    assert (room.x1, room.y1, room.x2, room.y2) == (2, 3, 7, 7)
    assert room.center == (4, 5)  # int((x1+x2)/2), int((y1+y2)/2)
    assert room.inner == (slice(3, 7), slice(4, 7))  # walls excluded


def test_rectangular_room_intersects_overlapping_disjoint_and_adjacent():
    room = RectangularRoom(2, 3, 5, 4)  # x 2..7, y 3..7

    assert room.intersects(RectangularRoom(5, 5, 4, 4)) is True  # real overlap
    assert room.intersects(RectangularRoom(10, 10, 2, 2)) is False  # disjoint
    # Adjacent rooms sharing an edge still count as intersecting today.
    assert room.intersects(RectangularRoom(7, 3, 4, 4)) is True
    assert room.intersects(RectangularRoom(7, 8, 4, 4)) is False


# ---------------------------------------------------------------------------
# CircularRoom
# ---------------------------------------------------------------------------


def test_circular_room_bounds_and_center_derived_from_radius():
    room = CircularRoom(10, 10, 3, 2)

    assert (room.x1, room.y1, room.x2, room.y2) == (7, 8, 13, 12)
    assert room.center == (10, 10)


def test_circular_room_is_floor_ellipse_inclusive_of_boundary():
    room = CircularRoom(10, 10, 3, 3)  # denominator: r^2 - 2r + 1 = 4

    assert room.is_floor(10, 10) is True  # center
    assert room.is_floor(11, 10) is True  # dx=1 -> 0.25
    assert room.is_floor(12, 10) is True  # dx=4 -> 1.0 (boundary is inclusive)
    assert room.is_floor(13, 10) is False  # dx=9 -> 2.25 (outer wall kept)
    assert room.is_floor(10, 11) is True
    assert room.is_floor(10, 12) is True  # dy=4 -> 1.0 (boundary is inclusive)
    assert room.is_floor(8, 8) is False  # dx=dy=4 -> 2.0 beyond the ellipse


def test_circular_room_get_inner_tiles_contains_center_and_excludes_rim():
    room = CircularRoom(10, 10, 3, 3)

    tiles = room.get_inner_tiles()

    assert (10, 10) in tiles
    assert (12, 10) in tiles
    assert (10, 12) in tiles  # ellipse boundary tile, inside the y range 8..12
    assert (13, 10) not in tiles  # bounding box edge excluded
    assert (7, 10) not in tiles
    assert (10, 13) not in tiles
    assert all(room.x1 < x < room.x2 and room.y1 < y < room.y2 for x, y in tiles)


def test_circular_room_radius_one_both_axes_is_floor_well_defined():
    """Radius 1: denominator r^2 - 2r + 1 would be 0; must stay well-defined."""
    room = CircularRoom(10, 10, 1, 1)

    # The only candidate inner tile is the center (bbox 9..11, inner x range {10}).
    assert room.is_floor(10, 10) is True
    assert room.get_inner_tiles() == [(10, 10)]


def test_circular_room_radius_one_on_each_single_axis_well_defined():
    room = CircularRoom(10, 10, 1, 3)  # radius_x 1 offends

    assert room.is_floor(10, 10) is True
    # radius_y 3 axis behaves exactly as before: boundary dy=4 inclusive.
    assert room.is_floor(10, 12) is True
    assert room.is_floor(10, 13) is False
    # x range 9..11 -> only x=10; y range 8..12, all satisfy dy/4 <= 1.
    assert room.get_inner_tiles() == [(10, 8), (10, 9), (10, 10), (10, 11), (10, 12)]

    room = CircularRoom(10, 10, 3, 1)  # radius_y 1 offends

    assert room.is_floor(10, 10) is True
    assert room.is_floor(12, 10) is True  # dx=4 -> 1.0 boundary inclusive
    assert room.is_floor(13, 10) is False
    # x range 8..12, all satisfy dx/4 <= 1; y range 9..11 -> only y=10.
    assert room.get_inner_tiles() == [(8, 10), (9, 10), (10, 10), (11, 10), (12, 10)]


def test_circular_room_intersects_uses_one_tile_margin():
    room = CircularRoom(10, 10, 3, 3)  # x1=7, x2=13

    # A box whose edge is exactly adjacent (x2=6) still counts as intersecting.
    assert room.intersects(Box(0, 0, 6, 20)) is True
    # One tile of empty space (x2=5) is enough to not intersect.
    assert room.intersects(Box(0, 0, 5, 20)) is False
    assert room.intersects(Box(14, 0, 20, 20)) is True  # x1-1 = 6 <= 14


# ---------------------------------------------------------------------------
# LShapedRoom
# ---------------------------------------------------------------------------


def test_l_shaped_room_se_tiles_are_two_overlapping_rectangles():
    room = LShapedRoom(0, 0, 4, 4, "SE")

    assert room.center == (2, 2)
    tiles = room.get_inner_tiles()

    assert (0, 0) not in tiles  # the cut-out corner
    assert (1, 1) not in tiles
    assert (3, 3) in tiles
    assert (2, 0) in tiles  # vertical bar
    assert (1, 3) in tiles  # horizontal bar
    # Overlap tiles (x 2..3, y 2..3) appear exactly once: first-seen order is
    # preserved (vertical bar scan first, then horizontal bar scan).
    assert len(tiles) == 12
    assert tiles.count((2, 2)) == 1
    assert tiles.count((3, 3)) == 1
    assert tiles == [
        (2, 0), (2, 1), (2, 2), (2, 3),
        (3, 0), (3, 1), (3, 2), (3, 3),
        (0, 2), (0, 3), (1, 2), (1, 3),
    ]


def test_l_shaped_room_no_duplicate_tiles_for_any_orientation():
    """The set of tiles stays the union of the two bars; no tile is listed twice."""
    half = {(x, y) for x in range(2, 5) for y in range(0, 5)}
    bars = {
        # orientation: (vertical-bar tiles, horizontal-bar tiles)
        "SE": (half, {(x, y) for x in range(0, 5) for y in range(2, 5)}),
        "NE": (half, {(x, y) for x in range(0, 5) for y in range(0, 2)}),
        "SW": ({(x, y) for x in range(0, 2) for y in range(0, 5)},
               {(x, y) for x in range(0, 5) for y in range(2, 5)}),
        "NW": ({(x, y) for x in range(0, 2) for y in range(0, 5)},
               {(x, y) for x in range(0, 5) for y in range(0, 2)}),
    }

    for orientation, (rect1, rect2) in bars.items():
        room = LShapedRoom(0, 0, 5, 5, orientation)
        tiles = room.get_inner_tiles()

        assert set(tiles) == rect1 | rect2, orientation
        assert len(tiles) == len(set(tiles)), orientation


def test_l_shaped_room_nw_tiles_cut_out_southeast_quadrant():
    room = LShapedRoom(0, 0, 4, 4, "NW")

    tiles = set(room.get_inner_tiles())
    assert (0, 0) in tiles
    assert (1, 3) in tiles
    assert (3, 1) in tiles
    assert (2, 2) not in tiles  # cut-out quadrant
    assert (3, 3) not in tiles


def test_l_shaped_room_intersects_uses_bounding_box():
    room = LShapedRoom(0, 0, 4, 4, "SE")

    assert room.intersects(RectangularRoom(3, 3, 2, 2)) is True
    assert room.intersects(RectangularRoom(10, 10, 2, 2)) is False


# ---------------------------------------------------------------------------
# TShapedRoom
# ---------------------------------------------------------------------------


def test_t_shaped_room_down_is_top_bar_plus_centered_stem():
    room = TShapedRoom(0, 0, 4, 4, "down")

    assert room.center == (2, 2)
    tiles = set(room.get_inner_tiles())
    assert tiles == {
        # top bar: x 0..3, y 0..1
        (0, 0), (1, 0), (2, 0), (3, 0),
        (0, 1), (1, 1), (2, 1), (3, 1),
        # stem: x 1..2, y 2..3
        (1, 2), (2, 2), (1, 3), (2, 3),
    }
    assert (0, 2) not in tiles
    assert (3, 3) not in tiles
    assert len(room.get_inner_tiles()) == 12  # no duplicates for T rooms


def test_t_shaped_room_left_is_left_bar_plus_centered_stem():
    room = TShapedRoom(0, 0, 4, 4, "left")

    tiles = set(room.get_inner_tiles())
    assert (0, 0) in tiles  # left bar
    assert (3, 2) in tiles  # stem rows 1..2
    assert (2, 0) not in tiles
    assert (2, 3) not in tiles
    assert len(room.get_inner_tiles()) == 12


def test_t_shaped_room_intersects_uses_bounding_box():
    room = TShapedRoom(0, 0, 4, 4, "down")

    assert room.intersects(RectangularRoom(3, 3, 2, 2)) is True
    assert room.intersects(RectangularRoom(10, 10, 2, 2)) is False


# ---------------------------------------------------------------------------
# Pure floor-level helpers
# ---------------------------------------------------------------------------


def test_get_max_value_for_floor_walks_the_threshold_table():
    table = procgen.max_monsters_by_floor  # [(1,1), (2,2), (4,3), (6,5)]

    assert get_max_value_for_floor(table, 0) == 0  # below every threshold
    assert get_max_value_for_floor(table, 1) == 1
    assert get_max_value_for_floor(table, 3) == 2
    assert get_max_value_for_floor(table, 5) == 3
    assert get_max_value_for_floor(table, 6) == 5
    assert get_max_value_for_floor(table, 100) == 5  # beyond the last entry


def test_get_entities_at_random_returns_empty_list_below_every_floor():
    assert get_entities_at_random(procgen.item_chances, 3, -1) == []


def test_get_entities_at_random_floor_one_yields_only_ratas():
    random.seed(42)

    result = get_entities_at_random(procgen.enemy_chances, 3, 1)

    assert len(result) == 3
    assert all(e is entity_factories.rata for e in result)


def test_get_entities_at_random_high_floor_samples_allowed_entities():
    random.seed(0)

    result = get_entities_at_random(procgen.enemy_chances, 4, 7)

    allowed = {"Rata", "Orco", "Goblin", "Esqueleto", "Troll", "Mimic", "Dragon"}
    assert len(result) == 4
    assert all(e.name in allowed for e in result)


# ---------------------------------------------------------------------------
# place_entities (direct, with fixed seed)
# ---------------------------------------------------------------------------


def test_place_entities_spawns_monsters_items_and_food_inside_the_room():
    random.seed(7)
    engine, game_map, player = make_engine_and_map()
    room = RectangularRoom(1, 1, 12, 12)  # inner tiles x 2..12, y 2..12

    place_entities(room, game_map, 1)

    spawned = [e for e in game_map.entities if e is not player]
    assert len(spawned) > 0  # food is always rolled (1-2 per room)
    # Everything landed inside the room's inner region, never twice on a tile.
    positions = [(e.x, e.y) for e in spawned]
    assert len(positions) == len(set(positions))
    for x, y in positions:
        assert 2 <= x <= 12 and 2 <= y <= 12
    # Monsters: at most max_monsters_by_floor[1] = 1, and only ratas on floor 1.
    actors = [e for e in spawned if isinstance(e, Actor)]
    assert len(actors) <= 1
    assert all(a.name == "Rata" for a in actors)
    # Items: at most max_items_by_floor[1] = 1 health potion...
    items = [e for e in spawned if isinstance(e, Item)]
    assert sum(1 for i in items if i.name == "Pocion de salud") <= 1
    # ...plus 1-2 food items drawn from the floor-1 food table.
    food = [i for i in items if i.name in {"Manzana", "Pan", "Queso"}]
    assert 1 <= len(food) <= 2
    # Factories are templates: spawns are deep copies, never the template itself.
    assert entity_factories.rata not in game_map.entities
    assert entity_factories.health_potion not in game_map.entities


def test_generate_secret_rooms_is_silent_and_generates(capsys):
    """Seed 0 places a secret room next to the parent; nothing may hit stdout."""
    random.seed(0)
    engine, game_map, player = make_engine_and_map(size=30)
    parent = RectangularRoom(10, 10, 10, 10)  # x 10..20, y 10..20
    game_map.tiles[parent.inner] = tile_types.floor
    rooms = [parent]

    generate_secret_rooms(game_map, rooms, num_secrets=1, width=6, height=6)

    # The seed actually produced a secret room, so the silence is meaningful.
    assert len(rooms) == 2
    captured = capsys.readouterr()
    assert captured.out == ""


def test_generate_dungeon_pins_global_seed_invariants():
    random.seed(42)
    player = copy.deepcopy(entity_factories.player)
    engine = Engine(player, None, None)
    engine.game_world = GameWorld(
        engine=engine, map_width=80, map_height=43, max_rooms=15,
        room_min_size=6, room_max_size=10, current_floor=1,
    )

    dungeon = generate_dungeon(
        max_rooms=15,
        room_min_size=6,
        room_max_size=10,
        map_width=80,
        map_height=43,
        engine=engine,
    )

    rooms = dungeon.rooms
    assert len(rooms) > 0
    # Every room lies inside the map bounds with the generator's own margins.
    for x1, y1, x2, y2 in rooms:
        assert 1 <= x1 and 1 <= y1  # noqa: SIM300  # Se conserva el texto original del test.
        assert x2 <= dungeon.width - 1 and y2 <= dungeon.height - 1
    # No two rooms overlap (same bbox semantics the generator enforces).
    for i, (ax1, ay1, ax2, ay2) in enumerate(rooms):
        for bx1, by1, bx2, by2 in rooms[i + 1:]:
            assert not (ax1 <= bx2 and ax2 >= bx1 and ay1 <= by2 and ay2 >= by1)
    # Player starts at the center of the first room.
    px1, py1, px2, py2 = rooms[0]
    assert (engine.player.x, engine.player.y) == (
        int((px1 + px2) / 2), int((py1 + py2) / 2),
    )
    # Stairs sit at the center of the last room, on a walkable stairs tile.
    sx1, sy1, sx2, sy2 = rooms[-1]
    expected_stairs = (int((sx1 + sx2) / 2), int((sy1 + sy2) / 2))
    assert dungeon.downstairs_location == expected_stairs
    assert dungeon.tiles[dungeon.downstairs_location] == tile_types.down_stairs
    assert dungeon.tiles["walkable"][dungeon.downstairs_location]
    assert sx1 <= expected_stairs[0] < sx2 and sy1 <= expected_stairs[1] < sy2
    # Every spawned entity is inside some room's bounding box, no tile shared.
    assert engine.player in dungeon.entities
    positions = [(e.x, e.y) for e in dungeon.entities]
    assert len(positions) == len(set(positions))
    for x, y in positions:
        assert any(r[0] <= x < r[2] and r[1] <= y < r[3] for r in rooms)
    # The stairs are reachable from the player through walkable tiles.
    cost = np.array(dungeon.tiles["walkable"], dtype=np.int8)
    for e in dungeon.entities:
        if e.blocks_movement and cost[e.x, e.y]:
            cost[e.x, e.y] += 10
    graph = tcod.path.SimpleGraph(cost=cost, cardinal=2, diagonal=3)
    pathfinder = tcod.path.Pathfinder(graph)
    pathfinder.add_root((engine.player.x, engine.player.y))
    path = pathfinder.path_to(dungeon.downstairs_location).tolist()
    assert path and tuple(path[-1]) == dungeon.downstairs_location


def test_generate_dungeon_places_no_entities_on_floor_zero():
    random.seed(42)
    player = copy.deepcopy(entity_factories.player)
    engine = Engine(player, None, None)
    engine.game_world = GameWorld(
        engine=engine, map_width=80, map_height=43, max_rooms=15,
        room_min_size=6, room_max_size=10, current_floor=0,
    )

    dungeon = generate_dungeon(
        max_rooms=15,
        room_min_size=6,
        room_max_size=10,
        map_width=80,
        map_height=43,
        engine=engine,
    )

    # current_floor 0 means both monster and item tables resolve to zero; the
    # food roll returns no templates (no floor-0 food weights), so nothing but
    # the player is ever spawned.
    spawned = [e for e in dungeon.entities if e is not engine.player]
    assert spawned == []
