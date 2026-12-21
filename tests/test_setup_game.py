"""Characterization tests for core/setup_game.py and the N branch of
GameOverEventHandler.

Every render goes through a real headless tcod.console.Console (order="F")
and every context is a stub object that only records present() calls; no tcod
display context, no real sleeps and no filesystem access is performed.
"""

import time as time_module

import pytest
import tcod
import tcod.event
from tcod.event import KeySym, Modifier, Scancode

import core.exceptions as exceptions
import core.setup_game as setup_game
import core.tile_types as tile_types
from components.ai import BaseAI
from components.equipment import Equipment
from components.fighter import Fighter
from components.inventory import Inventory
from components.level import Level
from core.engine import Engine
from core.game_map import GameMap, GameWorld
from entities.entity import Actor
from ui import input_handlers as ih

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")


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
    """Real engine with real GameMap/GameWorld wiring; context/console None."""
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
    return tcod.event.KeyDown(scancode=scancode, sym=sym, mod=mod)


def make_console(width=80, height=50):
    return tcod.console.Console(width, height, order="F")


def console_text(console):
    """All printable content of a headless console, row by row.

    With order="F" the ch array indexes columns, so transpose for rows.
    """
    return ["".join(chr(code) for code in row) for row in console.ch.T]


def full_text(console):
    return "\n".join(console_text(console))


class StubContext:
    """Stand-in for tcod.context.Context: only records present() calls."""

    def __init__(self):
        self.presented = []

    def present(self, console):
        self.presented.append(console)


@pytest.fixture
def context():
    return StubContext()


# ---------------------------------------------------------- MainMenu


def make_menu(context, console):
    return setup_game.MainMenu(context, console)


def test_main_menu_render_contains_title_options_and_credits(context):
    menu = make_menu(context, make_console())

    menu.on_render(menu.console)

    text = full_text(menu.console)
    for expected in (
        "ROGUETHON",
        "[N] Nueva partida",
        "[C] Continuar",
        "[L] Lenyenda",
        "[K] Controles",
        "[Q] Salir",
        "Copyright (c) 2025 por DaniPooh",
    ):
        assert expected in text


@pytest.mark.parametrize("sym", [KeySym.Q, KeySym.ESCAPE])
def test_main_menu_q_and_escape_raise_quit_without_saving(context, sym):
    menu = make_menu(context, make_console())

    with pytest.raises(exceptions.QuitWithoutSaving):
        menu.ev_keydown(key(sym))


def test_main_menu_ev_quit_raises_system_exit(context):
    menu = make_menu(context, make_console())

    with pytest.raises(SystemExit):
        menu.ev_quit(tcod.event.Quit())


def test_main_menu_c_without_saved_game_returns_popup(context, monkeypatch):
    menu = make_menu(context, make_console())

    def raise_missing(*args):
        raise FileNotFoundError

    monkeypatch.setattr(setup_game, "load_game", raise_missing)

    result = menu.ev_keydown(key(KeySym.C))

    assert isinstance(result, ih.PopupMessage)
    assert result.parent is menu
    assert result.text == "No hay una anterior partida guardada."


def test_main_menu_c_save_error_returns_popup_with_message(context, monkeypatch, capsys):
    from core import savegame

    menu = make_menu(context, make_console())

    def raise_save_error(*args):
        raise savegame.SaveError("boom")

    monkeypatch.setattr(setup_game, "load_game", raise_save_error)

    result = menu.ev_keydown(key(KeySym.C))

    assert isinstance(result, ih.PopupMessage)
    assert result.parent is menu
    assert "No se ha podido cargar el archivo guardado:" in result.text
    assert "boom" in result.text
    captured = capsys.readouterr()  # traceback is printed and absorbed
    assert captured.out == ""


def test_main_menu_c_success_returns_main_game_handler(context, monkeypatch):
    loaded_engine = make_engine()
    menu = make_menu(context, make_console())
    monkeypatch.setattr(setup_game, "load_game", lambda *args: loaded_engine)

    result = menu.ev_keydown(key(KeySym.C))

    assert isinstance(result, ih.MainGameEventHandler)
    assert result.engine is loaded_engine


