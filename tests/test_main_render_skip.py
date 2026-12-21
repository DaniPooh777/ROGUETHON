"""Tests for main._should_rerender_after_events and the frame-skip loop.

The helper decides, after processing a batch of tcod events, whether the next
frame must be rendered. Rendering is skipped only in the safe no-op case:
same handler, no scheduled tasks pending, every event a MouseMotion that
changed nothing (for EventHandler handlers: engine.mouse_location unchanged).

The second half drives main.main() end-to-end with stubbed tcod plumbing
(tileset, context, event.wait) to observe which iterations actually
clear/render/present, without opening a display.
"""

import pytest
import tcod
import tcod.event
from tcod.event import KeySym, Scancode

import main as main_module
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
    return engine


def motion(x=3.4, y=4.2):
    return tcod.event.MouseMotion(position=tcod.event.Point(x, y))


def keydown(sym=KeySym.RETURN):
    return tcod.event.KeyDown(scancode=Scancode.RETURN, sym=sym, mod=0)


class RecordingHandler(ih.BaseEventHandler):
    """Stub handler that records renders and returns itself for events."""

    def __init__(self, *, engine=None):
        self.engine = engine
        self.render_calls = 0

    def on_render(self, console):
        self.render_calls += 1

    def handle_events(self, event):
        return self


# --------------------------------------------------- pure helper decisions


def test_helper_skips_noop_mousemotion_same_handler_and_location():
    handler = ih.EventHandler(make_engine())
    assert (
        main_module._should_rerender_after_events(
            [motion(), motion()],
            before_handler=handler,
            after_handler=handler,
            mouse_before=(3, 4),
            mouse_after=(3, 4),
            scheduled_pending=False,
        )
        is False
    )


def test_helper_rerenders_when_mouse_location_changed():
    handler = ih.EventHandler(make_engine())
    assert (
        main_module._should_rerender_after_events(
            [motion()],
            before_handler=handler,
            after_handler=handler,
            mouse_before=(3, 4),
            mouse_after=(5, 5),
            scheduled_pending=False,
        )
        is True
    )


def test_helper_rerenders_when_handler_changed():
    before = ih.EventHandler(make_engine())
    after = RecordingHandler()
    assert (
        main_module._should_rerender_after_events(
            [motion()],
            before_handler=before,
            after_handler=after,
            mouse_before=(3, 4),
            mouse_after=(3, 4),
            scheduled_pending=False,
        )
        is True
    )


def test_helper_rerenders_on_keydown_even_if_state_is_unchanged():
    handler = ih.EventHandler(make_engine())
    assert (
        main_module._should_rerender_after_events(
            [keydown()],
            before_handler=handler,
            after_handler=handler,
            mouse_before=(3, 4),
            mouse_after=(3, 4),
            scheduled_pending=False,
        )
        is True
    )


def test_helper_rerenders_when_scheduled_tasks_were_pending():
    handler = ih.EventHandler(make_engine())
    assert (
        main_module._should_rerender_after_events(
            [motion()],
            before_handler=handler,
            after_handler=handler,
            mouse_before=(3, 4),
            mouse_after=(3, 4),
            scheduled_pending=True,
        )
        is True
    )


def test_helper_skips_noop_mousemotion_for_non_event_handler():
    """Non-EventHandler handlers keep no tracked mouse state: safe to skip."""
    handler = RecordingHandler()
    assert (
        main_module._should_rerender_after_events(
            [motion()],
            before_handler=handler,
            after_handler=handler,
            mouse_before=None,
            mouse_after=None,
            scheduled_pending=False,
        )
        is False
    )


def test_helper_skips_empty_batch_with_no_state_change():
    handler = ih.EventHandler(make_engine())
    assert (
        main_module._should_rerender_after_events(
            [],
            before_handler=handler,
            after_handler=handler,
            mouse_before=(3, 4),
            mouse_after=(3, 4),
            scheduled_pending=False,
        )
        is False
    )


def test_helper_rerenders_on_mixed_batch_with_keydown():
    handler = ih.EventHandler(make_engine())
    assert (
        main_module._should_rerender_after_events(
            [motion(), keydown()],
            before_handler=handler,
            after_handler=handler,
            mouse_before=(3, 4),
            mouse_after=(3, 4),
            scheduled_pending=False,
        )
        is True
    )


# ------------------------------------------- main.main() loop drive (stubbed)


class StubContext:
    """Records present()/convert_event() calls without a display."""

    def __init__(self):
        self.present_calls = 0
        self.converted = []

    def present(self, console):
        self.present_calls += 1

    def convert_event(self, event):
        self.converted.append(event)
        return event


