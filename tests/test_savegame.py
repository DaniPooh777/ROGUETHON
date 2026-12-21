"""Tests del formato de guardado v2 (core.savegame): JSON + LZMA, sin serializacion binaria.

Comportamiento fijado:
  - el formato v2 preserva todo el estado observable del motor: identidad y ciclos
    (slots de Equipment compartidos con Inventory.items, Actor.ai.entity, GameMap.engine,
    GameWorld.engine, engine.player en el mapa), componentes, IA, consumibles, log,
    tiles/visible/explored, rooms y flags de debug;
  - loads() deja context/console en None y scheduled_tasks en []; load() inyecta
    context/console;
  - las partidas viejas (flujo xz previo al versionado y envoltorio v1) se rechazan con
    los mensajes exactos de S2;
  - cabecera corta, checksum invalido, JSON malformado, tipo desconocido, campo faltante
    o sobrante, id fuera de rango, enum desconocido, shape de tiles invalida y payload
    no-Engine lanzan SaveError;
  - la escritura es atomica: sin .tmp residuales y con el archivo previo intacto si
    falla; archivo de solo lectura se rechaza; ruta inexistente lanza FileNotFoundError;
  - core/savegame.py no menciona pickle en ninguna rama.
"""

import ast
import base64
import hashlib
import json
import lzma
import os
import struct
from pathlib import Path

import numpy as np
import pytest

import core.savegame as savegame
import core.tile_types as tile_types
from components.ai import (
    BaseAI,
    ConfusedEnemy,
    DragonAI,
    HostileEnemy,
    MimicAI,
    RangedEnemy,
)
from components.consumable import (
    ConfusionConsumable,
    DefensiveScrollConsumable,
    FireballDamageConsumable,
    FoodConsumable,
    HealingConsumable,
    ImmunityScrollConsumable,
    InvisibilityScrollConsumable,
    LightningDamageConsumable,
)
from components.equipment import Equipment
from components.equippable import Dagger, LeatherArmor
from components.fighter import Fighter
from components.hunger import Hunger
from components.inventory import Inventory
from components.level import Level
from core.engine import Engine
from core.game_map import GameMap, GameWorld
from entities.entity import Actor, Item
from ui.message_log import Message, MessageLog
from ui.render_order import RenderOrder

# --------------------------------------------------------------------------
# Constructores de prueba
# --------------------------------------------------------------------------


def make_item(name, char="!", color=(0, 255, 255), consumable=None, equippable=None):
    return Item(
        x=1,
        y=1,
        char=char,
        color=color,
        name=name,
        consumable=consumable,
        equippable=equippable,
    )


def make_player(x=5, y=5):
    return Actor(
        x=x,
        y=y,
        char="@",
        color=(255, 255, 255),
        name="Player",
        ai_cls=BaseAI,
        equipment=Equipment(),
        fighter=Fighter(hp=30, base_defense=2, base_power=5),
        inventory=Inventory(capacity=26),
        level=Level(level_up_base=200),
        hunger=Hunger(max_hunger=1000),
    )


def make_actor(name, ai_cls, x, y, hp=10, power=3, xp_given=35):
    return Actor(
        x=x,
        y=y,
        char="g",
        color=(63, 255, 63),
        name=name,
        ai_cls=ai_cls,
        equipment=Equipment(),
        fighter=Fighter(hp=hp, base_defense=0, base_power=power),
        inventory=Inventory(capacity=0),
        level=Level(xp_given=xp_given),
    )


def make_full_engine(size=20):
    """Construye un motor con el grafo completo: ciclos, identidad compartida y efectos."""
    player = make_player()
    engine = Engine(player, None, None)
    game_map = GameMap(engine, size, size, entities=[player])
    engine.game_map = game_map
    engine.game_world = GameWorld(
        engine=engine,
        map_width=size,
        map_height=size,
        max_rooms=30,
        room_min_size=6,
        room_max_size=10,
        current_floor=3,
    )
    player.place(player.x, player.y, game_map)
    game_map.tiles[2:18, 2:18] = tile_types.floor
    game_map.tiles[4, 4] = tile_types.door
    game_map.visible[3, 3] = True
    game_map.explored[3, 3] = True
    game_map.explored[7, 7] = True
    game_map.downstairs_location = (9, 9)
    game_map.rooms = [(2, 2, 8, 8), (10, 10, 14, 14)]
    game_map.visited_rooms = {0, 1}

    # Identidad compartida: el arma y la armadura equipadas son los mismos Item
    # que estan en el inventario.
    dagger = make_item("Daga", char="/", equippable=Dagger())
    armor = make_item("Cuero", char="[", equippable=LeatherArmor())
    for item in (dagger, armor):
        item.parent = player.inventory
        player.inventory.items.append(item)
    player.equipment.weapon = dagger
    player.equipment.armor = armor

    # Consumibles, uno de cada clase, dentro del inventario.
    consumables = [
        make_item("Pocion", consumable=HealingConsumable(amount=8)),
        make_item("Bola de fuego", consumable=FireballDamageConsumable(damage=12, radius=3)),
        make_item("Rayo", consumable=LightningDamageConsumable(damage=20, maximum_range=5)),
        make_item("Confusion", consumable=ConfusionConsumable(number_of_turns=4)),
        make_item("Defensa", consumable=DefensiveScrollConsumable(defense_bonus=3, number_of_turns=6)),
        make_item("Invisibilidad", consumable=InvisibilityScrollConsumable(number_of_turns=5)),
        make_item("Inmunidad", consumable=ImmunityScrollConsumable(number_of_turns=7)),
        make_item("Comida", consumable=FoodConsumable(
            hunger_restore=250, defense_bonus=1, defense_turns=3, power_bonus=1, power_turns=2
        )),
    ]
    for item in consumables:
        item.parent = player.inventory
        player.inventory.items.append(item)

    # Efectos y estadisticas temporales del jugador.
    player.fighter._hp = 22
    player.fighter.defensive_turns = 3
    player.fighter.defense_bonus_turns = 4
    player.fighter.temp_defense_bonus = 2
    player.fighter.temp_power_bonus = 1
    player.fighter.power_bonus_turns = 5
    player.invisibility_turns = 2
    player.hunger.current_hunger = 640
    player.level.current_level = 2
    player.level.current_xp = 120

    # IA hostil con camino y contadores no triviales.
    goblin = make_actor("Goblin", HostileEnemy, x=6, y=6)
    goblin.place(6, 6, game_map)
    goblin.ai.path = [(3, 4), (5, 6)]
    goblin.ai.turns_without_target = 2
    goblin.ai.search_range = 10
    goblin.ai.fear_threshold = 0.5
    goblin.ai.fear_turns = 1

    # IA a distancia.
    archer = make_actor("Arquero", RangedEnemy, x=8, y=3)
    archer.place(8, 3, game_map)
    archer.ai.turns_to_attack = 1
    archer.ai.path = []

    # IA confundida: previous_ai es otra IA del mismo actor (ciclo).
    berserk = make_actor("Berserker", HostileEnemy, x=12, y=12)
    berserk.place(12, 12, game_map)
    previous = HostileEnemy(berserk)
    previous.path = [(11, 11)]
    berserk.ai = ConfusedEnemy(berserk, previous, 4)

    # Mimic despierto y dragon con camino.
    mimic = make_actor("Mimic", MimicAI, x=14, y=5)
    mimic.place(14, 5, game_map)
    mimic.ai.dormant = False
    dragon = make_actor("Dragon", DragonAI, x=15, y=15, hp=60, power=8)
    dragon.place(15, 15, game_map)
    dragon.ai.path = [(7, 7)]

    # Estado del motor.
    engine.turn_count = 42
    engine.last_player_name = "Ada"
    engine.mouse_location = (7, 8)
    engine.debug_mode = True
    engine.debug_god_mode = True
    engine.debug_original_stats = {
        "max_hp": 30,
        "hp": 22,
        "base_defense": 2,
        "base_power": 5,
    }
    engine.message_log.add_message("Bienvenido a la mazmorra.")
    engine.message_log.add_message("Golpeas al Goblin.", (255, 0, 0))
    engine.message_log.add_message("Golpeas al Goblin.", (255, 0, 0))  # count == 2
    engine.schedule_task(3, lambda: None)  # nunca viaja en el guardado
    return engine


