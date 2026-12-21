---
title: Glosario
owner: TBD
sources:
  - TBD
verified: 9ee2409
status: current
---

# 📖 Glosario

Términos de dominio de ROGUETHON tal como los usa el código. Las rutas apuntan al símbolo que
define cada término.

| Término | Significado | No confundir con | En código |
|---|---|---|---|
| Entidad | Objeto base con posición `(x, y)`, gráfico y nombre; de ella heredan actores e ítems | Componente | `entities/entity.py:38` (`Entity`) |
| Actor | Entidad viva (jugador o enemigo) con `Fighter` y, si es enemigo, una IA | Ítem | `entities/entity.py:113` (`Actor`) |
| Ítem | Entidad recogible, consumible o equipable; puede estar en el mapa o en el inventario | Actor | `entities/entity.py:172` (`Item`) |
| Componente | Pieza enchufable a una entidad (combate, hambre, inventario, IA); apunta a su dueño con `parent` | Entidad | `components/base_component.py`, `components/fighter.py:35`, etc. |
| Piso | Nivel de la mazmorra; `GameWorld.current_floor` avanza al bajar escaleras | Sala | `core/game_map.py:150`, `core/game_map.py:170` (`generate_floor`) |
| Mazmorra / `GameMap` | Mapa de un piso: tiles, actores, ítems, salas y salas visitadas | Mundo | `core/game_map.py:33` |
| Sala | Región generada de la mazmorra; base `BaseRoom` y variantes rectangular, circular, en L y en T | Piso | `systems/procgen.py:206`, `:218`, `:240`, `:300`, `:339` |
| Sala secreta | Sala oculta generada al azar (0–1 desde el piso 1–4, 0–2 desde el piso 5) | Sala normal | `systems/procgen.py:527` (`generate_secret_rooms`) |
| FOV | Campo de visión del jugador; se recalcula tras cada turno | Explorado | `core/engine.py:115` (`update_fov`) |
| Turno | Ciclo: acción del jugador → `on_turn_end()` (Fighter, Hunger) → turnos enemigos → FOV → salas visitadas | Render | `ui/input_handlers.py:790`, `docs/arquitectura.md` §2 |
| Acción imposible | Acción rechazada con `Impossible`: se registra en el log y no consume turno | Error | `core/exceptions.py` (`Impossible`) |
| Salir sin guardar | Excepción `QuitWithoutSaving` para terminar el proceso sin guardar | `SaveError` | `core/exceptions.py` (`QuitWithoutSaving`) |
| Orden de render | Capa de dibujo: cadáver < ítem < actor | — | `ui/render_order.py:10` (`RenderOrder`) |
| Tipo de equipo | Ranuras de equipamiento: arma y armadura | Equipable | `ui/equipment_types.py:6` (`EquipmentType`) |
| Equipable | Componente de un ítem que le da un tipo de equipo y bonificaciones | Equipo | `components/equippable.py:32` |
| Equipo | Componente de un actor con las ranuras ocupadas (arma, armadura) | Equipable | `components/equipment.py:33` |
| Inventario | Componente con la capacidad y la lista de ítems de un actor | Equipo | `components/inventory.py:29` |
| Consumible | Componente de un ítem que aplica un efecto al usarlo (pociones, pergaminos) | Equipable | `components/consumable.py:49` |
| Hambre | Componente del jugador: 1000 puntos máximos, baja 1 por turno y penaliza precisión y poder | Vida | `components/hunger.py:16` |
| Moribundo | Estado de hambre con `current_hunger < 200`; 50 % de fallar y no puede actuar | Muerto | `components/hunger.py:71` |
| Experiencia / Nivel | Componente `Level` con XP, nivel y subida de atributos | Hambre | `components/level.py:22` |
| `Fighter` | Componente de combate: HP, poder, defensa, esquiva y muerte | Nivel | `components/fighter.py:35` |
| IA enemiga | Componentes de comportamiento enemigo: base `BaseAI` y variantes hostil, confundida, a distancia, mimético y dragón | Acción | `components/ai.py:41`, `:170`, `:242`, `:277`, `:349`, `:383` |
| Partida guardada | Archivo `savegame.sav` en la raíz del juego; formato v2 con cabecera `RTNSAVE\0`, versión 2, sha256 y cuerpo LZMA+JSON por tabla de objetos, sin `pickle`; las partidas v1/legacy se rechazan con `SaveError` | Config | `core/savegame.py:54-55`, `core/paths.py:10`, `core/paths.py:29` |
| `SaveError` | Error de lectura/escritura de la partida guardada con mensaje en español | `Impossible` | `core/savegame.py:66` |

## ❓ Preguntas abiertas

- `owner` de cada documento: TBD (owner: TBD).
- El glosario no está atado a un archivo fuente (`sources: TBD`); se mantiene a mano junto con las features.