def test_main_menu_n_starts_new_game_with_asked_name(context, monkeypatch):
    new_engine = make_engine()
    fade_calls = []
    name_calls = []
    monkeypatch.setattr(setup_game, "fade_to_black", lambda console, ctx: fade_calls.append(1))
    monkeypatch.setattr(setup_game, "new_game", lambda ctx, console: new_engine)
    monkeypatch.setattr(
        setup_game,
        "get_player_name",
        lambda ctx, console: name_calls.append(1) or "Hero",
    )
    monkeypatch.setattr(time_module, "sleep", lambda seconds: None)
    menu = make_menu(context, make_console())

    result = menu.ev_keydown(key(KeySym.N))

    assert isinstance(result, ih.MainGameEventHandler)
    assert result.engine is new_engine
    assert new_engine.player.name == "Hero"
    assert menu.last_player_name == "Hero"
    assert new_engine.message_log.messages[-1].plain_text == (
        "Bienvenido, Hero, a una nueva mazmorra."
    )
    assert len(fade_calls) == 2
    assert context.presented == [menu.console]
    assert len(name_calls) == 1


def test_main_menu_n_second_time_reuses_cached_name(context, monkeypatch):
    engine_one = make_engine()
    engine_two = make_engine()
    fade_calls = []
    name_calls = []
    new_engines = [engine_one, engine_two]
    monkeypatch.setattr(setup_game, "fade_to_black", lambda console, ctx: fade_calls.append(1))
    monkeypatch.setattr(setup_game, "new_game", lambda ctx, console: new_engines.pop(0))
    monkeypatch.setattr(
        setup_game,
        "get_player_name",
        lambda ctx, console: name_calls.append(1) or "Hero",
    )
    monkeypatch.setattr(time_module, "sleep", lambda seconds: None)
    menu = make_menu(context, make_console())

    first = menu.ev_keydown(key(KeySym.N))
    fade_calls.clear()
    second = menu.ev_keydown(key(KeySym.N))

    assert isinstance(first, ih.MainGameEventHandler)
    assert isinstance(second, ih.MainGameEventHandler)
    assert first.engine is engine_one
    assert second.engine is engine_two
    assert second.engine.player.name == "Hero"  # cached name, not asked again
    assert len(name_calls) == 1
    assert len(fade_calls) == 2


def test_main_menu_l_opens_legend_and_closes_on_escape(context, monkeypatch):
    menu = make_menu(context, make_console())
    monkeypatch.setattr(tcod.event, "wait", lambda: [key(KeySym.ESCAPE)])

    result = menu.ev_keydown(key(KeySym.L))

    assert result is None
    assert len(context.presented) == 1
    text = full_text(menu.console)
    assert "Leyenda" in text
    assert "Jugador: @" in text


def test_main_menu_k_opens_controls_and_closes_on_k(context, monkeypatch):
    menu = make_menu(context, make_console())
    monkeypatch.setattr(tcod.event, "wait", lambda: [key(KeySym.K)])

    result = menu.ev_keydown(key(KeySym.K))

    assert result is None
    assert len(context.presented) == 1
    text = full_text(menu.console)
    assert "Controles" in text
    assert "Movimiento:" in text


# ------------------------------------------------------ fade_to_black


def test_fade_to_black_presents_ten_steps_and_clears_console(monkeypatch):
    console = make_console()
    context = StubContext()
    sleeps = []
    monkeypatch.setattr(time_module, "sleep", lambda seconds: sleeps.append(seconds))
    console.rgb[10, 10] = (ord("@"), (255, 0, 0), (200, 180, 160))

    setup_game.fade_to_black(console, context)

    assert sleeps == [0.05] * 10
    assert context.presented == [console] * 10
    assert console.rgb[10, 10]["fg"].tolist() == [0, 0, 0]
    assert console.rgb[10, 10]["bg"].tolist() == [0, 0, 0]