# --------------------------------------------------------------------------
# Utilidades de formato
# --------------------------------------------------------------------------


def envelope(version, body):
    """Construye un archivo completo: MAGIC + version + sha256 + cuerpo."""
    return (
        savegame.MAGIC
        + struct.pack("<I", version)
        + hashlib.sha256(body).digest()
        + body
    )


def payload_of(data):
    """Extrae el payload JSON de un archivo v2 valido (blanco de las mutaciones)."""
    body = data[len(savegame.MAGIC) + 4 + 32 :]
    return json.loads(lzma.decompress(body).decode("utf-8"))


def envelope_from_payload(payload):
    body = lzma.compress(
        json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    )
    return envelope(savegame.SAVE_VERSION, body)


def arrays_equal(a, b):
    """Comparacion campo a campo (los arrays estructurados no admiten ==)."""
    return (
        a.dtype == b.dtype
        and a.shape == b.shape
        and all(np.array_equal(a[name], b[name]) for name in a.dtype.names)
    )


def tampered_payload(mutate):
    """Archivo v2 con checksum valido: muta el JSON de una partida real y recalcula el sha256."""
    engine = make_full_engine()
    payload = payload_of(savegame.dumps(engine))
    mutate(payload)
    return envelope_from_payload(payload)


def _ndarray_field(array):
    """Valor del campo $ndarray coherente: bytes base64, shape y dtype del array dado."""
    return {
        "$ndarray": {
            "b64": base64.b64encode(array.tobytes(order="C")).decode("ascii"),
            "shape": list(array.shape),
            "dtype": "tile_dt" if array.dtype == tile_types.tile_dt else "bool",
            "order": "C",
        }
    }


# --------------------------------------------------------------------------
# S4/S5: roundtrip completo del grafo
# --------------------------------------------------------------------------


