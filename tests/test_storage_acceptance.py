import os
import sqlite3
import subprocess
import sys
from contextlib import closing

import pytest

import backup_database as backup
import verify_storage_acceptance as checks


@pytest.fixture(autouse=True)
def private_test_permissions():

    previous_mask = os.umask(0o077)

    try:

        yield

    finally:

        os.umask(previous_mask)

@pytest.fixture
def simulated(monkeypatch):
    monkeypatch.setattr(checks, "storage_audit", lambda root: (10, []))
    monkeypatch.setattr(checks, "inspect_db", lambda path, queue: set())
    monkeypatch.setattr(checks, "backup_audit", lambda root: (1, 0, 3))
    monkeypatch.setattr(checks, "drill", lambda root: "set_20200101_010203_000000_abcdef123456")


def test_real_pair(tmp_path, test_db, queue, monkeypatch):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text("*.db\n*.db-*\nbackups/\n")
    tmp_path.chmod(0o700)
    main = tmp_path / "argus.db"
    pending = tmp_path / "argus_queue.db"
    for src, dst in ((test_db, main), (queue.db_path, pending)):
        with closing(sqlite3.connect(src)) as source, closing(sqlite3.connect(dst)) as target:
            source.backup(target)
            target.execute("PRAGMA journal_mode=DELETE")
    for path in (main, pending):
        path.chmod(0o600)
    monkeypatch.setattr(backup, "BASE_DIR", tmp_path)
    monkeypatch.setattr(backup, "DB_PATH", main)
    monkeypatch.setattr(backup, "QUEUE_DB_PATH", pending)
    backup.backup_databases()
    assert checks.acceptance(tmp_path, 24) == 0


@pytest.mark.parametrize("limit,expected", [(None, 0), (1, 1)])
def test_age(simulated, tmp_path, limit, expected):
    assert checks.acceptance(tmp_path, limit) == expected


@pytest.mark.parametrize("result", [(0, 0, 3), (1, 1, 0)])
def test_backup_issue(simulated, tmp_path, monkeypatch, result):
    monkeypatch.setattr(checks, "backup_audit", lambda root: result)
    assert checks.acceptance(tmp_path) == 1


@pytest.mark.parametrize("name", ["storage_audit", "inspect_db", "backup_audit", "drill"])
def test_failure(simulated, tmp_path, monkeypatch, capsys, name):
    def fail(*args, **kwargs):
        raise OSError("private-sentinel")
    monkeypatch.setattr(checks, name, fail)
    assert checks.acceptance(tmp_path) == 2
    output = capsys.readouterr().out
    assert "private-sentinel" not in output
    assert "Recovery drill" in output


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf"])
def test_invalid_age(monkeypatch, value):
    monkeypatch.setattr(sys, "argv", ["check", "--max-age-hours", value])
    with pytest.raises(SystemExit) as exc:
        checks.main()
    assert exc.value.code == 2
