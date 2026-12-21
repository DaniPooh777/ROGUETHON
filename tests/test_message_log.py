"""Characterization tests for ui/message_log.py (pinned as-is, no behavior change).

Pinned behavior:
  - Message stores plain_text, fg and starts with count == 1;
  - MessageLog.add_message stacks identical consecutive normalized texts (count += 1),
    appends otherwise, and stores the accent-stripped normalized text;
  - wrap/render_messages draw the newest message at the bottom of the region,
    wrap long text, and stop silently once the region is full.
"""

import pytest
import tcod

from ui import colors as color
from ui.message_log import Message, MessageLog

pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")


def make_console(width=20, height=6):
    return tcod.console.Console(width, height, order="F")


# ---------------------------------------------------------------- Message


def test_message_stores_text_color_and_initial_count():
    msg = Message("Hola", (10, 20, 30))
    assert msg.plain_text == "Hola"
    assert msg.fg == (10, 20, 30)
    assert msg.count == 1
    assert msg.full_text == "Hola"


def test_message_full_text_includes_count_when_stacked():
    msg = Message("Hola", (0, 0, 0))
    msg.count = 3
    assert msg.full_text == "Hola (x3)"


# ------------------------------------------------- add_message / stacking


def test_add_message_appends_new_message():
    log = MessageLog()
    log.add_message("Uno", (1, 2, 3))
    assert len(log.messages) == 1
    assert log.messages[0].plain_text == "Uno"
    assert log.messages[0].fg == (1, 2, 3)
    assert log.messages[0].count == 1


def test_add_message_stacks_identical_consecutive_text():
    log = MessageLog()
    log.add_message("Golpe", (1, 2, 3))
    log.add_message("Golpe", (4, 5, 6))
    assert len(log.messages) == 1
    assert log.messages[0].count == 2
    # The first message's color is kept; stacking only compares the text.
    assert log.messages[0].fg == (1, 2, 3)
    assert log.messages[0].full_text == "Golpe (x2)"


def test_add_message_does_not_stack_non_consecutive_repetition():
    log = MessageLog()
    log.add_message("A")
    log.add_message("B")
    log.add_message("A")
    assert len(log.messages) == 3
    assert all(m.count == 1 for m in log.messages)


def test_add_message_stack_false_always_appends():
    log = MessageLog()
    log.add_message("A")
    log.add_message("A", stack=False)
    assert len(log.messages) == 2
    assert all(m.count == 1 for m in log.messages)


def test_add_message_normalizes_accents_and_tilde():
    log = MessageLog()
    log.add_message("áéíóú ÁÉÍÓÚ ñÑ")
    assert log.messages[0].plain_text == "aeiou AEIOU nN"


def test_add_message_stacks_after_normalization():
    log = MessageLog()
    log.add_message("Ataque rápido")
    log.add_message("Ataque rapido")
    assert len(log.messages) == 1
    assert log.messages[0].count == 2
    assert log.messages[0].plain_text == "Ataque rapido"


def test_add_message_default_color_is_white():
    log = MessageLog()
    log.add_message("Sin color")
    assert log.messages[0].fg == color.white


# --------------------------------------------------------------- wrapping


def test_wrap_splits_by_width():
    assert list(MessageLog.wrap("un texto bastante largo", 5)) == [
        "un",
        "texto",
        "basta",
        "nte",
        "largo",
    ]


def test_wrap_keeps_explicit_newlines():
    assert list(MessageLog.wrap("linea uno\nlinea dos", 20)) == [
        "linea uno",
        "linea dos",
    ]


def test_wrap_of_empty_string_yields_nothing():
    assert list(MessageLog.wrap("", 20)) == []


def test_wrap_breaks_long_words():
    assert list(MessageLog.wrap("aaaaaaaaaaaa", 5)) == ["aaaaa", "aaaaa", "aa"]


# ------------------------------------------------------------- rendering


def test_render_messages_draws_last_message_on_bottom_row():
    console = make_console(20, 6)
    MessageLog.render_messages(console, 0, 0, 20, 6, [Message("hola", (10, 20, 30))])
    # Console arrays are indexed [x, y] (order="F").
    assert tuple(console.fg[0, 5]) == (10, 20, 30)
    assert console.ch[0, 5] == ord("h")


def test_render_messages_draws_newest_message_below_older_one():
    console = make_console(20, 6)
    messages = [Message("primero", (10, 0, 0)), Message("segundo", (0, 10, 0))]
    MessageLog.render_messages(console, 0, 0, 20, 6, messages)
    assert tuple(console.fg[0, 5]) == (0, 10, 0)  # newest at the bottom
    assert tuple(console.fg[0, 4]) == (10, 0, 0)  # older just above


def test_render_messages_wraps_long_text_to_two_rows():
    console = make_console(20, 6)
    text = "x" * 30
    MessageLog.render_messages(console, 0, 0, 20, 6, [Message(text, (10, 20, 30))])
    assert tuple(console.fg[0, 5]) == (10, 20, 30)
    assert tuple(console.fg[0, 4]) == (10, 20, 30)
    assert console.ch[0, 5] == ord("x")


