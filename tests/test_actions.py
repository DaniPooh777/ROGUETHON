"""Characterization tests for systems/actions.py.

These tests pin the *current* observable behavior of turn actions through the
public interface (Action.perform), using the real Engine/GameMap/components and
a tcod context stub (Engine is constructed with context=None, console=None, so
no tcod display is ever initialized).

Known bugs intentionally NOT pinned here (they get fixed in the next phase):
  - core/engine.py increment_turn is never called in normal play, so no test
    asserts turn_count advancement from an action.
  - core/exceptions.py PlayerDied is never raised, so no test asserts it.
  - components/fighter.py die() grants xp to engine.player.level even when the
    dying actor is the player; only enemy deaths are exercised here.
"""

import random

import pytest

import core.exceptions as exceptions
import core.tile_types as tile_types
from components.ai import BaseAI
from components.consumable import FoodConsumable
from components.equipment import Equipment
from components.fighter import Fighter
from components.hunger import Hunger
from components.inventory import Inventory
from components.level import Level
from core.engine import Engine
from core.game_map import GameMap
from entities import factories as entity_factories
from entities.entity import Actor, Entity, Item
from systems.actions import (
    BumpAction,
    DropItem,
    EquipAction,
    ItemAction,
    MeleeAction,
    MovementAction,
    PickupAction,
    TakeStairsAction,
    WaitAction,
)
from ui import colors as color


def make_actor(
    x,
    y,
    *,
    name="Actor",
    hp=10,
    defense=0,
    power=2,
    capacity=0,
    hunger=None,
    xp_given=0,
    level_up_base=0,
):
    """Build a real Actor wired to real components (no map yet)."""
    return Actor(
        x=x,
        y=y,
        name=name,
        ai_cls=BaseAI,
        equipment=Equipment(),
        fighter=Fighter(hp=hp, base_defense=defense, base_power=power),
        inventory=Inventory(capacity=capacity),
        level=Level(xp_given=xp_given, level_up_base=level_up_base),
        hunger=hunger,
    )


class FakeGameWorld:
    """Minimal stand-in for GameWorld that only records generate_floor calls."""

    def __init__(self):
        self.generate_floor_calls = 0

    def generate_floor(self):
        self.generate_floor_calls += 1


def make_world(*entities, size=20):
    """Real Engine + real GameMap with a rectangular floor room at its center.

    Engine is constructed with context=None and console=None: those two
    arguments are stubbed because no tcod display/context is needed by the
    code paths under test (documented tcod-context stub).
    """
    first = entities[0] if entities else None
    engine = Engine(first, None, None)
    game_map = GameMap(engine, size, size, entities=entities)
    engine.game_map = game_map
    # Wire parent links the same way the game does when placing entities.
    for e in entities:
        e.place(e.x, e.y, game_map)
    # Carve a walkable floor room so movement/attacks have valid tiles.
    game_map.tiles[2:18, 2:18] = tile_types.floor
    return engine, game_map


def put_in_inventory(actor, item):
    item.parent = actor.inventory
    actor.inventory.items.append(item)


# ---------------------------------------------------------------------------
# MovementAction
# ---------------------------------------------------------------------------


def test_movement_into_free_tile_moves_entity():
    player = make_actor(5, 5, name="Player")
    engine, _ = make_world(player)

    MovementAction(player, 1, 0).perform()

    assert (player.x, player.y) == (6, 5)
    assert engine.message_log.messages == []  # silent move, no message


def test_movement_into_wall_does_not_move_and_logs_impossible_message():
    player = make_actor(2, 5, name="Player")  # x=1 is outside the carved room
    engine, _ = make_world(player)

    MovementAction(player, -1, 0).perform()  # (1,5) is still wall

    assert (player.x, player.y) == (2, 5)
    messages = engine.message_log.messages
    assert len(messages) == 1
    assert messages[0].plain_text == "Esto es una pared."
    assert messages[0].fg == color.impossible


