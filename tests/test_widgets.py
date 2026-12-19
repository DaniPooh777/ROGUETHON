"""
Pruebas para los widgets de interfaz, concretamente el helper
`draw_frame_with_title` que sustituye el parámetro deprecado `title`
de `Console.draw_frame` en tcod 21.
"""

import warnings

import pytest
import tcod

from ui.widgets import draw_frame_with_title

FG = (255, 0, 255)  # Color de primer plano del borde.
BG = (10, 20, 30)  # Color de fondo del borde.


def make_console(width: int = 60, height: int = 12) -> tcod.console.Console:
    """Crea una consola headless en el mismo orden de memoria que usa el juego."""
    return tcod.console.Console(width, height, order="F")


def top_row(console: tcod.console.Console, x: int, width: int, y: int = 0) -> str:
    """Devuelve la fila superior del marco como cadena."""
    return "".join(chr(console.ch[col, y]) for col in range(x, x + width))


def test_top_border_width_24_estados_title():
    console = make_console()
    draw_frame_with_title(console, 0, 0, 24, 10, " ESTADOS ", fg=FG, bg=BG)

    assert top_row(console, 0, 24) == "┌─────  ESTADOS  ──────┐"


def test_top_border_width_24_single_char_title_is_centered():
    console = make_console()
    draw_frame_with_title(console, 0, 0, 24, 10, "X", fg=FG, bg=BG)

    expected = "┌" + "─" * 9 + " X " + "─" * 10 + "┐"
    assert top_row(console, 0, 24) == expected


def test_title_cells_use_reversed_colors_and_border_keeps_its_own():
    console = make_console()
    draw_frame_with_title(console, 0, 0, 24, 10, " ESTADOS ", fg=FG, bg=BG)

    # Celdas del título (cols 6-16) con colores invertidos respecto al borde.
    for col in range(6, 17):
        assert tuple(console.fg[col, 0]) == BG
        assert tuple(console.bg[col, 0]) == FG

    # Bordes conservan los colores propios del marco.
    assert tuple(console.fg[0, 0]) == FG
    assert tuple(console.bg[0, 0]) == BG
    assert tuple(console.fg[23, 0]) == FG
    assert tuple(console.bg[23, 0]) == BG
    assert console.ch[0, 0] == ord("┌")
    assert console.ch[23, 0] == ord("┐")


def test_clear_true_empties_interior():
    console = make_console()
    console.ch[...] = ord("#")  # Contenido previo en toda la consola.
    draw_frame_with_title(console, 5, 2, 10, 6, "Título", fg=FG, bg=BG, clear=True)

    # Interior vacío (espacios), con el color del fondo del marco.
    for col in range(6, 14):
        for row in range(3, 7):
            assert console.ch[col, row] == ord(" ")
            assert tuple(console.bg[col, row]) == BG


def test_clear_false_preserves_prior_interior_content():
    console = make_console()
    console.ch[...] = ord("#")
    console.fg[...] = (7, 7, 7)
    console.bg[...] = (99, 99, 99)
    draw_frame_with_title(console, 5, 2, 10, 6, "Título", fg=FG, bg=BG, clear=False)

    # El interior previo se conserva intacto.
    for col in range(6, 14):
        for row in range(3, 7):
            assert console.ch[col, row] == ord("#")
            assert tuple(console.fg[col, row]) == (7, 7, 7)
            assert tuple(console.bg[col, row]) == (99, 99, 99)


def test_helper_emits_no_deprecation_warnings():
    console = make_console()
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # Cualquier aviso rompe la prueba.
        draw_frame_with_title(console, 0, 0, 24, 10, " ESTADOS ", fg=FG, bg=BG)


def test_overflow_title_is_clipped_to_interior():
    console = make_console()
    draw_frame_with_title(console, 0, 0, 10, 5, "ABCDEFGHIJ", fg=FG, bg=BG)

    # printed = " ABCDEFGHIJ " (12) no cabe en 8 celdas: se recorta a " ABCDEFG"
    # empezando en la columna x + 1.
    assert top_row(console, 0, 10) == "┌ ABCDEFG┐"


def test_width_too_small_for_title_draws_frame_without_text():
    console = make_console()
    draw_frame_with_title(console, 0, 0, 2, 3, "Demasiado", fg=FG, bg=BG)

    assert top_row(console, 0, 2) == "┌┐"


@pytest.mark.parametrize(
    ("title", "expected_center"),
    [
        ("Fin de la partida", " Fin de la partida "),
        ("X", " X "),
    ],
)
def test_centering_matches_libtcod_formula(title, expected_center):
    """El título centrado coincide con la posición usada por libtcod (width 24, x 0)."""
    console = make_console()
    draw_frame_with_title(console, 0, 0, 24, 10, title, fg=FG, bg=BG)

    row = top_row(console, 0, 24)
    offset = 1 + max(0, (24 - 2 - len(expected_center)) // 2)
    assert row[offset : offset + len(expected_center)] == expected_center
