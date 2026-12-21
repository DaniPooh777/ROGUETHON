---
title: Interfaz y controles — modelo de datos
owner: TBD
sources:
  - ui/message_log.py
  - ui/render_order.py
  - ui/equipment_types.py
  - ui/colors.py
  - core/engine.py
  - main.py
  - core/setup_game.py
verified: 9ee2409
status: current
---

# ⌨️ Interfaz y controles — modelo de datos

```mermaid
erDiagram
    MESSAGE_LOG ||--o{ MESSAGE : contiene
    MESSAGE_LOG {
        list messages "de Message, orden de llegada"
    }
    MESSAGE {
        string plain_text "texto normalizado"
        int3 fg "RGB"
        int count "veces apilado, inicia en 1"
    }
    RENDER_ORDER ||--o{ ENTITY : clasifica
    RENDER_ORDER {
        int CORPSE "1"
        int ITEM "2"
        int ACTOR "3"
    }
    EQUIPMENT_TYPE ||--o{ EQUIPPABLE : clasifica
    EQUIPMENT_TYPE {
        int WEAPON "1"
        int ARMOR "2"
    }
```

> Inferred: los valores numéricos de los enums vienen de `Enum.auto()`
> (`ui/render_order.py:8`, `ui/equipment_types.py:8-9`); el orden de asignación
> es el de declaración, y `GameMap.render` ordena por `render_order.value`
> (`core/game_map.py:130`), así que solo el orden relativo importa, no el número.

## 📋 Diccionario de datos

| Entity.field | Type | Meaning | Valid values | Units / precision | Written by |
|---|---|---|---|---|---|
| `Message.plain_text` | `str` | Texto del mensaje, normalizado sin tildes ni ñ | texto libre | — | `MessageLog.add_message` (`ui/message_log.py:67-78`) |
| `Message.fg` | `tuple[int, int, int]` | Color RGB del texto | colores de `ui/colors.py` u otros RGB | 0-255 por canal | `MessageLog.add_message` |
| `Message.count` | `int` | Cuántas veces consecutivas se repitió el mensaje | ≥ 1 | — | `MessageLog.add_message` (`ui/message_log.py:85-86`) |
| `Message.full_text` | `str` (propiedad) | `plain_text` + `(xN)` si `count > 1` | derivado | — | `Message.full_text` (`ui/message_log.py:45-51`) |
| `MessageLog.messages` | `list[Message]` | Historial completo en orden de llegada | sin límite de tamaño | — | `MessageLog.add_message` (`ui/message_log.py:54-55`) |
| `RenderOrder.<miembro>` | `Enum` | Capa Z de dibujado de una entidad | `CORPSE`, `ITEM`, `ACTOR` | — | fábricas y clases de entidades (`entities/entity.py:54`) |
| `EquipmentType.<miembro>` | `Enum` | Tipo de equipo para el slot correspondiente | `WEAPON`, `ARMOR` | — | fábricas de objetos (`entities/factories.py`) |

La normalización del texto (`á→a`, `ñ→n`, etc., `ui/message_log.py:67-78`) aplica
a **todo** mensaje que entra al log; el texto original no se conserva. Los
mensajes idénticos consecutivos se apilan incrementando `count` si `stack=True`
(valor por defecto, `ui/message_log.py:57-60`, `65-66`).

## 🖥️ Constantes de pantalla y render

| Constante | Valor | Significado | Código |
|---|---|---|---|
| `screen_width` / `screen_height` | 80 / 50 | Tamaño de la ventana y de la consola raíz | `main.py:42-43`, `50`, `56` |
| `map_width` / `map_height` | 80 / 43 | Tamaño del mapa de cada piso | `core/setup_game.py:54-55` |
| Región del log de mensajes | x=21, y=45, w=34, h=5 | Franja inferior donde se dibujan los mensajes | `core/engine.py:131-133` |
| Barra de HP | y=45, ancho 20 | Vida del jugador | `systems/rendering.py:71-93` |
| Barra de XP | y=46, ancho 20 | Progreso al siguiente nivel | `systems/rendering.py:95-115` |
| Piso actual | (0, 48) | Texto ` Piso: N` | `systems/rendering.py:117-128`, `core/engine.py:140-145` |
| Panel de estados | x=55, y=44, 24x5 | Efectos activos y hambre | `systems/rendering.py:131-180` |
| Nombres bajo el cursor | x=55, y=49 | Lista de entidades en el tile del ratón | `systems/rendering.py:55-68`, `core/engine.py:148-151` |
| Cuota de ítems por página | `ITEMS_PER_PAGE = 10` | Paginación del inventario | `ui/input_handlers.py:419` |

## 🎨 Paleta de colores (`ui/colors.py`)

Colores básicos:

| Nombre | RGB | Uso |
|---|---|---|
| `white` | (255, 255, 255) | Default de mensajes, texto de menús y barras |
| `black` | (0, 0, 0) | Fondos de marcos y popups |
| `red` | (255, 0, 0) | Marco del área de ataque en área (`ui/input_handlers.py:704`) |

Acciones, efectos y muertes (`ui/colors.py:8-20`): `player_atk` (gris claro),
`enemy_atk` (rosado claro), `needs_target` (cian), `status_effect_applied`
(verde claro), `descend` (violeta), `invisibility_applied` (azul), `player_die`
(rojo), `enemy_die` (naranja).

Errores y avisos (`ui/colors.py:23-26`): `invalid` (amarillo), `impossible`
(gris — usado por `MainGameEventHandler.handle_action` para atrapar
`exceptions.Impossible`, `ui/input_handlers.py:797-799`, y por la tecla `e`
fuera de escaleras, `ui/input_handlers.py:867-870`), `error` (rojo — tracebacks
en el loop principal, `main.py:104-107`).

Textos y barras (`ui/colors.py:29-35`): `welcome_text` (azul), `health_recovered`
(verde), `bar_text` (= `white`), `bar_filled` (verde oscuro), `bar_empty`
(rojo oscuro). Menús (`ui/colors.py:38-39`): `menu_title` (amarillo claro),
`menu_text` (= `white`).

> Inferred: los colores de leyenda, panel de estados y hambre están repetidos
> como literales RGB dentro de `core/setup_game.py:387-420` y
> `systems/rendering.py:139-148` en lugar de usar `ui/colors.py`; es deuda de
> centralización, no falta de valor.

## 🗄️ Retención y persistencia

`MessageLog` vive dentro de `Engine` (`core/engine.py:50-52`) y se serializa con
la partida en el formato v2 (ver [savegame](../savegame/README.md)); no hay
recorte de historial ni límite de tamaño en el código. `RenderOrder` y
`EquipmentType` están registrados como enums serializables en
`core.savegame._ENUMS` (`core/savegame.py:223-226`).

## ❓ Preguntas abiertas

- No hay límite de memoria para `MessageLog.messages`: una partida larga puede
  acumular miles de mensajes y el guardado crece con ella. TBD (owner: TBD).
