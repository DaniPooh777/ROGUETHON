---
title: Inventario y equipo
owner: TBD
sources:
  - components/inventory.py
  - components/equipment.py
  - components/equippable.py
  - ui/equipment_types.py
  - systems/actions.py
  - ui/input_handlers.py
  - entities/entity.py
  - entities/factories.py
  - core/setup_game.py
  - core/savegame.py
  - components/fighter.py
  - systems/procgen.py
verified: 9ee2409
status: current
---

# 🎒 Inventario y equipo

`inventory` abarca dos capacidades del actor: guardar ítems recogidos del suelo
(`Inventory`, `components/inventory.py:29`) y llevar armadura/arma equipadas que
modifican el combate (`Equipment`, `components/equipment.py:33`). Cubre las cuatro
operaciones visibles para el jugador: **recoger** (tecla `G`), **soltar** (tecla `F`),
**usar/equipar** (tecla `I`, que abre el menú de inventario) y **desequipar** (volver a
elegir el ítem equipado en el mismo menú, `toggle_equip`).

## 👥 Quién lo usa

- `MainGameEventHandler` (`ui/input_handlers.py:789`) — mapea las teclas `G`, `I` y `F`
  a `PickupAction`, `InventoryActivateHandler` e `InventoryDropHandler`
  (`ui/input_handlers.py:844-854`).
- El **jugador** — la fábrica le da un inventario con `capacity=26`
  (`entities/factories.py:29`); al empezar la partida lleva una daga y una armadura de
  cuero ya equipadas (`core/setup_game.py:79-91`).
- Los **enemigos** — la fábrica les da `Inventory(capacity=0)` (por ejemplo
  `entities/factories.py:44`), así que no pueden recoger nada: `Inventory.add` siempre
  devuelve `False` con capacidad 0 (`components/inventory.py:53`). Su IA nunca emite
  acciones de inventario (`components/ai.py` no referencia `Pickup`, `DropItem` ni `Equip`).
- `core/savegame.py` — persiste `Inventory`, `Equipment`, `Equippable` y sus
  subclases en el formato v2 (`core/savegame.py:169-176`).

Casos de uso principales (uno por línea):

- **Recoger**: el jugador pisa el tile de un ítem y pulsa `G`; si hay espacio, el ítem
  pasa del mapa al inventario.
- **Equipar/desequipar**: pulsa `I`, elige un ítem equipable con las letras `a`-`z`;
  si ya estaba equipado se quita, si no se equipa.
- **Soltar**: pulsa `F`, elige un ítem; si estaba equipado primero se desequipa, luego
  vuelve al suelo en la casilla del jugador.

## 🧩 Componentes (C4 nivel 3)

```mermaid
flowchart TB
    subgraph input["Entrada (ui/input_handlers.py)"]
        main["MainGameEventHandler (teclas G, I, F)"]
        menu["InventoryEventHandler (menu paginado a-z)"]
        acth["InventoryActivateHandler"]
        droph["InventoryDropHandler"]
    end
    subgraph actions["Acciones (systems/actions.py)"]
        pickup["PickupAction"]
        drop["DropItem"]
        equip["EquipAction"]
    end
    subgraph comp["Componentes (components/)"]
        inv["Inventory (capacity, items)"]
        eq["Equipment (weapon, armor)"]
        equippable["Equippable / Dagger / Sword / LeatherArmor / ChainMail"]
        etype["EquipmentType (WEAPON, ARMOR)"]
    end
    subgraph effects["Efectos"]
        fighter["Fighter.defense / power"]
        msg["MessageLog"]
        gm["GameMap.entities"]
    end
    subgraph persist["Persistencia"]
        save["core/savegame.py (v2)"]
    end

    main --> pickup
    main --> menu
    menu --> acth
    menu --> droph
    acth --> equip
    droph --> drop
    pickup --> inv
    drop --> eq
    drop --> inv
    equip --> eq
    inv --> gm
    eq --> equippable
    equippable --> etype
    eq --> fighter
    inv --> msg
    eq --> msg
    inv --> save
    eq --> save
```

