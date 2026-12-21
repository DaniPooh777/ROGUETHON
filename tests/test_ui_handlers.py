"""Characterization tests for ui/input_handlers.py (pinned as-is, no behavior change).

All keyboard events are hand-built tcod.event objects and every render goes
through a headless tcod.console.Console; no tcod context or display is created.
The N path of GameOverEventHandler (which calls new_game(context, console)) is
covered in tests/test_setup_game.py by monkeypatching new_game.
"""

import os
import subprocess
import sys

import pytest
import tcod
import tcod.event
from tcod.event import KeySym, Modifier, Scancode

import core.tile_types as tile_types
from components.ai import BaseAI
from components.consumable import HealingConsumable
from components.equipment import Equipment
from components.equippable import Equippable
from components.fighter import Fighter
from components.inventory import Inventory
from components.level import Level
from core.engine import Engine
from core.game_map import GameMap, GameWorld
from entities.entity import Actor, Item
from systems.actions import (
    BumpAction,
    DropItem,
    EquipAction,
    PickupAction,
    TakeStairsAction,
    WaitAction,
)
from ui import colors as color
from ui import input_handlers as ih
from ui.debug_menu import (
    DebugAddItemHandler,
    DebugEditStatsHandler,
    DebugGoToFloorHandler,
    DebugMenuHandler,
    DebugSpawnEnemyHandler,
)
from ui.equipment_types import EquipmentType

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")

ACENTED_COLOR = (10, 20, 30)


# ------------------------------------------------------------- fixtures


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
    """Real engine with real GameMap/GameWorld wiring; context and console are None."""
    player = make_player()
    engine = Engine(player, None, None)
    game_map = GameMap(engine, 20, 20, entities=[player])
    engine.game_map = game_map
    engine.game_world = GameWorld(
        engine=engine,
        map_width=20,
        map_height=20,
        max_rooms=10,
        room_min_size=3,
        room_max_size=6,
        current_floor=1,
    )
    player.place(5, 5, game_map)
    game_map.tiles[2:18, 2:18] = tile_types.floor
    return engine


def key(sym, mod=0, scancode=Scancode.A):
    """Minimal stand-in for tcod's KeyDown; handlers only read sym/mod."""
    return tcod.event.KeyDown(scancode=scancode, sym=sym, mod=mod)


def make_console(width=80, height=50):
    return tcod.console.Console(width, height, order="F")


# --------------------------------------------- BaseEventHandler contract


class StubHandler(ih.BaseEventHandler):
    """Stub that returns a fixed dispatch result (or None)."""

    def __init__(self, result=None):
        self.result = result

    def on_render(self, console):
        pass

    def ev_keydown(self, event):
        return self.result


def test_base_handle_events_returns_next_handler_when_dispatch_returns_handler():
    engine = make_engine()
    next_handler = ih.MainGameEventHandler(engine)
    handler = StubHandler(next_handler)

    returned = handler.handle_events(key(KeySym.X))

    assert returned is next_handler


def test_base_handle_events_returns_self_when_dispatch_returns_none():
    handler = StubHandler(None)

    assert handler.handle_events(key(KeySym.X)) is handler


def test_base_handle_events_cannot_manage_actions():
    """The base contract asserts actions are not dispatchable from the base class."""
    engine = make_engine()
    handler = StubHandler(WaitAction(engine.player))

    with pytest.raises(AssertionError):
        handler.handle_events(key(KeySym.SPACE))


def test_base_ev_quit_without_engine_raises_system_exit():
    with pytest.raises(SystemExit):
        ih.BaseEventHandler().ev_quit(None)


def test_event_handler_ev_quit_with_dead_player_raises_without_saving():
    """A dead player skips the save path; only the farewell message is added."""
    engine = make_engine()
    engine.player.ai = None  # kill the player so ev_quit must not touch the filesystem
    handler = ih.MainGameEventHandler(engine)

    with pytest.raises(SystemExit):
        handler.ev_quit(None)

    assert engine.message_log.messages[-1].plain_text == "Partida guardada antes de salir."


# ------------------------------------- EventHandler.handle_events contract


def test_handle_events_performs_action_and_returns_main_game_handler():
    engine = make_engine()
    handler = ih.MainGameEventHandler(engine)

    returned = handler.handle_events(key(KeySym.SPACE))

    assert isinstance(returned, ih.MainGameEventHandler)
    assert engine.turn_count == 1  # WaitAction was performed


