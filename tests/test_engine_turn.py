"""Regression tests for turn advancement (Fase 1 bug: turn_count never advanced).

Pinned behavior:
  - a successful player action advances engine.turn_count by exactly 1;
  - an Impossible action does not advance it;
  - a task scheduled N turns ahead runs once, after N successful turns.
"""

import core.tile_types as tile_types
from components.ai import BaseAI
from components.equipment import Equipment
from components.fighter import Fighter
from components.inventory import Inventory
from components.level import Level
from core.engine import Engine
from core.game_map import GameMap
from entities.entity import Actor
from systems.actions import TakeStairsAction, WaitAction
from ui.input_handlers import MainGameEventHandler


def make_player(x=5, y=5):
    return Actor(
        x=x,
        y=y,
        name="Player",
        ai_cls=BaseAI,
        equipment=Equipment(),
        fighter=Fighter(hp=30, base_defense=2, base_power=5),
        inventory=Inventory(capacity=26),
        level=Level(level_up_base=200),
    )


def make_engine(player, size=20):
    engine = Engine(player, None, None)
    game_map = GameMap(engine, size, size, entities=[player])
    engine.game_map = game_map
    player.place(player.x, player.y, game_map)
    game_map.tiles[2:18, 2:18] = tile_types.floor
    return engine


def test_successful_action_advances_turn_count_by_one():
    player = make_player()
    engine = make_engine(player)
    handler = MainGameEventHandler(engine)

    assert handler.handle_action(WaitAction(player)) is True

    assert engine.turn_count == 1


def test_impossible_action_does_not_advance_turn_count():
    player = make_player()  # standing on plain floor, not on stairs
    engine = make_engine(player)
    handler = MainGameEventHandler(engine)

    assert handler.handle_action(TakeStairsAction(player)) is False

    assert engine.turn_count == 0


def test_scheduled_task_runs_once_after_the_requested_number_of_turns():
    player = make_player()
    engine = make_engine(player)
    handler = MainGameEventHandler(engine)
    fired = []
    engine.schedule_task(2, lambda: fired.append(engine.turn_count))

    handler.handle_action(WaitAction(player))
    engine.process_scheduled_tasks()
    assert fired == []

    handler.handle_action(WaitAction(player))
    engine.process_scheduled_tasks()
    assert fired == [2]
    assert engine.scheduled_tasks == []
