import json
import sqlite3

from contextlib import closing

from config import DB_PATH

from ontology.schema import initialize_ontology

from ontology.synchronization import (
    OntologySynchronizer
)


def main():

    if not DB_PATH.exists():

        raise FileNotFoundError(
            "ARGUS production database does not exist."
        )

    print("Initializing ARGUS ontology...")

    initialize_ontology(DB_PATH)

    synchronizer = OntologySynchronizer(
        db_path=DB_PATH
    )

    result = synchronizer.synchronize()

    with closing(
        sqlite3.connect(DB_PATH, timeout=30)
    ) as db:

        integrity = db.execute(
            "PRAGMA integrity_check"
        ).fetchall()

        violations = db.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        objects = db.execute("""
            SELECT COUNT(*)
            FROM ontology_objects
        """).fetchone()[0]

        relationships = db.execute("""
            SELECT COUNT(*)
            FROM ontology_relationships
        """).fetchone()[0]

    if integrity != [("ok",)]:

        raise RuntimeError(
            f"Database integrity failure: {integrity}"
        )

    if violations:

        raise RuntimeError(
            f"Foreign key violations: {violations}"
        )

    result.update({
        "total_objects": objects,
        "total_relationships": relationships,
        "database_integrity": "ok",
        "foreign_key_violations": 0
    })

    print(json.dumps(result, indent=4))


if __name__ == "__main__":

    main()
