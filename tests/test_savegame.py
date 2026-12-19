"""Tests for the versioned save format (core.savegame): magic, checksum, atomic writes.

Pinned behavior:
  - a save/load roundtrip preserves engine state and injects the passed context/console;
  - save() restores the original context/console even when serialization fails;
  - saving is atomic: no `.tmp` leftovers and the old file survives a failed save;
  - a read-only existing save file is never overwritten (PermissionError, file untouched);
  - legacy raw xz saves (pre-versioning) still load;
  - corrupted, truncated, newer-version or non-Engine payloads raise SaveError;
  - load() on a missing path raises the original FileNotFoundError.
"""

import hashlib
import lzma
import os
import pickle
import struct

import pytest

import core.savegame as savegame
import core.tile_types as tile_types
from components.ai import BaseAI
from components.equipment import Equipment
from components.fighter import Fighter
from components.inventory import Inventory
from components.level import Level
from core.engine import Engine
from core.game_map import GameMap
from entities.entity import Actor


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


def test_save_then_load_roundtrip_preserves_state(tmp_path):
    player = make_player()
    engine = make_engine(player)
    engine.turn_count = 7
    context, console = object(), object()
    engine.context = context
    engine.console = console
    path = tmp_path / "savegame-roundtrip.sav"

    savegame.save(engine, str(path))

    # El motor conserva exactamente sus objetos de contexto y consola tras el guardado
    # (los guarda _body y los restaura en su finally).
    assert engine.context is context
    assert engine.console is console

    loaded = savegame.load(str(path), context, console)

    assert isinstance(loaded, Engine)
    assert loaded.player.name == engine.player.name
    assert loaded.turn_count == 7
    assert loaded.game_map.width == engine.game_map.width
    assert loaded.game_map.height == engine.game_map.height
    assert loaded.context is context
    assert loaded.console is console


def test_successful_save_leaves_no_temp_files(tmp_path):
    player = make_player()
    engine = make_engine(player)
    path = tmp_path / "savegame-clean.sav"

    savegame.save(engine, str(path))

    assert [p.name for p in tmp_path.iterdir()] == [path.name]


def test_failed_save_keeps_the_old_file_and_leaves_no_temp_files(tmp_path, monkeypatch):
    player = make_player()
    engine = make_engine(player)
    path = tmp_path / "savegame-atomic.sav"
    path.write_bytes(b"old-bytes")

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(savegame.pickle, "dumps", boom)

    with pytest.raises(RuntimeError):
        savegame.save(engine, str(path))

    assert path.read_bytes() == b"old-bytes"
    assert list(tmp_path.iterdir()) == [path]


def test_failed_serialization_restores_the_original_context_and_console(tmp_path, monkeypatch):
    player = make_player()
    engine = make_engine(player)
    context, console = object(), object()
    engine.context = context
    engine.console = console

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(savegame.pickle, "dumps", boom)

    with pytest.raises(RuntimeError):
        savegame.save(engine, str(tmp_path / "savegame-restore.sav"))

    assert engine.context is context
    assert engine.console is console


def test_failed_fsync_leaves_no_temp_files_and_keeps_the_old_file(tmp_path, monkeypatch):
    player = make_player()
    engine = make_engine(player)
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
    player = make_player()
    engine = make_engine(player)
    path = tmp_path / "savegame-replace.sav"
    path.write_bytes(b"old-bytes")

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(savegame.os, "replace", boom)

    with pytest.raises(RuntimeError):
        savegame.save(engine, str(path))

    assert path.read_bytes() == b"old-bytes"
    assert list(tmp_path.iterdir()) == [path]


def test_legacy_raw_xz_save_still_loads(tmp_path):
    player = make_player()
    engine = make_engine(player)
    path = tmp_path / "legacy.sav"
    path.write_bytes(lzma.compress(pickle.dumps(engine)))

    loaded = savegame.loads(path.read_bytes())
    assert isinstance(loaded, Engine)
    assert loaded.player.name == engine.player.name

    loaded = savegame.load(str(path), "ctx", "console")
    assert loaded.context == "ctx"
    assert loaded.console == "console"


def test_corrupted_body_raises_saveerror():
    engine = make_engine(make_player())
    data = bytearray(savegame.dumps(engine))
    # Un byte dentro del body (tras la cabecera de 44 bytes).
    data[len(data) // 2] ^= 0xFF

    with pytest.raises(savegame.SaveError):
        savegame.loads(bytes(data))


def test_truncated_file_raises_saveerror():
    engine = make_engine(make_player())
    data = savegame.dumps(engine)

    with pytest.raises(savegame.SaveError):
        savegame.loads(data[: len(data) // 2])


def test_newer_version_raises_saveerror_naming_the_version():
    engine = make_engine(make_player())
    data = bytearray(savegame.dumps(engine))
    struct.pack_into("<I", data, len(savegame.MAGIC), 999)

    with pytest.raises(savegame.SaveError) as excinfo:
        savegame.loads(bytes(data))

    assert "999" in str(excinfo.value)
    assert str(savegame.SAVE_VERSION) in str(excinfo.value)


def test_valid_envelope_with_non_engine_payload_raises_saveerror():
    body = lzma.compress(pickle.dumps(["not", "an", "engine"]))
    envelope = (
        savegame.MAGIC
        + struct.pack("<I", savegame.SAVE_VERSION)
        + hashlib.sha256(body).digest()
        + body
    )

    with pytest.raises(savegame.SaveError):
        savegame.loads(envelope)


# geteuid no existe en Windows: alli el test corre y chmod marca el archivo de solo
# lectura, que es exactamente lo que el guard de save() debe rechazar.
@pytest.mark.skipif(
    getattr(os, "geteuid", lambda: 1)() == 0,
    reason="root ignora los permisos de lectura/escritura de los archivos",
)
def test_save_refuses_to_overwrite_a_read_only_file(tmp_path):
    player = make_player()
    engine = make_engine(player)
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