def test_movement_out_of_bounds_does_not_move_and_logs_impossible_message():
    player = make_actor(0, 0, name="Player")
    engine, _ = make_world(player)

    MovementAction(player, -1, 0).perform()  # (-1, 0) is out of bounds

    assert (player.x, player.y) == (0, 0)
    messages = engine.message_log.messages
    assert len(messages) == 1
    assert messages[0].plain_text == "Esto es una pared."
    assert messages[0].fg == color.impossible


def test_movement_into_blocking_entity_is_silently_ignored():
    player = make_actor(5, 5, name="Player")
    blocker = Entity(x=6, y=5, name="Roca", blocks_movement=True)
    engine, game_map = make_world(player, blocker)
    assert game_map.tiles["walkable"][6, 5]  # tile itself is walkable

    MovementAction(player, 1, 0).perform()

    assert (player.x, player.y) == (5, 5)
    assert engine.message_log.messages == []  # no message for entity blocks


def test_movement_onto_item_tile_moves_entity():
    player = make_actor(5, 5, name="Player")
    potion = Item(x=6, y=5, name="Pocion de salud")
    engine, game_map = make_world(player, potion)

    MovementAction(player, 1, 0).perform()

    assert (player.x, player.y) == (6, 5)


# ---------------------------------------------------------------------------
# MeleeAction
# ---------------------------------------------------------------------------


def test_melee_without_target_raises_impossible_with_exact_message():
    player = make_actor(5, 5, name="Player")
    engine, _ = make_world(player)

    with pytest.raises(exceptions.Impossible) as excinfo:
        MeleeAction(player, 1, 0).perform()

    assert str(excinfo.value) == "Nada a lo que atacar."
    assert engine.message_log.messages == []


def test_melee_hit_deals_power_minus_defense_and_logs_message():
    random.seed(42)
    player = make_actor(5, 5, name="Player", power=3)
    engine, game_map = make_world(player)
    rata = entity_factories.rata.spawn(game_map, 6, 5)

    MeleeAction(player, 1, 0).perform()

    assert rata.fighter.hp == 5 - (3 - 0)  # power - defense
    messages = engine.message_log.messages
    assert messages[0].plain_text == "Player ataca a Rata. Hace 3 puntos de dano."
    assert messages[0].fg == color.player_atk
    assert rata.fighter.hp > 0  # not dead yet


def test_melee_from_enemy_uses_enemy_attack_color():
    random.seed(42)
    player = make_actor(5, 5, name="Player", hp=30, defense=1)
    engine, game_map = make_world(player)
    rata = entity_factories.rata.spawn(game_map, 6, 5)

    MeleeAction(rata, -1, 0).perform()

    assert player.fighter.hp == 30 - (2 - 1)  # rata power 2 - player defense 1
    messages = engine.message_log.messages
    assert messages[0].plain_text == "Rata ataca a Player. Hace 1 puntos de dano."
    assert messages[0].fg == color.enemy_atk


def test_melee_with_zero_damage_deals_exactly_one_point():
    random.seed(42)
    player = make_actor(5, 5, name="Player", power=2)
    engine, game_map = make_world(player)
    tank = make_actor(6, 5, name="Tanque", hp=10, defense=5)
    game_map.entities.add(tank)

    MeleeAction(player, 1, 0).perform()

    assert tank.fighter.hp == 9  # damage <= 0 collapses to 1 point of damage
    messages = engine.message_log.messages
    assert messages[0].plain_text == "Player ataca a Tanque. Hace 1 punto de dano."