def test_save_then_load_full_roundtrip(tmp_path):
    engine = make_full_engine()
    context, console = object(), object()
    engine.context = context
    engine.console = console
    path = tmp_path / "savegame-full.sav"

    savegame.save(engine, str(path))
    # El motor conserva sus objetos de contexto y consola tras el guardado.
    assert engine.context is context
    assert engine.console is console

    loaded = savegame.load(str(path), context, console)

    # Identidad y ciclos del grafo.
    assert isinstance(loaded, Engine)
    assert loaded.game_map.engine is loaded
    assert loaded.game_world.engine is loaded
    assert loaded.player in loaded.game_map.entities
    assert loaded.player.parent is loaded.game_map
    assert loaded.player.fighter.parent is loaded.player
    assert loaded.player.inventory.parent is loaded.player
    assert loaded.player.level.parent is loaded.player
    assert loaded.player.equipment.parent is loaded.player
    assert loaded.player.hunger.parent is loaded.player
    assert loaded.player.ai.entity is loaded.player

    # Slots de equipo comparten los mismos Item del inventario.
    weapon = loaded.player.equipment.weapon
    armor = loaded.player.equipment.armor
    assert weapon is not None and armor is not None
    assert weapon in loaded.player.inventory.items
    assert armor in loaded.player.inventory.items
    assert type(weapon.equippable) is Dagger
    assert type(armor.equippable) is LeatherArmor
    assert weapon.equippable.parent is weapon
    assert armor.equippable.parent is armor
    assert weapon.equippable.power_bonus == 2
    assert armor.equippable.defense_bonus == 1

    # Consumibles con sus atributos.
    consumables = {
        type(item.consumable): item.consumable
        for item in loaded.player.inventory.items
        if item.consumable is not None
    }
    assert set(consumables) == {
        HealingConsumable,
        FireballDamageConsumable,
        LightningDamageConsumable,
        ConfusionConsumable,
        DefensiveScrollConsumable,
        InvisibilityScrollConsumable,
        ImmunityScrollConsumable,
        FoodConsumable,
    }
    assert consumables[HealingConsumable].amount == 8
    assert consumables[FireballDamageConsumable].damage == 12
    assert consumables[FireballDamageConsumable].radius == 3
    assert consumables[LightningDamageConsumable].damage == 20
    assert consumables[LightningDamageConsumable].maximum_range == 5
    assert consumables[ConfusionConsumable].number_of_turns == 4
    assert consumables[DefensiveScrollConsumable].defense_bonus == 3
    assert consumables[DefensiveScrollConsumable].number_of_turns == 6
    assert consumables[InvisibilityScrollConsumable].number_of_turns == 5
    assert consumables[ImmunityScrollConsumable].number_of_turns == 7
    assert consumables[FoodConsumable].hunger_restore == 250
    assert consumables[FoodConsumable].defense_bonus == 1
    assert consumables[FoodConsumable].defense_turns == 3
    assert consumables[FoodConsumable].power_bonus == 1
    assert consumables[FoodConsumable].power_turns == 2
    for item in loaded.player.inventory.items:
        assert item.parent is loaded.player.inventory

    # Componentes del jugador.
    fighter = loaded.player.fighter
    assert fighter.max_hp == 30
    assert fighter.hp == 22
    assert fighter.base_defense == 2
    assert fighter.base_power == 5
    assert fighter.defensive_turns == 3
    assert fighter.defense_bonus_turns == 4
    assert fighter.temp_defense_bonus == 2
    assert fighter.temp_power_bonus == 1
    assert fighter.power_bonus_turns == 5
    level = loaded.player.level
    assert (level.current_level, level.current_xp, level.level_up_base, level.level_up_factor) == (2, 120, 200, 150)
    hunger = loaded.player.hunger
    assert (hunger.max_hunger, hunger.current_hunger) == (1000, 640)
    assert loaded.player.invisibility_turns == 2

    # Actores e IA del mapa.
    actors = {
        actor.name: actor
        for actor in loaded.game_map.entities
        if type(actor) is Actor and actor is not loaded.player
    }
    goblin = actors["Goblin"]
    assert type(goblin.ai) is HostileEnemy
    assert goblin.ai.entity is goblin
    assert goblin.ai.path == [(3, 4), (5, 6)]
    assert all(isinstance(step, tuple) for step in goblin.ai.path)
    assert goblin.ai.turns_without_target == 2
    assert goblin.ai.search_range == 10
    assert goblin.ai.fear_threshold == 0.5
    assert goblin.ai.fear_turns == 1
    assert goblin.fighter.parent is goblin

    archer = actors["Arquero"]
    assert type(archer.ai) is RangedEnemy
    assert archer.ai.turns_to_attack == 1

    berserk = actors["Berserker"]
    assert type(berserk.ai) is ConfusedEnemy
    assert berserk.ai.turns_remaining == 4
    assert type(berserk.ai.previous_ai) is HostileEnemy
    assert berserk.ai.previous_ai.entity is berserk
    assert berserk.ai.previous_ai.path == [(11, 11)]

    mimic = actors["Mimic"]
    assert type(mimic.ai) is MimicAI
    assert mimic.ai.dormant is False

    dragon = actors["Dragon"]
    assert type(dragon.ai) is DragonAI
    assert dragon.ai.path == [(7, 7)]

    # Mapa: tiles, visibilidad, exploracion y habitaciones.
    game_map = loaded.game_map
    assert (game_map.width, game_map.height) == (20, 20)
    assert arrays_equal(game_map.tiles, engine.game_map.tiles)
    assert np.array_equal(game_map.visible, engine.game_map.visible)
    assert np.array_equal(game_map.explored, engine.game_map.explored)
    assert game_map.tiles[2, 2]["walkable"]
    assert game_map.tiles[0, 0]["dark"]["ch"] == ord("#")
    assert game_map.tiles[4, 4]["light"]["ch"] == ord("&")
    assert game_map.downstairs_location == (9, 9)
    assert isinstance(game_map.downstairs_location, tuple)
    assert game_map.rooms == [(2, 2, 8, 8), (10, 10, 14, 14)]
    assert all(isinstance(room, tuple) for room in game_map.rooms)
    assert game_map.visited_rooms == {0, 1}
    assert isinstance(game_map.visited_rooms, set)

    game_world = loaded.game_world
    assert (game_world.map_width, game_world.map_height, game_world.current_floor) == (20, 20, 3)
    assert (game_world.max_rooms, game_world.room_min_size, game_world.room_max_size) == (30, 6, 10)

    # Log de mensajes con color y contador apilado.
    messages = loaded.message_log.messages
    assert [m.plain_text for m in messages] == [
        "Bienvenido a la mazmorra.",
        "Golpeas al Goblin.",
    ]
    assert messages[1].count == 2
    assert messages[1].fg == (255, 0, 0)
    assert type(messages[0]) is Message
    assert type(loaded.message_log) is MessageLog

    # Estado general del motor.
    assert loaded.turn_count == 42
    assert loaded.last_player_name == "Ada"
    assert loaded.mouse_location == (7, 8)
    assert isinstance(loaded.mouse_location, tuple)
    assert loaded.debug_mode is True
    assert loaded.debug_god_mode is True
    assert loaded.debug_original_stats == {"max_hp": 30, "hp": 22, "base_defense": 2, "base_power": 5}
    assert loaded.scheduled_tasks == []
    assert loaded.context is context
    assert loaded.console is console

    # RenderOrder preservado por nombre de enum.
    assert loaded.player.render_order is RenderOrder.ACTOR


def test_loads_leaves_context_console_none_and_tasks_empty(tmp_path):
    engine = make_full_engine()
    data = savegame.dumps(engine)

    loaded = savegame.loads(data)

    assert loaded.context is None
    assert loaded.console is None
    assert loaded.scheduled_tasks == []


def test_v2_body_is_lzma_of_compact_json(tmp_path):
    engine = make_full_engine()
    data = savegame.dumps(engine)

    body = data[len(savegame.MAGIC) + 4 + 32 :]
    text = lzma.decompress(body).decode("utf-8")
    payload = json.loads(text)
    assert set(payload) == {"objects", "root"}
    assert isinstance(payload["objects"], list)
    assert isinstance(payload["root"], int)
    # Sin separadores anchos: JSON compacto.
    assert ", " not in text and '": ' not in text


