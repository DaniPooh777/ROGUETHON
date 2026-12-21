---
title: Setup local
owner: TBD
sources:
  - pyproject.toml
  - README.md
  - main.py
  - core/paths.py
  - core/setup_game.py
verified: 9ee2409
status: current
---

# 🛠️ Setup local

Objetivo: desde un clon fresco hasta la partida funcionando en menos de 15 minutos.

## 📋 Requisitos

| Requisito | Versión / fuente |
|---|---|
| Python | 3.10 o superior (`requires-python = ">=3.10"`, `pyproject.toml:5`) |
| `tcod` | `>=21.2,<22` (`pyproject.toml:6-7`) |
| `numpy` | `>=2,<3` (`pyproject.toml:9-11`) |
| Git | Solo para clonar el repositorio (`README.md`, sección «Cómo jugar») |
| pytest y ruff | Opcionales, extras `dev` (`pyproject.toml:13-16`) |

## 🪜 Pasos

```bash
git clone https://github.com/DaniPooh777/ROGUETHON.git
cd ROGUETHON

# Windows (instrucción del README):
python -m venv venv
venv\Scripts\activate

# Instalar el juego y sus dependencias declaradas (tcod y numpy, pyproject.toml:6-11):
pip install .

# Para desarrollar (tests y linter), usar el extra dev:
pip install -e ".[dev]"
```

> Inferred: el README sugiere solo `pip install tcod` (sección «Opción 2: desde el código
> fuente»); el comando `pip install .` es el equivalente declarativo que instala también
> `numpy`, declarado directo en `pyproject.toml:9-11` porque lo importan
> `core/tile_types.py`, `core/game_map.py` y `components/ai.py`.

## ▶️ Ejecutar

```bash
python main.py
```

Punto de entrada: `main.py:main` (llamado desde el bloque `if __name__ == "__main__"`).
La verificación visual: se abre una ventana tcod de 80x50 caracteres titulada
`ROGUETHON` con vsync activado (`main.py:42-53`) y se muestra el menú principal
(`core/setup_game.py:MainMenu`, línea 224), que dibuja como fondo
`assets/images/menu_background.png` (`core/setup_game.py:43`).

Importante: ejecutar siempre desde la raíz del repositorio. `core/paths.py:game_root`
(12-19) resuelve la raíz como el directorio que contiene `main.py` cuando el juego corre
como script; la partida se escribe en `<raíz>/savegame.sav` (`SAVE_FILE_NAME`,
`core/paths.py:10`; `save_game_path`, 21-22). No hay variable de entorno ni flag que
cambie esa ruta: el único lugar que la conoce es `core/paths.py`.

## ✅ Verificación (opcional, para desarrollo)

```bash
pytest            # testpaths = ["tests"], pyproject.toml
ruff check .      # line-length 120, target py310, pyproject.toml
```

## 🚑 Problemas comunes

| Síntoma | Causa y arreglo |
|---|---|
| `ModuleNotFoundError: No module named 'tcod'` | El entorno no tiene las dependencias: `pip install .` (deps en `pyproject.toml:6-11`). |
| Error al cargar el tileset | Falta `assets/fonts/dejavu10x10_gs_tc.png`, que `main.py:29` une a la ruta base; no renombrar ni mover `assets/`. |
| Error al cargar la imagen de fondo del menú | Falta `assets/images/menu_background.png`, cargada en `core/setup_game.py:43`. |
| Popup «No hay una anterior partida guardada.» | Comportamiento esperado: se eligió Continuar (`C`) sin `savegame.sav` junto al ejecutable o `main.py`; los detalles están en [catalogo-errores](errors.md). |
| Popup «El archivo de partida está en un formato antiguo y ya no se puede cargar.» | El `savegame.sav` es de una versión anterior del juego (formato v1 con pickle o legacy xz): el formato v2 vigente lo rechaza con `SaveError` (`core/savegame.py:59-61`, 429-431); iniciar partida nueva |
| Windows SmartScreen advierte sobre el ejecutable | El `ROGUETHON.exe` de las Releases no tiene firma digital; el proyecto no está firmado (`README.md`, nota de la Opción 1). |
| Al guardar: «No se puede guardar la partida: el archivo … es de solo lectura» | `savegame.sav` tiene el atributo de solo lectura; quitarlo y reintentar (`core/savegame.py`, `PermissionError` en `save`). |
| Partida guardada en una carpeta y no se encuentra al correr desde otro sitio | La ruta del guardado depende de `game_root()` (`core/paths.py:12-19`): junto al `main.py` del repositorio o junto al ejecutable; no en el directorio de trabajo actual. |

## 🔀 Flujo de arranque

```mermaid
flowchart TD
    A["python main.py"] --> B["Cargar tileset\nassets/fonts/dejavu10x10_gs_tc.png\n(main.py:29)"]
    B --> C["tcod.context.new\n80x50, vsync\n(main.py:42-53)"]
    C --> D["MainMenu\n(core/setup_game.py:224)"]
    D -->|N| E["new_game: mapa 80x43\n(core/setup_game.py:49-56)"]
    D -->|C| F["load_game -> savegame.load\n(core/setup_game.py:97-101)"]
    F -->|ok| G["MainGameEventHandler"]
    F -->|sin archivo o error| H["PopupMessage"]
    E --> G
```
