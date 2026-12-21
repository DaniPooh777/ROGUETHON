---
title: Generación procedural — flujos
owner: TBD
sources:
  - systems/procgen.py
  - core/game_map.py
  - core/tile_types.py
  - entities/factories.py
  - entities/entity.py
  - systems/actions.py
verified: 9ee2409
status: current
---

# 🗺️ Generación procedural — flujos

El flujo crítico de la feature es `generate_dungeon`, disparado por `GameWorld.generate_floor`.
Cada diagrama cubre una parte del flujo y una idea: el bucle de salas y túneles, el poblado de
entidades por tablas y las salas secretas. No hay reintentos de nivel de flujo completo: si
`generate_dungeon` termina (siempre termina; los intentos fallidos se descartan en línea), el
mapa queda tal cual devuelto.

## 🔀 Flujo principal: nuevo piso (salas y túneles)

```mermaid
sequenceDiagram
    autonumber
    participant C as Caller
    participant GW as GameWorld.generate_floor
    participant G as generate_dungeon
    participant M as GameMap
    participant E as place_entities

    C->>GW: generate_floor()
    GW->>GW: current_floor += 1
    GW->>G: generate_dungeon(max_rooms=15, min=6, max=10, 80x43)
    G->>M: GameMap(engine, 80, 43, entities=[player])
    Note over M: tiles = np.full(wall)
    loop hasta max_rooms intentos (procgen.py:669)
        G->>G: tipo de sala al azar (rectangular/circular/L/T, 25% cada uno)
        G->>G: tamaño y posición aleatorios
        alt fuera de límites (procgen.py:707-712)
            G-->>G: sala descartada (continue)
        else se superpone con sala existente (procgen.py:714-715)
            G-->>G: sala descartada (continue)
        else sala válida
            G->>M: pintar tiles internos como floor
            alt primera sala
                G->>M: player.place(center)
            else salas posteriores
                G->>G: get_room_connection_point en ambas salas
                G->>G: tunnel_between(start, end, avoid_rooms)
                alt ambas rutas en L cruzan salas prohibidas (procgen.py:518-524)
                    G->>M: ruta por defecto (sin evitar salas) como floor
                else alguna ruta válida
                    G->>M: túnel en L (bresenham) como floor
                end
            end
            G->>E: place_entities(new_room, dungeon, current_floor)
            G->>G: rooms.append(new_room)
        end
    end
    G->>M: dungeon.rooms = [(x1, y1, x2, y2)]
    G->>M: tiles[center_of_last_room] = down_stairs
    G->>M: downstairs_location = center_of_last_room
    G-->>GW: return dungeon
    GW->>C: engine.game_map = dungeon
```

Notas del flujo, grounded en código:

- La sala descartada por límites o solape no consume más que el intento: `max_rooms` cuenta
  intentos, no salas efectivas (`systems/procgen.py:669-721`).
- `tunnel_between` intenta dos esquinas en L (horizontal-primero y vertical-primero) y elige la
  primera que no cruce `avoid_rooms`; si ambas cruzan, cae en la ruta por defecto que sí puede
  atravesarlas (`systems/procgen.py:485-524`).
- Si ninguna de las `max_rooms` salas fuera válida, `center_of_last_room` conserva su valor
  inicial `(0, 0)` y las escaleras se pintarían en la esquina del mapa
  (`systems/procgen.py:667`, `systems/procgen.py:760-766`).

> Inferred: con `max_rooms=15` y salas de 6–10 tiles sobre 80×43, terminar sin ninguna sala
> válida es improbable, pero el código no lo impide ni lo detecta.

## 🔀 Flujo: poblado por tablas de piso (`place_entities`)

```mermaid
sequenceDiagram
    autonumber
    participant G as generate_dungeon
    participant P as place_entities
    participant T as tablas por piso
    participant F as entity_factories
    participant M as GameMap

    G->>P: place_entities(room, dungeon, floor_number)
    P->>T: get_max_value_for_floor(max_monsters_by_floor, floor)
    P->>P: number_of_monsters = randint(0, max)
    P->>T: get_max_value_for_floor(max_items_by_floor, floor)
    P->>P: number_of_items = randint(0, max)
    P->>P: number_of_food = randint(1, 2)
    P->>T: get_entities_at_random(enemy_chances, ...)
    P->>T: get_entities_at_random(item_chances, ...)
    P->>T: get_entities_at_random(food_chances, ...)
    T-->>P: listas de plantillas (clones no; referencias)
    loop cada plantilla de monsters + items (procgen.py:434-448)
        alt es dragon y ya existe un Dragon en el piso (procgen.py:435-439)
            P-->>P: plantilla descartada (continue)
        else intentar hasta 10 veces (procgen.py:440-448)
            P->>P: tile al azar dentro de la sala
            alt tile fuera de límites u ocupado por otra entidad
                P-->>P: reintento (hasta 10)
            else tile libre
                P->>M: entity.spawn(dungeon, x, y)
                M->>F: copy.deepcopy(plantilla) añadida a dungeon.entities
            end
        end
    end
```

Rutas de fallo del poblado:

- **Sin plantillas para el piso**: si ninguna entrada de la tabla aplica (`key <= floor` sin
  coincidencias), `get_entities_at_random` devuelve `[]` y no se coloca nada
  (`systems/procgen.py:185-190`). En el piso 0, todas las tablas tienen mínimo 1, así que no
  aparece ninguna entidad (`tests/test_procgen.py:408` lo fija como invariante).
- **Sin espacio libre**: si tras 10 intentos aleatorios no aparece un tile libre, la entidad
  simplemente no se coloca; no hay reintento posterior ni registro del fallo
  (`systems/procgen.py:440-448`).
- **Límite del dragón**: `place_entities` compara por nombre (`e.name == "Dragon"`) contra todas
  las entidades ya presentes en el mapa (`systems/procgen.py:435-439`).

> Inferred: la plantilla `mimic` (char `?`) y el pergamino en el centro de las salas secretas
> sugieren recompensas con trampa/recompensa, pero el código no documenta la intención.

## 🔀 Flujo: salas secretas (`generate_secret_rooms`)

```mermaid
sequenceDiagram
    autonumber
    participant G as generate_dungeon
    participant S as generate_secret_rooms
    participant M as GameMap
    participant F as entity_factories

    G->>S: generate_secret_rooms(dungeon, rooms, num_secrets, width=6, height=6)
    Note over S: floors 1-4: num_secrets = randint(0, 1); floors 5+: randint(0, 2) (procgen.py:750-751)
    loop por cada secreta solicitada (procgen.py:535-617)
        loop hasta 10 intentos (procgen.py:537)
            S->>S: parent_room al azar + dirección N/S/E/W al azar
            alt rango de posición inválido (x1_start > x1_end)
                S-->>S: intento fallido (attempts += 1)
            else fuera de límites del mapa (procgen.py:579-581)
                S-->>S: intento fallido
            else solapa una sala existente (procgen.py:586-587)
                S-->>S: intento fallido
            else solapa pasillos (tiles ya floor) (procgen.py:592-598)
                S-->>S: intento fallido
            else posición válida
                S->>M: tiles del interior = floor
                S->>F: invisibility_scroll o immunity_scroll al azar
                F->>M: spawn en el centro de la sala
                S->>S: connect_secret_room(parent, secret, direction)
                S->>M: túnel hasta la secreta + tile door en la boca (procgen.py:645-650)
            end
        end
        Note over S: tras 10 intentos fallidos la secreta se omite silenciosamente
    end
```

Detalles grounded:

- `connect_secret_room` deja una pared de separación entre la sala principal y la secreta
  (el túnel va desde la boca hasta el borde interior de la secreta) y marca la boca con
  `tile_types.door`, que es caminable pero no transparente (`systems/procgen.py:621-650`,
  `core/tile_types.py:68-75`).
- La secreta se añade a `rooms`, así que las siguientes la ven en su test de solape; el bucle
  principal de salas ya terminó cuando se generan
  (`systems/procgen.py:602`, `systems/procgen.py:753-757`).
- Si `num_secrets` sorteado es 0, no se invoca nada: los pisos pueden no tener secretas
  (`systems/procgen.py:751-754`).

## 🔎 Hallazgos

- **Colocación silenciosamente fallida**: una entidad que no consigue tile libre en 10 intentos
  desaparece sin aviso ni contadores (`systems/procgen.py:440-448`); lo mismo ocurre con una
  secreta tras 10 intentos (`systems/procgen.py:537-617`). Si se quisieran garantizar mínimos
  de población, haría falta una política de reintento o de registro.
- **El túnel de emergencia puede cruzar salas**: `tunnel_between` cae en la ruta sin evitar
  salas cuando ambas esquinas chocan (`systems/procgen.py:518-524`); el resultado es jugable
  pero puede atravesar una habitación que la llamada quería evitar.
- **Escaleras si no hay salas**: `center_of_last_room` inicializado a `(0, 0)` coloca las
  escaleras en la esquina del mapa si ninguna sala resultó válida
  (`systems/procgen.py:667`, `760-766`).
- **Escaleras sobre un tile que no era suelo**: las escaleras se pintan sobre el centro de la
  última sala sin verificar que ese tile sea `floor` (`systems/procgen.py:760-766`). Para
  `RectangularRoom` el centro siempre es interior (`systems/procgen.py:225-231`), y para
  `CircularRoom` lo es por construcción (`is_floor` con radios internos acotados a ≥ 1,
  `systems/procgen.py:276-287`); en `LShapedRoom` y `TShapedRoom` el centro pertenece a la barra
  o al tallo salvo una combinación: **orientación `NW` en la sala en L**, cuyo centro queda
  fuera de sus tiles internos (verificado con un script ad hoc sobre las clases del módulo).
  El tile resultante es `down_stairs` (caminable) con vecinos de suelo, así que sigue accesible,
  pero el mapa dibuja un `>` sobre lo que visualmente era pared (`core/tile_types.py:60-66`).

## ❓ Preguntas abiertas

- ¿Existe un límite superior documentado de densidad de entidades por tile que la colocación
  respete más allá del chequeo `e.x == x and e.y == y`? `TBD (owner: TBD)`
- ¿Se desea registrar (log/mensaje) las colocaciones y secretas fallidas? `TBD (owner: TBD)`
