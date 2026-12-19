"""Characterization tests for the components/ package.

These tests pin today's observable behavior of components/fighter.py, level.py,
inventory.py, equipment.py, equippable.py, hunger.py and consumable.py through
their public interfaces. They are snapshots, not specifications: if a test here
fails after a refactor, the behavior changed.

Deliberately NOT pinned (known bugs scheduled for a fix):
- core/engine.py increment_turn is never called, so turn_count never advances.
- core/exceptions.py PlayerDied is never raised anywhere.
- Fighter.die() grants xp to engine.player.level even when the dying actor IS
  the player; the player-death branch of die() also deletes "savegame.sav"
  relative to the CWD (components/fighter.py:76-79), so no test exercises the
  player-death path (all die() tests use non-player actors).
"""

from __future__ import annotations

import pytest

from components.consumable import (
    ConfusionConsumable,
    Consumable,
    DefensiveScrollConsumable,
    FireballDamageConsumable,
    FoodConsumable,
    HealingConsumable,
    ImmunityScrollConsumable,
    InvisibilityScrollConsumable,
    LightningDamageConsumable,
)
from components.equipment import Equipment
from components.equippable import ChainMail, Dagger, Equippable, LeatherArmor, Sword
from components.fighter import Fighter
from components.hunger import Hunger
from components.inventory import Inventory
from components.level import Level
from core.exceptions import Impossible
from core.game_map import GameMap
from entities.entity import Actor, Item
from systems.actions import ItemAction
from ui import colors as color
from ui.equipment_types import EquipmentType
from ui.input_handlers import SingleRangedAttackHandler
from ui.message_log import MessageLog
from ui.render_order import RenderOrder


# ---------------------------------------------------------------------------
# Test infrastructure: real components wired to a minimal headless engine.
# tcod display is never initialized; only pure-Python objects are used.
# ---------------------------------------------------------------------------


class StubAI:
    """Minimal truthy stand-in so Actor.is_alive is True."""

    def __init__(self, entity: Actor) -> None:
        self.entity = entity

    def perform(self) -> None:  # pragma: no cover - never performed here
        raise NotImplementedError


class FakeEngine:
    """Headless stand-in for core.engine.Engine.

    Only attributes actually accessed by the components under test.
    """

    def __init__(self, player: Actor) -> None:
        self.player = player
        self.message_log = MessageLog()
        self.turn_count = 0
        self.scheduled_tasks: list = []
        self.mouse_location = (player.x, player.y)
        self.last_player_name = player.name
        self.game_map: GameMap | None = None


def make_actor(
    name: str = "Orco",
    hp: int = 10,
    defense: int = 0,
    power: int = 2,
    xp_given: int = 0,
    level_up_base: int = 0,
    equipment: Equipment | None = None,
    hunger: Hunger | None = None,
) -> Actor:
    return Actor(
        name=name,
        ai_cls=StubAI,
        equipment=equipment if equipment is not None else Equipment(),
        fighter=Fighter(hp=hp, base_defense=defense, base_power=power),
        inventory=Inventory(capacity=8),
        level=Level(xp_given=xp_given, level_up_base=level_up_base),
        hunger=hunger,
    )


def make_world() -> tuple[Actor, FakeEngine, GameMap]:
    """Return (player, engine, game_map) wired together; player is on the map."""
    player = make_actor(
        name="Player", hp=30, defense=1, power=2, level_up_base=200
    )
    engine = FakeEngine(player)
    game_map = GameMap(engine, 20, 20)
    engine.game_map = game_map
    player.parent = game_map
    game_map.entities.add(player)
    return player, engine, game_map


def spawn(actor: Actor, game_map: GameMap) -> Actor:
    actor.parent = game_map
    game_map.entities.add(actor)
    return actor


def put_in_inventory(actor: Actor, item: Item) -> Item:
    item.parent = actor.inventory
    actor.inventory.items.append(item)
    return item


def last_message(engine: FakeEngine):
    return engine.message_log.messages[-1]


def message_texts(engine: FakeEngine) -> list[str]:
    return [m.plain_text for m in engine.message_log.messages]


# ---------------------------------------------------------------------------
# components/fighter.py
# ---------------------------------------------------------------------------