def test_melee_kills_target_grants_xp_to_player_and_turns_it_into_corpse():
    random.seed(42)
    player = make_actor(5, 5, name="Player", power=2, level_up_base=200)
    engine, game_map = make_world(player)
    rata = entity_factories.rata.spawn(game_map, 6, 5)  # hp 5 -> three hits of 2

    for _ in range(3):
        MeleeAction(player, 1, 0).perform()

    assert rata.fighter.hp == 0
    assert rata.char == "%"
    assert rata.color == (191, 0, 0)
    assert rata.blocks_movement is False
    assert rata.ai is None
    assert rata.is_alive is False
    assert rata not in list(game_map.actors)
    # Player received the dead enemy's xp_given (normal behavior for enemy death).
    assert player.level.current_xp == 15
    messages = engine.message_log.messages
    plain = [m.plain_text for m in messages]
    assert plain[0] == "Player ataca a Rata. Hace 2 puntos de dano."
    assert messages[0].count == 3  # identical consecutive messages stack
    assert "Rata esta muerto" in plain
    assert plain[-1] == "Has ganado 15 puntos de experiencia."


def test_melee_miss_when_hunger_reduces_hit_chance():
    # Moribund attacker -> hit_chance 50; seed(19) makes the first roll 87 > 50.
    random.seed(19)
    attacker = make_actor(
        5, 5, name="Goblin", power=4, hunger=Hunger(max_hunger=1000)
    )
    attacker.hunger.current_hunger = 100  # -> state "moribund", hit_chance 50
    engine, game_map = make_world(attacker)
    target = make_actor(6, 5, name="Player", hp=10, defense=0)
    game_map.entities.add(target)

    MeleeAction(attacker, 1, 0).perform()

    assert target.fighter.hp == 10  # miss: no damage at all
    messages = engine.message_log.messages
    assert len(messages) == 1
    assert messages[0].plain_text == "Goblin ataca a Player. Falla el ataque."


def test_melee_hunger_weak_state_reduces_power():
    # Weak attacker -> power int(4 * 0.75) = 3 and hit_chance 75; seed(3) roll 31 <= 75.
    random.seed(3)
    attacker = make_actor(
        5, 5, name="Troll", power=4, hunger=Hunger(max_hunger=1000)
    )
    attacker.hunger.current_hunger = 300  # -> state "weak"
    engine, game_map = make_world(attacker)
    target = make_actor(6, 5, name="Player", hp=10, defense=0)
    game_map.entities.add(target)

    MeleeAction(attacker, 1, 0).perform()

    assert target.fighter.hp == 10 - 3  # int(power * 0.75) applied
    messages = engine.message_log.messages
    assert messages[0].plain_text == "Troll ataca a Player. Hace 3 puntos de dano."


# ---------------------------------------------------------------------------
# BumpAction dispatch
# ---------------------------------------------------------------------------


def test_bump_into_actor_performs_melee_attack():
    random.seed(42)
    player = make_actor(5, 5, name="Player", power=3)
    engine, game_map = make_world(player)
    rata = entity_factories.rata.spawn(game_map, 6, 5)

    BumpAction(player, 1, 0).perform()

    assert rata.fighter.hp == 5 - 3  # melee happened, not a move
    assert (player.x, player.y) == (5, 5)  # attacker did not move


def test_bump_into_free_tile_performs_movement():
    player = make_actor(5, 5, name="Player")
    engine, _ = make_world(player)

    BumpAction(player, 1, 0).perform()

    assert (player.x, player.y) == (6, 5)
    assert engine.message_log.messages == []  # movement, not an attack


# ---------------------------------------------------------------------------
# PickupAction
# ---------------------------------------------------------------------------


def test_pickup_adds_item_to_inventory_and_removes_it_from_map():
    player = make_actor(5, 5, name="Player", capacity=10)
    engine, game_map = make_world(player)
    potion = entity_factories.health_potion.spawn(game_map, 5, 5)

    PickupAction(player).perform()

    assert potion not in game_map.entities
    assert potion.parent is player.inventory
    assert player.inventory.items == [potion]
    messages = engine.message_log.messages
    assert len(messages) == 1
    assert messages[0].plain_text == "Has recogido Pocion de salud."