# --------------------------------------------------------------------------
# S2/S5: rechazo de partidas viejas con mensajes exactos
# --------------------------------------------------------------------------


def test_legacy_xz_save_is_rejected_with_the_exact_old_format_message():
    legacy = lzma.compress(b"estado del motor de una partida pre-versionado")

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(legacy)

    assert str(excinfo.value) == (
        "El archivo de partida está en un formato antiguo y ya no se puede cargar."
    )


def test_v1_envelope_is_rejected_with_the_exact_version_message():
    body = lzma.compress(json.dumps({"objects": [], "root": 0}).encode("utf-8"))
    v1 = envelope(1, body)

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(v1)

    assert str(excinfo.value) == (
        f"La partida usa la versión 1, pero este juego soporta la versión {savegame.SAVE_VERSION}."
    )


def test_version_999_is_rejected_naming_both_versions():
    body = lzma.compress(b"{}")
    future = envelope(999, body)

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(future)

    assert str(excinfo.value) == (
        f"La partida usa la versión 999, pero este juego soporta la versión {savegame.SAVE_VERSION}."
    )


def test_corrupted_body_raises_the_exact_checksum_message():
    engine = make_full_engine()
    data = bytearray(savegame.dumps(engine))
    data[len(data) // 2] ^= 0xFF  # Un byte dentro del cuerpo (tras la cabecera de 44).

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(bytes(data))

    assert str(excinfo.value) == "El archivo de partida está corrupto (el checksum no coincide)."


def test_header_shorter_than_the_version_field_raises_the_incomplete_prefix():
    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(savegame.MAGIC + b"\x02")

    assert str(excinfo.value).startswith("El archivo de partida está incompleto o corrupto: ")


def test_header_shorter_than_44_bytes_with_a_valid_version_raises_the_incomplete_prefix():
    # MAGIC + version valida + checksum incompleto: cabe la version, no la cabecera.
    truncated = savegame.MAGIC + struct.pack("<I", savegame.SAVE_VERSION) + b"\x01\x02\x03"

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(truncated)

    assert str(excinfo.value).startswith("El archivo de partida está incompleto o corrupto: ")


def test_truncated_body_beyond_the_header_raises_saveerror():
    engine = make_full_engine()
    data = savegame.dumps(engine)
    assert len(data) > 44

    with pytest.raises(savegame.SaveError):
        savegame.loads(data[: len(data) // 2])


# --------------------------------------------------------------------------
# S3/S5: validacion del payload v2
# --------------------------------------------------------------------------


def test_malformed_json_body_raises_the_decode_error():
    body = lzma.compress(b'{"objects": ["no", "cierra"]')

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope(savegame.SAVE_VERSION, body))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")


def test_unknown_type_raises_the_decode_error():
    engine = make_full_engine()
    payload = payload_of(savegame.dumps(engine))
    payload["objects"][0]["t"] = "Zorp"

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope_from_payload(payload))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")
    assert "Zorp" in str(excinfo.value)


def test_missing_field_raises_the_decode_error():
    engine = make_full_engine()
    payload = payload_of(savegame.dumps(engine))
    fighter = next(o for o in payload["objects"] if o["t"] == "Fighter")
    del fighter["v"]["base_power"]

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope_from_payload(payload))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")
    assert "base_power" in str(excinfo.value)


def test_extra_field_raises_the_decode_error():
    engine = make_full_engine()
    payload = payload_of(savegame.dumps(engine))
    fighter = next(o for o in payload["objects"] if o["t"] == "Fighter")
    fighter["v"]["curado"] = 1

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope_from_payload(payload))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")
    assert "curado" in str(excinfo.value)


def test_out_of_range_reference_id_raises_the_decode_error():
    engine = make_full_engine()
    payload = payload_of(savegame.dumps(engine))
    fighter = next(o for o in payload["objects"] if o["t"] == "Fighter")
    fighter["v"]["parent"] = {"$ref": 9999}

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope_from_payload(payload))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")


def test_unknown_enum_value_raises_the_decode_error():
    engine = make_full_engine()
    payload = payload_of(savegame.dumps(engine))
    actor = next(o for o in payload["objects"] if o["t"] == "Actor")
    actor["v"]["render_order"] = {"$enum": ["RenderOrder", "ZZZ"]}

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope_from_payload(payload))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")


def test_unknown_enum_class_raises_the_decode_error():
    engine = make_full_engine()
    payload = payload_of(savegame.dumps(engine))
    actor = next(o for o in payload["objects"] if o["t"] == "Actor")
    actor["v"]["render_order"] = {"$enum": ["Rareza", "ACTOR"]}

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope_from_payload(payload))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")


def test_payload_whose_root_is_not_an_engine_raises_the_exact_invalid_message():
    engine = make_full_engine()
    payload = payload_of(savegame.dumps(engine))
    fighter_index = next(i for i, o in enumerate(payload["objects"]) if o["t"] == "Fighter")
    payload["root"] = fighter_index

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope_from_payload(payload))

    assert str(excinfo.value) == "El archivo de partida no contiene una partida válida."


def test_root_id_out_of_range_raises_the_decode_error():
    engine = make_full_engine()
    payload = payload_of(savegame.dumps(engine))
    payload["root"] = len(payload["objects"])

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope_from_payload(payload))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")


def test_tiles_with_a_declared_shape_that_differs_from_the_map_raise_the_decode_error():
    # La shape declarada (10, 20) es coherente con sus bytes base64 y distinta de la
    # del mapa (20, 20): la validación de shape contra width/height es la que rechaza.
    engine = make_full_engine()
    payload = payload_of(savegame.dumps(engine))
    game_map = next(o for o in payload["objects"] if o["t"] == "GameMap")
    game_map["v"]["tiles"] = _ndarray_field(np.zeros((10, 20), dtype=tile_types.tile_dt))

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope_from_payload(payload))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")