class TestFighterHp:
    def test_initial_hp_equals_max_hp(self):
        _, engine, gm = make_world()
        enemy = spawn(make_actor(hp=10), gm)
        assert enemy.fighter.hp == 10
        assert enemy.fighter.max_hp == 10

    def test_hp_setter_clamps_above_max(self):
        _, engine, gm = make_world()
        enemy = spawn(make_actor(hp=10), gm)
        enemy.fighter.hp = 999
        assert enemy.fighter.hp == 10

    def test_hp_setter_clamps_at_zero(self):
        _, engine, gm = make_world()
        enemy = spawn(make_actor(hp=10), gm)
        enemy.fighter.hp = -50
        assert enemy.fighter.hp == 0

    def test_hp_zero_triggers_die_for_actor_with_ai(self):
        player, engine, gm = make_world()
        enemy = spawn(make_actor(name="Orco", hp=10, xp_given=40), gm)
        enemy.fighter.hp = 0  # hp setter calls die() because ai is truthy
        assert enemy.char == "%"
        assert enemy.color == (191, 0, 0)
        assert enemy.blocks_movement is False
        assert enemy.ai is None
        assert enemy.render_order == RenderOrder.CORPSE
        assert enemy.is_alive is False
        # Death message, then the xp gained by the player's level:
        assert message_texts(engine) == [
            "Orco esta muerto",
            "Has ganado 40 puntos de experiencia.",
        ]
        assert engine.message_log.messages[0].fg == color.enemy_die
        assert engine.message_log.messages[1].fg == color.white  # xp uses default fg
        assert player.level.current_xp == 40

    def test_dead_actor_takes_no_further_damage(self):
        _, engine, gm = make_world()
        enemy = spawn(make_actor(hp=10, xp_given=40), gm)
        enemy.fighter.hp = 0  # dies
        engine.message_log.messages.clear()
        enemy.fighter.take_damage(5)
        assert enemy.fighter.hp == 0
        assert engine.message_log.messages == []  # no second death, no messages

    def test_heal_at_full_hp_returns_zero(self):
        _, engine, gm = make_world()
        enemy = spawn(make_actor(hp=10), gm)
        assert enemy.fighter.heal(5) == 0
        assert enemy.fighter.hp == 10

    def test_heal_returns_amount_recovered(self):
        _, engine, gm = make_world()
        enemy = spawn(make_actor(hp=10), gm)
        enemy.fighter.take_damage(8)
        assert enemy.fighter.hp == 2
        assert enemy.fighter.heal(3) == 3
        assert enemy.fighter.hp == 5

    def test_heal_caps_at_max_and_returns_actual_amount(self):
        _, engine, gm = make_world()
        enemy = spawn(make_actor(hp=10), gm)
        enemy.fighter.take_damage(2)
        assert enemy.fighter.heal(100) == 2
        assert enemy.fighter.hp == 10

    def test_take_damage_reduces_hp_without_messages(self):
        _, engine, gm = make_world()
        enemy = spawn(make_actor(hp=10), gm)
        enemy.fighter.take_damage(4)
        assert enemy.fighter.hp == 6
        assert engine.message_log.messages == []


class TestFighterDefenseMode:
    def test_defensive_mode_ignores_damage_and_logs(self):
        _, engine, gm = make_world()
        enemy = spawn(make_actor(name="Orco", hp=10), gm)
        enemy.fighter.activate_defensive_mode(2)
        enemy.fighter.take_damage(7)
        assert enemy.fighter.hp == 10
        assert last_message(engine).plain_text == (
            "Orco ignora el dano gracias al efecto defensivo."
        )
        assert last_message(engine).fg == color.status_effect_applied

    def test_defensive_turns_expire_on_turn_end_without_message(self):
        _, engine, gm = make_world()
        enemy = spawn(make_actor(hp=10), gm)
        enemy.fighter.activate_defensive_mode(2)
        enemy.fighter.on_turn_end()
        assert enemy.fighter.defensive_turns == 1
        assert engine.message_log.messages == []

    def test_defense_bonus_adds_temp_bonus_and_turns(self):
        _, engine, gm = make_world()
        enemy = spawn(make_actor(hp=10, defense=4), gm)
        enemy.fighter.activate_defense_bonus(2, 5)
        assert enemy.fighter.temp_defense_bonus == 2
        assert enemy.fighter.defense_bonus_turns == 5
        assert enemy.fighter.defense == 6  # base 4 + temp 2

    def test_defense_bonus_accumulates_when_reactivated(self):
        _, engine, gm = make_world()
        enemy = spawn(make_actor(hp=10), gm)
        enemy.fighter.activate_defense_bonus(2, 5)
        enemy.fighter.activate_defense_bonus(3, 5)
        assert enemy.fighter.temp_defense_bonus == 5

    def test_defense_bonus_expires_with_message(self):
        _, engine, gm = make_world()
        enemy = spawn(make_actor(name="Orco", hp=10), gm)
        enemy.fighter.activate_defense_bonus(2, 1)
        enemy.fighter.on_turn_end()
        assert enemy.fighter.temp_defense_bonus == 0
        assert enemy.fighter.defense_bonus_turns == 0
        assert last_message(engine).plain_text == (
            "Orco siente que su piel vuelve a la normalidad."
        )
        assert last_message(engine).fg == color.status_effect_applied

    def test_power_bonus_expires_with_message(self):
        _, engine, gm = make_world()
        enemy = spawn(make_actor(name="Orco", hp=10), gm)
        enemy.fighter.temp_power_bonus = 3
        enemy.fighter.power_bonus_turns = 1
        enemy.fighter.on_turn_end()
        assert enemy.fighter.temp_power_bonus == 0
        assert enemy.fighter.power_bonus_turns == 0
        assert last_message(engine).plain_text == (
            "Orco siente que su fuerza vuelve a la normalidad."
        )


