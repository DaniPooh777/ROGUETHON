"""Regression tests for player death and save-file location (Fase 1).

Pinned behavior:
  - the player's death never awards experience to the player;
  - the save file is addressed through core.paths, independent of the cwd;
  - dying as the player removes that resolved save file and nothing else;
  - no module other than core.paths hardcodes the save file name.
"""

import ast
import pathlib

import core.tile_types as tile_types
from components.ai import BaseAI
from components.equipment import Equipment
from components.fighter import Fighter
from components.inventory import Inventory
from components.level import Level
from core.engine import Engine
from core.game_map import GameMap
from entities.entity import Actor
from ui import colors as color

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SKIPPED_DIRS = {
    ".git",
    ".atl",
    ".ruff_cache",
    "venv",
    ".venv",
    "build",
    "dist",
    "saves",
    "sdd",
    "tests",
    "__pycache__",
}
SAVE_NAME = "savegame.sav"


def make_player(level=None, x=5, y=5):
    return Actor(
        x=x,
        y=y,
        name="Player",
        ai_cls=BaseAI,
        equipment=Equipment(),
        fighter=Fighter(hp=30, base_defense=2, base_power=5),
        inventory=Inventory(capacity=26),
        level=level or Level(level_up_base=200),
    )


def make_engine(player, size=20):
    engine = Engine(player, None, None)
    game_map = GameMap(engine, size, size, entities=[player])
    engine.game_map = game_map
    player.place(player.x, player.y, game_map)
    game_map.tiles[2:18, 2:18] = tile_types.floor
    return engine


def kill(player):
    player.fighter.hp = 0


def test_player_death_does_not_award_xp_to_the_player(tmp_path, monkeypatch):
    from core import paths

    monkeypatch.setattr(paths, "game_root", lambda: str(tmp_path))
    level = Level(current_level=1, current_xp=0, level_up_base=200, xp_given=40)
    player = make_player(level=level)
    engine = make_engine(player)

    kill(player)

    assert player.fighter.hp == 0
    assert player.level.current_xp == 0
    assert [m.plain_text for m in engine.message_log.messages] == ["Has muerto"]


def test_player_death_marks_the_corpse_and_logs_the_death_message(tmp_path, monkeypatch):
    from core import paths

    monkeypatch.setattr(paths, "game_root", lambda: str(tmp_path))
    player = make_player()
    engine = make_engine(player)

    kill(player)

    assert player.char == "%"
    assert player.blocks_movement is False
    assert player.ai is None
    messages = engine.message_log.messages
    assert [(m.plain_text, m.fg) for m in messages] == [("Has muerto", color.player_die)]


def test_save_game_path_is_absolute_and_independent_of_the_working_directory(tmp_path, monkeypatch):
    from core import paths

    monkeypatch.setattr(paths, "game_root", lambda: str(tmp_path))
    first = paths.save_game_path()
    monkeypatch.chdir(tmp_path)
    second = paths.save_game_path()

    assert first == second
    assert first.endswith(SAVE_NAME)
    assert pathlib.Path(first).is_absolute()


def test_player_death_removes_the_resolved_save_file_not_a_cwd_relative_one(tmp_path, monkeypatch):
    from core import paths

    save_dir = tmp_path / "game"
    save_dir.mkdir()
    monkeypatch.setattr(paths, "game_root", lambda: str(save_dir))
    real_save = save_dir / SAVE_NAME
    real_save.write_bytes(b"real-save")

    cwd_dir = tmp_path / "cwd"
    cwd_dir.mkdir()
    decoy = cwd_dir / SAVE_NAME
    decoy.write_bytes(b"decoy")
    monkeypatch.chdir(cwd_dir)

    player = make_player()
    _engine = make_engine(player)
    kill(player)

    assert not real_save.exists()
    assert decoy.exists()


def test_only_core_paths_hardcodes_the_save_file_name():
    offenders = []
    for path in REPO_ROOT.rglob("*.py"):
        relative = path.relative_to(REPO_ROOT)
        if any(part in SKIPPED_DIRS for part in relative.parts[:-1]):
            continue
        if relative.as_posix() == "core/paths.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant):
                continue
            value = node.value
            if isinstance(value, bytes):
                value = value.decode("utf-8", errors="replace")
            if isinstance(value, str) and SAVE_NAME in value:
                offenders.append(f"{relative}:{node.lineno}")

    assert offenders == []
