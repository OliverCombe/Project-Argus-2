from subprocess import CompletedProcess
from unittest.mock import Mock

import pytest

import services


@pytest.mark.parametrize("name", ["api", "bot"])
@pytest.mark.parametrize("case", ["running", "registered", "absent", "missing", "error"])
def test_start(monkeypatch, tmp_path, name, case):
    target = f"{services.DOMAIN}/{services.SERVICES[name]}"
    path = tmp_path / f"{services.SERVICES[name]}.plist"
    if case != "missing":
        path.touch()
    code = {"error": 5, "absent": 113, "missing": 113}.get(case, 0)
    output = "state = running" if case == "running" else "state = waiting"
    probe = Mock(return_value=CompletedProcess([], code, output, ""))
    action = Mock(return_value=0)
    monkeypatch.setattr(services, "AGENTS_DIR", tmp_path)
    monkeypatch.setattr(services.subprocess, "run", probe)
    monkeypatch.setattr(services, "execute", action)
    assert services.start(name) == int(case in ("missing", "error"))
    assert probe.call_args.args[0] == ["launchctl", "print", target]
    if case == "registered":
        action.assert_called_once_with("kickstart", target)
    elif case == "absent":
        action.assert_called_once_with("bootstrap", services.DOMAIN, str(path))
    else:
        action.assert_not_called()