class TestFighterStats:
    def test_defense_is_base_plus_equipment_and_temp(self):
        player, engine, gm = make_world()
        weapon = Item(name="Daga", equippable=Dagger())
        armor = Item(name="Armadura de cuero", equippable=LeatherArmor())
        player.equipment.weapon = weapon
        player.equipment.armor = armor
        player.fighter.temp_defense_bonus = 2
        # base 1 + armor 1 + temp 2
        assert player.fighter.defense == 4

    def test_power_is_base_plus_equipment_and_temp(self):
        player, engine, gm = make_world()
        player.equipment.weapon = Item(name="Daga", equippable=Dagger())
        player.fighter.temp_power_bonus = 1
        # base 2 + dagger 2 + temp 1
        assert player.fighter.power == 5

    def test_power_without_equipment_is_base_plus_temp(self):
        player, engine, gm = make_world()
        assert player.fighter.power == 2  # no bonuses
        player.fighter.temp_power_bonus = 3
        assert player.fighter.power == 5

    def test_hit_chance_defaults_to_100_without_hunger(self):
        _, engine, gm = make_world()
        enemy = spawn(make_actor(), gm)  # no hunger component
        assert enemy.fighter.hit_chance == 100

    def test_hunger_weak_reduces_defense_and_power_by_25_percent(self):
        _, engine, gm = make_world()
        enemy = spawn(
            make_actor(hp=10, defense=4, power=10, hunger=Hunger(max_hunger=1000)),
            gm,
        )
        enemy.hunger.current_hunger = 400  # weak
        assert enemy.fighter.defense == 3  # int(4 * 0.75)
        assert enemy.fighter.power == 7  # int(10 * 0.75)
        assert enemy.fighter.hit_chance == 75

    def test_hunger_moribund_reduces_defense_and_power_by_50_percent(self):
        _, engine, gm = make_world()
        enemy = spawn(
            make_actor(hp=10, defense=4, power=10, hunger=Hunger(max_hunger=1000)),
            gm,
        )
        enemy.hunger.current_hunger = 100  # moribund
        assert enemy.fighter.defense == 2  # int(4 * 0.50)
        assert enemy.fighter.power == 5  # int(10 * 0.50)
        assert enemy.fighter.hit_chance == 50

    def test_hunger_satisfied_leaves_stats_unmodified(self):
        _, engine, gm = make_world()
        enemy = spawn(
            make_actor(hp=10, defense=4, power=10, hunger=Hunger(max_hunger=1000)),
            gm,
        )
        assert enemy.fighter.defense == 4
        assert enemy.fighter.power == 10
        assert enemy.fighter.hit_chance == 100


# ---------------------------------------------------------------------------
# components/level.py
# ---------------------------------------------------------------------------


class TestLevelThresholds:
    def test_experience_to_next_level_formula(self):
        level = Level(current_level=2, level_up_base=100, level_up_factor=50)
        assert level.experience_to_next_level == 100 + 2 * 50

    def test_default_level_up_factor_is_150(self):
        level = Level(level_up_base=200)
        assert level.experience_to_next_level == 200 + 1 * 150

    def test_requires_level_up_at_exact_threshold(self):
        level = Level(level_up_base=200)
        level.current_xp = level.experience_to_next_level
        assert level.requires_level_up is True

    def test_does_not_require_level_up_below_threshold(self):
        level = Level(level_up_base=200)
        level.current_xp = level.experience_to_next_level - 1
        assert level.requires_level_up is False


class TestLevelAddXp:
    def test_add_xp_accumulates_and_logs(self):
        player, engine, gm = make_world()
        player.level.add_xp(30)
        assert player.level.current_xp == 30
        assert last_message(engine).plain_text == "Has ganado 30 puntos de experiencia."

    def test_add_xp_zero_is_a_noop(self):
        player, engine, gm = make_world()
        player.level.add_xp(0)
        assert player.level.current_xp == 0
        assert engine.message_log.messages == []

    def test_add_xp_is_a_noop_when_level_up_base_is_zero(self):
        # Enemies are built with level_up_base=0 (entities/factories.py);
        # their own level component silently ignores xp.
        enemy = make_actor(level_up_base=0)
        enemy.parent = None
        enemy.level.current_xp = 0
        enemy.level.add_xp(50)
        assert enemy.level.current_xp == 0

    def test_add_xp_crossing_threshold_logs_level_up_message(self):
        player, engine, gm = make_world()
        player.level.add_xp(360)  # threshold is 200 + 1*150 = 350
        assert player.level.current_xp == 360
        assert player.level.requires_level_up is True
        assert message_texts(engine) == [
            "Has ganado 360 puntos de experiencia.",
            "Has subido al nivel 2!",
        ]
        # add_xp does NOT advance the level by itself
        assert player.level.current_level == 1


