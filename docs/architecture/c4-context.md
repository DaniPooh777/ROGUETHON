---
title: Contexto del sistema
owner: TBD
sources:
  - main.py
  - pyproject.toml
  - README.md
  - core/paths.py
  - core/setup_game.py
  - .github/workflows/release.yml
verified: 9ee2409
status: current
---

# 🧭 Contexto del sistema

ROGUETHON es un roguelike por turnos para un solo jugador que corre íntegramente en la
máquina del jugador: mazmorras procedurales, combate, inventario, hambre y progresión por
niveles (`pyproject.toml:6`, `README.md:3`). No hay servidor, cuentas ni conexión de red en
tiempo de juego: el sistema es un programa Python sobre `tcod` (`pyproject.toml:9`) que
abre una ventana local de 80×50 caracteres (`main.py:42`-`main.py:43`) y guarda la partida
en un archivo local junto al ejecutable (`core/paths.py:26`-`core/paths.py:28`).

```mermaid
flowchart LR
    player(["Jugador<br/>Juega en su PC con Windows"])
    dev(["Desarrollador<br/>Ejecuta la suite pytest y publica tags v*"])
    system["<b>ROGUETHON</b><br/>Roguelike por turnos:<br/>mazmorras, combate, inventario"]
    releases["GitHub Releases<br/>(external)"]
    tcodLib["tcod / SDL<br/>(external)"]

    player -->|"Descarga y ejecuta ROGUETHON.exe,<br/>o lo corre desde fuente con python main.py"| system
    dev -->|"Prueba con pytest; publicar un tag v* dispara el build"| system
    system -->|"Renderiza la consola y captura<br/>teclado/ratón vía tcod.context.new"| tcodLib
    dev -->|"El build adjunta ROGUETHON.exe<br/>a la release del tag"| releases
    releases -->|"Descarga ROGUETHON.exe (sin firmar)"| player
```

| Actor o sistema | Rol | Integración | Owner |
|---|---|---|---|
| Jugador | Juega partidas; guarda/carga `savegame.sav` local | Ejecutable Windows descargado de Releases o `python main.py` (`README.md:171`) | TBD |
| Desarrollador | Mantiene el código, corre `pytest` (`pyproject.toml:30`) y publica tags `v*` | Git + GitHub Actions (`.github/workflows/release.yml`) | TBD |
| tcod / SDL (external) | Biblioteca de renderizado en consola, eventos y ventana | Import directo (`main.py:12`-`main.py:13`, `tcod.context.new` en `main.py:48`) | python-tcod |
| GitHub Releases (external) | Distribuye el ejecutable `ROGUETHON.exe` por tag | Build y subida del asset en `.github/workflows/release.yml:63`-`:68` | TBD |

Notas de integración:

- La partida se guarda en `savegame.sav` resuelto por `core/paths.py:26`-`core/paths.py:28`
  junto al ejecutable; la codificación y la escritura atómica viven en
  `core/savegame.py:657` (`save`).
- El ejecutable no tiene firma digital: el README lo documenta como esperado
  (`README.md` nota bajo "Opción 1").

> Inferred: el actor "Desarrollador" se deduce del flujo de release y de la suite de
> tests declarada en `pyproject.toml`; no existe un equipo formal en el repositorio.

## ❓ Preguntas abiertas

- ¿Quién es el owner de este documento y del sistema? TBD (owner: TBD)
- ¿Está previsto distribuir binarios para otras plataformas (Linux/macOS)? Hoy
  `.github/workflows/release.yml` solo compila en `windows-latest` y PyInstaller no
  cross-compila. TBD (owner: TBD)
- ¿Existe una versión objetivo mínima de Windows o requisitos de hardware documentados?
  No aparecen en el código ni en el README. TBD (owner: TBD)
