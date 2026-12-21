import os
import sqlite3
from contextlib import closing

import pytest

from verify_backups import audit, legacy_check
from verify_integrity import inspect_db

STAMP = "20261220_023550_655697"

@pytest.fixture(autouse=True)
def private_test_permissions():

    previous_mask = os.umask(0o077)

    try:

        yield

    finally:

        os.umask(previous_mask)

@pytest.fixture
def pair(tmp_path, test_db, queue):
    root = tmp_path / "historical"
    root.mkdir(mode=0o700)
    queue.record("111111", "100")
    queue.prepare_batch()
    for prefix, source in (("argus", test_db), ("argus_queue", queue.db_path)):
        path = root / f"{prefix}_{STAMP}.db"
        with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(path)) as dst:
            src.backup(dst)
            assert dst.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        path.chmod(0o600)
    return root


@pytest.mark.parametrize("old", [False, True])
def test_wal_copy(pair, old):
    main = pair / f"argus_{STAMP}.db"
    if old:
        with closing(sqlite3.connect(main)) as db:
            db.executescript("DROP TABLE ontology_relationships; DROP TABLE ontology_objects;")
    before = {p.name: p.read_bytes() for p in pair.iterdir()}
    expected = "LEGACY_SCHEMA" if old else "LEGACY_COMPATIBLE"
    assert legacy_check(pair, STAMP) == expected
    assert before == {p.name: p.read_bytes() for p in pair.iterdir()}
    if old:
        assert inspect_db(main)


@pytest.mark.parametrize("sql", [
    "DROP TABLE ontology_relationships",
    "DROP TABLE ontology_relationships; DROP TABLE ontology_objects; DROP TABLE events",
    (
        "DROP TABLE ontology_relationships; DROP TABLE ontology_objects;"
        "INSERT INTO collection_coverage VALUES ('1','hour',61)"
    ),
])
def test_reject_partial_or_invalid(pair, sql):
    with closing(sqlite3.connect(pair / f"argus_{STAMP}.db")) as db:
        db.executescript(sql)
    assert audit(pair) == (0, 1, 0)


def test_old_main_still_checks_queue(pair):
    with closing(sqlite3.connect(pair / f"argus_{STAMP}.db")) as db:
        db.executescript("DROP TABLE ontology_relationships; DROP TABLE ontology_objects;")
    with closing(sqlite3.connect(pair / f"argus_queue_{STAMP}.db")) as db:
        db.executescript("UPDATE pending_batches SET payload='invalid'")
    assert audit(pair) == (0, 1, 0)