class TestLevelUpSideEffects:
    def test_increase_level_deducts_threshold_and_bumps_level(self):
        player, engine, gm = make_world()
        player.level.current_xp = 360
        player.level.increase_level()
        assert player.level.current_level == 2
        assert player.level.current_xp == 360 - 350
        assert player.level.requires_level_up is False

    def test_increase_max_hp_default_20_and_heals(self):
        player, engine, gm = make_world()
        player.fighter.take_damage(5)  # hp 25/30
        player.level.current_xp = 360
        player.level.increase_max_hp()
        assert player.fighter.max_hp == 50
        assert player.fighter.hp == 50  # restaurado al nuevo maximo, no 25 + 20
        assert player.level.current_level == 2
        assert last_message(engine).plain_text == "Te sientes con mas vigor."

    def test_increase_power_default_1(self):
        player, engine, gm = make_world()
        player.level.increase_power()
        assert player.fighter.base_power == 3
        assert player.level.current_level == 2
        assert last_message(engine).plain_text == "Te sientes mas fuerte."

    def test_increase_defense_default_1(self):
        player, engine, gm = make_world()
        player.level.increase_defense()
        assert player.fighter.base_defense == 2
        assert player.level.current_level == 2
        assert last_message(engine).plain_text == "Te sientes mas robusto."


# ---------------------------------------------------------------------------
# components/inventory.py
# ---------------------------------------------------------------------------


class TestInventory:
    def test_initial_state(self):
        inventory = Inventory(capacity=5)
        assert inventory.capacity == 5
        assert inventory.items == []

    def test_drop_removes_item_and_places_it_at_actor_position(self):
        player, engine, gm = make_world()
        item = Item(name="Pocion de curacion")
        put_in_inventory(player, item)
        player.inventory.drop(item)
        assert item not in player.inventory.items
        assert (item.x, item.y) == (player.x, player.y)
        assert item.parent is gm
        assert item in gm.entities
        assert last_message(engine).plain_text == "Has soltado Pocion de curacion."

    def test_drop_item_not_in_inventory_raises_value_error(self):
        player, engine, gm = make_world()
        stranger = Item(name="Ajenjo")
        with pytest.raises(ValueError):
            player.inventory.drop(stranger)

    def test_add_with_room_appends_sets_parent_and_returns_true(self):
        inventory = Inventory(capacity=2)
        first = Item(name="Uno")
        second = Item(name="Dos")
        assert inventory.add(first) is True
        assert inventory.add(second) is True
        assert inventory.items == [first, second]
        assert first.parent is inventory
        assert second.parent is inventory

    def test_add_when_full_returns_false_and_leaves_state_unchanged(self):
        inventory = Inventory(capacity=1)
        existing = Item(name="Uno")
        assert inventory.add(existing) is True
        rejected = Item(name="Dos")
        other_inventory = Inventory(capacity=1)
        rejected.parent = other_inventory
        other_inventory.items.append(rejected)
        assert inventory.add(rejected) is False
        assert inventory.items == [existing]
        assert rejected.parent is other_inventory
        assert rejected in other_inventory.items

    def test_add_fits_exactly_capacity_items_and_no_more(self):
        inventory = Inventory(capacity=3)
        items = [Item(name=f"Item {i}") for i in range(4)]
        results = [inventory.add(item) for item in items]
        assert results == [True, True, True, False]
        assert inventory.items == items[:3]
        assert all(item.parent is inventory for item in items[:3])


# ---------------------------------------------------------------------------
# components/equippable.py
# ---------------------------------------------------------------------------


class TestEquippable:
    def test_equippable_defaults(self):
        eq = Equippable(equipment_type=EquipmentType.WEAPON)
        assert eq.equipment_type == EquipmentType.WEAPON
        assert eq.power_bonus == 0
        assert eq.defense_bonus == 0

    def test_dagger(self):
        dagger = Dagger()
        assert dagger.equipment_type == EquipmentType.WEAPON
        assert dagger.power_bonus == 2
        assert dagger.defense_bonus == 0

    def test_sword(self):
        sword = Sword()
        assert sword.equipment_type == EquipmentType.WEAPON
        assert sword.power_bonus == 4

    def test_leather_armor(self):
        armor = LeatherArmor()
        assert armor.equipment_type == EquipmentType.ARMOR
        assert armor.defense_bonus == 1
        assert armor.power_bonus == 0

    def test_chain_mail(self):
        armor = ChainMail()
        assert armor.equipment_type == EquipmentType.ARMOR
        assert armor.defense_bonus == 3


# ---------------------------------------------------------------------------
# components/equipment.py
# ---------------------------------------------------------------------------