def test_pickup_with_no_item_at_location_raises_impossible():
    player = make_actor(5, 5, name="Player", capacity=10)
    engine, _ = make_world(player)

    with pytest.raises(exceptions.Impossible) as excinfo:
        PickupAction(player).perform()

    assert str(excinfo.value) == "No hay nada para recoger."
    assert player.inventory.items == []
    assert engine.message_log.messages == []  # nothing was logged


def test_pickup_with_full_inventory_raises_impossible_and_keeps_item_on_map():
    player = make_actor(5, 5, name="Player", capacity=1)
    engine, game_map = make_world(player)
    filler = Item(x=0, y=0, name="Rocoso")
    put_in_inventory(player, filler)
    potion = entity_factories.health_potion.spawn(game_map, 5, 5)

    with pytest.raises(exceptions.Impossible) as excinfo:
        PickupAction(player).perform()

    assert str(excinfo.value) == "Tu inventario esta lleno."
    assert potion in game_map.entities  # item stayed on the map
    assert potion.parent is game_map
    assert player.inventory.items == [filler]  # inventory unchanged
    assert engine.message_log.messages == []


# ---------------------------------------------------------------------------
# DropItem
# ---------------------------------------------------------------------------


def test_drop_item_removes_it_from_inventory_and_places_it_on_map():
    player = make_actor(5, 5, name="Player", capacity=10)
    engine, game_map = make_world(player)
    potion = entity_factories.health_potion.spawn(game_map, 0, 0)
    put_in_inventory(player, potion)

    DropItem(player, potion).perform()

    assert potion not in player.inventory.items
    assert potion.parent is game_map
    assert (potion.x, potion.y) == (5, 5)  # dropped at the actor's location
    assert potion in game_map.entities
    messages = engine.message_log.messages
    assert len(messages) == 1
    assert messages[0].plain_text == "Has soltado Pocion de salud."


def test_drop_equipped_item_unequips_it_first_and_then_drops_it():
    player = make_actor(5, 5, name="Player", capacity=10)
    engine, game_map = make_world(player)
    sword = entity_factories.sword.spawn(game_map, 0, 0)
    put_in_inventory(player, sword)
    player.equipment.toggle_equip(sword, add_message=False)
    assert player.equipment.weapon is sword

    DropItem(player, sword).perform()

    assert player.equipment.weapon is None  # unequipped by the drop
    assert sword not in player.inventory.items
    assert sword.parent is game_map
    assert sword in game_map.entities
    plain = [m.plain_text for m in engine.message_log.messages]
    assert plain == ["Te has quitado Espada.", "Has soltado Espada."]


# ---------------------------------------------------------------------------
# EquipAction
# ---------------------------------------------------------------------------


def test_equip_weapon_sets_slot_adds_message_and_bonuses_power():
    player = make_actor(5, 5, name="Player", power=2)
    engine, game_map = make_world(player)
    sword = entity_factories.sword.spawn(game_map, 0, 0)

    EquipAction(player, sword).perform()

    assert player.equipment.weapon is sword
    assert player.fighter.power == 2 + 4  # sword power_bonus
    messages = engine.message_log.messages
    assert len(messages) == 1
    assert messages[0].plain_text == "Te has equipado Espada."


def test_equip_same_item_again_unequips_it_and_restores_stats():
    player = make_actor(5, 5, name="Player", power=2)
    engine, game_map = make_world(player)
    sword = entity_factories.sword.spawn(game_map, 0, 0)
    EquipAction(player, sword).perform()

    EquipAction(player, sword).perform()  # toggle off

    assert player.equipment.weapon is None
    assert player.fighter.power == 2
    plain = [m.plain_text for m in engine.message_log.messages]
    assert plain == ["Te has equipado Espada.", "Te has quitado Espada."]


def test_equip_armor_sets_armor_slot_and_bonuses_defense():
    player = make_actor(5, 5, name="Player", defense=1)
    engine, game_map = make_world(player)
    mail = entity_factories.chain_mail.spawn(game_map, 0, 0)

    EquipAction(player, mail).perform()

    assert player.equipment.armor is mail
    assert player.fighter.defense == 1 + 3  # chain_mail defense_bonus
    messages = engine.message_log.messages
    assert messages[0].plain_text == "Te has equipado Armadura de hierro."


