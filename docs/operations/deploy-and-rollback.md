---
title: Deploy y rollback
owner: TBD
sources:
  - .github/workflows/release.yml
  - main.spec
  - README.md
verified: 9ee2409
status: current
---

# 🚀 Deploy y rollback

ROGUETHON es un juego de escritorio sin servidores ni base de datos: «deploy» significa
publicar el ejecutable `ROGUETHON.exe` como asset de una GitHub Release. El build y la
publicación están automatizados en `.github/workflows/release.yml`.

## 🚀 Despliegue

1. Crear y empujar un tag de versión que empiece por `v` (por ejemplo `v1.1.3`):
   el workflow se dispara con `on: push: tags: - 'v*'` (`.github/workflows/release.yml:6-14`).
   También se puede relanzar a mano con `workflow_dispatch`, pasando el input `tag`
   del release a (re)compilar (mismo bloque de triggers).
2. El workflow corre en un runner `windows-latest` (`.github/workflows/release.yml`,
   job `release`): PyInstaller no puede cross-compilar desde Linux, por eso el build
   no corre en Linux (comentario del workflow y `README.md`, Opción 1).
3. Pasos del job (en orden, `.github/workflows/release.yml`):
   - Checkout con `ref: ${{ inputs.tag || github.ref_name }}`: en `workflow_dispatch`
     compila el tag pedido, no la rama por defecto (comentario del workflow), y con
     `persist-credentials: false`.
   - Setup Python 3.12 (`actions/setup-python@v5`).
   - `pip install . pyinstaller`: las dependencias de runtime (tcod y numpy, pinneadas)
     salen de `pyproject.toml`; PyInstaller solo compila el ejecutable.
   - `pyinstaller --noconfirm main.spec`: produce `dist/main.exe`; el spec empaqueta
     como datas `assets/images/menu_background.png` y
     `assets/fonts/dejavu10x10_gs_tc.png` (`main.spec`, bloque `datas`), crea un
     ejecutable de una pieza (`runtime_tmpdir=None`) y sin consola (`console=False`).
   - Renombrar `dist/main.exe` a `ROGUETHON.exe`; el paso falla si PyInstaller no
     produjo `dist/main.exe`.
   - Publicar: si la Release del tag no existe, `gh release create` con
     `--generate-notes --verify-tag`; luego `gh release upload ... --clobber`
     sube o reemplaza el asset. El workflow necesita el permiso `contents: write`
     (bloque `permissions`) y usa `GH_TOKEN: ${{ github.token }}`.

### Qué verificar tras el deploy

- El job terminó en verde y todos sus pasos pasaron (el renombrado lanza error si
  no hay `dist/main.exe`).
- En la Release del tag aparece el asset `ROGUETHON.exe` y se puede descargar.
- Descargar el exe y ejecutarlo: se abre la ventana 80x50 con el menú principal
  (`main.py:42-53`), como describe [setup local](local-setup.md).

## ↩️ Rollback

No hay servidor que revertir. Las dos situaciones posibles:

- **El asset publicado está roto (crashea al abrir):** recompilar el mismo tag con
  `workflow_dispatch` (`tag: v1.1.3`) y dejar que `gh release upload --clobber`
  reemplace el asset defectuoso por el nuevo. Es la vía más rápida y segura.
- **Publicar una corrección nueva:** crear el tag siguiente (por ejemplo `v1.1.4`);
  los usuarios instalan la versión anterior descargando el exe de la Release vieja,
  que permanece publicada. No se borra ni se oculta el asset anterior.

### Notas

- El ejecutable no está firmado: Windows puede avisar que no tiene firma digital;
  es esperable y está documentado para los usuarios (`README.md`, nota de la Opción 1).
- No hay migraciones de base de datos. La «migración» relevante es el formato del
  archivo de partida (`savegame.sav`, v2 JSON+LZMA sin pickle): un exe nuevo rechaza
  las partidas de versiones del formato anteriores con `SaveError`, según el catálogo
  de [errores](errors.md).

## 🔀 Flujo del release

```mermaid
sequenceDiagram
    participant Dev as Desarrollador
    participant GH as GitHub Actions
    participant Rel as GitHub Release
    Dev->>GH: push tag v1.1.3
    GH->>GH: checkout ref=v1.1.3 (windows-latest)
    GH->>GH: pip install . pyinstaller
    GH->>GH: pyinstaller --noconfirm main.spec
    GH->>GH: renombrar dist/main.exe a ROGUETHON.exe
    GH->>Rel: gh release create (si no existe) + upload --clobber
    Rel-->>Dev: asset ROGUETHON.exe publicado
```
