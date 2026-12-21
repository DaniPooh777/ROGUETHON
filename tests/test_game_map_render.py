"""Characterization tests for core/game_map.py GameMap.render (equivalence guard).

Pinned behavior of the tile compositing:
  - visible -> tiles["light"] (takes precedence, even when explored is False);
  - explored (not visible) -> tiles["dark"];
  - neither -> SHROUD;
  - entities are drawn only on visible in-bounds cells, lowest render_order first
    (higher render_order paints on top);
  - cells outside the map region are left untouched.

Everything renders on a headless tcod.console.Console; no tcod context is created.
"""

import pytest
import tcod

import core.tile_types as tile_types
from components.ai import BaseAI
from components.equipment import Equipment
from components.fighter import Fighter
from components.inventory import Inventory
from components.level import Level
from core.engine import Engine
from core.game_map import GameMap
from entities.entity import Actor, Item

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")

MAP_W, MAP_H = 20, 20


def make_player(x=5, y=5):
    return Actor(
        x=x,
        y=y,
        name="Player",
        ai_cls=BaseAI,
        equipment=Equipment(),
        fighter=Fighter(hp=30, base_defense=2, base_power=5),
        inventory=Inventory(capacity=26),
        level=Level(level_up_base=200),
    )


def make_engine():
    """Headless engine + 20x20 GameMap wired like tests/test_ui_handlers.py."""
    player = make_player()
    engine = Engine(player, None, None)
    game_map = GameMap(engine, MAP_W, MAP_H, entities=[player])
    engine.game_map = game_map
    player.place(5, 5, game_map)
    game_map.tiles[:] = tile_types.floor
    game_map.tiles[2, 2] = tile_types.wall
    game_map.tiles[3, 3] = tile_types.down_stairs
    return engine, game_map


def make_console():
    return tcod.console.Console(80, 50, order="F")


def assert_cell_is(console, x, y, ch, fg, bg):
    cell = console.rgb[x, y]
    assert cell["ch"] == ch, f"({x},{y}) ch: {cell['ch']!r} != {ch!r}"
    assert tuple(cell["fg"]) == fg, f"({x},{y}) fg: {tuple(cell['fg'])} != {fg}"
    assert tuple(cell["bg"]) == bg, f"({x},{y}) bg: {tuple(cell['bg'])} != {bg}"


SHROUD = (ord(" "), (255, 255, 255), (0, 0, 0))


# --------------------------------------------------- tile compositing states


def test_render_shroud_when_neither_visible_nor_explored():
    _, game_map = make_engine()
    console = make_console()
    game_map.render(console)
    assert_cell_is(console, 0, 0, *SHROUD)
    assert_cell_is(console, 19, 19, *SHROUD)
    assert_cell_is(console, 5, 5, *SHROUD)


def test_render_visible_and_explored_shows_light_tile():
    _, game_map = make_engine()
    game_map.visible[1, 1] = True
    game_map.explored[1, 1] = True
    console = make_console()
    game_map.render(console)
    tile = game_map.tiles[1, 1]["light"]
    assert_cell_is(console, 1, 1, tile["ch"], tuple(tile["fg"]), tuple(tile["bg"]))
    assert_cell_is(console, 1, 1, ord("."), (200, 200, 200), (0, 0, 0))
    # Everything else stays shroud.
    assert_cell_is(console, 1, 2, *SHROUD)


def test_render_explored_only_shows_dark_tile():
    _, game_map = make_engine()
    game_map.explored[2, 2] = True  # a wall, not visible
    console = make_console()
    game_map.render(console)
    tile = game_map.tiles[2, 2]["dark"]
    assert_cell_is(console, 2, 2, tile["ch"], tuple(tile["fg"]), tuple(tile["bg"]))
    assert_cell_is(console, 2, 2, ord("#"), (100, 100, 100), (0, 0, 0))


