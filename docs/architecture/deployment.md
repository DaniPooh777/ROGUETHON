---
title: Despliegue
owner: TBD
sources:
  - .github/workflows/release.yml
  - main.spec
  - pyproject.toml
  - README.md
  - core/paths.py
verified: 9ee2409
status: current
---

# 🚀 Despliegue

No hay servidores: el "despliegue" de ROGUETHON es la publicación de un ejecutable
Windows como asset de una GitHub Release, automatizado en
`.github/workflows/release.yml`. PyInstaller no puede cross-compilar desde Linux, por lo
que el build corre en un runner `windows-latest` (`.github/workflows/release.yml:3`-`:5`,
`.github/workflows/release.yml:23`).

```mermaid
flowchart TB
    dev["Desarrollador"] -->|"push tag v*<br/>o workflow_dispatch (input: tag)"| wf["GitHub Actions release.yml<br/><i>windows-latest</i>"]
    wf -->|"checkout del tag pedido"| tag["Código fuente del tag"]
    tag --> build["pip install . pyinstaller<br/>pyinstaller --noconfirm main.spec"]
    build --> rename["dist/main.exe → ROGUETHON.exe"]
    rename --> publish["gh release create (si no existe)<br/>gh release upload --clobber"]
    publish --> rel["GitHub Release del tag<br/><i>asset: ROGUETHON.exe</i>"]
    rel --> player["Jugador"]
```

| Entorno | URL | Dónde corre | Desplegado por | Datos |
|---|---|---|---|---|
| Desarrollo local | — | Máquina del desarrollador (`python main.py`, Python ≥3.10, `pyproject.toml:7`) | Manual | `savegame.sav` en la raíz del repo (`core/paths.py:19`-`core/paths.py:23`) |
| Distribución (release) | Releases del repo | Máquina del jugador (Windows) | `.github/workflows/release.yml` | `savegame.sav` junto al ejecutable (`core/paths.py:14`-`core/paths.py:23`) |

No existe entorno de staging: el pipeline no tiene etapa de pruebas previas a la
publicación; la suite pytest (`pyproject.toml:30`) se corre localmente, no en el
workflow de release.

## 🔀 Flujo de despliegue

Pasos del job `release` en `.github/workflows/release.yml`, tal como están escritos:

1. **Disparo** — `push` de un tag que empiece por `v*` (`.github/workflows/release.yml:8`-`:9`)
   o `workflow_dispatch` con el input requerido `tag`, por ejemplo `v1.1.3`
   (`.github/workflows/release.yml:10`-`:15`). El job necesita `permissions: contents: write`
   (`.github/workflows/release.yml:17`-`:18`).
2. **Checkout del tag pedido** — `ref: ${{ inputs.tag || github.ref_name }}`
   (`.github/workflows/release.yml:27`-`:31`): en un re-disparo manual se compila el código del
   tag indicado, nunca la rama por defecto.
3. **Entorno** — Python 3.12 vía `actions/setup-python@v5` (`.github/workflows/release.yml:36`) e
   instalación de `pip install . pyinstaller` (`.github/workflows/release.yml:43`): las dependencias de
   runtime (`tcod`, `numpy` pinneadas) salen de `pyproject.toml` y PyInstaller solo se
   usa para compilar.
4. **Build** — `pyinstaller --noconfirm main.spec` (`.github/workflows/release.yml:46`). El spec empaqueta
   un ejecutable *onefile* de ventana (`console=False`, `main.spec:32`) con los assets
   declarados en `datas` (`main.spec:8`).
5. **Renombrado** — PowerShell verifica que exista `dist/main.exe` (falla el job si no)
   y lo renombra a `ROGUETHON.exe` (`.github/workflows/release.yml:48`-`:55`).
6. **Publicación** — con `gh release view` comprueba si la release del tag ya existe
   (`.github/workflows/release.yml:63`); si no, la crea con
   `--generate-notes --verify-tag` (`.github/workflows/release.yml:64`-`:66`, falla si el tag no
   existe); sube el asset con `gh release upload ... --clobber`
   (`.github/workflows/release.yml:68`), que reemplaza cualquier `ROGUETHON.exe` previo
   del mismo tag.

## 🔄 Rebuild y rollback

- **Rebuild**: re-disparar el workflow con `workflow_dispatch` y el tag deseado
  recompila el binario desde el código del tag y re-sube el asset con `--clobber`
  (`.github/workflows/release.yml:10`-`:15`, `.github/workflows/release.yml:68`); el binario
  anterior queda reemplazado por el nuevo. La release no se recrea si ya existe, así que
  las notas generadas no se regeneran (`.github/workflows/release.yml:63`-`:66`).
- **Rollback**: no hay pipeline de rollback ni mecanismo de descartar releases en el
  workflow.

  > Inferred: el rollback disponible para el jugador es descargar el `ROGUETHON.exe`
  > del tag anterior en Releases (cada tag conserva su propio asset). Se deduce del
  > modelo un-asset-por-tag de `release.yml`; ningún paso del workflow borra releases,
  > assets ni tags.

- El ejecutable no está firmado digitalmente; el README advierte que Windows puede
  marcarlo como esperado (`README.md` nota bajo "Opción 1").

## ❓ Preguntas abiertas

- ¿Quién es el owner de este documento y quién tiene permisos de publicar tags?
  TBD (owner: TBD)
- ¿Se quiere firmar el ejecutable (certificado de firma) o publicar un checksum SHA256
  del asset en la release? Hoy no hay ningún paso de firma ni de checksum en
  `release.yml`. TBD (owner: TBD)
- ¿Debería el workflow correr la suite pytest antes de publicar el binario? El job
  actual no corre tests (`.github/workflows/release.yml:33`-`:46`). TBD (owner: TBD)
