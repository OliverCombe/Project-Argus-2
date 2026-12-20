import subprocess

import pytest

from verify_secrets import audit


@pytest.fixture
def checkout(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text(".env\n")
    path = tmp_path / ".env"
    path.write_text(
        "DISCORD_TOKEN=test-only-discord\n"
        + "".join(
            f"ARGUS_{role}_KEY={char * 64}\n"
            for role, char in zip(
                ("INGESTION", "LOCAL_ANALYTICS", "REPORTING", "ADMINISTRATION"),
                "abcd",
            )
        )
    )
    path.chmod(0o600)
    return path


@pytest.mark.parametrize("mode", [0o400, 0o600, 0o644, 0o660, 0o700])
def test_permissions(checkout, mode):
    checkout.chmod(mode)
    assert bool(audit(checkout.parent, {})) == (mode not in (0o400, 0o600))


def test_tracked_even_if_ignored(checkout):
    subprocess.run(["git", "add", "-f", ".env"], cwd=checkout.parent, check=True)
    assert "tracked" in audit(checkout.parent, {})[0]


def test_unignored(checkout):
    (checkout.parent / ".gitignore").write_text("!.env\n")
    assert audit(checkout.parent, {})


@pytest.mark.parametrize("kind", ["missing", "symlink", "hardlink"])
def test_unsafe_path(checkout, kind):
    source = checkout.rename(checkout.parent / "other")
    if kind == "symlink":
        checkout.symlink_to(source)
    elif kind == "hardlink":
        import os

        os.link(source, checkout)
    assert audit(checkout.parent, {})


@pytest.mark.parametrize("old,new", [
    ("test-only-discord", ""),
    ("test-only-discord", "a" * 64),
    ("a" * 64, "b" * 64),
    ("a" * 64, "private-invalid-value"),
    ("DISCORD_TOKEN=", "ARGUS_API_KEY=old-secret\nDISCORD_TOKEN="),
])
def test_redacted_errors(checkout, old, new, capsys):
    checkout.write_text(checkout.read_text().replace(old, new))
    issues = audit(checkout.parent, {})
    assert issues
    output = str(issues) + str(capsys.readouterr())
    for secret in ("test-only-discord", "old-secret", "private-invalid-value", "b" * 64):
        assert secret not in output


@pytest.mark.parametrize("key", ["DISCORD_TOKEN", "ARGUS_REPORTING_KEY", "ARGUS_API_KEY"])
def test_shell_conflict(checkout, key):
    issues = audit(checkout.parent, {key: "private-override"})
    assert issues and "private-override" not in str(issues)
