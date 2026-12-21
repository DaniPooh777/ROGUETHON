---
title: Inventario y equipo — estados
owner: TBD
sources:
  - components/inventory.py
  - components/equipment.py
  - ui/equipment_types.py
  - entities/entity.py
  - systems/actions.py
  - ui/input_handlers.py
verified: 9ee2409
status: current
---

# 🎒 Inventario y equipo — estados

No hay campos `status` con un enum de ciclo de vida; el estado se deduce de dos cosas
legibles en el código: **dónde apunta `Item.parent`** (`GameMap` o `Inventory`) y
**si una ranura de `Equipment` es `None` u ocupa un `Item`**.

## 📍 Ubicación de un ítem

```mermaid
stateDiagram-v2
    [*] --> en_mapa: spawn de la plantilla (Entity.spawn)
    en_mapa --> en_inventario: PickupAction / Inventory.add
    en_inventario --> en_mapa: DropItem / Inventory.drop
    en_inventario --> equipado: Equipment.equip_to_slot
    equipado --> en_inventario: Equipment.unequip_from_slot
    en_mapa --> [*]: (no se destruye; permanece en el mapa)
```

El estado `equipado` **no saca el ítem de la lista** `inventory.items`: equipar solo
asigna la ranura (`components/equipment.py:137-138`), así que `equipado` es una
superposición sobre `en_inventario`, no un destino exclusivo. La identidad compartida
está fijada por el comentario del test de guardado (`tests/test_savegame.py:137-143`).

| Desde | Hasta | Disparador | Guarda | Código |
|---|---|---|---|---|
| en_mapa | en_inventario | tecla `G` → `PickupAction` | `len(items) < capacity` (`components/inventory.py:53`); si no, `Impossible` | `Inventory.add` (`components/inventory.py:45-59`), `PickupAction.perform` (`systems/actions.py:55-76`) |
| en_inventario | en_mapa | tecla `F` → menú → `DropItem` | el ítem está en el inventario (garantizado por el menú) | `Inventory.drop` (`components/inventory.py:61-74`), `DropItem.perform` (`systems/actions.py:117-123`) |
| en_inventario | equipado | tecla `I` → menú → `EquipAction` | el ítem tiene `equippable`; si no, `InventoryActivateHandler` devuelve `None` (`ui/input_handlers.py:559-570`) | `Equipment.toggle_equip` (`components/equipment.py:177-193`) |
| equipado | en_inventario | repetir `I` sobre el ítem equipado | — | `Equipment.unequip_from_slot` (`components/equipment.py:156-174`) |
| equipado (indirecto) | en_mapa | soltar un ítem equipado | — | `DropItem.perform` desequipa primero con `toggle_equip` (`systems/actions.py:119-120`) |

## 🎒 Ocupación de ranuras de `Equipment`

```mermaid
stateDiagram-v2
    state "slot" as s {
        [*] --> vacia: Equipment() / unequip_from_slot
        vacia --> ocupada: equip_to_slot
        ocupada --> vacia: unequip_from_slot
        ocupada --> ocupada: equip_to_slot (reemplaza; desequipa el anterior)
    }
```

| Desde | Hasta | Disparador | Guarda | Código |
|---|---|---|---|---|
| vacia | ocupada | `toggle_equip` de un ítem no equipado | elección de ranura por `EquipmentType`: `WEAPON` → `weapon`, cualquier otro → `armor` (`components/equipment.py:183-190`) | `Equipment.equip_to_slot` (`components/equipment.py:129-154`) |
| ocupada | ocupada | equipar otro ítem en la misma ranura | — | `equip_to_slot` llama a `unequip_from_slot` antes de asignar (`components/equipment.py:139-141`) |
| ocupada | vacia | `toggle_equip` del ítem equipado, o `DropItem` de ese ítem | — | `Equipment.unequip_from_slot` (`components/equipment.py:156-174`) |

## 🔎 Hallazgos

- **Toda transición es determinista y revocable**: no hay estados terminales que
  bloqueen; recoger, soltar, equipar y desequipar se pueden repetir sin coste.
- **El ítem guardado conserva sus coordenadas del mapa.** `Inventory.add` cambia el
  `parent` pero no toca `item.x`/`item.y` (`components/inventory.py:45-59`); las
  coordenadas quedan obsoletas hasta que `Inventory.drop` las reescribe con
  `item.place(...)` (`components/inventory.py:69`). No produce errores hoy porque nada
  consulta la posición de un ítem que no está en `game_map.entities`.
- **Equipar no falla jamás con `Impossible`.** `EquipAction.perform` y
  `DropItem.perform` no pueden fallar en el código actual; no hay guardas de ranura,
  capacidad ni tipo inválido (`systems/actions.py:117-136`). En cambio, el manejador que
  ejecuta las acciones devueltas por el menú de inventario es
  `EventHandler.handle_action` (`ui/input_handlers.py:162-168`), que **no** captura
  `Impossible` (a diferencia de `MainGameEventHandler.handle_action`,
  `ui/input_handlers.py:794-798`): si alguien añadiera una guarda que fallara, la
  excepción subiría al traceback global de `main.py:71-77` en vez de al registro de
  mensajes.
- **Un ítem sin `consumable` ni `equippable` elegido en el menú de uso devuelve `None`**
  (`ui/input_handlers.py:570`): el menú se cierra sin acción y sin mensaje.
- Las letras del menú son `chr(ord("a") + real_index)` con tope implícito de 26 teclas
  (`ui/input_handlers.py:487-489`); la capacidad del jugador (26,
  `entities/factories.py:29`) coincide con el alfabeto, pero nada en `Inventory` impone
  ese tope: una capacidad mayor haría los ítems del índice ≥ 26 inelegibles.
  TBD (owner: TBD) — si el límite debe ser de capacidad o del menú.
