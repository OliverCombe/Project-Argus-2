import subprocess

import pytest

from verify_history import NAMES, main


@pytest.fixture
def repo(tmp_path):
    def git(*args):
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=t@example.org", *args],
            cwd=tmp_path, check=True, capture_output=True,
        )

    git("init", "-q")
    (tmp_path / ".env").write_text("".join(
        f"{name}=private-value-{i}-for-testing\n" for i, name in enumerate(NAMES)
        if name != "ARGUS_API_KEY"
    ))
    git("commit", "--allow-empty", "-qm", "base")
    return tmp_path, git


def test_clean(repo):
    assert main(repo[0]) == 0


@pytest.mark.parametrize("value", [
    "private-value-0-for-testing",
    "ARGUS_API_KEY=" + "q" * 35,
    "DISCORD_TOKEN=" + "b" * 40,
    "x" * 24 + ".abcdef." + "y" * 30,
    "-----BEGIN OPENSSH PRIVATE KEY-----",
])
def test_deleted_and_redacted(repo, capsys, value):
    root, git = repo
    file = root / "private-filename"
    file.write_text(value)
    git("add", "-f", file.name)
    git("commit", "-qm", "old")
    git("rm", file.name)
    git("commit", "-qm", "removed")
    assert main(root) == 1
    output = capsys.readouterr()
    assert "REVIEW" in output.out
    assert value not in str(output)
    assert file.name not in str(output)


def test_commit_message(repo):
    root, git = repo
    git("commit", "--allow-empty", "-qm", "private-value-0-for-testing")
    assert main(root) == 1


def test_environment_file(repo):
    root, git = repo
    (root / ".env.old").write_text("unrelated")
    git("add", "-f", ".env.old")
    git("commit", "-qm", "old config")
    assert main(root) == 1


def test_missing_config(repo):
    repo[0].joinpath(".env").unlink()
    assert main(repo[0]) == 2


def test_archive_incomplete(repo):
    root, git = repo
    (root / "old.zip").write_bytes(b"PK\x03\x04")
    git("add", "-f", "old.zip")
    git("commit", "-qm", "archive")
    assert main(root) == 2

def test_empty_environment_template(repo):

    root, git = repo

    template = root / ".env.example"

    template.write_text(
        "ARGUS_INGESTION_KEY=\n"
        "ARGUS_LOCAL_ANALYTICS_KEY=\n"
        "ARGUS_REPORTING_KEY=\n"
        "ARGUS_ADMINISTRATION_KEY=\n"
    )

    git("add", ".env.example")
    git("commit", "-qm", "Add environment template")

    assert main(root) == 0