class TestEquipmentBonuses:
    def test_empty_equipment_has_zero_bonuses(self):
        equipment = Equipment()
        assert equipment.weapon is None
        assert equipment.armor is None
        assert equipment.defense_bonus == 0
        assert equipment.power_bonus == 0

    def test_weapon_and_armor_bonuses_sum(self):
        weapon = Item(name="Espada", equippable=Sword())
        armor = Item(name="Cota de malla", equippable=ChainMail())
        equipment = Equipment(weapon=weapon, armor=armor)
        assert equipment.power_bonus == 4
        assert equipment.defense_bonus == 3

    def test_item_is_equipped(self):
        weapon = Item(name="Espada", equippable=Sword())
        armor = Item(name="Cota de malla", equippable=ChainMail())
        equipment = Equipment(weapon=weapon, armor=armor)
        assert equipment.item_is_equipped(weapon) is True
        assert equipment.item_is_equipped(armor) is True
        assert equipment.item_is_equipped(Item(name="Otro")) is False


class TestEquipmentSlots:
    def test_equip_to_empty_slot_logs_message(self):
        player, engine, gm = make_world()
        weapon = Item(name="Daga", equippable=Dagger())
        player.equipment.equip_to_slot("weapon", weapon, add_message=True)
        assert player.equipment.weapon is weapon
        assert last_message(engine).plain_text == "Te has equipado Daga."

    def test_equip_without_message(self):
        player, engine, gm = make_world()
        weapon = Item(name="Daga", equippable=Dagger())
        player.equipment.equip_to_slot("weapon", weapon, add_message=False)
        assert player.equipment.weapon is weapon
        assert engine.message_log.messages == []

    def test_equip_swaps_existing_item_with_two_messages(self):
        player, engine, gm = make_world()
        old = Item(name="Daga", equippable=Dagger())
        new = Item(name="Espada", equippable=Sword())
        player.equipment.equip_to_slot("weapon", old, add_message=False)
        player.equipment.equip_to_slot("weapon", new, add_message=True)
        assert player.equipment.weapon is new
        assert message_texts(engine) == [
            "Te has quitado Daga.",
            "Te has equipado Espada.",
        ]

    def test_unequip_from_slot_clears_slot_and_logs(self):
        player, engine, gm = make_world()
        armor = Item(name="Cota de malla", equippable=ChainMail())
        player.equipment.armor = armor
        player.equipment.unequip_from_slot("armor", add_message=True)
        assert player.equipment.armor is None
        assert last_message(engine).plain_text == "Te has quitado Cota de malla."

    def test_unequip_empty_slot_logs_nothing(self):
        player, engine, gm = make_world()
        player.equipment.unequip_from_slot("weapon", add_message=True)
        assert player.equipment.weapon is None
        assert engine.message_log.messages == []

    def test_toggle_equip_equips_unequipped_weapon(self):
        player, engine, gm = make_world()
        weapon = Item(name="Daga", equippable=Dagger())
        player.equipment.toggle_equip(weapon)
        assert player.equipment.weapon is weapon
        assert last_message(engine).plain_text == "Te has equipado Daga."

    def test_toggle_equip_unequips_equipped_weapon(self):
        player, engine, gm = make_world()
        weapon = Item(name="Daga", equippable=Dagger())
        player.equipment.weapon = weapon
        player.equipment.toggle_equip(weapon, add_message=False)
        assert player.equipment.weapon is None
        assert engine.message_log.messages == []

    def test_toggle_equip_routes_armor_to_armor_slot(self):
        player, engine, gm = make_world()
        armor = Item(name="Cota de malla", equippable=ChainMail())
        player.equipment.toggle_equip(armor, add_message=False)
        assert player.equipment.armor is armor
        assert player.equipment.weapon is None


# ---------------------------------------------------------------------------
# components/hunger.py
# ---------------------------------------------------------------------------


class TestHungerStates:
    @pytest.mark.parametrize(
        ("current", "expected"),
        [
            (1000, "satisfied"),
            (800, "satisfied"),
            (799, "hungry"),
            (500, "hungry"),
            (499, "weak"),
            (200, "weak"),
            (199, "moribund"),
            (0, "moribund"),
        ],
    )
    def test_state_thresholds(self, current, expected):
        hunger = Hunger(max_hunger=1000)
        hunger.current_hunger = current
        assert hunger.state == expected

    @pytest.mark.parametrize(
        ("current", "expected"),
        [
            (1000, 100),
            (800, 100),
            (799, 90),
            (500, 90),
            (499, 75),
            (200, 75),
            (199, 50),
            (0, 50),
        ],
    )
    def test_hit_chance_by_state(self, current, expected):
        hunger = Hunger(max_hunger=1000)
        hunger.current_hunger = current
        assert hunger.hit_chance == expected

    @pytest.mark.parametrize(
        ("current", "expected"),
        [(200, False), (199, True), (0, True)],
    )
    def test_is_moribund_boundary(self, current, expected):
        hunger = Hunger(max_hunger=1000)
        hunger.current_hunger = current
        assert hunger.is_moribund is expected

    def test_eat_restores_hunger(self):
        hunger = Hunger(max_hunger=1000)
        hunger.current_hunger = 500
        hunger.eat(100)
        assert hunger.current_hunger == 600

    def test_eat_caps_at_max(self):
        hunger = Hunger(max_hunger=1000)
        hunger.current_hunger = 950
        hunger.eat(500)
        assert hunger.current_hunger == 1000

    def test_on_turn_end_decrements_hunger_by_one(self):
        player, engine, gm = make_world()
        enemy = spawn(
            make_actor(hp=10, hunger=Hunger(max_hunger=1000)), gm
        )
        enemy.hunger.current_hunger = 500
        enemy.hunger.on_turn_end()
        assert enemy.hunger.current_hunger == 499
        assert enemy.ai is not None  # still alive

    def test_on_turn_end_at_zero_hunger_kills_the_actor(self):
        # Non-player actor: exercises the enemy branch of Fighter.die()
        # (the player-death branch is deliberately not covered here).
        player, engine, gm = make_world()
        enemy = spawn(
            make_actor(name="Orco", hp=10, hunger=Hunger(max_hunger=1)), gm
        )
        assert enemy.hunger.current_hunger == 1
        enemy.hunger.on_turn_end()
        assert enemy.hunger.current_hunger == 0
        assert enemy.hunger.state == "moribund"
        assert enemy.ai is None  # dead via Fighter.die()
        assert enemy.char == "%"
        assert last_message(engine).plain_text == "Orco esta muerto"


