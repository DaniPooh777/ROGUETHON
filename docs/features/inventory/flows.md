---
title: Inventario y equipo — flujos
owner: TBD
sources:
  - ui/input_handlers.py
  - systems/actions.py
  - components/inventory.py
  - components/equipment.py
  - entities/entity.py
  - core/game_map.py
verified: 9ee2409
status: current
---

# 🎒 Inventario y equipo — flujos

Tres flujos críticos, uno por operación. Todos se disparan desde el manejador principal
de juego y terminan en un mensaje del `MessageLog`. No hay reintentos: los fallos de
recogida se muestran una vez y el turno no avanza
(`MainGameEventHandler.handle_action` devuelve `False` tras capturar `Impossible`,
`ui/input_handlers.py:794-798`).

## 🎒 Recoger (tecla `G`, con control de capacidad)

```mermaid
sequenceDiagram
    autonumber
    actor P as Jugador
    participant MH as MainGameEventHandler
    participant PA as PickupAction
    participant INV as Inventory
    participant MAP as GameMap.entities
    participant LOG as MessageLog

    P->>MH: tecla G (input_handlers.py:846)
    MH->>PA: perform()
    PA->>PA: buscar Item en (x, y) del actor
    alt no hay ningun Item en la casilla
        PA--xMH: Impossible "No hay nada para recoger."
        MH->>LOG: mensaje en color impossible (794-798)
    else hay un Item
        PA->>INV: add(item)
        INV->>INV: len(items) >= capacity ?
        alt inventario lleno
            INV--xPA: False
            PA--xMH: Impossible "Tu inventario esta lleno."
            MH->>LOG: mensaje en color impossible
        else hay espacio
            INV->>INV: item.parent = inventory; items.append(item)
            PA->>MAP: entities.remove(item)
            PA->>LOG: "Has recogido {item.name}."
        end
    end
```

Notas del flujo, grounded en código:

- El tope de capacidad se comprueba dentro de `Inventory.add`
  (`components/inventory.py:53-55`); `PickupAction` lo convierte en `Impossible`
  (`systems/actions.py:64-65`).
- Solo se recoge **un** ítem por pulsación: `PickupAction.perform` hace `return` tras el
  primero que encuentra en la casilla (`systems/actions.py:62-75`), en el orden de
  iteración de `game_map.items` (`core/game_map.py:81-83`).
- El ítem sigue existiendo al caer del inventario: `Inventory.drop` lo reubica con
  `item.place(x, y, gamemap)`, que lo vuelve a insertar en `entities`
  (`components/inventory.py:69`, `entities/entity.py:87-96`).
- Un actor con capacidad 0 (los enemigos, `entities/factories.py:44`) siempre cae en la
  rama de inventario lleno.

## 🎒 Soltar (tecla `F` → menú → `DropItem`)

```mermaid
sequenceDiagram
    autonumber
    actor P as Jugador
    participant MH as MainGameEventHandler
    participant DH as InventoryDropHandler
    participant DI as DropItem
    participant EQ as Equipment
    participant INV as Inventory
    participant MAP as GameMap
    participant LOG as MessageLog

    P->>MH: tecla F (input_handlers.py:854)
    MH->>DH: abrir menu de inventario
    P->>DH: elegir letra a-z (paginas con , y .)
    DH->>DI: DropItem(player, item)
    DI->>EQ: item_is_equipped(item) ?
    alt item equipado
        DI->>EQ: toggle_equip(item) (desequipa; dos mensajes)
    end
    DI->>INV: drop(item)
    INV->>INV: items.remove(item)
    INV->>MAP: item.place(player.x, player.y, gamemap)
    INV->>LOG: "Has soltado {item.name}."
```

Notas del flujo, grounded en código:

- La ranura de destino de `toggle_equip` la decide `EquipmentType`: `WEAPON` → `weapon`,
  cualquier otro → `armor` (`components/equipment.py:183-190`).
- Al soltar un ítem equipado salen dos mensajes: "Te has quitado …" del desequipado y
  "Has soltado …" (`components/equipment.py:156-166`, `components/inventory.py:73`).
  En cambio, reemplazar el ítem de una ranura ocupada produce dos mensajes de equipo,
  uno por ítem (`components/equipment.py:139-151`).
- El ítem reaparece exactamente en la casilla del jugador
  (`components/inventory.py:69`), no en una libre adyacente: dos ítems pueden solaparse
  en el mismo tile, porque `Item` no bloquea movimiento
  (`entities/factories.py:202-225` no marca `blocks_movement`).

## 🎒 Equipar / desequipar (tecla `I` → menú → `EquipAction`)

```mermaid
sequenceDiagram
    autonumber
    actor P as Jugador
    participant MH as MainGameEventHandler
    participant AH as InventoryActivateHandler
    participant EA as EquipAction
    participant EQ as Equipment
    participant FIG as Fighter
    participant LOG as MessageLog

    P->>MH: tecla I (input_handlers.py:850)
    MH->>AH: abrir menu de inventario
    P->>AH: elegir letra a-z
    alt item es consumible
        AH--xP: delega en consumable.get_action (fuera de esta feature)
    else item es equipable
        AH->>EA: EquipAction(player, item)
        EA->>EQ: toggle_equip(item)
        EQ->>EQ: equipment_type == WEAPON ? slot=weapon : slot=armor
        alt item ya estaba en esa ranura
            EQ->>LOG: "Te has quitado {item.name}."
        else ranura ocupada por otro
            EQ->>LOG: "Te has quitado {anterior.name}."
            EQ->>LOG: "Te has equipado {item.name}."
        else ranura vacia
            EQ->>LOG: "Te has equipado {item.name}."
        end
    else sin consumable ni equippable
        AH--xP: None (el menu se cierra sin accion)
    end
    Note over FIG: defense/power recalculados al vuelo via<br/>Equipment.defense_bonus / power_bonus (fighter.py:103-119)
```

Notas del flujo, grounded en código:

- El efecto en combate es inmediato y perezoso: `Fighter.defense` y `Fighter.power` suman
  los bonos del equipo en cada lectura (`components/fighter.py:69`,
  `components/fighter.py:84`, `components/fighter.py:103-119`); equipar o desequipar no
  recalcula nada, solo cambia las ranuras.
- `EquipAction` no consume turnos de efectos temporales ni de hambre: el turno avanza por
  `EventHandler.handle_action` → `engine.increment_turn()` tras cualquier acción
  devuelta por el menú (`ui/input_handlers.py:162-168`).
- Ruta de fallo posible hoy: solo la del ítem inútil (`None`, sin mensaje, punto 4 de los
  findings de [states](states.md)); no hay ninguna condición que lance `Impossible` en
  equipar/desequipar (`systems/actions.py:126-136`).
