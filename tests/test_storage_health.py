import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import backup_database as backup
import verify_storage_health as health

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def folder(root, seconds, now=NOW):
    stamp = (now - timedelta(seconds=seconds)).strftime("%Y%m%d_%H%M%S_%f")
    path = root / f"set_{stamp}_abcdef123456"
    path.mkdir(mode=0o700)
    return path


@pytest.mark.parametrize("age,code", [(-1, 1), (0, 0), (86400, 0), (86401, 1)])
def test_age(tmp_path, monkeypatch, age, code):
    tmp_path.chmod(0o700)
    folder(tmp_path, age)
    monkeypatch.setattr(health, "verify", lambda p: None)
    assert health.newest(tmp_path, 24, NOW)[0] == code


def test_pending_only(tmp_path):
    tmp_path.chmod(0o700)
    (tmp_path / ".pending-test").mkdir()
    assert health.newest(tmp_path, 24)[0] == 1


@pytest.mark.parametrize("offset,code", [(-1, 1), (0, 0), (1, 0)])
def test_space(monkeypatch, tmp_path, offset, code):
    usage = SimpleNamespace(free=health.MIB + offset)
    monkeypatch.setattr(health.shutil, "disk_usage", lambda p: usage)
    assert health.capacity(tmp_path, 1)[0] == code


def test_missing(tmp_path):
    assert health.check(tmp_path) == 1
    assert not list(tmp_path.iterdir())


def test_bad_schema(tmp_path):
    path = tmp_path / "sample.db"
    path.touch(mode=0o600)
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE events(other TEXT)")
    assert health.database(path, health.MAIN)[0] == 1


def test_incomplete(tmp_path, monkeypatch):
    def broken(*args):
        raise PermissionError

    monkeypatch.setattr(health, "capacity", broken)
    assert health.check(tmp_path) == 2


@pytest.mark.parametrize("option", ["--max-age-hours", "--min-free-mib"])
def test_limit(monkeypatch, option):
    monkeypatch.setattr(sys, "argv", ["health", option, "0"])
    with pytest.raises(SystemExit) as exc:
        health.main()
    assert exc.value.code == 2


def test_pair(tmp_path, test_db, queue, monkeypatch):
    monkeypatch.setattr(backup, "BASE_DIR", tmp_path)
    for src, name, config in zip((test_db, queue.db_path), health.FILES, ("DB_PATH", "QUEUE_DB_PATH")):
        path = tmp_path / name
        path.touch(mode=0o600)
        with closing(sqlite3.connect(src)) as source, closing(sqlite3.connect(path)) as target:
            source.backup(target)
            target.execute("PRAGMA journal_mode=DELETE")
        monkeypatch.setattr(backup, config, path)
    backup.backup_databases()
    monkeypatch.setattr(health, "capacity", lambda *args: (0, "ok"))
    assert health.check(tmp_path) == 0
    monkeypatch.setattr(health, "acceptance", lambda root, hours: 2)
    assert health.check(tmp_path, deep=True) == 2
    folder(tmp_path / "backups", -3600, datetime.now(timezone.utc))
    assert health.check(tmp_path) == 1
