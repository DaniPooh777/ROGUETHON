"""
Widgets de interfaz reutilizables para renderizar componentes comunes (marcos con título).
Sustituye el parámetro `title` de `Console.draw_frame`, obsoleto en tcod 21,
replicando exactamente el comportamiento del título de libtcod.
"""

from __future__ import annotations

import tcod  # Librería para desarrollo de juegos roguelike.


def draw_frame_with_title(
    console: tcod.console.Console,
    x: int,
    y: int,
    width: int,
    height: int,
    title: str,
    *,
    clear: bool = True,
    fg: tuple[int, int, int],
    bg: tuple[int, int, int],
) -> None:
    """Dibuja un marco con el título centrado sobre su borde superior.

    Reproduce el resultado de `Console.draw_frame(..., title=title)` sin usar el
    parámetro `title` obsoleto en tcod 21: libtcod imprime el título rodeado por
    un espacio extra a cada lado (`" " + title + " "`), centrado en la fila
    superior del marco, con los colores invertidos respecto al borde.
    """
    console.draw_frame(x=x, y=y, width=width, height=height, clear=clear, fg=fg, bg=bg)

    printed = " " + title + " "  # libtcod añade un espacio extra a cada lado del título.
    if width - 2 <= 0:
        return  # Sin hueco interior donde dibujar el título.
    if len(printed) > width - 2:
        printed = printed[: width - 2]  # Recorta si el título no cabe entre los bordes.

    column = x + 1 + max(0, (width - 2 - len(printed)) // 2)
    console.print(column, y, printed, fg=bg, bg=fg)  # Colores invertidos respecto al borde.
