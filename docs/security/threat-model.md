---
title: Modelo de amenazas (STRIDE)
owner: TBD
sources:
  - core/savegame.py
  - core/paths.py
  - core/setup_game.py
  - main.py
  - .github/workflows/release.yml
verified: 9ee2409
status: current
---

# 🛡️ Modelo de amenazas (STRIDE)

ROGUETHON es un juego de escritorio para un solo jugador, sin red: el código Python
del juego no contiene llamadas de red (no hay `urllib`, `requests`, `socket` ni
`urlopen` en el repositorio) y solo habla con el disco (partida guardada y assets).
La superficie de ataque útil por tanto no es «Internet → API», sino el sistema de
archivos local y la cadena de distribución del ejecutable.

## 🛡️ Fronteras de confianza

```mermaid
flowchart LR
    P["Jugador\n(teclado, mouse)"] -->|eventos tcod| G["Proceso del juego\nROGUETHON.exe / python main.py"]
    FS["Sistema de archivos local\nsavegame.sav + assets"] -->|carga al continuar| G
    G -->|guardado atomico| FS
    CI["GitHub Actions\nwindows-latest"] -->|gh release upload| REL["GitHub Release\nROGUETHON.exe"]
    REL -->|descarga manual| U["Usuario que instala el exe"]
    U --> P
```

S Spoofing · T Tampering · R Repudiation · I Information disclosure · D Denial of service · E Elevation of privilege.

## ⚠️ Superficie principal: el `.sav` cargado con el formato v2

La partida guardada (`savegame.sav`, ruta resuelta por `core/paths.py:save_game_path`,
21-22) es la única entrada de datos estructurados que el proceso acepta del exterior.
En el formato v2 vigente, el cuerpo se decodifica como JSON + LZMA con una tabla de
objetos por id: `json.loads(lzma.decompress(body))` (`core/savegame.py:loads`, 426-470)
y `_build_engine` (473-523) reconstruyen el grafo alojando cada clase con `__new__` y
asignando atributos validados contra el esquema `_SCHEMAS` (70-283). **No se ejecuta
código al cargar**: no hay `pickle`, `subprocess`, `eval` ni `exec` en el módulo
(verificado por grep sobre `core/savegame.py` en 3786d37); solo se aceptan primitivos
JSON y marcadores validados (`$ref`, `$tuple`, `$set`, `$dict`, `$enum`, `$ndarray`).
Un `.sav` hostil puede a lo sumo provocar un `SaveError` o un estado de juego raro,
no ejecución de código.

Los formatos anteriores (v1 con pickle y el flujo xz previo al versionado) ya no se
cargan: cualquier archivo sin la cabecera `MAGIC` `b"RTNSAVE\x00"` se rechaza con
`SaveError(_OLD_FORMAT_MESSAGE)` («El archivo de partida está en un formato antiguo y
ya no se puede cargar.», `core/savegame.py:59-61` y `429-431`); lo mismo ocurre con
cualquier versión distinta de `SAVE_VERSION = 2` (442-445). La superficie de
ejecución que existía en v1 desapareció con su ruta de carga legacy.

El checksum sha256 del cuerpo (`core/savegame.py:455-458`) detecta corrupción
accidental, no tampereado: quien modifica el cuerpo puede recalcular el checksum; la
validación estricta de campos y shapes (`_build_engine`, `_validate_maps` 636-647)
redundaría su trabajo ante alteraciones.

> Inferred: un `.sav` compartido por terceros sigue siendo una entrada no confiable,
> pero el peor caso hoy es una partida corrupta o tramposa, no código malicioso.

## 📋 Catálogo STRIDE por frontera

| Frontera | Amenaza (STRIDE) | Ejemplo | Mitigación en el código | Brecha / acción |
|---|---|---|---|---|
| Jugador → proceso | S — Spoofing | Otro proceso local suplanta la ventana y captura teclas | Fuera de alcance del juego; depende del sistema operativo | `TBD (owner: TBD)` |
| Jugador → proceso | D — Denial of service | Entrada maliciosa inunda el bucle de eventos | Ninguna específica; el bucle procesa todos los eventos tcod (`main.py:69-77`) | Bajo riesgo para un juego local; sin acción planificada |
| Sistema de archivos → proceso | **E — Elevation of privilege** | `.sav` hostil que ejecute código al Continuar | **Cerrado en v2**: la carga es JSON validado, sin ejecución de código (`core/savegame.py:loads` 426-470, `_build_engine` 473-523); los formatos v1/legacy se rechazan con `SaveError` (429-431, 442-445) | Sin brecha conocida: la carga no interpreta código |
| Sistema de archivos → proceso | T — Tampering | Se edita el `.sav` para dar stats infinitas o se recalcula el checksum | Checksum sha256 del cuerpo (455-458) más validación estructural estricta de la tabla de objetos (473-523) y de las shapes del mapa (636-647) | Insuficiente contra un atacante activo (checksum no autenticado); la validación evita estados inconsistentes, no trampas deliberadas |
| Sistema de archivos → proceso | D — Denial of service | `.sav` corrupto o truncado rompe el guardado automático al salir | Todo fallo de lectura se convierte en `SaveError` y acaba en popup del menú (`core/setup_game.py:331`); el guardado es atómico: temporal + `os.replace` (`save`, 657-677) | Correcto: un `.sav` roto no corrompe más datos; el juego sigue jugable y puede crear partida nueva |
| Sistema de archivos → proceso | I — Information disclosure | El `.sav` contiene el estado completo del juego, incluido el nombre del jugador | Sin mitigación: no aplica realmente (archivo local del propio usuario) | Ver [clasificación de datos](data-classification.md) |
| Distribución: Actions → Release | T — Tampering | Asset reemplazado por un exe malicioso en la Release | Workflow con `ref` fijado al tag y `persist-credentials: false`; `--clobber` solo sobrescribe con un build del mismo tag (`.github/workflows/release.yml`) | El token del workflow tiene `permissions: contents: write`: un compromiso del repo permite publicar un exe malicioso; sin firma de binarios (`codesign_identity=None` en `main.spec`) |
| Distribución: Release → usuario | S — Spoofing | Un tercero distribuye un exe falso haciéndose pasar por ROGUETHON | Sin firma digital: Windows puede avisar y el usuario no tiene forma criptográfica de verificar (`README.md`, nota de la Opción 1) | `TBD (owner: TBD)`: firmar el ejecutable o publicar checksums en la Release |

## 🚫 Amenazas consideradas y descartadas

- **Repudiation (R):** no hay acciones auditables ni usuarios múltiples; el juego no
  registra eventos de seguridad. No aplica.
- **Red y servidores:** no existe backend ni comunicación en línea; las amenazas
  STRIDE de red no aplican al proceso del juego.

## ❓ Preguntas abiertas

- ¿Firmar el `ROGUETHON.exe` (certificado de firma de código) o al menos publicar el
  sha256 del asset en la nota de la Release? `TBD (owner: TBD)`
- ¿Debe el juego validar la ruta de carga para ignorar `.sav` que no sean del propio
  `game_root()`? `TBD (owner: TBD)`
