---
title: Guardado y carga — estados
owner: TBD
sources:
  - core/savegame.py
  - core/paths.py
  - components/fighter.py
  - core/setup_game.py
  - main.py
  - ui/input_handlers.py
verified: 9ee2409
status: current
---

# 💾 Guardado y carga — estados

El único estado con ciclo de vida de esta feature es el archivo
`savegame.sav` (`core/paths.py:26-28`): no existe, existe en formato v2, o
existe con un formato antiguo que el juego ya no puede cargar.

```mermaid
stateDiagram-v2
    [*] --> ausente
    [*] --> formato_antiguo: partida de una version anterior del juego
    ausente --> v2: save() (Quit, Escape o cierre de ventana)
    v2 --> v2: cada guardado (os.replace atomico)
    v2 --> ausente: Fighter.die (muerte del jugador)
    formato_antiguo --> v2: siguiente guardado lo sobrescribe
```

## 🔄 Estados

| Estado | Significado | Código |
|---|---|---|
| `ausente` | No hay archivo en `save_game_path()`; continuar desde el menú muestra el popup "No hay una anterior partida guardada." | `core/setup_game.py:324-326` |
| `v2` | Archivo válido `MAGIC + version 2 + sha256 + LZMA(JSON)`; se puede cargar | `core/savegame.py:54-57`, `core/savegame.py:426-471` |
| `formato_antiguo` | Archivo sin el prefijo `MAGIC` (v1 o xz-pickle previo); toda carga falla con `SaveError` y el archivo no se modifica | `core/savegame.py:429-432` |

## 🔄 Transiciones

| De | A | Disparador | Guarda | Código |
|---|---|---|---|---|
| `ausente` | `v2` | Guardar (Quit, Escape o cierre de ventana) con el jugador vivo | — | `main.py:78-82`, `main.py:86-98`, `ui/input_handlers.py:89-96` → `core/savegame.py:657-677` |
| `v2` | `v2` | Cada guardado posterior: `os.replace` atómico sobre el mismo path | `os.access(path, os.W_OK)` o `PermissionError` sin tocar el archivo | `core/savegame.py:660-677` |
| `v2` | `ausente` | Muerte del jugador: `Fighter.die` hace `os.remove` | el archivo existe (`os.path.exists`) | `components/fighter.py:139-142` |
| `formato_antiguo` | `v2` | El siguiente guardado sobrescribe el archivo viejo | — | `core/savegame.py:677` (mismo path) |
| `v2`/`formato_antiguo` | (rechazo de carga) | Cargar un archivo que no valida: `SaveError`, popup de error, archivo intacto | — | `core/savegame.py:429-471`, `core/setup_game.py:327-332` |

## 🔎 Hallazgos

- El borrado por muerte (`Fighter.die`, `components/fighter.py:139-142`) es
  inmediato e irreversible, sin confirmación adicional: es el comportamiento
  roguelike de muerte permanente que también documenta [combat](../combat/README.md).
- Un archivo en `formato_antiguo` no se migra ni se borra automáticamente: solo
  la muerte del jugador (que no puede ocurrir sin cargar la partida) o el
  siguiente guardado lo eliminan; hasta entonces cada intento de continuar
  falla con el mismo `SaveError` (`core/savegame.py:429-432`).
  > Inferred: la decisión de "descartarlas" sin conversión fue explícita del
  usuario (`odd/tasks/savegame-v2.md`, Log L2), así que no migrar es el
  comportamiento previsto, no una omisión.
- `Fighter.die` solo borra cuando el actor muerto es el jugador
  (`components/fighter.py:126-146`); los cadáveres de enemigos no afectan al
  archivo.