def test_handle_events_returns_self_for_unmapped_key_without_turn():
    engine = make_engine()
    handler = ih.MainGameEventHandler(engine)

    assert handler.handle_events(key(KeySym.Z)) is handler
    assert engine.turn_count == 0


def test_handle_events_returns_game_over_when_player_died_during_action():
    class KillingHandler(ih.MainGameEventHandler):
        def ev_keydown(self, event):
            self.engine.player.ai = None  # kill the player while performing
            return WaitAction(self.engine.player)

    engine = make_engine()
    handler = KillingHandler(engine)

    returned = handler.handle_events(key(KeySym.SPACE))

    assert isinstance(returned, ih.GameOverEventHandler)


def test_main_game_handle_action_adds_message_for_impossible_action():
    engine = make_engine()
    handler = ih.MainGameEventHandler(engine)  # player is on plain floor, not stairs

    assert handler.handle_action(TakeStairsAction(engine.player)) is False
    assert engine.turn_count == 0
    assert len(engine.message_log.messages) == 1
    assert engine.message_log.messages[0].fg == color.impossible


# --------------------------------------------------------- mouse handling


def test_mousemotion_in_bounds_updates_mouse_location():
    engine = make_engine()
    handler = ih.MainGameEventHandler(engine)

    handler.ev_mousemotion(tcod.event.MouseMotion(position=tcod.event.Point(3.4, 4.2)))

    assert engine.mouse_location == (3, 4)


def test_mousemotion_out_of_bounds_keeps_mouse_location():
    engine = make_engine()
    handler = ih.MainGameEventHandler(engine)

    handler.ev_mousemotion(tcod.event.MouseMotion(position=tcod.event.Point(50.2, 4.0)))

    assert engine.mouse_location == (5, 5)


def test_mousebuttondown_returns_main_game_handler():
    engine = make_engine()
    handler = ih.AskUserEventHandler(engine)
    button = tcod.event.MouseButtonDown(button=1, tile=tcod.event.Point(1, 1))

    assert isinstance(handler.ev_mousebuttondown(button), ih.MainGameEventHandler)


# -------------------------------------------- MainGameEventHandler keys


@pytest.mark.parametrize(
    ("sym", "dx", "dy"),
    [
        (KeySym.UP, 0, -1),
        (KeySym.W, 0, -1),
        (KeySym.DOWN, 0, 1),
        (KeySym.S, 0, 1),
        (KeySym.LEFT, -1, 0),
        (KeySym.A, -1, 0),
        (KeySym.RIGHT, 1, 0),
        (KeySym.D, 1, 0),
    ],
)
def test_movement_keys_map_to_bump_action(sym, dx, dy):
    engine = make_engine()
    handler = ih.MainGameEventHandler(engine)

    action = handler.ev_keydown(key(sym))

    assert isinstance(action, BumpAction)
    assert (action.dx, action.dy) == (dx, dy)


def test_space_is_the_wait_key():
    engine = make_engine()
    handler = ih.MainGameEventHandler(engine)

    action = handler.ev_keydown(key(KeySym.SPACE))

    assert isinstance(action, WaitAction)


def test_g_is_the_pickup_key():
    engine = make_engine()
    handler = ih.MainGameEventHandler(engine)

    action = handler.ev_keydown(key(KeySym.G))

    assert isinstance(action, PickupAction)


def test_i_opens_inventory_activate_handler():
    engine = make_engine()
    handler = ih.MainGameEventHandler(engine)

    assert isinstance(handler.ev_keydown(key(KeySym.I)), ih.InventoryActivateHandler)


def test_f_opens_inventory_drop_handler():
    engine = make_engine()
    handler = ih.MainGameEventHandler(engine)

    assert isinstance(handler.ev_keydown(key(KeySym.F)), ih.InventoryDropHandler)


def test_c_opens_character_screen():
    engine = make_engine()
    handler = ih.MainGameEventHandler(engine)

    assert isinstance(handler.ev_keydown(key(KeySym.C)), ih.CharacterScreenEventHandler)


def test_slash_opens_look_handler():
    engine = make_engine()
    handler = ih.MainGameEventHandler(engine)

    assert isinstance(handler.ev_keydown(key(KeySym.SLASH)), ih.LookHandler)


def test_h_opens_history_viewer():
    engine = make_engine()
    handler = ih.MainGameEventHandler(engine)

    assert isinstance(handler.ev_keydown(key(KeySym.H)), ih.HistoryViewer)


