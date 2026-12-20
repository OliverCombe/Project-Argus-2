import json
import sqlite3

from contextlib import contextmanager
from datetime import datetime, timezone

from config import DB_PATH

from ontology.models import OntologyObject


class OntologyRepository:

    def __init__(self, db_path=None):

        self.db_path = (
            DB_PATH if db_path is None else db_path
        )

    @contextmanager
    def connect(self):

        db = sqlite3.connect(
            self.db_path,
            timeout=30
        )

        db.row_factory = sqlite3.Row

        db.execute("PRAGMA foreign_keys = ON")

        try:

            with db:
                yield db

        finally:

            db.close()

    def upsert_object(self, obj: OntologyObject):

        now = datetime.now(
            timezone.utc
        ).isoformat()

        with self.connect() as db:

            db.execute("""
                INSERT INTO ontology_objects (
                    object_id,
                    object_type,
                    name,
                    external_id,
                    platform,
                    properties,
                    created_at,
                    updated_at
                )

                VALUES (?, ?, ?, ?, ?, ?, ?, ?)

                ON CONFLICT (
                    platform,
                    object_type,
                    external_id
                )

                DO UPDATE SET
                    name = excluded.name,
                    properties = excluded.properties,
                    updated_at = excluded.updated_at
            """, (
                obj.object_id,
                obj.object_type.value,
                obj.name,
                obj.external_id,
                obj.platform.value,
                json.dumps(obj.properties),
                obj.created_at.isoformat(),
                now
            ))

            row = db.execute("""
                SELECT *
                FROM ontology_objects

                WHERE platform = ?
                AND object_type = ?
                AND external_id = ?
            """, (
                obj.platform.value,
                obj.object_type.value,
                obj.external_id
            )).fetchone()

            return self.deserialize_object(row)

    def get_object(self, object_id):

        with self.connect() as db:

            row = db.execute("""
                SELECT *
                FROM ontology_objects
                WHERE object_id = ?
            """, (object_id,)).fetchone()

        if row is None:
            return None

        return self.deserialize_object(row)

    def list_objects(
        self,
        object_type=None,
        platform=None
    ):

        conditions = []
        parameters = []

        if object_type is not None:

            conditions.append("object_type = ?")
            parameters.append(object_type)

        if platform is not None:

            conditions.append("platform = ?")
            parameters.append(platform)

        query = """
            SELECT *
            FROM ontology_objects
        """

        if conditions:

            query += (
                " WHERE "
                + " AND ".join(conditions)
            )

        query += " ORDER BY name, object_id"

        with self.connect() as db:

            rows = db.execute(
                query,
                parameters
            ).fetchall()

        return [
            self.deserialize_object(row)
            for row in rows
        ]

    @staticmethod
    def deserialize_object(row):

        return OntologyObject(
            object_id=row["object_id"],
            object_type=row["object_type"],
            name=row["name"],
            external_id=row["external_id"],
            platform=row["platform"],
            properties=json.loads(
                row["properties"]
            ),
            created_at=row["created_at"]
        )
