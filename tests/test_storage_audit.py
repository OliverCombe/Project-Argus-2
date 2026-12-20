import os
import subprocess

import pytest

from verify_storage import DATABASES, audit


@pytest.fixture
def repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    tmp_path.chmod(0o700)
    (tmp_path / ".gitignore").write_text("*.db\n*.db-*\nbackups/\n")
    (tmp_path / "backups").mkdir(mode=0o700)
    for name in (*DATABASES, "backups/sample.db"):
        (tmp_path / name).write_bytes(b"synthetic")
        (tmp_path / name).chmod(0o600)
    return tmp_path


def test_clean(repo):
    assert audit(repo) == (3, [])


@pytest.mark.parametrize("suffix", ["", "-wal", "-shm", "-journal"])
@pytest.mark.parametrize("name", DATABASES)
def test_permissions(repo, name, suffix):
    path = repo / (name + suffix)
    path.touch()
    path.chmod(0o644)
    assert any("0644" in line for line in audit(repo)[1])
    assert path.stat().st_mode & 0o777 == 0o644


def test_missing(repo):
    path = repo / DATABASES[0]
    path.unlink()
    assert audit(repo)[1]
    assert not path.exists()


def test_tracked(repo):
    subprocess.run(["git", "add", "-f", DATABASES[0]], cwd=repo, check=True)
    assert any("tracked" in line for line in audit(repo)[1])


def test_links(repo):
    os.link(repo / DATABASES[0], repo / "copy")
    (repo / "backups" / "loop").symlink_to(repo)
    issues = audit(repo)[1]
    assert any("hard links" in line for line in issues)
    assert any("symlink" in line for line in issues)


def test_backup_missing(repo):
    assert audit(repo, repo / "absent")[1]


def test_empty_backup(repo):
    (repo / "backups/sample.db").unlink()
    assert audit(repo)[1]


def test_rules_for_absent_sidecars(repo):
    (repo / ".gitignore").write_text("*.db\n!*.db-*\nbackups/\n")
    assert any("argus.db-wal" in line for line in audit(repo)[1])