def test_e_on_stairs_opens_stairs_confirmation():
    engine = make_engine()
    engine.game_map.downstairs_location = (5, 5)
    handler = ih.MainGameEventHandler(engine)

    assert isinstance(handler.ev_keydown(key(KeySym.E)), ih.StairsConfirmationHandler)


def test_e_off_stairs_adds_message_and_returns_none():
    engine = make_engine()
    engine.game_map.downstairs_location = (10, 10)
    handler = ih.MainGameEventHandler(engine)

    result = handler.ev_keydown(key(KeySym.E))

    assert result is None
    assert engine.message_log.messages[-1].plain_text == "No hay ninguna escalera aqui."
    assert engine.message_log.messages[-1].fg == color.impossible


def test_unmapped_key_returns_none():
    engine = make_engine()
    handler = ih.MainGameEventHandler(engine)

    assert handler.ev_keydown(key(KeySym.Z)) is None


def test_escape_returns_main_menu(monkeypatch):
    """MainGame ESC saves the game (same as the old main-loop intercept) and
    returns to the main menu."""
    from core.setup_game import MainMenu

    engine = make_engine()
    handler = ih.MainGameEventHandler(engine)
    save_calls = []
    monkeypatch.setattr(ih.paths, "save_game_path", lambda: "fake_save_path")
    monkeypatch.setattr(engine, "save_as", lambda path: save_calls.append(path))

    returned = handler.handle_events(key(KeySym.ESCAPE))

    assert isinstance(returned, MainMenu)
    assert save_calls == ["fake_save_path"]


@pytest.mark.parametrize(
    "make_handler",
    [
        pytest.param(
            lambda engine: ih.InventoryActivateHandler(engine),
            id="inventory_activate",
        ),
        pytest.param(
            lambda engine: ih.InventoryDropHandler(engine),
            id="inventory_drop",
        ),
        pytest.param(
            lambda engine: ih.CharacterScreenEventHandler(engine),
            id="character_screen",
        ),
        pytest.param(
            lambda engine: ih.LevelUpEventHandler(engine),
            id="level_up",
        ),
        pytest.param(
            lambda engine: ih.LookHandler(engine),
            id="look",
        ),
        pytest.param(
            lambda engine: ih.SingleRangedAttackHandler(engine, lambda xy: None),
            id="single_ranged",
        ),
        pytest.param(
            lambda engine: ih.AreaRangedAttackHandler(
                engine, radius=3, callback=lambda xy: None
            ),
            id="area_ranged",
        ),
        pytest.param(
            lambda engine: ih.StairsConfirmationHandler(engine),
            id="stairs_confirmation",
        ),
        pytest.param(
            lambda engine: ih.HistoryViewer(engine),
            id="history_viewer",
        ),
        pytest.param(
            lambda engine: DebugMenuHandler(engine),
            id="debug_menu",
        ),
        pytest.param(
            lambda engine: DebugGoToFloorHandler(engine),
            id="debug_goto_floor",
        ),
        pytest.param(
            lambda engine: DebugEditStatsHandler(engine),
            id="debug_edit_stats",
        ),
        pytest.param(
            lambda engine: DebugAddItemHandler(engine),
            id="debug_add_item",
        ),
        pytest.param(
            lambda engine: DebugSpawnEnemyHandler(engine),
            id="debug_spawn_enemy",
        ),
    ],
)
def test_escape_on_in_game_modal_returns_main_game_handler_without_saving(
    make_handler, monkeypatch
):
    """ESC closes any in-game window/modal and returns to gameplay, saving nothing."""
    engine = make_engine()
    save_calls = []
    monkeypatch.setattr(ih.paths, "save_game_path", lambda: "fake_save_path")
    monkeypatch.setattr(engine, "save_as", lambda path: save_calls.append(path))
    handler = make_handler(engine)

    returned = handler.handle_events(key(KeySym.ESCAPE))

    assert isinstance(returned, ih.MainGameEventHandler)
    assert save_calls == []


def test_f1_returns_debug_menu_handler():
    engine = make_engine()
    handler = ih.MainGameEventHandler(engine)

    assert isinstance(handler.ev_keydown(key(KeySym.F1)), DebugMenuHandler)


# ------------------------------------------------ AskUserEventHandler


