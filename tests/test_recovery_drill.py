from pathlib import Path

import pytest

import backup_database as backup
import verify_recovery as recovery


@pytest.fixture
def folder(tmp_path, test_db, queue, monkeypatch):
    queue.record("111111", "100")
    queue.prepare_batch()
    for path in (test_db, queue.db_path):
        path.chmod(0o600)
    monkeypatch.setattr(backup, "BASE_DIR", tmp_path)
    monkeypatch.setattr(backup, "DB_PATH", test_db)
    monkeypatch.setattr(backup, "QUEUE_DB_PATH", queue.db_path)
    return Path(backup.backup_databases()[0]).parent


def test_unchanged(folder):
    paths = [*folder.iterdir(), backup.DB_PATH, backup.QUEUE_DB_PATH]
    before = [path.read_bytes() for path in paths]
    assert recovery.drill(folder.parent) == folder.name
    assert before == [path.read_bytes() for path in paths]


@pytest.mark.parametrize("name", ["../escape", "/tmp", "latest", ""])
def test_no_arbitrary_paths(folder, name):
    with pytest.raises(ValueError):
        recovery.drill(folder.parent, name)


@pytest.mark.parametrize("name", [*recovery.FILES, recovery.MANIFEST])
def test_tampered(folder, name):
    (folder / name).write_bytes(b"broken")
    with pytest.raises(ValueError):
        recovery.drill(folder.parent)


def test_no_silent_fallback(folder):
    newer = folder.parent / "set_99991231_235959_999999_abcdef123456"
    newer.mkdir(mode=0o700)
    with pytest.raises(ValueError):
        recovery.drill(folder.parent)
    assert recovery.drill(folder.parent, folder.name) == folder.name


@pytest.mark.parametrize("fail", [False, True])
def test_cleanup(folder, monkeypatch, fail):
    seen = []
    original = recovery.exercise

    def observe(path, queue):
        seen.append(path)
        assert path.parent != folder
        if queue and fail:
            raise ValueError("simulated failure")
        original(path, queue)

    monkeypatch.setattr(recovery, "exercise", observe)
    if fail:
        with pytest.raises(ValueError, match="simulated failure"):
            recovery.drill(folder.parent)
    else:
        recovery.drill(folder.parent)
    assert len(seen) == 2
    assert all(not path.parent.exists() for path in seen)
