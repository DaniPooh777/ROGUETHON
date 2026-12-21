---
title: Requisitos no funcionales
owner: TBD
sources:
  - main.py
  - core/setup_game.py
  - core/engine.py
  - core/game_map.py
  - core/paths.py
  - components/fighter.py
  - systems/actions.py
  - tests/test_determinism.py
  - tests/test_docs_anchors.py
  - pyproject.toml
verified: 9ee2409
status: current
---

# 📊 Requisitos no funcionales

Solo se listan los objetivos con fuente verificable en el código o en los tests. Los
valores que nadie ha definido quedan como `TBD (owner: TBD)` y como pregunta abierta;
no se inventan SLOs, límites ni políticas de retención.

| Área | Objetivo | Cómo se mide | Fuente | Estado |
|---|---|---|---|---|
| Resolución de pantalla | Consola de 80×50 caracteres | Constantes en el arranque | `main.py:42`-`main.py:43` | 80×50, fijo |
| Tileset | Tilesheet 32×8 con `CHARMAP_TCOD`, ventana con `vsync=True` | Parámetros de `tcod.tileset.load_tilesheet` y `tcod.context.new` | `main.py:44`-`main.py:54` | Implementado |
| Mapa por piso | 80×43 tiles, hasta 15 salas de 6–10 tiles | Parámetros de `new_game` hacia `GameWorld` | `core/setup_game.py:51`-`core/setup_game.py:57` | Implementado |
| Campo de visión | Radio 8 alrededor del jugador | `compute_fov(..., radius=8)` | `core/engine.py:115`-`core/engine.py:122` | Implementado |
| Determinismo (combate) | Con la misma semilla, la secuencia de aciertos/fallos y daño de `MeleeAction` es idéntica | `random.seed(seed)` + 12 ataques con resultado reproducible y pinneado | `systems/actions.py:206`, `tests/test_determinism.py:96`, `tests/test_determinism.py:100` | Cubierto por tests |
| Determinismo (orden de actores) | `GameMap.actors` itera por `render_order`, luego `y`, luego `x`, sin depender del orden de hash | Tests de orden estable ante órdenes de inserción distintos | `core/game_map.py:63`-`core/game_map.py:75`, `tests/test_determinism.py:149` | Cubierto por tests |
| Suite de tests | Suite pytest en `tests/` (`pytest -q` por defecto) | `pytest` (config en `pyproject.toml:30`-`pyproject.toml:32`) | `pyproject.toml:30`-`pyproject.toml:32` | Activa |
| Guardas estructurales | Las referencias `ruta:línea` de `docs/arquitectura.md` deben apuntar a código existente | `tests/test_docs_anchors.py:24`-`tests/test_docs_anchors.py:26` | `tests/test_docs_anchors.py` | Activa |
| Persistencia | Escritura atómica: archivo temporal en el mismo directorio + `fsync` + `os.replace` | Inspección de `save` | `core/savegame.py:657`-`core/savegame.py:680` | Implementado |
| Retención de datos | La partida guardada se elimina al morir el jugador (pérdida total intencional, roguelike) | `Fighter.die` hace `os.remove(paths.save_game_path())` si existe | `components/fighter.py:140`-`components/fighter.py:142` | Implementado |
| Disponibilidad (SLO) | No aplica al jugador: es una app local sin servidor; sin objetivo definido | — | TBD | TBD (owner: TBD) |
| Latencia por frame / por turno | Sin objetivo definido | — | TBD | TBD (owner: TBD) |
| Rendimiento / límites de escala | Sin objetivo definido (tamaño de mapa y nº de entidades máximos no documentados) | — | TBD | TBD (owner: TBD) |
| Backups (RPO/RTO) | No existe mecanismo de backup: `savegame.sav` es un único archivo cuya ubicación conoce solo `core/paths.py` | — | `core/paths.py:2`-`core/paths.py:4` | Sin backup |

Notas:

- El determinismo de combate se ancla al uso de `random` del módulo global
  (`systems/actions.py:206`); los tests de `tests/test_determinism.py` fijan la semilla
  con `random.seed` (`tests/test_determinism.py:78`) y pinnean la secuencia completa de
  mensajes y el daño final (`tests/test_determinism.py:100`-`tests/test_determinism.py:110`).
- La latencia percibida depende de `vsync=True` (`main.py:54`), pero no hay medición ni
  objetivo declarado en el código.

## ❓ Preguntas abiertas

- ¿Se define un objetivo de rendimiento (por ejemplo, tiempo máximo por turno con N
  actores) que los tests deban vigilar? Hoy no existe ninguna medición en `tests/`.
  TBD (owner: TBD)
- ¿Se quiere una política de respaldo o copia del `savegame.sav` (por ejemplo, versión
  previa antes de sobrescribir)? El diseño actual es un solo archivo con escritura
  atómica y borrado al morir (`components/fighter.py:140`-`components/fighter.py:142`).
  TBD (owner: TBD)
- ¿Se documentan límites de escala del mapa (número máximo de actores/ítems por piso)
  o quedan implícitos? No aparecen en el código. TBD (owner: TBD)
- ¿Quién es el owner de este documento y de los objetivos pendientes? TBD (owner: TBD)