def test_tiles_with_an_unknown_dtype_raise_the_decode_error():
    engine = make_full_engine()
    payload = payload_of(savegame.dumps(engine))
    game_map = next(o for o in payload["objects"] if o["t"] == "GameMap")
    game_map["v"]["tiles"]["$ndarray"]["dtype"] = "int64"

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope_from_payload(payload))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")


def test_tiles_with_a_truncated_base64_payload_raise_the_decode_error():
    engine = make_full_engine()
    payload = payload_of(savegame.dumps(engine))
    game_map = next(o for o in payload["objects"] if o["t"] == "GameMap")
    b64 = game_map["v"]["tiles"]["$ndarray"]["b64"]
    game_map["v"]["tiles"]["$ndarray"]["b64"] = base64.b64encode(
        base64.b64decode(b64)[:-8]
    ).decode("ascii")

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope_from_payload(payload))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")


def test_top_level_payload_with_extra_field_raises_the_decode_error():
    engine = make_full_engine()
    payload = payload_of(savegame.dumps(engine))
    payload["extra"] = True

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope_from_payload(payload))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")


# --------------------------------------------------------------------------
# S1-S4/S5: endurecimiento del decoder (descompresión acotada, tipos, dtype, grafo)
# --------------------------------------------------------------------------


_EXACT_SIZE_MESSAGE = (
    "El archivo de partida está corrupto (el cuerpo descomprimido excede el tamaño máximo permitido)."
)
_HEADER_LEN = len(savegame.MAGIC) + 4 + 32


def test_lzma_body_decompressing_beyond_the_limit_raises_the_exact_size_message():
    body = lzma.compress(b"\x00" * (savegame.MAX_DECOMPRESSED_BYTES + 1))

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope(savegame.SAVE_VERSION, body))

    assert str(excinfo.value) == _EXACT_SIZE_MESSAGE


def test_truncated_lzma_stream_raises_the_exact_size_message():
    engine = make_full_engine()
    data = savegame.dumps(engine)
    truncated_body = data[_HEADER_LEN:][: (len(data) - _HEADER_LEN) // 2]

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope(savegame.SAVE_VERSION, truncated_body))

    assert str(excinfo.value) == _EXACT_SIZE_MESSAGE


def test_body_decompressing_to_exactly_the_limit_passes_decompression_and_fails_as_json():
    # El límite es inclusivo: un cuerpo que descomprime a exactamente MAX bytes
    # supera la descompresión y falla después como JSON, no por tamaño.
    body = lzma.compress(b"\x00" * savegame.MAX_DECOMPRESSED_BYTES)

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope(savegame.SAVE_VERSION, body))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")
    assert "tamaño máximo" not in str(excinfo.value)


def test_tiles_with_a_bool_dtype_raise_the_decode_error():
    # Shape correcta y dtype booleano: solo la validación de dtype debe rechazarla.
    engine = make_full_engine()
    payload = payload_of(savegame.dumps(engine))
    game_map = next(o for o in payload["objects"] if o["t"] == "GameMap")
    game_map["v"]["tiles"] = _ndarray_field(np.zeros((20, 20), dtype=bool))

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope_from_payload(payload))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")


def test_visible_with_a_tile_dtype_raises_the_decode_error():
    engine = make_full_engine()
    payload = payload_of(savegame.dumps(engine))
    game_map = next(o for o in payload["objects"] if o["t"] == "GameMap")
    game_map["v"]["visible"] = _ndarray_field(np.zeros((20, 20), dtype=tile_types.tile_dt))

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope_from_payload(payload))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")


def test_explored_with_a_tile_dtype_raises_the_decode_error():
    engine = make_full_engine()
    payload = payload_of(savegame.dumps(engine))
    game_map = next(o for o in payload["objects"] if o["t"] == "GameMap")
    game_map["v"]["explored"] = _ndarray_field(np.zeros((20, 20), dtype=tile_types.tile_dt))

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope_from_payload(payload))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")


def test_fighter_max_hp_as_a_string_raises_the_decode_error():
    def mutate(payload):
        fighter = next(o for o in payload["objects"] if o["t"] == "Fighter")
        fighter["v"]["max_hp"] = "30"

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(tampered_payload(mutate))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")
    assert "max_hp" in str(excinfo.value)


def test_fighter_max_hp_as_a_bool_raises_the_decode_error():
    def mutate(payload):
        fighter = next(o for o in payload["objects"] if o["t"] == "Fighter")
        fighter["v"]["max_hp"] = True

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(tampered_payload(mutate))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")
    assert "max_hp" in str(excinfo.value)


def test_fighter_hp_negative_raises_the_decode_error():
    def mutate(payload):
        fighter = next(o for o in payload["objects"] if o["t"] == "Fighter")
        fighter["v"]["_hp"] = -1

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(tampered_payload(mutate))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")
    assert "_hp" in str(excinfo.value)


def test_actor_x_as_a_float_raises_the_decode_error():
    def mutate(payload):
        actor = next(o for o in payload["objects"] if o["t"] == "Actor")
        actor["v"]["x"] = 5.0

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(tampered_payload(mutate))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")
    assert "x" in str(excinfo.value)


def test_actor_x_negative_raises_the_decode_error():
    def mutate(payload):
        actor = next(o for o in payload["objects"] if o["t"] == "Actor")
        actor["v"]["x"] = -1

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(tampered_payload(mutate))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")
    assert "x" in str(excinfo.value)


def test_inventory_negative_capacity_raises_the_decode_error():
    def mutate(payload):
        inventory = next(o for o in payload["objects"] if o["t"] == "Inventory")
        inventory["v"]["capacity"] = -1

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(tampered_payload(mutate))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")
    assert "capacity" in str(excinfo.value)


def test_engine_debug_mode_as_an_int_raises_the_decode_error():
    def mutate(payload):
        engine_entry = payload["objects"][payload["root"]]
        engine_entry["v"]["debug_mode"] = 1

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(tampered_payload(mutate))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")
    assert "debug_mode" in str(excinfo.value)