@pytest.mark.parametrize(
    "sym",
    [
        KeySym.LSHIFT,
        KeySym.RSHIFT,
        KeySym.LCTRL,
        KeySym.RCTRL,
        KeySym.LALT,
        KeySym.RALT,
    ],
)
def test_ask_user_ignores_modifier_keys(sym):
    engine = make_engine()
    handler = ih.AskUserEventHandler(engine)

    assert handler.ev_keydown(key(sym)) is None


def test_ask_user_any_other_key_returns_main_game_handler():
    engine = make_engine()
    handler = ih.AskUserEventHandler(engine)

    assert isinstance(handler.ev_keydown(key(KeySym.ESCAPE)), ih.MainGameEventHandler)


# ------------------------------------------------- inventory handlers


@pytest.fixture
def engine_with_items():
    engine = make_engine()
    player = engine.player
    player.inventory.add(Item(name="Pocion", consumable=HealingConsumable(amount=4)))
    player.inventory.add(
        Item(name="Espada", equippable=Equippable(EquipmentType.WEAPON, power_bonus=2))
    )
    return engine


def test_inventory_activate_returns_action_for_consumable(engine_with_items):
    handler = ih.InventoryActivateHandler(engine_with_items)

    action = handler.ev_keydown(key(KeySym.A))

    assert isinstance(action, ih.actions.ItemAction)
    assert action.item.name == "Pocion"


def test_inventory_activate_returns_equip_action_for_equippable(engine_with_items):
    handler = ih.InventoryActivateHandler(engine_with_items)

    action = handler.ev_keydown(key(KeySym.B))

    assert isinstance(action, EquipAction)
    assert action.item.name == "Espada"


def test_inventory_drop_returns_drop_item(engine_with_items):
    handler = ih.InventoryDropHandler(engine_with_items)

    action = handler.ev_keydown(key(KeySym.A))

    assert isinstance(action, DropItem)
    assert action.item.name == "Pocion"


def test_inventory_letter_beyond_item_count_falls_back_to_exit(engine_with_items):
    handler = ih.InventoryDropHandler(engine_with_items)  # 2 items: only a/b select

    assert isinstance(handler.ev_keydown(key(KeySym.X)), ih.MainGameEventHandler)


def test_inventory_period_advances_page_and_comma_goes_back(engine_with_items):
    engine = engine_with_items
    for i in range(12):
        engine.player.inventory.add(Item(name=f"i{i}"))  # 14 items -> 2 pages
    handler = ih.InventoryDropHandler(engine)
    handler.current_page = 0

    assert handler.ev_keydown(key(KeySym.PERIOD)) is None
    assert handler.current_page == 1

    # Already on the last page: stays clamped.
    assert handler.ev_keydown(key(KeySym.PERIOD)) is None
    assert handler.current_page == 1

    assert handler.ev_keydown(key(KeySym.COMMA)) is None
    assert handler.current_page == 0

    # Already on the first page: stays clamped.
    assert handler.ev_keydown(key(KeySym.COMMA)) is None
    assert handler.current_page == 0


# ------------------------------------------------ LevelUpEventHandler


def test_level_up_a_increases_max_hp_and_returns_main_handler():
    engine = make_engine()
    engine.player.level.current_level = 1
    engine.player.level.current_xp = 300
    handler = ih.LevelUpEventHandler(engine)
    old_hp = engine.player.fighter.max_hp

    returned = handler.ev_keydown(key(KeySym.A))

    assert isinstance(returned, ih.MainGameEventHandler)
    assert engine.player.fighter.max_hp == old_hp + 20


def test_level_up_invalid_key_adds_message_and_returns_none():
    engine = make_engine()
    engine.player.level.current_level = 1
    engine.player.level.current_xp = 300
    handler = ih.LevelUpEventHandler(engine)

    assert handler.ev_keydown(key(KeySym.D)) is None
    assert engine.message_log.messages[-1].plain_text == "Tecla no valida."


# ---------------------------------------------- SelectIndex / Look


def test_look_handler_starts_cursor_on_player_position():
    engine = make_engine()
    _handler = ih.LookHandler(engine)

    assert engine.mouse_location == (5, 5)


def test_look_handler_moves_cursor_with_movement_keys():
    engine = make_engine()
    handler = ih.LookHandler(engine)

    handler.ev_keydown(key(KeySym.LEFT))
    assert engine.mouse_location == (4, 5)

    handler.ev_keydown(key(KeySym.RIGHT, mod=Modifier.LSHIFT))  # x5
    assert engine.mouse_location == (9, 5)

    handler.ev_keydown(key(KeySym.UP, mod=Modifier.LALT))  # x20, clamped at top
    assert engine.mouse_location == (9, 0)


