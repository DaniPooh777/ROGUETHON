---
title: Clasificación de datos
owner: TBD
sources:
  - core/savegame.py
  - core/setup_game.py
  - core/engine.py
verified: 9ee2409
status: current
---

# 🗄️ Clasificación de datos

ROGUETHON es un juego de un solo jugador, sin red y sin cuentas: el código del juego
no contiene llamadas de red (no hay `urllib`, `requests`, `socket` ni `urlopen` en el
repositorio), no hay base de datos y no se almacenan credenciales ni tokens. Los únicos
datos persistentes son los assets del propio juego y el archivo de partida
`savegame.sav`, escrito por `core/savegame.py:save` (657-677) en la ruta
`<game_root>/savegame.sav` (`core/paths.py:21-22`).

Clases usadas: `public` · `internal` · `personal (PII)` · `restricted`
(financiero, credenciales, salud).

## 📋 Inventario de datos

| Dato | Clase | Dónde vive | Quién puede leerlo | Cifrado en reposo / en tránsito | Retención |
|---|---|---|---|---|---|
| Estado de la partida (mapa, entidades, componentes, IA, log de mensajes) | internal | `savegame.sav`, cuerpo LZMA de JSON con tabla de objetos (`core/savegame.py:_body`, 405-408) | Solo quien tenga acceso al archivo del disco del jugador | No / no aplica (no hay red) | Hasta que el jugador guarde de nuevo (sobrescritura atómica, `os.replace`) o borre el archivo |
| Nombre del jugador | personal (PII, voluntario) | Lo pide `get_player_name` (`core/setup_game.py:107`); viaja en el campo `last_player_name` del `Engine` en el `.sav` (esquema `_SCHEMAS["Engine"]`, `core/savegame.py:75-86`); defecto `Link` si se confirma vacío | Solo quien tenga acceso al archivo | No / no aplica | Igual que el `.sav` |
| `last_player_name` del menú | personal (PII, voluntario) | Atributo del `MainMenu` de la sesión (`core/setup_game.py:224-230`) | Proceso del juego en memoria; no se escribe a disco por separado | — | Solo la sesión |
| Flags de debug (`debug_mode`, `debug_god_mode`, `debug_original_stats`) | internal | Atributos del `Engine` (`core/engine.py:61-64`); viajan en el `.sav` porque están en el esquema `_SCHEMAS["Engine"]` (`core/savegame.py:83-85`) | Solo quien tenga acceso al archivo | No / no aplica | Igual que el `.sav` |
| Assets (logo, fondo del menú, tileset, capturas) | public | `assets/images/`, `assets/fonts/` y el README; empaquetados en el exe (`main.spec`, bloque `datas`) | Público en el repositorio y en las Releases | — | Vida del repositorio |
| Contraseñas, tokens, datos financieros o de salud | — | No existen: el juego no los maneja | — | — | — |

## 📝 Notas

- El nombre del jugador es la única entrada personal: lo escribe el propio usuario en
  el prompt del menú (`core/setup_game.py:107`) y solo se usa para el saludo del log
  (`Bienvenido, <nombre>, a una nueva mazmorra.`) y el render. Se guarda porque está en
  el esquema del `Engine` serializado (`core/savegame.py:81`).
- El archivo de partida es local y se guarda sin cifrar: cualquier persona con acceso
  al disco del jugador puede leerlo y editarlo (el JSON es legible tras descomprimir
  LZMA); el checksum detecta corrupción accidental, no ediciones deliberadas (ver
  [modelo de amenazas](threat-model.md)).
- El guardado escribe en la raíz del juego, no en el perfil de usuario; el archivo
  viaja con la carpeta si se copia el juego entero.
- Cargar un `.sav` no ejecuta código (JSON validado, sin `pickle`; ver
  [modelo de amenazas](threat-model.md)).

## 💾 Contenido del `.sav`

El archivo es cabecera + cuerpo (`core/savegame.py:dumps`, 410-418): cabecera
`MAGIC b"RTNSAVE\x00"` + `SAVE_VERSION = 2` (`<I`) + sha256 del cuerpo; cuerpo = JSON
comprimido con LZMA con dos claves, `objects` (tabla) y `root` (id del `Engine`)
(`_engine_to_json`, 313-323).

| Dato en el `.sav` | Clase | Representación v2 | Fuente |
|---|---|---|---|
| Mapa: `tiles` (dtype estructurado `tile_dt`), `visible`, `explored` | internal | bytes crudos numpy en base64 con shape, dtype y orden C/F, validados contra el tamaño del mapa al cargar | `_encode_array`/`_decode_array` (372-390, 600-634), `_validate_maps` (636-647) |
| Entidades: jugador, enemigos, objetos (posición, símbolo, color, nombre) | internal | objetos de la tabla con clases `Entity`/`Actor`/`Item` por nombre y campos exactos | `_SCHEMAS` (74-283), `_encode_object` (325-370) |
| Componentes: `Fighter` (HP, defensa, poder y bonos temporales), `Level`, `Inventory`, `Equipment`, `Hunger`, consumibles y equipables | internal | objetos de la tabla con sus esquemas | `_SCHEMAS` (74-283) |
| IA: clase (`HostileEnemy`, `RangedEnemy`, `ConfusedEnemy`, `MimicAI`, `DragonAI`), `path`, umbrales de miedo, turnos restantes | internal | objetos de la tabla con sus esquemas | `_SCHEMAS` (74-283) |
| Log de mensajes (`plain_text`, `fg`, `count`) | internal | objetos `MessageLog`/`Message` de la tabla | `_SCHEMAS` (74-283) |
| Enums (`RenderOrder`, `EquipmentType`) | internal | `{"$enum": [clase, miembro]}` por nombre | `_ENUMS` (223-226), `_encode_value` (363-384) |
| Identidad compartida y ciclos (slots de `Equipment`, `Inventory.items`, `ai.entity`) | internal | referencias `{"$ref": id}` a la misma entrada de la tabla | `_engine_to_json` (313-323), `_decode_value` (543-597) |
| `context`, `console`, `scheduled_tasks` | — | **No se serializan**: `loads()` deja context/console en None y scheduled_tasks en `[]`; `load()` inyecta el contexto y la consola actuales | docstring del módulo, `_fill_object` (528-541), `load` (684-691) |

```mermaid
erDiagram
    ENGINE ||--o{ MESSAGE : "message_log"
    ENGINE ||--|| ACTOR : "player"
    ENGINE ||--|| GAME_MAP : "game_map"
    ENGINE ||--|| GAME_WORLD : "game_world"
    GAME_WORLD ||--o{ GAME_MAP : "genera pisos"
    ACTOR ||--o| FIGHTER : ""
    ACTOR ||--o| INVENTORY : ""
    ACTOR ||--o| EQUIPMENT : ""
    ACTOR ||--o| LEVEL : ""
    ACTOR ||--o| HUNGER : ""
    ACTOR ||--o| AI : ""
    INVENTORY ||--o{ ITEM : "items"
    EQUIPMENT ||--o| ITEM : "weapon"
    EQUIPMENT ||--o| ITEM : "armor"
    GAME_MAP ||--o{ ENTITY : "entities"
```

## ❓ Preguntas abiertas

- ¿Se quiere mover el guardado al perfil de usuario (por ejemplo
  `%APPDATA%/ROGUETHON`) para separar datos de programa y permitir reinstalar sin
  perder partidas? `TBD (owner: TBD)`