# ---------------------------------------------------------------------------
# components/consumable.py
# ---------------------------------------------------------------------------


class TestConsumableBase:
    def test_get_action_returns_item_action_for_consumer(self):
        player, engine, gm = make_world()
        item = Item(name="Pocion", consumable=HealingConsumable(amount=5))
        put_in_inventory(player, item)
        action = item.consumable.get_action(player)
        assert isinstance(action, ItemAction)
        assert action.entity is player
        assert action.item is item
        assert action.target_xy == (player.x, player.y)


class TestHealingConsumable:
    def test_activate_heals_logs_and_consumes(self):
        player, engine, gm = make_world()
        item = Item(name="Pocion de curacion", consumable=HealingConsumable(amount=8))
        put_in_inventory(player, item)
        player.fighter.take_damage(10)  # hp 20/30
        item.consumable.activate(ItemAction(player, item))
        assert player.fighter.hp == 28
        assert item not in player.inventory.items
        assert last_message(engine).plain_text == "Recuperaste 8 puntos de vida."
        assert last_message(engine).fg == color.health_recovered

    def test_activate_at_full_hp_raises_impossible_and_keeps_item(self):
        player, engine, gm = make_world()
        item = Item(name="Pocion", consumable=HealingConsumable(amount=8))
        put_in_inventory(player, item)
        with pytest.raises(Impossible, match="Tienes la vida al maximo."):
            item.consumable.activate(ItemAction(player, item))
        assert player.fighter.hp == 30
        assert item in player.inventory.items  # not consumed
        assert engine.message_log.messages == []

    def test_activate_overheal_caps_at_max(self):
        player, engine, gm = make_world()
        item = Item(name="Pocion", consumable=HealingConsumable(amount=100))
        put_in_inventory(player, item)
        player.fighter.take_damage(2)  # hp 28/30
        item.consumable.activate(ItemAction(player, item))
        assert player.fighter.hp == 30
        assert last_message(engine).plain_text == "Recuperaste 2 puntos de vida."


class TestLightningDamageConsumable:
    def test_activate_hits_closest_visible_enemy_and_consumes(self):
        player, engine, gm = make_world()
        near = spawn(make_actor(name="Cercano", hp=20), gm)
        near.x, near.y = 0, 2
        far = spawn(make_actor(name="Lejano", hp=20), gm)
        far.x, far.y = 0, 5
        gm.visible[0, 2] = True
        gm.visible[0, 5] = True
        item = Item(
            name="Vara de rayos",
            consumable=LightningDamageConsumable(damage=5, maximum_range=8),
        )
        put_in_inventory(player, item)
        item.consumable.activate(ItemAction(player, item))
        assert near.fighter.hp == 15  # closest target hit
        assert far.fighter.hp == 20  # farther target untouched
        assert item not in player.inventory.items
        assert last_message(engine).plain_text == (
            "Un rayo golpea al Cercano con gran estruendo. Hace 5 de dano."
        )

    def test_activate_without_visible_enemy_raises_impossible(self):
        player, engine, gm = make_world()
        enemy = spawn(make_actor(hp=20), gm)
        enemy.x, enemy.y = 1, 1
        # visible[1, 1] stays False
        item = Item(
            name="Vara de rayos",
            consumable=LightningDamageConsumable(damage=5, maximum_range=8),
        )
        put_in_inventory(player, item)
        with pytest.raises(Impossible, match="Ningun enemigo a la vista para atacar."):
            item.consumable.activate(ItemAction(player, item))
        assert enemy.fighter.hp == 20
        assert item in player.inventory.items  # not consumed


