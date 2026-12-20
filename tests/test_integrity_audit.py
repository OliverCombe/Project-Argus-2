import json
import sqlite3

import pytest

from verify_integrity import inspect_db


def test_clean(test_db, queue):
    queue.record("111111", "100")
    queue.prepare_batch()
    assert not inspect_db(test_db)
    assert not inspect_db(queue.db_path, True)


@pytest.mark.parametrize("sql", [
    "DROP TABLE processed_batches",
    "DROP TABLE events; CREATE TABLE events(event_id INTEGER)",
    "INSERT INTO discord_activity VALUES ('1','2','hour',-1)",
    "INSERT INTO collection_coverage VALUES ('1','hour',61)",
    "INSERT INTO ontology_relationships VALUES ('1','x','y','contains','now')",
    "INSERT INTO ontology_objects VALUES ('a','channel','n','1','discord','{}','t','t')",
    "INSERT INTO ontology_objects VALUES ('a','platform','n','1','discord','bad','t','t')",
])
def test_main_issues(test_db, sql):
    with sqlite3.connect(test_db) as db:
        db.execute("PRAGMA foreign_keys=OFF")
        db.executescript(sql)
    assert inspect_db(test_db)


@pytest.mark.parametrize("field", ["created_at", "events", "batch_id", "count", "json"])
def test_pending_issues(queue, field):
    queue.record("111111", "100")
    batch = queue.prepare_batch()
    if field == "count":
        batch["events"][0]["message_count"] = True
    else:
        batch[field] = None
    raw = "broken" if field == "json" else json.dumps(batch)
    with sqlite3.connect(queue.db_path) as db:
        db.execute("UPDATE pending_batches SET payload=?", (raw,))
    assert "invalid pending batch" in inspect_db(queue.db_path, True)
    with sqlite3.connect(queue.db_path) as db:
        assert db.execute("SELECT payload FROM pending_batches").fetchone()[0] == raw


def test_missing(tmp_path):
    path = tmp_path / "missing.db"
    assert inspect_db(path)
    assert not path.exists()


def test_corrupt(tmp_path):
    path = tmp_path / "corrupt.db"
    path.write_bytes(b"invalid database")
    assert inspect_db(path)
    assert path.read_bytes() == b"invalid database"


@pytest.mark.parametrize("owner", ["111111", "222222"])
def test_channel_owner(test_db, owner):
    with sqlite3.connect(test_db) as db:
        db.executemany(
            "INSERT INTO ontology_objects VALUES (?,?,'n',?,'discord',?,'t','t')",
            [
                ("p", "platform", "discord", "{}"),
                ("s", "server", "111111", "{}"),
                ("c", "channel", "100", json.dumps({"guild_id": owner})),
            ],
        )
        db.executemany(
            "INSERT INTO ontology_relationships VALUES (?,?,?,'contains','t')",
            [("1", "p", "s"), ("2", "s", "c")],
        )
    expected = set() if owner == "111111" else {"channel ownership mismatch"}
    assert inspect_db(test_db) == expected
