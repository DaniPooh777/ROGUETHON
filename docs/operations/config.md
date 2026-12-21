---
title: Configuración
owner: TBD
sources:
  - main.py
  - core/setup_game.py
  - core/paths.py
  - core/savegame.py
  - main.spec
verified: 9ee2409
status: current
---

# ⚙️ Configuración

ROGUETHON no lee variables de entorno ni archivos de configuración en tiempo de
ejecución: no hay ninguna llamada a `os.environ` ni `os.getenv` en el código Python
del repositorio. Toda la configuración son constantes escritas a mano en el código
y rutas de assets empaquetadas. No hay flags de línea de comandos: `main()` no lee
`sys.argv`.

## 🔢 Constantes de juego

| Constante | Valor | Efecto | Dónde está |
|---|---|---|---|
| Tamaño de pantalla | 80x50 caracteres | Consola raíz y contexto tcod, con vsync y título `ROGUETHON` | `main.py:42-53` |
| Mapa | 80x43 tiles | Dimensiones de cada piso de la mazmorra | `core/setup_game.py:51-52` |
| `max_rooms` | 15 | Habitaciones por intento de generación | `core/setup_game.py:56` |
| `room_min_size` / `room_max_size` | 6 / 10 | Tamaño mínimo y máximo de sala | `core/setup_game.py:54-55` |
| Nombre por defecto del jugador | `Link` | Se usa si se confirma el nombre vacío | `core/setup_game.py:107` (función `get_player_name`) |

## 📁 Rutas de archivos

| Ruta | Valor | Efecto | Dónde está |
|---|---|---|---|
| Partida guardada | `<game_root>/savegame.sav` | Único lugar del código que conoce nombre y ubicación del guardado | `core/paths.py:10` (`SAVE_FILE_NAME`), `save_game_path` (21-22) |
| `game_root` | Directorio del ejecutable si está empaquetado (`sys.frozen`), raíz del repositorio si corre como script | La partida sobrevive entre ejecuciones | `core/paths.py:game_root` (12-19) |
| Tileset | `assets/fonts/dejavu10x10_gs_tc.png`, cargado como tilesheet 32x8 con `CHARMAP_TCOD` | Fuente del render | `main.py:29`, `main.py:45-48` |
| Fondo del menú | `assets/images/menu_background.png` | Imagen de fondo del `MainMenu` | `core/setup_game.py:43` |
| Formato de guardado | Cabecera `MAGIC b"RTNSAVE\x00"` + `SAVE_VERSION = 2` + checksum sha256 del cuerpo; cuerpo JSON + LZMA sin `pickle` | Identifica y versiona el `.sav` | `core/savegame.py:54-57`, `dumps` (410-418) |

Ambas rutas de assets se resuelven contra `sys._MEIPASS` cuando el juego está
empaquetado con PyInstaller, o contra el directorio del script / del paquete si corre
como código (`main.py:23-28`, `core/setup_game.py:35-41`).

## 📦 Empaquetado

| Ajuste | Valor | Dónde está |
|---|---|---|
| Datas incluidas en el exe | `assets/images/menu_background.png` y `assets/fonts/dejavu10x10_gs_tc.png` | `main.spec`, bloque `datas` |
| Modo | Ejecutable de una pieza, `runtime_tmpdir=None`, `console=False` | `main.spec`, bloque `EXE` |

## 🐞 Modo debug

El motor tiene `debug_mode` y `debug_god_mode` inicializados a `False` en
`core/engine.py:61-64`. Viajan dentro de la partida guardada: están en el esquema del
`Engine` serializado (`_SCHEMAS["Engine"]`, `core/savegame.py:75-86`). No hay variable
de entorno ni constante que los active al arrancar.

## ❓ Preguntas abiertas

- ¿Deberían los tamaños de pantalla/mapa y los parámetros de generación salir a un
  módulo de configuración único en vez de quedar repartidos entre `main.py` y
  `core/setup_game.py`? `TBD (owner: TBD)`
- ¿El directorio `saves/` del repositorio (vacío y listado en el README) debería usarse
  como ubicación del guardado, o se mantiene `savegame.sav` en la raíz? Hoy el código
  solo usa `core/paths.py:save_game_path` (raíz). `TBD (owner: TBD)`