| Componente | Responsabilidad | Código |
|---|---|---|
| `Inventory` | Guarda la lista `items` con tope `capacity`; `add()` rechaza si está lleno, `drop()` devuelve el ítem al mapa | `components/inventory.py:29-74` |
| `Equipment` | Ranuras `weapon`/`armor`; suma `defense_bonus`/`power_bonus` de lo equipado; equipa, desequipa y alterna | `components/equipment.py:33-193` |
| `Equippable` y subclases | Tipo de equipo y bonificaciones; `Dagger` +2 poder, `Sword` +4 poder, `LeatherArmor` +1 defensa, `ChainMail` +3 defensa | `components/equippable.py:32-87` |
| `EquipmentType` | Enum de ranuras: `WEAPON`, `ARMOR` | `ui/equipment_types.py:6-9` |
| `PickupAction` | Busca un ítem en la casilla del actor y lo pasa al inventario; falla con `Impossible` si no hay ítem o el inventario está lleno | `systems/actions.py:49-76` |
| `DropItem` | Desequipa el ítem si estaba equipado y lo suelta en la casilla del actor | `systems/actions.py:114-123` |
| `EquipAction` | Alterna equipar/desequipar un ítem | `systems/actions.py:126-136` |
| `InventoryEventHandler` | Menú de inventario paginado (10 ítems por página, teclas `,`/`.` para navegar, `a`-`z` para elegir) | `ui/input_handlers.py:414-552` |
| `InventoryActivateHandler` | Usa el ítem elegido: si es consumible delega en `consumable.get_action`; si es equipable devuelve `EquipAction` | `ui/input_handlers.py:554-570` |
| `InventoryDropHandler` | Devuelve `DropItem` para el ítem elegido | `ui/input_handlers.py:574-581` |
| `Fighter` | Lee los bonos del equipo para calcular defensa y poder totales | `components/fighter.py:103-119` |

> Inferred: el diseño de ranuras fijas (`weapon`/`armor`) con un solo ítem por ranura y
> bonos aditivos existe para mantener el cálculo de combate trivial
> (`components/fighter.py:69`, `components/fighter.py:84`); el código no explica el motivo.

## 🧠 Detalle de diseño: identidad compartida

Un ítem equipado **sigue estando en `inventory.items`**: `equip_to_slot` solo asigna la
ranura (`components/equipment.py:137-138`) y no lo saca de la lista. El menú marca los
equipados con "(Equipado)" (`ui/input_handlers.py:490-495`) y el comentario del test de
guardado lo afirma: "el arma y la armadura equipadas son los mismos Item que estan en el
inventario" (`tests/test_savegame.py:137-143`). Consecuencia: el equipo equipado ocupa
capacidad del inventario.

## 🌐 Dependencias externas

- **`tcod`** — la consola y los eventos de teclado que disparan todo el flujo
  (`ui/input_handlers.py:17`, `ui/input_handlers.py:512`).
- **`random` (stdlib)** — no interviene aquí: recoger, soltar, equipar y desequipar son
  deterministas (sin tiradas).

## 🔗 Véase también

- [Arquitectura general](../../arquitectura.md)
- [Glosario](../../glossary.md) (Ítem, Inventario, Equipo, Equipable, Tipo de equipo)
- [procgen](../procgen/README.md) — de dónde aparecen los ítems en el suelo
  (`item_chances` pone espadas desde el piso 4 y cota de malla desde el 6,
  `systems/procgen.py:59-93`).
- [consumables](../consumables/README.md) — la otra rama del menú de uso
  (`InventoryActivateHandler`, `ui/input_handlers.py:559-564`).
- [savegame](../savegame/README.md) — cómo viaja el inventario al disco.

## 📚 Subdocumentos

| Documento | Estado |
|---|---|
| [data.md](data.md) | Existe: ER de `Inventory`/`Equipment`/`Equippable`/`EquipmentType`/`Item` y diccionario de datos. |
| [states.md](states.md) | Existe: ciclo de vida de la ubicación del ítem y ocupación de ranuras de equipo. |
| [flows.md](flows.md) | Existe: recoger (con tope de capacidad), soltar y equipar/desequipar, con rutas de fallo. |