def test_look_handler_confirm_key_returns_main_game_handler():
    engine = make_engine()
    handler = ih.LookHandler(engine)

    assert isinstance(handler.ev_keydown(key(KeySym.RETURN)), ih.MainGameEventHandler)


# ---------------------------------------- StairsConfirmationHandler


def make_engine_with_stairs_scene():
    engine = make_engine()
    game_map = engine.game_map
    game_map.downstairs_location = (5, 5)
    game_map.rooms = [(1, 1, 10, 10), (11, 11, 18, 18)]
    game_map.visited_rooms = {0}
    enemy = Actor(
        x=3,
        y=3,
        name="Orco",
        ai_cls=BaseAI,
        equipment=Equipment(),
        fighter=Fighter(hp=10, base_defense=0, base_power=3),
        inventory=Inventory(capacity=0),
        level=Level(level_up_base=200),
    )
    enemy.place(3, 3, game_map)
    return engine


def test_stairs_confirmation_render_on_headless_console():
    engine = make_engine_with_stairs_scene()
    handler = ih.StairsConfirmationHandler(engine)

    handler.on_render(make_console())  # must not raise


def test_stairs_confirmation_return_key_returns_take_stairs_action():
    engine = make_engine_with_stairs_scene()
    handler = ih.StairsConfirmationHandler(engine)

    action = handler.ev_keydown(key(KeySym.RETURN))

    assert isinstance(action, TakeStairsAction)


def test_stairs_confirmation_other_key_cancels_to_main_handler():
    engine = make_engine_with_stairs_scene()
    handler = ih.StairsConfirmationHandler(engine)

    assert isinstance(handler.ev_keydown(key(KeySym.ESCAPE)), ih.MainGameEventHandler)


def test_stairs_confirmation_numpad_enter_confirms():
    engine = make_engine_with_stairs_scene()
    handler = ih.StairsConfirmationHandler(engine)

    action = handler.ev_keydown(key(KeySym.KP_ENTER, scancode=Scancode.KP_ENTER))

    assert isinstance(action, TakeStairsAction)


# ----------------------------------------------------- HistoryViewer


def make_history_engine():
    engine = make_engine()
    engine.message_log.add_message("uno", ACENTED_COLOR)
    engine.message_log.add_message("dos", (0, 10, 0))
    engine.message_log.add_message("tres", (0, 0, 10))
    return engine


def test_history_viewer_starts_cursor_on_last_message():
    engine = make_history_engine()
    viewer = ih.HistoryViewer(engine)

    assert viewer.log_length == 3
    assert viewer.cursor == 2


def test_history_viewer_cursor_movement_keys():
    engine = make_history_engine()
    viewer = ih.HistoryViewer(engine)

    viewer.ev_keydown(key(KeySym.UP))  # 2 -> 1
    assert viewer.cursor == 1

    viewer.ev_keydown(key(KeySym.DOWN))  # 1 -> 2
    assert viewer.cursor == 2

    # At the bottom, DOWN wraps to the top.
    viewer.ev_keydown(key(KeySym.DOWN))
    assert viewer.cursor == 0

    # At the top, UP wraps to the bottom.
    viewer.ev_keydown(key(KeySym.UP))
    assert viewer.cursor == 2

    viewer.ev_keydown(key(KeySym.PAGEUP))  # max(0, min(2-10, 2))
    assert viewer.cursor == 0

    viewer.ev_keydown(key(KeySym.PAGEDOWN))  # min(0+10, 2)
    assert viewer.cursor == 2

    viewer.ev_keydown(key(KeySym.HOME))
    assert viewer.cursor == 0

    viewer.ev_keydown(key(KeySym.END))
    assert viewer.cursor == 2


def test_history_viewer_other_key_returns_main_game_handler():
    engine = make_history_engine()
    viewer = ih.HistoryViewer(engine)

    assert isinstance(viewer.ev_keydown(key(KeySym.H)), ih.MainGameEventHandler)


def test_history_viewer_render_on_headless_console():
    engine = make_history_engine()
    viewer = ih.HistoryViewer(engine)

    viewer.on_render(make_console())  # must not raise


# ------------------------------------------------ GameOverEventHandler


