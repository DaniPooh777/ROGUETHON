"""Guard: every ``tile_types.<name>`` referenced by the source must exist.

This is the regression pin for the Fase 1 bug where
``systems/actions.py`` evaluated ``tile_types.hidden_wall_tile`` while
``core/tile_types.py`` only defined floor/wall/down_stairs/door (the old name
was renamed to ``door`` in commit a43465f), so the action crashed with
AttributeError if it ever ran.
"""

import pathlib
import re

import core.tile_types as tile_types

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
TILE_REFERENCE = re.compile(r"tile_types\.([A-Za-z_][A-Za-z0-9_]*)")


def _source_files():
    for path in REPO_ROOT.rglob("*.py"):
        relative_parts = path.relative_to(REPO_ROOT).parts[:-1]
        if any(part in SKIPPED_DIRS for part in relative_parts):
            continue
        yield path


def test_every_tile_type_referenced_in_source_exists():
    missing = []
    for path in _source_files():
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for name in TILE_REFERENCE.findall(line):
                if not hasattr(tile_types, name):
                    missing.append(f"{path.relative_to(REPO_ROOT)}:{lineno} tile_types.{name}")

    assert missing == []


def test_the_guard_scans_the_game_modules():
    scanned = {path.name for path in _source_files()}

    assert "actions.py" in scanned
    assert "input_handlers.py" in scanned
    assert "procgen.py" in scanned