def test_render_messages_stops_when_region_is_full_without_raising():
    console = make_console(10, 3)
    messages = [Message(f"mensaje numero {i}", (10, 20, 30)) for i in range(10)]
    MessageLog.render_messages(console, 0, 0, 10, 3, messages)  # must not raise
    # Only the top rows can be painted; the oldest overflow is dropped.
    assert tuple(console.fg[0, 0]) == (10, 20, 30)


def test_render_messages_honors_offset_region():
    console = make_console(20, 6)
    MessageLog.render_messages(console, 2, 1, 10, 4, [Message("hi", (10, 20, 30))])
    # Bottom row of the region: y + height - 1 = 1 + 4 - 1 = 4.
    assert tuple(console.fg[2, 4]) == (10, 20, 30)


def test_message_log_render_delegates_to_render_messages():
    log = MessageLog()
    log.add_message("hola", (10, 20, 30))
    console = make_console(20, 6)
    log.render(console, x=0, y=0, width=20, height=6)
    assert tuple(console.fg[0, 5]) == (10, 20, 30)


def test_render_through_a_real_engine_message_log_on_headless_console():
    """The engine's own message log renders on a headless console without raising."""
    from components.ai import BaseAI
    from components.equipment import Equipment
    from components.fighter import Fighter
    from components.inventory import Inventory
    from components.level import Level
    from core.engine import Engine
    from entities.entity import Actor

    player = Actor(
        x=5,
        y=5,
        name="Player",
        ai_cls=BaseAI,
        equipment=Equipment(),
        fighter=Fighter(hp=30, base_defense=2, base_power=5),
        inventory=Inventory(capacity=26),
        level=Level(level_up_base=200),
    )
    engine = Engine(player, None, None)
    engine.message_log.add_message("Bienvenido")
    engine.message_log.add_message("Bienvenido")
    engine.message_log.add_message("Mundo", color.invalid)

    console = make_console(80, 50)
    engine.message_log.render(console=console, x=21, y=45, width=34, height=5)

    # "Mundo" is the newest single-line message: bottom row of the region.
    assert tuple(console.fg[21, 49]) == color.invalid


# ------------------------------------ wrap caching (characterization + RED)


def _reference_render(messages, width=80, height=50):
    """Reference renderer built from the public wrap() staticmethod, no cache."""
    console = tcod.console.Console(80, 50, order="F")
    y_offset = height - 1
    for message in reversed(messages):
        for line in reversed(list(MessageLog.wrap(message.full_text, width))):
            console.print(x=0, y=y_offset, string=line, fg=message.fg)
            y_offset -= 1
            if y_offset < 0:
                return console
    return console


def _assert_same_console_output(console, reference):
    import numpy as np

    assert np.array_equal(console.ch, reference.ch)
    assert np.array_equal(console.fg, reference.fg)
    assert np.array_equal(console.bg, reference.bg)


def test_render_messages_output_equals_reference_wrap_rendering():
    """Cached rendering must be pixel-identical to a wrap()-based reference render."""

    texts = [
        "linea uno\nlinea dos",  # multiple lines
        "\n",  # empty/blank line
        "",  # empty message
        "una palabra extraordinariamente larga sin espacios en absoluto",  # long word
        "texto\tcon\ttabulaciones\tbastante\tlargo\tpara\tenvolver",  # tabs
    ]
    messages = [Message(t, (10, 20, 30)) for t in texts]
    messages[-1].count = 3  # stacked: full_text gains " (x3)"

    console = tcod.console.Console(80, 50, order="F")
    MessageLog.render_messages(console, 0, 0, 80, 50, messages)

    reference = _reference_render(messages)
    _assert_same_console_output(console, reference)


def test_render_messages_second_render_makes_zero_textwrap_calls(monkeypatch):
    """The wrap cache must make the second identical render textwrap-free (RED before optimization)."""
    import ui.message_log as ml

    calls = {"n": 0}
    real_wrap = ml.textwrap.wrap

    def counting_wrap(text, width=None, *args, **kwargs):
        calls["n"] += 1
        return real_wrap(text, width, *args, **kwargs)

    monkeypatch.setattr(ml.textwrap, "wrap", counting_wrap)

    import numpy as np

    log = MessageLog()
    log.add_message("Mensaje de prueba bastante largo para envolver en dos lineas", (10, 20, 30))
    log.add_message("Otro mensaje", (1, 2, 3))

    console1 = make_console(20, 6)
    log.render(console1, x=0, y=0, width=20, height=6)
    first_calls = calls["n"]
    assert first_calls > 0  # sanity: first render does go through textwrap

    console2 = make_console(20, 6)
    log.render(console2, x=0, y=0, width=20, height=6)
    assert calls["n"] == first_calls  # zero additional textwrap calls on re-render
    assert np.array_equal(console1.ch, console2.ch)
    assert np.array_equal(console1.fg, console2.fg)
    assert np.array_equal(console1.bg, console2.bg)
