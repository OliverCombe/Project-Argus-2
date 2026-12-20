import sqlite3

import pytest

from ontology.synchronization import OntologySynchronizer
from verify_ontology import audit

ALLOWED = {111111, 222222}


@pytest.fixture
def graph(test_db):
    with sqlite3.connect(test_db) as db:
        db.execute("INSERT INTO discord_activity VALUES ('111111','100','hour',5)")
    OntologySynchronizer(
        db_path=test_db, allowed_guilds=ALLOWED, reporting_guilds={111111}
    ).synchronize()
    return test_db


@pytest.mark.parametrize("reporting", [set(), {111111}, ALLOWED])
def test_reporting_subset(graph, reporting):
    assert not audit(graph, ALLOWED, reporting)


def test_reporting_outside(graph):
    assert "reporting outside monitoring scope" in audit(graph, ALLOWED, {999999})


@pytest.mark.parametrize("sql,issue", [
    ("DELETE FROM ontology_objects WHERE object_type='platform'", "dangling relationship"),
    ("DELETE FROM ontology_objects WHERE object_type='data_source'",
     "missing or unexpected activity collector"),
    ("DELETE FROM ontology_objects WHERE object_type='server'", "monitored server missing from graph"),
    ("DELETE FROM ontology_relationships", "invalid or missing ontology parent"),
    ("UPDATE ontology_objects SET properties='{}' WHERE object_type='channel'",
     "channel ownership mismatch"),
    ("UPDATE discord_activity SET guild_id='222222'", "activity disagrees with graph ownership"),
    ("UPDATE discord_activity SET guild_id='999999'", "activity outside monitoring scope"),
    ("UPDATE discord_activity SET channel_id='200'", "activity channel missing from graph"),
    ("INSERT INTO discord_activity VALUES ('222222','100','hour',1)",
     "channel observed under multiple servers"),
])
def test_inconsistent(graph, sql, issue):
    with sqlite3.connect(graph) as db:
        db.execute("PRAGMA foreign_keys=OFF")
        db.execute(sql)
    assert issue in audit(graph, ALLOWED, set())


def test_retention(graph):
    with sqlite3.connect(graph) as db:
        db.execute("DELETE FROM discord_activity")
    assert not audit(graph, ALLOWED, set())


def test_contracted_scope(graph):
    assert "server outside monitoring scope" in audit(graph, {111111}, set())


def test_no_creation(tmp_path):
    path = tmp_path / "missing.db"
    with pytest.raises(ValueError):
        audit(path, set(), set())
    assert not path.exists()
