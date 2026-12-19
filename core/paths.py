"""Rutas de archivos en tiempo de ejecución, independientes del directorio de trabajo.

El único lugar del código que conoce el nombre y la ubicación de la partida guardada.
"""

from __future__ import annotations

import os
import sys

SAVE_FILE_NAME = "savegame.sav"


def game_root() -> str:
    """Directorio que contiene los archivos de ejecución del juego.

    Empaquetado con PyInstaller: el directorio del ejecutable, para que la partida
    guardada sobreviva entre ejecuciones (sys._MEIPASS es un directorio temporal).
    Como script: la raíz del repositorio, es decir el directorio que contiene main.py.
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def save_game_path() -> str:
    """Ruta absoluta del archivo de partida guardada."""
    return os.path.join(game_root(), SAVE_FILE_NAME)
