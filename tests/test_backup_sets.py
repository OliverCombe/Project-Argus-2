from pathlib import Path

import pytest

import backup_database as backup
from verify_backups import FILES, MANIFEST, audit


@pytest.fixture
def setup_backup(tmp_path, test_db, queue, monkeypatch):
    queue.record("111111", "100")
    queue.prepare_batch()
    for path in (test_db, queue.db_path):
        path.chmod(0o600)
    monkeypatch.setattr(backup, "BASE_DIR", tmp_path)
    monkeypatch.setattr(backup, "DB_PATH", test_db)
    monkeypatch.setattr(backup, "QUEUE_DB_PATH", queue.db_path)
    return tmp_path / "backups"


def test_repeat(setup_backup):
    first = backup.backup_databases()
    second = backup.backup_databases()
    assert first != second
    assert [Path(p).name for p in first] == list(FILES)
    assert audit(setup_backup) == (2, 0, 0)


@pytest.mark.parametrize("name", [*FILES, MANIFEST])
@pytest.mark.parametrize("change", ["missing", "modified", "permissions", "link"])
def test_bad_set(setup_backup, name, change):
    folder = Path(backup.backup_databases()[0]).parent
    path = folder / name
    if change == "missing":
        path.unlink()
    elif change == "modified":
        path.write_bytes(b"changed")
    elif change == "permissions":
        path.chmod(0o644)
    else:
        path.unlink()
        path.symlink_to(folder / "missing")
    assert audit(setup_backup) == (0, 1, 0)


def test_second_failure(setup_backup):
    backup.DB_PATH.unlink()
    with pytest.raises(FileNotFoundError):
        backup.backup_databases()
    assert not backup.DB_PATH.exists()
    assert not list(setup_backup.iterdir())


def test_legacy(setup_backup):
    setup_backup.mkdir(mode=0o700)
    old = setup_backup / "argus_20261220_000000_123456.db"
    old.write_bytes(b"old")
    backup.backup_databases()
    assert audit(setup_backup) == (1, 1, 0)
    assert old.read_bytes() == b"old"


def test_unsafe_directory(setup_backup):
    setup_backup.mkdir()
    setup_backup.chmod(0o755)
    with pytest.raises(ValueError):
        backup.backup_databases()


@pytest.mark.parametrize("suffix", ["-shm", "-wal", "-journal"])
def test_staged_sidecars(setup_backup, monkeypatch, suffix):
    original = backup.snapshot

    def snapshot_with_sidecar(source, destination):
        original(source, destination)
        if source == backup.QUEUE_DB_PATH:
            extra = Path(str(destination) + suffix)
            extra.touch(mode=0o600)
            extra.write_bytes(b"simulated leftover")

    monkeypatch.setattr(backup, "snapshot", snapshot_with_sidecar)
    if suffix == "-shm":
        folder = Path(backup.backup_databases()[0]).parent
        assert {item.name for item in folder.iterdir()} == {*FILES, MANIFEST}
        assert audit(setup_backup) == (1, 0, 0)
    else:
        with pytest.raises(RuntimeError, match="Unresolved transaction"):
            backup.backup_databases()
        assert not list(setup_backup.iterdir())


@pytest.mark.parametrize("case", ["valid", "wal", "shm", "missing", "corrupt", "orphan"])
def test_historical_pair(setup_backup, case):
    import shutil

    root = setup_backup
    files = backup.backup_databases()
    stamp = "20261220_023550_655697"
    main = root / f"argus_{stamp}.db"
    queue = root / f"argus_queue_{stamp}.db"
    shutil.copy(files[0], main)
    shutil.copy(files[1], queue)
    wal = Path(str(queue) + "-wal")
    shm = Path(str(queue) + "-shm")
    wal.touch(mode=0o600)
    shm.touch(mode=0o600)
    shm.write_bytes(bytes(32768))
    if case == "wal":
        wal.write_bytes(b"unresolved")
    elif case == "shm":
        shm.write_bytes(b"unexpected")
    elif case == "missing":
        main.unlink()
    elif case == "corrupt":
        queue.write_bytes(b"invalid")
    elif case == "orphan":
        queue.unlink()
        main.unlink()
    before = {p: p.read_bytes() for p in root.iterdir() if p.is_file()}
    assert audit(root) == ((1, 0, 1) if case == "valid" else (1, 1, 0))
    assert before == {p: p.read_bytes() for p in root.iterdir() if p.is_file()}
