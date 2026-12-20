import subprocess

import pytest

import separate_token
from security import bot_token
from verify_secrets import audit


@pytest.fixture
def files(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (root / ".gitignore").write_text(".env\n")
    path = root / ".env"
    target = tmp_path / "private" / "discord.token"
    monkeypatch.setattr(bot_token, "location", lambda: target)
    monkeypatch.setattr(separate_token, "location", lambda: target)
    monkeypatch.delenv("DISCORD_TOKEN", raising=False)
    monkeypatch.delenv("ARGUS_API_KEY", raising=False)
    names = ("INGESTION", "LOCAL_ANALYTICS", "REPORTING", "ADMINISTRATION")
    data = "DISCORD_TOKEN='test-token'\r\n" + "".join(
        f"ARGUS_{name}_KEY={char * 64}\r\n" for name, char in zip(names, "abcd")
    )
    path.write_bytes(data.encode())
    path.chmod(0o600)
    return root, path, target


def test_preview(files):
    root, path, target = files
    before = path.read_bytes()
    separate_token.migrate(root)
    assert path.read_bytes() == before and not target.exists()


def test_migration(files, capsys):
    root, path, target = files
    before = path.read_bytes()
    separate_token.migrate(root, True)
    assert path.read_bytes() == before.split(b"\n", 1)[1]
    assert bot_token.read_token() == "test-token"
    assert target.stat().st_mode & 0o777 == 0o600
    assert not audit(root, {})
    assert "test-token" not in str(capsys.readouterr())


@pytest.mark.parametrize("case", ["duplicate", "different", "symlink", "permissions", "export"])
def test_refuse(files, case, monkeypatch):
    root, path, target = files
    target.parent.mkdir(mode=0o700)
    if case == "duplicate":
        path.write_bytes(path.read_bytes() + b"DISCORD_TOKEN=other\n")
    elif case == "different":
        target.write_text("different")
        target.chmod(0o600)
    elif case == "symlink":
        target.symlink_to(path)
    elif case == "permissions":
        target.parent.chmod(0o755)
    else:
        monkeypatch.setenv("DISCORD_TOKEN", "override")
    before = path.read_bytes()
    with pytest.raises((OSError, ValueError)):
        separate_token.migrate(root, True)
    assert path.read_bytes() == before


def test_resume_verified_copy(files):
    root, _, target = files
    target.parent.mkdir(mode=0o700)
    target.write_text("test-token")
    target.chmod(0o600)
    separate_token.migrate(root, True)
    assert not audit(root, {})