def test_actor_typed_ref_to_the_wrong_class_raises_the_decode_error():
    def mutate(payload):
        goblin = next(o for o in payload["objects"] if o["t"] == "Actor" and o["v"]["name"] == "Goblin")
        fighter_index = next(i for i, o in enumerate(payload["objects"]) if o["t"] == "Fighter")
        goblin["v"]["ai"] = {"$ref": fighter_index}

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(tampered_payload(mutate))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")
    assert "Fighter" in str(excinfo.value)


def test_engine_player_ref_to_a_non_actor_raises_the_decode_error():
    def mutate(payload):
        item_index = next(i for i, o in enumerate(payload["objects"]) if o["t"] == "Item")
        payload["objects"][payload["root"]]["v"]["player"] = {"$ref": item_index}

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(tampered_payload(mutate))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")
    assert "Item" in str(excinfo.value)


def test_actor_ai_whose_entity_is_another_actor_raises_the_decode_error():
    def mutate(payload):
        goblin = next(o for o in payload["objects"] if o["t"] == "Actor" and o["v"]["name"] == "Goblin")
        archer_ai_index = next(i for i, o in enumerate(payload["objects"]) if o["t"] == "RangedEnemy")
        goblin["v"]["ai"] = {"$ref": archer_ai_index}

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(tampered_payload(mutate))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")


def test_game_map_width_above_the_maximum_dimension_raises_the_decode_error():
    # Arrays reconstruidos con la shape declarada: la violación del límite de
    # dimensión es la única validación que puede rechazar la carga.
    def mutate(payload):
        game_map = next(o for o in payload["objects"] if o["t"] == "GameMap")
        shape = (savegame.MAX_MAP_DIMENSION + 1, 20)
        game_map["v"]["width"] = shape[0]
        game_map["v"]["tiles"] = _ndarray_field(np.zeros(shape, dtype=tile_types.tile_dt))
        game_map["v"]["visible"] = _ndarray_field(np.zeros(shape, dtype=bool))
        game_map["v"]["explored"] = _ndarray_field(np.zeros(shape, dtype=bool))

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(tampered_payload(mutate))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")
    assert "width" in str(excinfo.value)


def test_loads_accepts_optional_states_none_ai_empty_slots_and_no_hunger():
    engine = make_full_engine()
    player = engine.player
    player.ai = None
    player.equipment.weapon = None
    player.equipment.armor = None
    player.inventory.items.clear()
    player.hunger = None

    loaded = savegame.loads(savegame.dumps(engine))

    assert loaded.player.ai is None
    assert loaded.player.equipment.weapon is None
    assert loaded.player.equipment.armor is None
    assert loaded.player.inventory.items == []


# --------------------------------------------------------------------------
# S4/S5: E/S atomica
# --------------------------------------------------------------------------


def test_successful_save_leaves_no_temp_files(tmp_path):
    engine = make_full_engine()
    path = tmp_path / "savegame-clean.sav"

    savegame.save(engine, str(path))

    assert [p.name for p in tmp_path.iterdir()] == [path.name]
    assert path.read_bytes().startswith(savegame.MAGIC)


def test_failed_serialization_keeps_the_old_file_and_leaves_no_temp_files(tmp_path, monkeypatch):
    engine = make_full_engine()
    path = tmp_path / "savegame-atomic.sav"
    path.write_bytes(b"old-bytes")

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(savegame, "_engine_to_json", boom)

    with pytest.raises(RuntimeError):
        savegame.save(engine, str(path))

    assert path.read_bytes() == b"old-bytes"
    assert list(tmp_path.iterdir()) == [path]


def test_failed_serialization_restores_the_original_context_and_console(tmp_path, monkeypatch):
    engine = make_full_engine()
    context, console = object(), object()
    engine.context = context
    engine.console = console

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(savegame, "_engine_to_json", boom)

    with pytest.raises(RuntimeError):
        savegame.save(engine, str(tmp_path / "savegame-restore.sav"))

    assert engine.context is context
    assert engine.console is console


def test_failed_fsync_leaves_no_temp_files_and_keeps_the_old_file(tmp_path, monkeypatch):
    engine = make_full_engine()
    path = tmp_path / "savegame-fsync.sav"
    path.write_bytes(b"old-bytes")

    def boom(*args, **kwargs):
        raise OSError("fsync falla")

    monkeypatch.setattr(savegame.os, "fsync", boom)

    with pytest.raises(OSError):
        savegame.save(engine, str(path))

    assert path.read_bytes() == b"old-bytes"
    assert list(tmp_path.iterdir()) == [path]


def test_failed_replace_leaves_no_temp_files_and_keeps_the_old_file(tmp_path, monkeypatch):
    engine = make_full_engine()
    path = tmp_path / "savegame-replace.sav"
    path.write_bytes(b"old-bytes")

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(savegame.os, "replace", boom)

    with pytest.raises(RuntimeError):
        savegame.save(engine, str(path))

    assert path.read_bytes() == b"old-bytes"
    assert list(tmp_path.iterdir()) == [path]


# geteuid no existe en Windows: alli el test corre y chmod marca el archivo de solo
# lectura, que es exactamente lo que el guard de save() debe rechazar.
@pytest.mark.skipif(
    getattr(os, "geteuid", lambda: 1)() == 0,
    reason="root ignora los permisos de lectura/escritura de los archivos",
)
def test_save_refuses_to_overwrite_a_read_only_file(tmp_path):
    engine = make_full_engine()
    path = tmp_path / "savegame-readonly.sav"

    savegame.save(engine, str(path))
    original = path.read_bytes()
    path.chmod(0o444)

    try:
        with pytest.raises(PermissionError):
            savegame.save(engine, str(path))
    finally:
        path.chmod(0o644)  # Restaura el permiso para que tmp_path se pueda limpiar.

    assert path.read_bytes() == original
    assert [p.name for p in tmp_path.iterdir()] == [path.name]


def test_load_on_a_missing_path_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        savegame.load(str(tmp_path / "nope.sav"), None, None)


# --------------------------------------------------------------------------
# S1/S5: guard anti-serializacion binaria
# --------------------------------------------------------------------------