def test_render_visible_without_explored_still_shows_light_tile():
    """Precedence: visible=True with explored=False must show light, not shroud."""
    _, game_map = make_engine()
    game_map.visible[4, 4] = True  # explored stays False
    console = make_console()
    game_map.render(console)
    tile = game_map.tiles[4, 4]["light"]
    assert_cell_is(console, 4, 4, tile["ch"], tuple(tile["fg"]), tuple(tile["bg"]))
    assert_cell_is(console, 4, 4, ord("."), (200, 200, 200), (0, 0, 0))


def test_render_fully_visible_map_pins_all_tile_pixels():
    """Whole-region pin: every cell equals its tile's light graphics (entity cells excluded)."""
    engine, game_map = make_engine()
    game_map.visible[:] = True
    game_map.explored[:] = True
    console = make_console()
    game_map.render(console)
    tiles_light = game_map.tiles["light"]
    for x in range(MAP_W):
        for y in range(MAP_H):
            if (x, y) == (engine.player.x, engine.player.y):
                continue  # the visible player glyph overwrites the tile there
            tile = tiles_light[x, y]
            assert_cell_is(console, x, y, tile["ch"], tuple(tile["fg"]), tuple(tile["bg"]))


def test_render_fully_explored_not_visible_pins_all_tile_pixels():
    """Whole-region pin with no visible entity: dark tiles everywhere."""
    _, game_map = make_engine()
    game_map.explored[:] = True
    console = make_console()
    game_map.render(console)
    tiles_dark = game_map.tiles["dark"]
    for x in range(MAP_W):
        for y in range(MAP_H):
            tile = tiles_dark[x, y]
            assert_cell_is(console, x, y, tile["ch"], tuple(tile["fg"]), tuple(tile["bg"]))


# ---------------------------------------------------------------- entities


def test_render_draws_visible_entity_over_tile():
    engine, game_map = make_engine()
    player = engine.player
    game_map.visible[5, 5] = True
    console = make_console()
    game_map.render(console)
    assert_cell_is(console, 5, 5, ord(player.char), tuple(player.color), (0, 0, 0))


def test_render_does_not_draw_entity_on_unexplored_or_dark_cell():
    engine, game_map = make_engine()
    game_map.explored[5, 5] = True  # not visible
    console = make_console()
    game_map.render(console)
    # Tile pixels stay; no entity glyph.
    assert_cell_is(console, 5, 5, ord("."), (100, 100, 100), (0, 0, 0))


def test_render_entity_z_order_actor_over_item():
    engine, game_map = make_engine()
    player = engine.player
    item = Item(x=5, y=5, char="!", color=(255, 255, 0), name="Pocion")
    item.parent = game_map
    game_map.entities.add(item)
    game_map.visible[5, 5] = True
    console = make_console()
    game_map.render(console)
    # ACTOR render_order > ITEM: the player's glyph wins.
    assert_cell_is(console, 5, 5, ord(player.char), tuple(player.color), (0, 0, 0))


def test_render_entity_only_when_in_bounds():
    engine, game_map = make_engine()
    orphan = Item(x=0, y=0, char="?", color=(0, 0, 255), name="Fuera")
    orphan.parent = game_map
    game_map.entities.add(orphan)
    orphan.x, orphan.y = 25, 25  # outside the 20x20 map, inside the console
    game_map.visible[0, 0] = True
    console = make_console()
    game_map.render(console)
    # (25,25) keeps the tile-compositing result, not the entity glyph.
    assert_cell_is(console, 25, 25, *SHROUD)


# ------------------------------------------------- cells outside the map region


def test_render_leaves_cells_outside_map_region_untouched():
    _, game_map = make_engine()
    game_map.visible[:] = True
    game_map.explored[:] = True
    console = make_console()
    snapshot = console.rgb.copy()
    game_map.render(console)
    # Region is x<20 and y<20; everything else must be identical.
    assert (console.rgb[MAP_W:, :] == snapshot[MAP_W:, :]).all()
    assert (console.rgb[:, MAP_H:] == snapshot[:, MAP_H:]).all()