class TestFireballDamageConsumable:
    def _make_fireball(self, player: Actor) -> Item:
        return Item(
            name="Bola de fuego",
            consumable=FireballDamageConsumable(damage=6, radius=2),
        )

    def test_activate_damages_all_actors_within_radius_and_consumes(self):
        player, engine, gm = make_world()
        inside_a = spawn(make_actor(name="DentroA", hp=20), gm)
        inside_a.x, inside_a.y = 3, 3
        inside_b = spawn(make_actor(name="DentroB", hp=20), gm)
        inside_b.x, inside_b.y = 4, 3  # distance sqrt(2) <= 2
        outside = spawn(make_actor(name="Fuera", hp=20), gm)
        outside.x, outside.y = 8, 8  # distance ~11.3 > 2
        gm.visible[3, 3] = True
        item = self._make_fireball(player)
        put_in_inventory(player, item)
        item.consumable.activate(ItemAction(player, item, target_xy=(3, 3)))
        assert inside_a.fighter.hp == 14
        assert inside_b.fighter.hp == 14
        assert outside.fighter.hp == 20
        assert player.fighter.hp == 30  # consumer is out of radius at (0, 0)
        assert item not in player.inventory.items
        # GameMap.actors iterates a set, so multi-target message order is
        # hash-dependent; pin the messages, not their order.
        assert sorted(message_texts(engine)) == sorted(
            [
                "DentroA se ve envuelto en una gran explosion, recibe 6 de dano.",
                "DentroB se ve envuelto en una gran explosion, recibe 6 de dano.",
            ]
        )

    def test_activate_on_invisible_tile_raises_impossible(self):
        player, engine, gm = make_world()
        gm.visible[3, 3] = False
        item = self._make_fireball(player)
        put_in_inventory(player, item)
        with pytest.raises(
            Impossible, match="No puedes disparar a un lugar que no puedes ver."
        ):
            item.consumable.activate(ItemAction(player, item, target_xy=(3, 3)))
        assert item in player.inventory.items

    def test_activate_without_targets_in_radius_raises_impossible(self):
        player, engine, gm = make_world()
        gm.visible[3, 3] = True  # visible but nobody there
        item = self._make_fireball(player)
        put_in_inventory(player, item)
        with pytest.raises(Impossible, match="No hay objetivos en el radio."):
            item.consumable.activate(ItemAction(player, item, target_xy=(3, 3)))
        assert item in player.inventory.items


class TestConfusionConsumable:
    def _make_scroll(self, player: Actor) -> Item:
        return Item(
            name="Pergamino de confusion",
            consumable=ConfusionConsumable(number_of_turns=5),
        )

    def test_get_action_adds_target_prompt_and_returns_ranged_handler(self):
        player, engine, gm = make_world()
        item = self._make_scroll(player)
        put_in_inventory(player, item)
        handler = item.consumable.get_action(player)
        assert isinstance(handler, SingleRangedAttackHandler)
        assert last_message(engine).plain_text == "Seleccione un objetivo."
        assert last_message(engine).fg == color.needs_target

    def test_activate_confuses_target_and_consumes(self):
        player, engine, gm = make_world()
        enemy = spawn(make_actor(name="Orco", hp=20), gm)
        enemy.x, enemy.y = 3, 3
        original_ai = enemy.ai
        gm.visible[3, 3] = True
        item = self._make_scroll(player)
        put_in_inventory(player, item)
        item.consumable.activate(ItemAction(player, item, target_xy=(3, 3)))
        assert enemy.ai is not original_ai
        assert enemy.ai.entity is enemy
        assert enemy.ai.previous_ai is original_ai
        assert enemy.ai.turns_remaining == 5
        assert item not in player.inventory.items
        assert last_message(engine).plain_text == (
            "Los ojos de Orco parecen distraidos, como empieza a dar tumbos."
        )
        assert last_message(engine).fg == color.status_effect_applied

    def test_activate_on_invisible_tile_raises_impossible(self):
        player, engine, gm = make_world()
        enemy = spawn(make_actor(hp=20), gm)
        enemy.x, enemy.y = 3, 3
        gm.visible[3, 3] = False
        item = self._make_scroll(player)
        put_in_inventory(player, item)
        with pytest.raises(
            Impossible, match="No puedes disparar a un lugar que no puedes ver."
        ):
            item.consumable.activate(ItemAction(player, item, target_xy=(3, 3)))
        assert enemy.ai is not None
        assert item in player.inventory.items

    def test_activate_on_empty_visible_tile_raises_impossible(self):
        player, engine, gm = make_world()
        gm.visible[3, 3] = True  # visible but no actor there
        item = self._make_scroll(player)
        put_in_inventory(player, item)
        with pytest.raises(
            Impossible, match="Debes seleccionar a un enemigo como objetivo."
        ):
            item.consumable.activate(ItemAction(player, item, target_xy=(3, 3)))
        assert item in player.inventory.items

    def test_activate_on_self_raises_impossible(self):
        player, engine, gm = make_world()
        gm.visible[player.x, player.y] = True
        item = self._make_scroll(player)
        put_in_inventory(player, item)
        with pytest.raises(Impossible, match="No puedes confundirte a ti mismo."):
            item.consumable.activate(
                ItemAction(player, item, target_xy=(player.x, player.y))
            )
        assert item in player.inventory.items


