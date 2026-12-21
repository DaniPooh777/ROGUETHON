"""
Este es el archivo principal de ejecución del juego 'ROGUETHON'.
Se encarga de iniciar la interfaz gráfica con `tcod`, mostrar el menú principal,
manejar eventos del usuario y controlar el ciclo de vida del juego,
incluyendo la carga, guardado y manejo de errores y excepciones.
"""

import os  # Permite interactuar con el sistema operativo, por ejemplo, para manejar rutas y archivos.
import sys  # Acceso a variables del sistema, como el estado del intérprete o argumentos.
import traceback  # Para imprimir errores en consola.

import tcod  # Librería principal para crear roguelikes.
import tcod.sdl.mouse  # Submódulo SDL para el cursor del ratón.

import core.exceptions as exceptions  # Excepciones personalizadas del juego.
from core import (
    paths,  # Rutas de archivos independientes del directorio de trabajo.
    setup_game,  # Configuración inicial del juego.
)
from ui import colors as color  # Módulo personalizado con colores para mensajes.
from ui import input_handlers  # Gestión de entrada y eventos del usuario.

# Cambiar la ruta del tileset para que sea relativa al directorio del ejecutable o del script
# Si el programa está empaquetado como un ejecutable usa _MEIPASS; si es un script, el directorio del script.
base_path = (
    sys._MEIPASS if getattr(sys, "frozen", False) else os.path.dirname(__file__)
)

tileset_path = os.path.join(base_path, "assets", "fonts", "dejavu10x10_gs_tc.png")


# Función para guardar la partida actual.
def save_game(handler: input_handlers.BaseEventHandler, filename: str) -> None:
    """Guarda el estado del juego en un archivo si el handler tiene un Engine activo."""
    if isinstance(handler, input_handlers.EventHandler):
        handler.engine.save_as(filename)
        print("Partida guardada correctamente.")


# Función principal del juego, donde se configura la pantalla y el bucle de juego.
def main() -> None:
    screen_width = 80
    screen_height = 50

    tileset = tcod.tileset.load_tilesheet(
        tileset_path, 32, 8, tcod.tileset.CHARMAP_TCOD
    )

    with tcod.context.new(
        columns=screen_width,
        rows=screen_height,
        tileset=tileset,
        title="ROGUETHON",
        vsync=True,
    ) as context:
        root_console = tcod.console.Console(screen_width, screen_height, order="F")

        # Muestra el cursor del ratón
        tcod.sdl.mouse.show(True)

        while True:
            handler: input_handlers.BaseEventHandler = setup_game.MainMenu(
                context, root_console
            )

            try:
                needs_render = True
                while True:
                    if needs_render:
                        root_console.clear()
                        handler.on_render(console=root_console)
                        context.present(root_console)

                    # Estado previo al lote de eventos, para decidir el salto de render.
                    before_handler = handler
                    scheduled_pending = False
                    mouse_before = None
                    if isinstance(handler, input_handlers.EventHandler):
                        mouse_before = handler.engine.mouse_location
                        scheduled_pending = bool(handler.engine.scheduled_tasks)
                        handler.engine.process_scheduled_tasks()

                    events: list[tcod.event.Event] = []
                    failed = False
                    try:
                        for event in tcod.event.wait():
                            context.convert_event(event)
                            if isinstance(event, tcod.event.Quit):
                                if isinstance(
                                    handler, input_handlers.EventHandler
                                ) and handler.engine.player.is_alive:
                                    save_game(handler, paths.save_game_path())
                                raise SystemExit()

                            # Pasar TODOS los eventos al handler (incluye MouseMotion)
                            handler = handler.handle_events(event)
                            events.append(event)

                    except Exception:
                        failed = True
                        traceback.print_exc()
                        if isinstance(handler, input_handlers.EventHandler):
                            handler.engine.message_log.add_message(
                                traceback.format_exc(), color.error
                            )

                    if isinstance(handler, input_handlers.EventHandler):
                        mouse_after = handler.engine.mouse_location
                    else:
                        mouse_after = None

                    # Renderiza siempre tras excepciones, tareas pendientes, cambios de
                    # handler o eventos con efecto; solo se salta el lote MouseMotion no-op.
                    needs_render = failed or _should_rerender_after_events(
                        events=events,
                        before_handler=before_handler,
                        after_handler=handler,
                        mouse_before=mouse_before,
                        mouse_after=mouse_after,
                        scheduled_pending=scheduled_pending,
                    )

            except exceptions.QuitWithoutSaving:
                break

            except SystemExit:
                raise

            except BaseException:
                raise


def _should_rerender_after_events(
    events: list[tcod.event.Event],
    before_handler: input_handlers.BaseEventHandler,
    after_handler: input_handlers.BaseEventHandler,
    mouse_before: tuple[int, int] | None,
    mouse_after: tuple[int, int] | None,
    scheduled_pending: bool,
) -> bool:
    """Decide si se debe renderizar tras procesar un lote de eventos.

    Devuelve False (se salta el render) solo en el caso seguro: el handler no
    cambió, no había tareas programadas pendientes, y todos los eventos del
    lote son MouseMotion que no cambiaron nada visible (para handlers con
    motor, engine.mouse_location se mantiene igual).
    """
    if before_handler is not after_handler:
        return True
    if scheduled_pending:
        return True
    for event in events:
        if not isinstance(event, tcod.event.MouseMotion):
            return True
    return isinstance(before_handler, input_handlers.EventHandler) and (
        mouse_before != mouse_after
    )


# Punto de entrada del script, que llama a la función principal y maneja excepciones globales.
if __name__ == "__main__":
    try:
        main()
    except exceptions.Impossible as exc:
        print(f"Error capturado: {exc}")
        input("Presiona Enter para salir...")
    except Exception:
        traceback.print_exc()
        input("Se produjo un error. Presiona Enter para salir...")