# ---------------------------------------------------------------------------
# WaitAction
# ---------------------------------------------------------------------------


def test_wait_action_does_nothing_and_logs_nothing():
    player = make_actor(5, 5, name="Player")
    engine, _ = make_world(player)

    result = WaitAction(player).perform()

    assert result is None
    assert engine.message_log.messages == []
    assert (player.x, player.y) == (5, 5)


# ---------------------------------------------------------------------------
# ItemAction / consumables
# ---------------------------------------------------------------------------


def test_item_action_defaults_target_xy_to_entity_position_and_resolves_target():
    player = make_actor(5, 5, name="Player")
    engine, game_map = make_world(player)
    rata = entity_factories.rata.spawn(game_map, 7, 7)
    potion = entity_factories.health_potion.spawn(game_map, 0, 0)

    default_action = ItemAction(player, potion)
    assert default_action.target_xy == (5, 5)
    # Today the default target is the actor's own tile, so the consumer itself
    # is returned as the target actor when nobody else stands there.
    assert default_action.target_actor is player

    targeted = ItemAction(player, potion, target_xy=(7, 7))
    assert targeted.target_xy == (7, 7)
    assert targeted.target_actor is rata


def test_item_action_with_non_consumable_item_silently_does_nothing():
    player = make_actor(5, 5, name="Player")
    engine, game_map = make_world(player)
    sword = entity_factories.sword.spawn(game_map, 0, 0)

    ItemAction(player, sword).perform()  # no exception, no effect

    assert engine.message_log.messages == []
    assert sword.equippable is not None  # item untouched


def test_healing_potion_recovering_less_than_max_heals_and_is_consumed():
    player = make_actor(5, 5, name="Player", hp=30)
    engine, game_map = make_world(player)
    player.fighter.hp = 20
    potion = entity_factories.health_potion.spawn(game_map, 0, 0)  # heals 5
    put_in_inventory(player, potion)

    ItemAction(player, potion).perform()

    assert player.fighter.hp == 25
    assert player.inventory.items == []  # consumed
    messages = engine.message_log.messages
    assert len(messages) == 1
    assert messages[0].plain_text == "Recuperaste 5 puntos de vida."
    assert messages[0].fg == color.health_recovered


def test_healing_potion_is_capped_at_max_hp():
    player = make_actor(5, 5, name="Player", hp=30)
    engine, game_map = make_world(player)
    player.fighter.hp = 29  # only 1 missing of the 5 the potion heals
    potion = entity_factories.health_potion.spawn(game_map, 0, 0)
    put_in_inventory(player, potion)

    ItemAction(player, potion).perform()

    assert player.fighter.hp == 30
    assert player.inventory.items == []
    assert (
        engine.message_log.messages[0].plain_text == "Recuperaste 1 puntos de vida."
    )


def test_healing_potion_at_full_hp_is_impossible_and_item_is_kept():
    player = make_actor(5, 5, name="Player", hp=30)
    engine, game_map = make_world(player)
    potion = entity_factories.health_potion.spawn(game_map, 0, 0)
    put_in_inventory(player, potion)

    ItemAction(player, potion).perform()  # Impossible is caught and logged

    assert player.fighter.hp == 30
    assert player.inventory.items == [potion]  # NOT consumed
    messages = engine.message_log.messages
    assert len(messages) == 1
    assert messages[0].plain_text == "Tienes la vida al maximo."
    assert messages[0].fg == color.impossible