class TestScrollConsumables:
    def test_defensive_scroll_activates_bonus_consumes_and_logs(self):
        player, engine, gm = make_world()
        item = Item(
            name="Pergamino defensivo",
            consumable=DefensiveScrollConsumable(defense_bonus=2, number_of_turns=5),
        )
        put_in_inventory(player, item)
        item.consumable.activate(ItemAction(player, item))
        assert player.fighter.temp_defense_bonus == 2
        assert player.fighter.defense_bonus_turns == 5
        assert item not in player.inventory.items
        assert last_message(engine).plain_text == (
            "Player siente su piel endurecerse, ganando 2 puntos de defensa durante 5 turnos."
        )
        assert last_message(engine).fg == color.status_effect_applied

    def test_invisibility_scroll_sets_turns_consumes_and_logs(self):
        player, engine, gm = make_world()
        item = Item(
            name="Pergamino de invisibilidad",
            consumable=InvisibilityScrollConsumable(number_of_turns=4),
        )
        put_in_inventory(player, item)
        item.consumable.activate(ItemAction(player, item))
        assert player.invisibility_turns == 4
        assert player.invisible is True
        assert item not in player.inventory.items
        assert last_message(engine).plain_text == (
            "Player se desvanece en el aire, volviendose invisible durante 4 turnos."
        )

    def test_immunity_scroll_activates_defensive_mode_consumes_and_logs(self):
        player, engine, gm = make_world()
        item = Item(
            name="Pergamino de inmunidad",
            consumable=ImmunityScrollConsumable(number_of_turns=3),
        )
        put_in_inventory(player, item)
        item.consumable.activate(ItemAction(player, item))
        assert player.fighter.defensive_turns == 3
        assert item not in player.inventory.items
        assert last_message(engine).plain_text == (
            "Player es completamente inmune durante 3 turnos!"
        )
        assert last_message(engine).fg == color.status_effect_applied


class TestFoodConsumable:
    def test_activate_restores_hunger_consumes_and_logs(self):
        player, engine, gm = make_world()
        player.hunger = Hunger(max_hunger=1000)
        player.hunger.parent = player
        player.hunger.current_hunger = 400
        item = Item(name="Pan", consumable=FoodConsumable(hunger_restore=300))
        put_in_inventory(player, item)
        item.consumable.activate(ItemAction(player, item))
        assert player.hunger.current_hunger == 700
        assert item not in player.inventory.items
        assert last_message(engine).plain_text == "Has comido Pan."
        assert player.fighter.temp_defense_bonus == 0
        assert player.fighter.temp_power_bonus == 0

    def test_activate_without_hunger_component_raises_impossible(self):
        player, engine, gm = make_world()
        item = Item(name="Pan", consumable=FoodConsumable(hunger_restore=300))
        put_in_inventory(player, item)
        # make_actor builds the player without a hunger component
        assert not hasattr(player, "hunger")
        with pytest.raises(Impossible, match="No puedes comer esto."):
            item.consumable.activate(ItemAction(player, item))
        assert item in player.inventory.items  # not consumed

    def test_activate_with_defense_buff_applies_bonus_and_logs_both_messages(self):
        player, engine, gm = make_world()
        player.hunger = Hunger(max_hunger=1000)
        player.hunger.parent = player
        player.hunger.current_hunger = 400
        item = Item(
            name="Queso",
            consumable=FoodConsumable(
                hunger_restore=100, defense_bonus=2, defense_turns=5
            ),
        )
        put_in_inventory(player, item)
        item.consumable.activate(ItemAction(player, item))
        assert player.hunger.current_hunger == 500
        assert player.fighter.temp_defense_bonus == 2
        assert player.fighter.defense_bonus_turns == 5
        assert message_texts(engine) == [
            "Ganas 2 puntos de defensa durante 5 turnos.",
            "Has comido Queso.",
        ]

    def test_activate_with_power_buff_sets_temp_bonus_and_turns(self):
        player, engine, gm = make_world()
        player.hunger = Hunger(max_hunger=1000)
        player.hunger.parent = player
        player.hunger.current_hunger = 400
        item = Item(
            name="Estofado",
            consumable=FoodConsumable(
                hunger_restore=100, power_bonus=3, power_turns=6
            ),
        )
        put_in_inventory(player, item)
        item.consumable.activate(ItemAction(player, item))
        assert player.fighter.temp_power_bonus == 3
        assert player.fighter.power_bonus_turns == 6
        assert message_texts(engine) == [
            "Ganas 3 puntos de poder durante 6 turnos.",
            "Has comido Estofado.",
        ]