def test_game_over_b_returns_main_menu():
    from core.setup_game import MainMenu

    engine = make_engine()
    handler = ih.GameOverEventHandler(engine)

    assert isinstance(handler.ev_keydown(key(KeySym.B)), MainMenu)


def test_game_over_escape_returns_main_menu_without_saving(monkeypatch):
    from core.setup_game import MainMenu

    engine = make_engine()
    save_calls = []
    monkeypatch.setattr(ih.paths, "save_game_path", lambda: "fake_save_path")
    monkeypatch.setattr(engine, "save_as", lambda path: save_calls.append(path))
    handler = ih.GameOverEventHandler(engine)

    result = handler.ev_keydown(key(KeySym.ESCAPE))

    assert isinstance(result, MainMenu)
    assert save_calls == []


def test_game_over_q_raises_quit_without_saving():
    import core.exceptions as exceptions

    engine = make_engine()
    handler = ih.GameOverEventHandler(engine)

    with pytest.raises(exceptions.QuitWithoutSaving):
        handler.ev_keydown(key(KeySym.Q))


def test_game_over_unmapped_key_returns_none():
    engine = make_engine()
    handler = ih.GameOverEventHandler(engine)

    assert handler.ev_keydown(key(KeySym.Z)) is None


def test_game_over_render_on_headless_console():
    engine = make_engine()
    handler = ih.GameOverEventHandler(engine)

    handler.on_render(make_console())  # must not raise


# ------------------------------------------------------- PopupMessage


def test_popup_any_key_returns_parent_handler():
    engine = make_engine()
    parent = ih.MainGameEventHandler(engine)
    popup = ih.PopupMessage(parent, "mensaje")

    assert popup.ev_keydown(key(KeySym.X)) is parent


def test_popup_render_on_headless_console():
    engine = make_engine()
    popup = ih.PopupMessage(ih.MainGameEventHandler(engine), "mensaje")

    popup.on_render(make_console())  # must not raise


# ------------------------------------------ tcod 21 deprecation hygiene


def test_import_ui_input_handlers_raises_no_deprecation_warning():
    """Importing ui.input_handlers must not emit any DeprecationWarning.

    Guards the removal of the deprecated tcod.event.EventDispatch inheritance.
    """
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    result = subprocess.run(
        [sys.executable, "-W", "error::DeprecationWarning", "-c", "import ui.input_handlers"],
        cwd=repo_root,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


class RecordingHandler(ih.BaseEventHandler):
    """Stub that records which ev_* method each dispatched event reached."""

    def __init__(self):
        self.calls = []

    def on_render(self, console):
        pass

    def ev_quit(self, event):
        self.calls.append(("ev_quit", event))

    def ev_keydown(self, event):
        self.calls.append(("ev_keydown", event))

    def ev_mousemotion(self, event):
        self.calls.append(("ev_mousemotion", event))

    def ev_mousebuttondown(self, event):
        self.calls.append(("ev_mousebuttondown", event))


def test_handle_events_routes_quit_to_ev_quit():
    handler = RecordingHandler()
    event = tcod.event.Quit()

    assert handler.handle_events(event) is handler
    assert handler.calls == [("ev_quit", event)]


def test_handle_events_routes_keydown_to_ev_keydown():
    handler = RecordingHandler()
    event = key(KeySym.X)

    assert handler.handle_events(event) is handler
    assert handler.calls == [("ev_keydown", event)]


def test_handle_events_routes_mousemotion_to_ev_mousemotion():
    handler = RecordingHandler()
    event = tcod.event.MouseMotion(position=tcod.event.Point(1, 1))

    assert handler.handle_events(event) is handler
    assert handler.calls == [("ev_mousemotion", event)]


def test_handle_events_routes_mousebuttondown_to_ev_mousebuttondown():
    handler = RecordingHandler()
    event = tcod.event.MouseButtonDown(button=1, tile=tcod.event.Point(1, 1))

    assert handler.handle_events(event) is handler
    assert handler.calls == [("ev_mousebuttondown", event)]


@pytest.mark.filterwarnings("error::RuntimeWarning")
def test_handle_events_ignores_unhandled_event_types_without_runtime_warning():
    handler = RecordingHandler()
    keyup = tcod.event.KeyUp(scancode=Scancode.A, sym=KeySym.A, mod=0)
    textinput = tcod.event.TextInput(text="a")

    assert handler.handle_events(keyup) is handler
    assert handler.handle_events(textinput) is handler
    assert handler.calls == []
