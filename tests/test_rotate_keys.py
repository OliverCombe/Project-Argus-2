import pytest
from dotenv import dotenv_values

import rotate_keys as rk


@pytest.fixture
def setup_env(tmp_path, monkeypatch):
    monkeypatch.setattr(rk, "audit", lambda *_: [])
    path = tmp_path / ".env"
    data = "# preserved\r\nDISCORD_TOKEN=fake-token\r\n"
    for i, name in enumerate(rk.NAMES):
        monkeypatch.delenv(name, raising=False)
        data += f'{name}="{str(i) * 64}" # role\r\n'
    path.write_bytes(data.encode())
    path.chmod(0o600)
    return path


def test_keep(setup_env, capsys):
    path = setup_env
    before = dotenv_values(path)
    answers = iter(["ROTATE", "KEEP"])
    rk.rotate(path.parent, lambda _: next(answers))
    after = dotenv_values(path)
    assert before["DISCORD_TOKEN"] == after["DISCORD_TOKEN"]
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.read_bytes().count(b" # role\r\n") == 4
    assert len({after[k] for k in rk.NAMES}) == 4
    output = capsys.readouterr().out
    for key in rk.NAMES:
        assert after[key] not in before.values()
        assert after[key] not in output and before[key] not in output


@pytest.mark.parametrize("mode", ["cancel", "rollback", "dry", "eof", "interrupt"])
def test_unchanged(setup_env, mode):
    path = setup_env
    original = path.read_bytes()

    def answer(prompt):
        if mode == "cancel":
            return "NO"
        if "ROTATE" in prompt:
            return "ROTATE"
        if mode == "interrupt":
            raise KeyboardInterrupt
        if mode == "eof":
            raise EOFError
        return "ROLLBACK"

    if mode in ("interrupt", "eof"):
        with pytest.raises((KeyboardInterrupt, EOFError)):
            rk.rotate(path.parent, answer)
    else:
        rk.rotate(path.parent, answer, mode == "dry")
    assert path.read_bytes() == original


@pytest.mark.parametrize("case", ["duplicate", "missing", "readonly", "export", "collision"])
def test_refuse(setup_env, monkeypatch, case):
    path = setup_env
    if case == "duplicate":
        path.write_bytes(path.read_bytes() + path.read_bytes())
    elif case == "missing":
        path.write_text("")
    elif case == "readonly":
        path.chmod(0o400)
    elif case == "export":
        monkeypatch.setenv(rk.NAMES[0], "0" * 64)
    else:
        monkeypatch.setattr(rk.secrets, "token_hex", lambda _: "0" * 64)
    original = path.read_bytes()
    with pytest.raises(ValueError):
        rk.rotate(path.parent, lambda _: "ROTATE")
    assert path.read_bytes() == original


def test_preserve_external_edit(setup_env):
    path = setup_env

    def answer(_):
        path.write_text("changed")
        return "ROTATE"

    with pytest.raises(ValueError):
        rk.rotate(path.parent, answer)
    assert path.read_text() == "changed"
    assert not list(path.parent.glob(".argus-rotate-*"))
