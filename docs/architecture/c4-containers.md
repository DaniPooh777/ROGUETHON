---
title: Contenedores
owner: TBD
sources:
  - main.py
  - main.spec
  - pyproject.toml
  - core/paths.py
  - core/savegame.py
  - core/engine.py
  - core/setup_game.py
  - ui/input_handlers.py
  - .github/workflows/release.yml
verified: 9ee2409
status: current
---

# 📦 Contenedores

ROGUETHON tiene **un único contenedor desplegable**: el juego en sí. Se ejecuta de dos
formas, la misma aplicación: como script Python (`python main.py`) o como ejecutable
Windows de un archivo empaquetado con PyInstaller (`main.spec`), que GitHub Actions
adjunta a las releases (`.github/workflows/release.yml:46`). Su única "base de datos" es
un archivo plano local, `savegame.sav` (`core/paths.py:3`, `core/paths.py:26`-`core/paths.py:28`).

```mermaid
flowchart LR
    player(["Jugador"])
    dev(["Desarrollador"])
    subgraph app["ROGUETHON — proceso local"]
        game["Juego tcod<br/><i>Python 3.10+, tcod 21.x</i><br/>main.py"]
        save[("savegame.sav<br/><i>formato versionado propio</i>")]
        assets["assets/<br/>tileset + fondo del menú"]
    end
    ci["GitHub Actions<br/><i>windows-latest, PyInstaller</i>"]
    releases["GitHub Releases"]

    player -->|"teclado/ratón"| game
    game -->|"guarda y carga (escritura atómica)"| save
    game -->|"carga tileset y fondo"| assets
    dev -->|"push tag v* / workflow_dispatch"| ci
    ci -->|"pyinstaller main.spec<br/>→ ROGUETHON.exe"| releases
    player -->|"descarga ROGUETHON.exe"| releases
```

| Contenedor | Tecnología | Responsabilidad | Código | Despliegue |
|---|---|---|---|---|
| Juego | Python ≥3.10, `tcod>=21.2,<22`, `numpy>=2,<3` (`pyproject.toml:7`-`pyproject.toml:12`) | Bucle de render/eventos, menú, turnos, mapa, combate, inventario, hambre, guardado | `main.py`, `core/`, `ui/`, `systems/`, `entities/`, `components/` | Script `python main.py` o `ROGUETHON.exe` (PyInstaller, `console=False` en `main.spec:32`) |
| Partida guardada | Archivo plano `savegame.sav` | Persistencia del estado completo del `Engine`; escritura atómica con `os.fsync` + `os.replace` (`core/savegame.py:657`-`core/savegame.py:680`) | `core/savegame.py`, `core/paths.py` | Archivo local junto al ejecutable (`core/paths.py:26`-`core/paths.py:28`) |
| Assets | PNG empaquetados en el ejecutable | Tileset `dejavu10x10_gs_tc.png` (`main.py:29`) y fondo del menú (`core/setup_game.py:35`-`core/setup_game.py:37`) | `main.spec:8` (`datas`) | Empotrados en `ROGUETHON.exe` vía `datas` de PyInstaller |
| CI de release | GitHub Actions, runner `windows-latest`, Python 3.12 | Compila el ejecutable y lo publica como asset de la release del tag | `.github/workflows/release.yml` | Servicio (no se despliega en la máquina del jugador) |

Notas:

- El ejecutable es *onefile*: `EXE` recibe scripts, binarios y datos en un único binario
  (`main.spec:19`-`main.spec:38`); el juego resuelve `sys._MEIPASS` para leer los assets
  empaquetados (`main.py:24`-`main.py:26`) y el directorio del ejecutable para la partida
  guardada (`core/paths.py:14`-`core/paths.py:18`).
- El `Engine` (`core/engine.py:42`) concentra el estado del juego (jugador, mapa, mundo,
  log, turno) y el guardado delega en `core/savegame.py:163` (`save_as`). El formato del
  archivo es versionado, con cabecera (magic + versión + checksum) y cuerpo comprimido;
  el detalle del formato se documenta en el feature `savegame`.
- La entrada del jugador se despacha por la pila de handlers de
  `ui/input_handlers.py:75` (`BaseEventHandler`) hacia `systems/actions.py`.

> Inferred: "assets" se muestra como contenedor separado solo para explicar el
> empaquetado; en realidad viajan dentro del ejecutable, no son un servicio ni un store.

## ❓ Preguntas abiertas

- ¿Quién es el owner de este documento? TBD (owner: TBD)
- ¿Se planea un modo headless o CLI sin ventana (por ejemplo para CI)? Hoy el arranque
  exige `tcod.context.new` con ventana (`main.py:48`). TBD (owner: TBD)
