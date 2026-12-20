import json
import sqlite3

from contextlib import contextmanager
from datetime import datetime, timezone

from config import DB_PATH

from ontology.models import (
    OntologyObject,
    OntologyRelationship,
    RelationshipType
)

from ontology.validation import (
    validate_relationship
)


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

    def find_object(
        self,
        platform,
        object_type,
        external_id
    ):

        with self.connect() as db:

            row = db.execute("""
                SELECT *
                FROM ontology_objects

                WHERE platform = ?
                AND object_type = ?
                AND external_id = ?
            """, (
                platform,
                object_type,
                str(external_id)
            )).fetchone()

        if row is None:

            return None

        return self.deserialize_object(row)

    def create_relationship(
        self,
        source_id,
        target_id,
        relationship_type
    ):

        relationship_type = RelationshipType(
            relationship_type
        )

        with self.connect() as db:

            db.execute("BEGIN IMMEDIATE")

            source_row = db.execute("""
                SELECT *
                FROM ontology_objects
                WHERE object_id = ?
            """, (source_id,)).fetchone()

            target_row = db.execute("""
                SELECT *
                FROM ontology_objects
                WHERE object_id = ?
            """, (target_id,)).fetchone()

            if source_row is None:

                raise ValueError(
                    "Source object does not exist."
                )

            if target_row is None:

                raise ValueError(
                    "Target object does not exist."
                )

            source = self.deserialize_object(
                source_row
            )

            target = self.deserialize_object(
                target_row
            )

            validate_relationship(
                source,
                target,
                relationship_type
            )

            existing = db.execute("""
                SELECT *
                FROM ontology_relationships

                WHERE source_id = ?
                AND target_id = ?
                AND relationship_type = ?
            """, (
                source_id,
                target_id,
                relationship_type.value
            )).fetchone()

            if existing is not None:

                return self.deserialize_relationship(
                    existing
                )

            if relationship_type == RelationshipType.CONTAINS:

                parent = db.execute("""
                    SELECT source_id
                    FROM ontology_relationships

                    WHERE target_id = ?
                    AND relationship_type = 'contains'
                """, (target_id,)).fetchone()

                if parent is not None:

                    raise ValueError(
                        "Object already has a containment parent."
                    )

            relationship = OntologyRelationship(
                source_id=source_id,
                target_id=target_id,
                relationship_type=relationship_type
            )

            db.execute("""
                INSERT INTO ontology_relationships (
                    relationship_id,
                    source_id,
                    target_id,
                    relationship_type,
                    created_at
                )

                VALUES (?, ?, ?, ?, ?)
            """, (
                relationship.relationship_id,
                relationship.source_id,
                relationship.target_id,
                relationship.relationship_type.value,
                relationship.created_at.isoformat()
            ))

            return relationship

    @staticmethod
    def deserialize_relationship(row):

        return OntologyRelationship(
            relationship_id=row["relationship_id"],
            source_id=row["source_id"],
            target_id=row["target_id"],
            relationship_type=row["relationship_type"],
            created_at=row["created_at"]
        )
    
    def get_outgoing_relationships(
        self,
        object_id
    ):

        with self.connect() as db:

            rows = db.execute("""
                SELECT *
                FROM ontology_relationships
                WHERE source_id = ?
                ORDER BY created_at
            """, (object_id,)).fetchall()

        return [
            self.deserialize_relationship(row)
            for row in rows
        ]

    def get_incoming_relationships(
        self,
        object_id
    ):

        with self.connect() as db:

            rows = db.execute("""
                SELECT *
                FROM ontology_relationships
                WHERE target_id = ?
                ORDER BY created_at
            """, (object_id,)).fetchall()

        return [
            self.deserialize_relationship(row)
            for row in rows
        ]

    def get_children(self, object_id):

        with self.connect() as db:

            rows = db.execute("""
                SELECT objects.*

                FROM ontology_objects AS objects

                JOIN ontology_relationships AS relationships

                    ON objects.object_id =
                        relationships.target_id

                WHERE relationships.source_id = ?

                AND relationships.relationship_type =
                    'contains'

                ORDER BY objects.name, objects.object_id
            """, (object_id,)).fetchall()

        return [
            self.deserialize_object(row)
            for row in rows
        ]

    def get_parent(self, object_id):

        with self.connect() as db:

            row = db.execute("""
                SELECT objects.*

                FROM ontology_objects AS objects

                JOIN ontology_relationships AS relationships

                    ON objects.object_id =
                        relationships.source_id

                WHERE relationships.target_id = ?

                AND relationships.relationship_type =
                    'contains'
            """, (object_id,)).fetchone()

        if row is None:

            return None

        return self.deserialize_object(row)

    def get_descendants(self, object_id):

        with self.connect() as db:

            rows = db.execute("""
                WITH RECURSIVE descendants(object_id) AS (

                    SELECT target_id
                    FROM ontology_relationships

                    WHERE source_id = ?

                    AND relationship_type = 'contains'

                    UNION

                    SELECT relationships.target_id

                    FROM ontology_relationships
                        AS relationships

                    JOIN descendants

                        ON relationships.source_id =
                            descendants.object_id

                    WHERE relationships.relationship_type =
                        'contains'
                )

                SELECT objects.*

                FROM ontology_objects AS objects

                JOIN descendants

                    ON objects.object_id =
                        descendants.object_id

                ORDER BY objects.object_type,
                         objects.name,
                         objects.object_id
            """, (object_id,)).fetchall()

        return [
            self.deserialize_object(row)
            for row in rows
        ]

    def delete_relationship(
        self,
        relationship_id
    ):

        with self.connect() as db:

            result = db.execute("""
                DELETE FROM ontology_relationships

                WHERE relationship_id = ?
            """, (relationship_id,))

            return result.rowcount > 0

    def delete_object(self, object_id):

        with self.connect() as db:

            result = db.execute("""
                DELETE FROM ontology_objects

                WHERE object_id = ?
            """, (object_id,))

            return result.rowcount > 0