def test_fade_to_black_darkens_progressively_and_preserves_characters(monkeypatch):
    console = make_console()
    snapshots = []

    class RecordingContext(StubContext):
        def present(self, console):
            super().present(console)
            cell = console.rgb[10, 10]
            snapshots.append((int(cell["ch"]), cell["fg"].tolist(), cell["bg"].tolist()))

    monkeypatch.setattr(time_module, "sleep", lambda seconds: None)
    console.rgb[10, 10] = (ord("@"), (200, 100, 50), (40, 20, 10))

    setup_game.fade_to_black(console, RecordingContext())

    assert [snap[0] for snap in snapshots] == [ord("@")] * 10
    assert snapshots[0][1] == [180, 90, 45]
    assert snapshots[0][2] == [36, 18, 9]
    assert snapshots[-1][1] == [0, 0, 0]
    assert snapshots[-1][2] == [0, 0, 0]
    expected_red = [200 * (10 - step) // 10 for step in range(1, 11)]
    assert [snap[1][0] for snap in snapshots] == expected_red


# ----------------------------------------------------- get_player_name


def test_get_player_name_types_letters_then_return(monkeypatch):
    console = make_console()
    context = StubContext()
    fade_calls = []
    monkeypatch.setattr(setup_game, "fade_to_black", lambda console, ctx: fade_calls.append(1))
    monkeypatch.setattr(time_module, "sleep", lambda seconds: None)
    monkeypatch.setattr(
        tcod.event,
        "get",
        lambda: [
            key(KeySym.H),
            key(KeySym.E, mod=Modifier.SHIFT),
            key(KeySym.L),
            key(KeySym.L),
            key(KeySym.O),
            key(KeySym.RETURN),
        ],
    )

    name = setup_game.get_player_name(context, console)

    assert name == "hEllo"  # unshifted H -> 'h', SHIFT+E -> 'E'
    assert len(fade_calls) == 1
    assert len(context.presented) >= 1
    assert "Ingresa el nombre de tu personaje" in full_text(console)


def test_get_player_name_empty_name_defaults_to_link(monkeypatch):
    console = make_console()
    context = StubContext()
    fade_calls = []
    monkeypatch.setattr(setup_game, "fade_to_black", lambda console, ctx: fade_calls.append(1))
    monkeypatch.setattr(time_module, "sleep", lambda seconds: None)
    monkeypatch.setattr(tcod.event, "get", lambda: [key(KeySym.RETURN)])

    assert setup_game.get_player_name(context, console) == "Link"
    assert len(fade_calls) == 1


def test_get_player_name_backspace_space_and_twenty_char_cap(monkeypatch):
    console = make_console()
    context = StubContext()
    monkeypatch.setattr(setup_game, "fade_to_black", lambda console, ctx: None)
    monkeypatch.setattr(time_module, "sleep", lambda seconds: None)
    events = [key(KeySym.H), key(KeySym.O), key(KeySym.L), key(KeySym.A)]
    events.append(key(KeySym.BACKSPACE))  # "hol"
    events.append(key(KeySym.SPACE))  # "hol "
    events.extend(key(KeySym.X) for _ in range(20))  # capped at 20 chars
    events.append(key(KeySym.RETURN))
    monkeypatch.setattr(tcod.event, "get", lambda: events)

    name = setup_game.get_player_name(context, console)

    assert name == "hol " + "x" * 16
    assert len(name) == 20


def test_get_player_name_escape_raises_system_exit(monkeypatch):
    console = make_console()
    context = StubContext()
    fade_calls = []
    monkeypatch.setattr(setup_game, "fade_to_black", lambda console, ctx: fade_calls.append(1))
    monkeypatch.setattr(time_module, "sleep", lambda seconds: None)
    monkeypatch.setattr(tcod.event, "get", lambda: [key(KeySym.ESCAPE)])

    with pytest.raises(SystemExit):
        setup_game.get_player_name(context, console)
    assert fade_calls == []


def test_get_player_name_quit_event_raises_system_exit(monkeypatch):
    console = make_console()
    context = StubContext()
    monkeypatch.setattr(setup_game, "fade_to_black", lambda console, ctx: None)
    monkeypatch.setattr(time_module, "sleep", lambda seconds: None)
    monkeypatch.setattr(tcod.event, "get", lambda: [tcod.event.Quit()])

    with pytest.raises(SystemExit):
        setup_game.get_player_name(context, console)


# ------------------------------------ GameOverEventHandler N branch


def test_game_over_n_starts_new_game_keeping_player_name(monkeypatch):
    old_engine = make_engine()
    old_engine.player.name = "Viejo"
    new_engine = make_engine()  # fresh engine, player defaults to "Player"
    monkeypatch.setattr(setup_game, "new_game", lambda ctx, console: new_engine)
    handler = ih.GameOverEventHandler(old_engine)

    result = handler.ev_keydown(key(KeySym.N))

    assert isinstance(result, ih.MainGameEventHandler)
    assert result.engine is new_engine
    assert new_engine.player.name == "Viejo"
    assert new_engine.message_log.messages[-1].plain_text == (
        "Bienvenido, Viejo, a una nueva mazmorra."
    )


# ------------------------------------------ tcod 21 deprecation hygiene


def test_import_core_setup_game_raises_no_deprecation_warning():
    """Importing core.setup_game must not emit any DeprecationWarning.

    Guards the removal of the deprecated tcod.image.load call at import time.
    """
    import os
    import subprocess
    import sys

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    result = subprocess.run(
        [sys.executable, "-W", "error::DeprecationWarning", "-c", "import core.setup_game"],
        cwd=repo_root,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