def test_savegame_module_never_mentions_pickle():
    source = Path(savegame.__file__).read_text(encoding="utf-8")

    assert "pickle" not in source.lower()

    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert not any("pickle" in alias.name.lower() for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            assert "pickle" not in module.lower()
            assert not any("pickle" in alias.name.lower() for alias in node.names)


def test_save_version_is_2_and_magic_is_unchanged():
    assert savegame.SAVE_VERSION == 2
    assert savegame.MAGIC == b"RTNSAVE\x00"

# ------------------------------------------ verifier blockers (S1/S2/S4)


@pytest.mark.parametrize("bad_name", [123, True, None])
def test_entity_name_must_be_a_string_raises_the_decode_error(bad_name):
    """S2: Entity/Actor/Item.name must be a string like every primitive field."""

    def mutate(payload):
        goblin = next(
            o for o in payload["objects"] if o["t"] == "Actor" and o["v"]["name"] == "Goblin"
        )
        goblin["v"]["name"] = bad_name

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(tampered_payload(mutate))
    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")
    assert "name" in str(excinfo.value)


def test_body_decompressing_to_exactly_the_limit_is_accepted():
    """S1 boundary: a body decompressing to exactly MAX_DECOMPRESSED_BYTES loads."""
    engine = make_full_engine()
    raw = json.dumps(
        payload_of(savegame.dumps(engine)), separators=(",", ":"), ensure_ascii=False
    ).encode()
    padded = raw + b" " * (savegame.MAX_DECOMPRESSED_BYTES - len(raw))
    loaded = savegame.loads(envelope(savegame.SAVE_VERSION, lzma.compress(padded)))
    assert loaded.player.name == engine.player.name


def test_game_map_engine_backref_to_non_root_engine_raises_the_decode_error():
    """S4: GameMap.engine must point to the root Engine instance, not a copy."""

    def mutate(payload):
        payload["objects"].append(dict(payload["objects"][payload["root"]]))
        new_id = len(payload["objects"]) - 1
        game_map = next(o for o in payload["objects"] if o["t"] == "GameMap")
        game_map["v"]["engine"] = {"$ref": new_id}

    with pytest.raises(savegame.SaveError):
        savegame.loads(tampered_payload(mutate))


# --------------------------------------------------------------------------
# Advisories v2 (S1-S6): streams concatenados, memlimit, enteros enormes,
# coordenadas acotadas, dimensiones cruzadas y previous_ai propio
# --------------------------------------------------------------------------


def _raw_json_of_engine(engine=None):
    """JSON compacto (bytes) de una partida real: base de los cuerpos compuestos."""
    if engine is None:
        engine = make_full_engine()
    return json.dumps(
        payload_of(savegame.dumps(engine)), separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def test_concatenated_lzma_streams_load_like_the_baseline():
    """S1: un payload partido en dos streams LZMA concatenados se carga entero."""
    raw = _raw_json_of_engine()
    half = len(raw) // 2
    body = lzma.compress(raw[:half]) + lzma.compress(raw[half:])

    loaded = savegame.loads(envelope(savegame.SAVE_VERSION, body))

    assert isinstance(loaded, Engine)
    assert loaded.player.name == "Player"
    assert loaded.game_map.rooms == [(2, 2, 8, 8), (10, 10, 14, 14)]


def test_trailing_bytes_after_a_valid_stream_are_ignored_like_the_baseline():
    """S1: basura final tras un stream valido se ignora (semantica de lzma.decompress)."""
    raw = _raw_json_of_engine()
    body = lzma.compress(raw) + b"basura que no forma un stream lzma"

    loaded = savegame.loads(envelope(savegame.SAVE_VERSION, body))

    assert isinstance(loaded, Engine)


def test_first_invalid_stream_raises_the_decode_prefix():
    """S1: un primer stream invalido produce SaveError con el prefijo de decode."""
    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope(savegame.SAVE_VERSION, b"garbage-not-a-stream"))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")


def test_second_stream_overflowing_the_total_limit_raises_the_exact_size_message():
    """S1: el techo de MAX_DECOMPRESSED_BYTES cubre la suma de todos los streams."""
    half = savegame.MAX_DECOMPRESSED_BYTES // 2 + 1
    body = lzma.compress(b"\x00" * half) + lzma.compress(b"\x00" * half)

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope(savegame.SAVE_VERSION, body))

    assert str(excinfo.value) == _EXACT_SIZE_MESSAGE


def test_concatenated_streams_decompressing_to_exactly_the_limit_pass_decompression():
    """S1: la suma de streams que descomprime exactamente al limite no falla por tamaño."""
    half = savegame.MAX_DECOMPRESSED_BYTES // 2
    body = lzma.compress(b"\x00" * half) + lzma.compress(b"\x00" * half)

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope(savegame.SAVE_VERSION, body))

    assert str(excinfo.value).startswith("No se ha podido decodificar la partida guardada: ")
    assert "tamaño máximo" not in str(excinfo.value)


def test_max_lzma_memlimit_is_64_mib():
    """S2: el limite de memoria de cada LZMADecompressor es 64 MiB."""
    assert savegame.MAX_LZMA_MEMLIMIT == 64 * 1024 * 1024


def test_lzma_memory_limit_rejection_raises_saveerror(monkeypatch):
    """S2: un memlimit insuficiente produce SaveError, nunca la excepcion cruda de lzma."""
    monkeypatch.setattr(savegame, "MAX_LZMA_MEMLIMIT", 1024)
    engine = make_full_engine()

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(savegame.dumps(engine))

    message = str(excinfo.value)
    assert message.startswith("No se ha podido decodificar la partida guardada: ")
    assert "Memory usage limit exceeded" in message


