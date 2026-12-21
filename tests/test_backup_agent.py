import plistlib
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import backup_agent as agent
import backup_database as backup
from verify_backups import FILES, MANIFEST

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def root(tmp_path, monkeypatch):
    tmp_path.chmod(0o700)
    monkeypatch.setattr(
        agent.shutil, "disk_usage", lambda p: SimpleNamespace(free=10**12)
    )
    monkeypatch.setattr(
        backup, "backup_databases", lambda: pytest.fail("unexpected snapshot")
    )
    return tmp_path


def add(root, age):
    stamp = (NOW - age).strftime("%Y%m%d_%H%M%S_%f")
    path = root / f"set_{stamp}_abcdef123456"
    path.mkdir(mode=0o700)
    for name in (*FILES, MANIFEST):
        (path / name).touch(mode=0o600)
    return path


@pytest.mark.parametrize("prune", [True, False])
def test_prepare(root, monkeypatch, prune):
    path = root / "job.plist"
    monkeypatch.setattr(agent, "PLIST", path)
    monkeypatch.setattr(sys, "executable", "/folder with spaces/.venv/bin/python")
    agent.prepare(prune)
    agent.prepare(prune)
    data = plistlib.loads(path.read_bytes())
    assert data["ProgramArguments"][0] == sys.executable
    assert ("--prune" in data["ProgramArguments"]) == prune
    assert data["StartInterval"] == 3600 and data["RunAtLoad"]
    assert "EnvironmentVariables" not in data
    with pytest.raises(FileExistsError):
        agent.prepare(not prune)


def test_boundary(root):
    for i in range(7):
        add(root, timedelta(days=i))
    add(root, agent.RETENTION)
    old = add(root, agent.RETENTION + timedelta(microseconds=1))
    assert agent.candidates(agent.inventory(root), NOW) == [old]


def test_floor(root):
    for i in range(7):
        add(root, timedelta(days=20 + i))
    assert not agent.candidates(agent.inventory(root), NOW)


def test_future(root):
    add(root, timedelta(seconds=-1))
    with pytest.raises(ValueError):
        agent.cycle(root, NOW, False, True)


def test_low_space(root, monkeypatch):
    monkeypatch.setattr(agent.shutil, "disk_usage", lambda p: SimpleNamespace(free=10))
    with pytest.raises(OSError):
        agent.cycle(root, NOW, False, True)


@pytest.mark.parametrize(
    "preview,prune", [(True, True), (True, False), (False, False), (False, True)]
)
def test_policy(root, monkeypatch, preview, prune):
    for i in range(8):
        add(root, timedelta(days=20 + i))
    legacy = root / "argus_legacy.db"
    legacy.touch()
    monkeypatch.setattr(agent, "verify", lambda p: None)
    monkeypatch.setattr(
        backup, "backup_databases", lambda: [add(root, timedelta()) / FILES[0]]
    )
    agent.cycle(root, NOW, preview, prune)
    assert len(agent.inventory(root)) == (8 if preview else (7 if prune else 9))
    assert legacy.exists()


def test_invalid_blocks_deletion(root, monkeypatch):
    old = [add(root, timedelta(days=20 + i)) for i in range(9)]
    monkeypatch.setattr(
        backup, "backup_databases", lambda: [add(root, timedelta()) / FILES[0]]
    )

    def verify(path):
        if path == old[-1]:
            raise ValueError

    monkeypatch.setattr(agent, "verify", verify)
    with pytest.raises(ValueError):
        agent.cycle(root, NOW, False, True)
    assert all(p.exists() for p in old)


def test_real_pair(tmp_path, test_db, queue, monkeypatch):
    folder = tmp_path / "backups"
    folder.mkdir(mode=0o700)
    for path in (test_db, queue.db_path):
        path.chmod(0o600)
    monkeypatch.setattr(backup, "BASE_DIR", tmp_path)
    monkeypatch.setattr(backup, "DB_PATH", test_db)
    monkeypatch.setattr(backup, "QUEUE_DB_PATH", queue.db_path)
    agent.cycle(folder, datetime.now(timezone.utc), False, False)
    (pair,) = agent.inventory(folder)
    stamp = agent.timestamp(pair)
    agent.cycle(folder, stamp + timedelta(hours=11), False, False)
    assert agent.inventory(folder) == [pair]
    agent.cycle(folder, stamp + timedelta(hours=12), False, False)
    assert len(agent.inventory(folder)) == 2


def test_failed_snapshot_preserves_old_sets(root, monkeypatch):
    old = [add(root, timedelta(days=30 + i)) for i in range(9)]

    def fail():
        raise TimeoutError

    monkeypatch.setattr(backup, "backup_databases", fail)
    with pytest.raises(TimeoutError):
        agent.cycle(root, NOW, False, True)
    assert agent.inventory(root) == old
    assert all((p / MANIFEST).exists() for p in old)
