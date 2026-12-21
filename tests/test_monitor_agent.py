import json
import plistlib
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import monitor_agent as agent


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "STATE", tmp_path / "state")
    monkeypatch.setattr(agent, "PLIST", tmp_path / "test.plist")
    monkeypatch.setattr(agent.subprocess, "run", lambda *a, **kw: pytest.fail("unexpected process"))


def test_prepare(monkeypatch):
    monkeypatch.setattr(sys, "executable", "/example path/.venv/bin/python")
    agent.prepare()
    agent.prepare()
    data = plistlib.loads(agent.PLIST.read_bytes())
    assert data["ProgramArguments"] == [sys.executable, str(agent.ROOT / "monitor_agent.py"), "run"]
    assert data["RunAtLoad"] and data["StartInterval"] == 300
    assert data["Umask"] == 0o077
    assert "EnvironmentVariables" not in data
    assert "KeepAlive" not in data


def test_existing():
    agent.PLIST.write_text("other")
    with pytest.raises(FileExistsError):
        agent.prepare()
    assert agent.PLIST.read_text() == "other"


@pytest.mark.parametrize("checks,delivery,expected", [
    (0, 0, 0), (1, 0, 1), (2, 0, 2), (0, 1, 2), (0, 2, 2), (-9, 0, 2),
])
def test_cycle(monkeypatch, checks, delivery, expected):
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        assert kwargs["timeout"] > 0
        return SimpleNamespace(returncode=checks if len(calls) == 1 else delivery)

    monkeypatch.setattr(agent.subprocess, "run", run)
    assert agent.cycle() == expected
    assert len(calls) == 2
    assert calls[0][1].endswith("monitor_incidents.py")
    assert calls[1][1].endswith("incident_alerts.py")
    assert calls[1][-1] == "--send"
    result = agent.STATE / agent.LAST
    assert result.stat().st_mode & 0o777 == 0o600
    assert json.loads(result.read_text())["checks"] == checks


@pytest.mark.parametrize("failure", [subprocess.TimeoutExpired("test", 1), OSError()])
def test_retry_next_cycle(monkeypatch, failure):
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        if len(calls) == 2:
            raise failure
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(agent.subprocess, "run", run)
    assert agent.cycle() == 2
    assert agent.cycle() == 0
    assert len(calls) == 4


def test_overlap(monkeypatch):
    def execute(*args):
        with pytest.raises(BlockingIOError):
            agent.cycle()
        return 0

    monkeypatch.setattr(agent, "execute", execute)
    assert agent.cycle() == 0


@pytest.mark.parametrize("minutes", [16, -1])
def test_stale(minutes):
    stamp = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    assert agent.display({"completed": stamp.isoformat(), "checks": 0, "delivery": 0}) == 2


def test_bad_permissions():
    agent.STATE.mkdir()
    agent.STATE.chmod(0o755)
    with pytest.raises(PermissionError):
        agent.cycle()