def test_lightning_scroll_without_visible_target_is_impossible_and_item_kept():
    player = make_actor(5, 5, name="Player")
    engine, game_map = make_world(player)
    entity_factories.rata.spawn(game_map, 7, 7)  # exists but not "visible"
    scroll = entity_factories.lightning_scroll.spawn(game_map, 0, 0)
    put_in_inventory(player, scroll)

    ItemAction(player, scroll).perform()

    assert player.inventory.items == [scroll]  # not consumed
    messages = engine.message_log.messages
    assert len(messages) == 1
    assert messages[0].plain_text == "Ningun enemigo a la vista para atacar."
    assert messages[0].fg == color.impossible


def test_lightning_scroll_hits_closest_visible_enemy_and_is_consumed():
    player = make_actor(5, 5, name="Player", level_up_base=200)
    engine, game_map = make_world(player)
    rata = entity_factories.rata.spawn(game_map, 7, 7)
    game_map.visible[7, 7] = True  # mark the target tile as visible
    scroll = entity_factories.lightning_scroll.spawn(game_map, 0, 0)
    put_in_inventory(player, scroll)

    ItemAction(player, scroll).perform()

    assert rata.fighter.hp == 0  # 20 damage vs 5 hp
    assert rata.char == "%"  # killed by the strike
    assert player.inventory.items == []  # consumed
    messages = engine.message_log.messages
    assert (
        messages[0].plain_text
        == "Un rayo golpea al Rata con gran estruendo. Hace 20 de dano."
    )


def test_defensive_scroll_raises_temp_defense_and_is_consumed():
    player = make_actor(5, 5, name="Player", defense=1)
    engine, game_map = make_world(player)
    scroll = entity_factories.defensive_scroll.spawn(game_map, 0, 0)  # +5 / 10 turns
    put_in_inventory(player, scroll)

    ItemAction(player, scroll).perform()

    assert player.fighter.temp_defense_bonus == 5
    assert player.fighter.defense_bonus_turns == 10
    assert player.fighter.defense == 1 + 5
    assert player.inventory.items == []
    messages = engine.message_log.messages
    assert len(messages) == 1
    assert (
        messages[0].plain_text
        == "Player siente su piel endurecerse, ganando 5 puntos de defensa durante 10 turnos."
    )
    assert messages[0].fg == color.status_effect_applied


def test_immunity_scroll_grants_defensive_turns_that_ignore_damage():
    player = make_actor(5, 5, name="Player", hp=30)
    engine, game_map = make_world(player)
    scroll = entity_factories.immunity_scroll.spawn(game_map, 0, 0)  # 15 turns
    put_in_inventory(player, scroll)

    ItemAction(player, scroll).perform()
    assert player.fighter.defensive_turns == 15
    assert player.inventory.items == []

    player.fighter.take_damage(7)  # damage is ignored while immune

    assert player.fighter.hp == 30
    messages = engine.message_log.messages
    assert len(messages) == 2
    assert (
        messages[1].plain_text
        == "Player ignora el dano gracias al efecto defensivo."
    )


def test_invisibility_scroll_sets_turn_counter_and_is_consumed():
    player = make_actor(5, 5, name="Player")
    engine, game_map = make_world(player)
    scroll = entity_factories.invisibility_scroll.spawn(game_map, 0, 0)  # 30 turns
    put_in_inventory(player, scroll)

    ItemAction(player, scroll).perform()

    assert player.invisibility_turns == 30
    assert player.invisible is True
    assert player.inventory.items == []
    messages = engine.message_log.messages
    assert len(messages) == 1
    assert (
        messages[0].plain_text
        == "Player se desvanece en el aire, volviendose invisible durante 30 turnos."
    )


def test_fireball_damages_every_actor_in_radius_including_the_user():
    player = make_actor(5, 5, name="Player", hp=30)
    engine, game_map = make_world(player)
    enemy = make_actor(6, 5, name="Orco", hp=20)
    game_map.entities.add(enemy)
    game_map.visible[5, 5] = True
    scroll = entity_factories.fireball_scroll.spawn(game_map, 0, 0)  # 12 dmg, r=3
    put_in_inventory(player, scroll)

    ItemAction(player, scroll).perform()

    assert player.fighter.hp == 30 - 12  # user is inside the radius too
    assert enemy.fighter.hp == 20 - 12
    assert player.inventory.items == []
    plain = [m.plain_text for m in engine.message_log.messages]
    assert "Player se ve envuelto en una gran explosion, recibe 12 de dano." in plain
    assert "Orco se ve envuelto en una gran explosion, recibe 12 de dano." in plain


