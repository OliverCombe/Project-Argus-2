import sqlite3
import subprocess
from contextlib import closing
from types import SimpleNamespace

import pytest

import monitor_incidents as m


@pytest.mark.parametrize("name,code,out,status", [
    ("runtime", 0, b"PASS | ok\n" * 4, "PASS"),
    ("runtime", 0, b"", "INCOMPLETE"),
    ("runtime", 1, b"REVIEW | bot", "REVIEW"),
    ("delivery", 0, b"INFO | Work outstanding", "BUSY"),
    ("delivery", 0, b"PASS | Queue empty", "PASS"),
    ("storage", 0, b"Storage health: PASS", "PASS"),
    ("storage", 1, b"REVIEW | Disk", "REVIEW"),
    ("storage", 1, b"", "INCOMPLETE"),
    ("delivery", 2, b"INCOMPLETE", "INCOMPLETE"),
    ("runtime", -9, b"", "INCOMPLETE"),
])
def test_probe(monkeypatch, name, code, out, status):
    result = SimpleNamespace(returncode=code, stdout=out)
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **kw: result)
    assert m.probe(name) == status


@pytest.mark.parametrize("error", [OSError(), subprocess.TimeoutExpired("test", 1)])
def test_failure(monkeypatch, error):
    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(m.subprocess, "run", fail)
    assert m.probe("runtime") == "INCOMPLETE"


def test_lifecycle(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "private"
    states = {"delivery": "BUSY"}
    monkeypatch.setattr(m, "probe", lambda name: states.get(name, "PASS"))
    for status, code, action in [
        ("BUSY", 0, "BUSY"), ("REVIEW", 1, "OPENED #1"),
        ("REVIEW", 1, "ONGOING #1"), ("INCOMPLETE", 2, "ONGOING #1"),
        ("BUSY", 1, "HELD #1"), ("PASS", 0, "RESOLVED #1"),
        ("PASS", 0, "HEALTHY"), ("REVIEW", 1, "OPENED #2"),
    ]:
        states["delivery"] = status
        assert m.monitor(folder) == code
        assert f"delivery | {status} | {action}" in capsys.readouterr().out
    monkeypatch.setattr(m, "probe", lambda name: pytest.fail("history ran probes"))
    assert m.monitor(folder, True) == 0
    assert "observations 3" in capsys.readouterr().out
    with closing(sqlite3.connect(folder / "incidents.db")) as db:
        assert db.execute("SELECT observations, resolved IS NULL FROM incidents ORDER BY id").fetchall() == [(3, 0), (1, 1)]


def test_independent(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "private"
    monkeypatch.setattr(m, "probe", lambda name: "INCOMPLETE")
    assert m.monitor(folder) == 2
    assert capsys.readouterr().out.count("OPENED") == 3
    monkeypatch.setattr(m, "probe", lambda name: "PASS" if name == "storage" else "REVIEW")
    assert m.monitor(folder) == 1
    assert capsys.readouterr().out.count("RESOLVED") == 1


def test_overlap(tmp_path, monkeypatch):
    folder = tmp_path / "private"

    def probe(name):
        with pytest.raises(BlockingIOError):
            m.monitor(folder)
        return "PASS"

    monkeypatch.setattr(m, "probe", probe)
    assert m.monitor(folder) == 0


def test_permissions(tmp_path):
    tmp_path.chmod(0o755)
    with pytest.raises(PermissionError):
        m.monitor(tmp_path, True)


def test_symlink(tmp_path):
    tmp_path.chmod(0o700)
    (tmp_path / "incidents.db").symlink_to(tmp_path / "target")
    with pytest.raises(OSError):
        m.monitor(tmp_path, True)
    assert not (tmp_path / "target").exists()


def test_lock_separate_from_sqlite(tmp_path, monkeypatch):
    folder = tmp_path / "private"
    original = m.fcntl.flock

    def verify_lock(fd, flags):
        assert m.os.path.samefile(fd, folder / "monitor.lock")
        return original(fd, flags)

    monkeypatch.setattr(m.fcntl, "flock", verify_lock)
    monkeypatch.setattr(m, "probe", lambda name: "REVIEW")
    assert m.monitor(folder) == 1
    assert not (folder / "monitor.lock").samefile(folder / "incidents.db")
    assert m.monitor(folder, True) == 0


def test_lock_symlink(tmp_path):
    tmp_path.chmod(0o700)
    (tmp_path / "monitor.lock").symlink_to(tmp_path / "target")
    with pytest.raises(OSError):
        m.monitor(tmp_path, True)
    assert not (tmp_path / "target").exists()