@pytest.fixture()
def stubbed_main(monkeypatch):
    """Patch tcod plumbing used by main.main() and return the stubs."""
    context = StubContext()
    consoles = []

    class FakeTileset:
        pass

    class FakeContextCM:
        def __enter__(self):
            return context

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(
        main_module.tcod.tileset, "load_tilesheet", lambda *a, **k: FakeTileset()
    )
    monkeypatch.setattr(main_module.tcod.context, "new", lambda *a, **k: FakeContextCM())
    monkeypatch.setattr(main_module.tcod.sdl.mouse, "show", lambda value: None)

    def fake_wait():
        batches = fake_wait.queue
        if not batches:
            raise SystemExit()
        return batches.pop(0)

    fake_wait.queue = []

    RealConsole = main_module.tcod.console.Console

    def fake_console(width, height, order="F"):
        console = RealConsole(width, height, order=order)
        consoles.append(console)
        return console

    monkeypatch.setattr(main_module.tcod.console, "Console", fake_console)
    monkeypatch.setattr(main_module.tcod.event, "wait", fake_wait)
    return context, fake_wait, consoles


def run_main_with_batches(monkeypatch, stubbed_main, batches, handler_factory):
    """Run main.main() with the given event batches and a handler factory.

    handler_factory() must return a fresh handler per outer iteration; it is
    patched in as setup_game.MainMenu.
    """
    context, fake_wait, consoles = stubbed_main
    fake_wait.queue = list(batches)
    monkeypatch.setattr(
        main_module.setup_game, "MainMenu", lambda ctx, con: handler_factory()
    )
    # El lote agotado lanza SystemExit, igual que la app real al cerrar la ventana.
    with pytest.raises(SystemExit):
        main_module.main()
    return context


def test_main_skips_present_after_noop_mousemotion_and_rerenders_after_keydown(
    monkeypatch, stubbed_main
):
    """Present happens on frame 1, is skipped for a no-op MouseMotion batch,
    and happens again after a KeyDown batch."""
    handler = RecordingHandler()
    context = run_main_with_batches(
        monkeypatch,
        stubbed_main,
        batches=[
            [motion(x=3.4, y=4.2)],  # fuera de los límites: no cambia nada
            [keydown()],  # fuerza re-render
        ],
        handler_factory=lambda: handler,
    )
    assert context.present_calls == 2
    assert handler.render_calls == 2


def test_main_presents_after_mousemotion_that_changes_mouse_location(
    monkeypatch, stubbed_main
):
    engine = make_engine()

    class GameHandler(ih.EventHandler):
        pass

    handler = GameHandler(engine)
    # MouseMotion dentro de los límites del mapa (20x20) cambia mouse_location.
    context = run_main_with_batches(
        monkeypatch,
        stubbed_main,
        batches=[[motion(x=7.6, y=8.9)]],
        handler_factory=lambda: handler,
    )
    assert engine.mouse_location == (7, 8)
    assert context.present_calls == 2


def test_main_presents_after_keydown_only_batch(monkeypatch, stubbed_main):
    handler = RecordingHandler()
    context = run_main_with_batches(
        monkeypatch,
        stubbed_main,
        batches=[[keydown()]],
        handler_factory=lambda: handler,
    )
    assert context.present_calls == 2


def test_main_still_runs_scheduled_tasks_on_skip_iteration(
    monkeypatch, stubbed_main
):
    """process_scheduled_tasks() keeps running every iteration, including the
    one whose render is skipped."""
    engine = make_engine()
    handler = ih.EventHandler(engine)
    spy_calls = []
    original = engine.process_scheduled_tasks

    def spy():
        spy_calls.append(list(engine.scheduled_tasks))
        original()

    engine.process_scheduled_tasks = spy
    context = run_main_with_batches(
        monkeypatch,
        stubbed_main,
        batches=[[motion(x=50.4, y=60.2)]],  # fuera de límites: no-op
        handler_factory=lambda: handler,
    )
    # Iteración 1: render + procesa; iteración 2: render saltado + procesa.
    assert context.present_calls == 1
    assert len(spy_calls) == 2


def test_main_rerenders_after_a_scheduled_task_runs_during_skip_candidate_batch(
    monkeypatch, stubbed_main
):
    """A scheduled task pending before process_scheduled_tasks() forces a repaint."""
    engine = make_engine()
    handler = ih.EventHandler(engine)
    executed = []
    engine.schedule_task(0, lambda: executed.append(True))

    context = run_main_with_batches(
        monkeypatch,
        stubbed_main,
        batches=[[motion(x=50.4, y=60.2)]],  # fuera de límites: MouseMotion no-op
        handler_factory=lambda: handler,
    )

    assert executed == [True]
    assert context.present_calls == 2  # frame inicial + repintado tras la tarea