def test_huge_integer_fear_threshold_raises_the_field_error():
    """S3: un entero enorme produce el error de campo, nunca OverflowError crudo."""

    def mutate(payload):
        hostile = next(o for o in payload["objects"] if o["t"] == "HostileEnemy")
        hostile["v"]["fear_threshold"] = 10 ** 400

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(tampered_payload(mutate))

    message = str(excinfo.value)
    assert message.startswith("No se ha podido decodificar la partida guardada: ")
    assert "fear_threshold" in message
    assert "OverflowError" not in message


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("mouse_location", {"$tuple": [savegame.MAX_MAP_DIMENSION + 1, 0]}),
        ("downstairs_location", {"$tuple": [0, savegame.MAX_MAP_DIMENSION + 1]}),
        (
            "rooms",
            [
                {"$tuple": [2, 2, 8, 8]},
                {"$tuple": [10, 10, 14, savegame.MAX_MAP_DIMENSION + 1]},
            ],
        ),
    ],
)
def test_coordinate_fields_above_the_map_dimension_raise_the_field_error(field, value):
    """S4: los componentes de las tuplas de coordenadas no pasan de MAX_MAP_DIMENSION."""

    def mutate(payload):
        if field == "mouse_location":
            payload["objects"][payload["root"]]["v"][field] = value
        else:
            game_map = next(o for o in payload["objects"] if o["t"] == "GameMap")
            game_map["v"][field] = value

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(tampered_payload(mutate))

    message = str(excinfo.value)
    assert message.startswith("No se ha podido decodificar la partida guardada: ")
    assert field in message


def test_coordinates_at_the_map_dimension_limit_are_accepted():
    """S4: el limite MAX_MAP_DIMENSION es inclusivo."""
    engine = make_full_engine()
    limit = savegame.MAX_MAP_DIMENSION
    engine.mouse_location = (limit, limit)
    engine.game_map.downstairs_location = (limit, limit)
    engine.game_map.rooms = [(limit, limit, 0, 0)]

    loaded = savegame.loads(savegame.dumps(engine))

    assert loaded.mouse_location == (limit, limit)
    assert loaded.game_map.downstairs_location == (limit, limit)
    assert loaded.game_map.rooms == [(limit, limit, 0, 0)]


@pytest.mark.parametrize("field", ["map_width", "map_height"])
def test_game_world_dimensions_must_match_the_game_map(field):
    """S5: GameWorld.map_width/map_height deben coincidir con GameMap.width/height."""

    def mutate(payload):
        game_world = next(o for o in payload["objects"] if o["t"] == "GameWorld")
        game_world["v"][field] = 30

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(tampered_payload(mutate))

    message = str(excinfo.value)
    assert message.startswith("No se ha podido decodificar la partida guardada: ")
    assert "no coinciden" in message


def test_confused_enemy_previous_ai_of_another_actor_raises_saveerror():
    """S6: previous_ai debe pertenecer al mismo actor que la IA confundida."""

    def mutate(payload):
        confused = next(o for o in payload["objects"] if o["t"] == "ConfusedEnemy")
        ranged_ai = next(i for i, o in enumerate(payload["objects"]) if o["t"] == "RangedEnemy")
        confused["v"]["previous_ai"] = {"$ref": ranged_ai}

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(tampered_payload(mutate))

    message = str(excinfo.value)
    assert message.startswith("No se ha podido decodificar la partida guardada: ")
    assert "otro actor" in message


def test_confused_enemy_with_none_previous_ai_is_accepted():
    """S6: un ConfusedEnemy con previous_ai None sigue cargando."""
    engine = make_full_engine()
    berserker = next(
        actor for actor in engine.game_map.entities if getattr(actor, "name", None) == "Berserker"
    )
    berserker.ai.previous_ai = None

    loaded = savegame.loads(savegame.dumps(engine))

    loaded_berserker = next(
        actor for actor in loaded.game_map.entities if getattr(actor, "name", None) == "Berserker"
    )
    assert loaded_berserker.ai.previous_ai is None


def test_incomplete_stream_prefix_after_a_valid_stream_is_ignored():
    """R3-001: un prefijo incompleto de cabecera XZ tras un stream válido se ignora."""
    body = lzma.compress(_raw_json_of_engine()) + b"\xfd7zXZ"

    loaded = savegame.loads(envelope(savegame.SAVE_VERSION, body))

    assert isinstance(loaded, Engine)
    assert loaded.player.name == "Player"


def test_too_many_concatenated_streams_raise_saveerror():
    """R4-001: la cantidad de streams concatenados está acotada."""
    body = lzma.compress(_raw_json_of_engine()) + lzma.compress(b"") * savegame.MAX_LZMA_STREAMS

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope(savegame.SAVE_VERSION, body))

    assert "demasiados streams LZMA" in str(excinfo.value)


def test_a_few_empty_concatenated_streams_are_accepted():
    """R4-001: unos pocos streams vacíos concatenados siguen cargando como el baseline."""
    body = lzma.compress(_raw_json_of_engine()) + lzma.compress(b"") * 3

    loaded = savegame.loads(envelope(savegame.SAVE_VERSION, body))

    assert isinstance(loaded, Engine)


def test_second_stream_rejected_by_memlimit_raises_saveerror():
    """S2/S1: un stream posterior rechazado por memlimit da SaveError, no se ignora."""
    small = lzma.compress(
        b"trailing",
        format=lzma.FORMAT_ALONE,
        filters=[{"id": lzma.FILTER_LZMA1, "dict_size": 1 << 16}],
    )
    huge = bytearray(small)
    huge[1:5] = struct.pack("<I", 256 * 1024 * 1024)
    body = lzma.compress(_raw_json_of_engine()) + bytes(huge)

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope(savegame.SAVE_VERSION, body))

    assert "Memory usage limit exceeded" in str(excinfo.value)

def test_truncated_second_stream_raises_the_exact_size_message():
    """S1: un stream posterior truncado a mitad debe dar el SaveError exacto, no ignorarse."""
    raw = _raw_json_of_engine()
    second = lzma.compress(b"EXTRA" * 100)
    body = lzma.compress(raw) + second[: len(second) - 4]

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope(savegame.SAVE_VERSION, body))

    assert str(excinfo.value) == _EXACT_SIZE_MESSAGE

def test_truncated_lzma_alone_second_stream_raises_the_exact_size_message():
    """S1: un stream LZMA1 (FORMAT_ALONE) posterior truncado da el SaveError exacto."""
    raw = _raw_json_of_engine()
    second = lzma.compress(b"EXTRA" * 100, format=lzma.FORMAT_ALONE)
    body = lzma.compress(raw) + second[:-4]

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(envelope(savegame.SAVE_VERSION, body))

    assert str(excinfo.value) == _EXACT_SIZE_MESSAGE