def test_fireball_without_targets_in_radius_is_impossible_and_item_kept():
    player = make_actor(5, 5, name="Player", hp=30)
    engine, game_map = make_world(player)
    game_map.visible[15, 15] = True
    scroll = entity_factories.fireball_scroll.spawn(game_map, 0, 0)
    put_in_inventory(player, scroll)

    ItemAction(player, scroll, target_xy=(15, 15)).perform()

    assert player.fighter.hp == 30
    assert player.inventory.items == [scroll]  # not consumed
    messages = engine.message_log.messages
    assert len(messages) == 1
    assert messages[0].plain_text == "No hay objetivos en el radio."


def test_food_restores_hunger_applies_buffs_and_is_consumed():
    player = make_actor(
        5, 5, name="Player", hunger=Hunger(max_hunger=1000)
    )
    player.hunger.current_hunger = 950
    engine, game_map = make_world(player)
    meal = Item(
        x=0,
        y=0,
        name="Banquete",
        consumable=FoodConsumable(
            hunger_restore=100, defense_bonus=2, defense_turns=3,
            power_bonus=1, power_turns=2,
        ),
    )
    put_in_inventory(player, meal)

    ItemAction(player, meal).perform()

    assert player.hunger.current_hunger == 1000  # capped at max_hunger
    assert player.fighter.temp_defense_bonus == 2
    assert player.fighter.defense_bonus_turns == 3
    assert player.fighter.temp_power_bonus == 1
    assert player.fighter.power_bonus_turns == 2
    assert player.inventory.items == []
    plain = [m.plain_text for m in engine.message_log.messages]
    assert plain[0] == "Ganas 2 puntos de defensa durante 3 turnos."
    assert plain[1] == "Ganas 1 puntos de poder durante 2 turnos."
    assert plain[2] == "Has comido Banquete."


def test_food_on_actor_without_hunger_is_impossible_and_item_kept():
    player = make_actor(5, 5, name="Player")  # no hunger component
    engine, game_map = make_world(player)
    meal = Item(x=0, y=0, name="Manzana", consumable=FoodConsumable(hunger_restore=10))
    put_in_inventory(player, meal)

    ItemAction(player, meal).perform()

    assert player.inventory.items == [meal]  # not consumed
    messages = engine.message_log.messages
    assert len(messages) == 1
    assert messages[0].plain_text == "No puedes comer esto."
    assert messages[0].fg == color.impossible


# ---------------------------------------------------------------------------
# TakeStairsAction
# ---------------------------------------------------------------------------


def test_take_stairs_not_on_stairs_raises_impossible():
    player = make_actor(5, 5, name="Player")
    engine, _ = make_world(player)
    engine.game_world = FakeGameWorld()

    with pytest.raises(exceptions.Impossible) as excinfo:
        TakeStairsAction(player).perform()

    assert str(excinfo.value) == "No hay ninguna escalera aqui."
    assert engine.game_world.generate_floor_calls == 0
    assert engine.message_log.messages == []


def test_take_stairs_on_stairs_generates_floor_and_logs_descend_message():
    player = make_actor(5, 5, name="Player")
    engine, game_map = make_world(player)
    game_map.downstairs_location = (5, 5)
    engine.game_world = FakeGameWorld()

    TakeStairsAction(player).perform()

    assert engine.game_world.generate_floor_calls == 1
    messages = engine.message_log.messages
    assert len(messages) == 1
    assert messages[0].plain_text == "Bajas la escalera."
    assert messages[0].fg == color.descend
    # engine.update_fov() ran: the player's own tile is now visible.
    assert game_map.visible[5, 5]
