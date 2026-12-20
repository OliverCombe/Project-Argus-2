import sqlite3

from contextlib import closing

from config import DB_PATH


def initialize_ontology(db_path=None):

    if db_path is None:
        db_path = DB_PATH

    with closing(
        sqlite3.connect(db_path, timeout=30)
    ) as db:

        db.execute("PRAGMA foreign_keys = ON")

        with db:

            db.execute("""
                CREATE TABLE IF NOT EXISTS ontology_objects (
                    object_id TEXT PRIMARY KEY,
                    object_type TEXT NOT NULL,
                    name TEXT NOT NULL,
                    external_id TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    properties TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,

                    UNIQUE (
                        platform,
                        object_type,
                        external_id
                    )
                )
            """)

            db.execute("""
                CREATE TABLE IF NOT EXISTS ontology_relationships (
                    relationship_id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    relationship_type TEXT NOT NULL,
                    created_at TEXT NOT NULL,

                    FOREIGN KEY (source_id)
                        REFERENCES ontology_objects(object_id)
                        ON DELETE CASCADE,

                    FOREIGN KEY (target_id)
                        REFERENCES ontology_objects(object_id)
                        ON DELETE CASCADE,

                    UNIQUE (
                        source_id,
                        target_id,
                        relationship_type
                    ),

                    CHECK (source_id != target_id)
                )
            """)

            db.execute("""
                CREATE INDEX IF NOT EXISTS
                    idx_ontology_object_type
                ON ontology_objects (
                    object_type
                )
            """)

            db.execute("""
                CREATE INDEX IF NOT EXISTS
                    idx_ontology_relationship_source
                ON ontology_relationships (
                    source_id
                )
            """)

            db.execute("""
                CREATE INDEX IF NOT EXISTS
                    idx_ontology_relationship_target
                ON ontology_relationships (
                    target_id
                )
            """)

            db.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS
                    idx_ontology_single_parent

                ON ontology_relationships (
                    target_id
                )

                WHERE relationship_type = 'contains'
            """)
