import sqlite3

from contextlib import closing

from config import DB_PATH, is_authorized_guild


def delete_guild_ontology(guild_id, db_path=None):

    guild_id = str(guild_id)

    if is_authorized_guild(guild_id):

        raise PermissionError(
            "Remove the server from authorized monitoring "
            "before deleting its ontology."
        )

    if db_path is None:
        db_path = DB_PATH

    with closing(
        sqlite3.connect(db_path, timeout=30)
    ) as db:

        db.execute("PRAGMA foreign_keys = ON")

        with db:

            db.execute("BEGIN IMMEDIATE")

            tables = {
                row[0]
                for row in db.execute("""
                    SELECT name
                    FROM sqlite_master
                    WHERE type = 'table'
                """)
            }

            if not {
                "ontology_objects",
                "ontology_relationships"
            }.issubset(tables):

                return {
                    "ontology_servers_deleted": 0,
                    "ontology_channels_deleted": 0,
                    "ontology_relationships_deleted": 0
                }

            relationships_before = db.execute("""
                SELECT COUNT(*)
                FROM ontology_relationships
            """).fetchone()[0]

            channels = db.execute("""
                DELETE FROM ontology_objects

                WHERE platform = 'discord'
                AND object_type = 'channel'

                AND (
                    json_extract(
                        properties,
                        '$.guild_id'
                    ) = ?

                    OR object_id IN (

                        SELECT relationships.target_id

                        FROM ontology_relationships
                            AS relationships

                        JOIN ontology_objects AS servers

                            ON servers.object_id =
                                relationships.source_id

                        WHERE servers.platform = 'discord'
                        AND servers.object_type = 'server'
                        AND servers.external_id = ?
                        AND relationships.relationship_type =
                            'contains'
                    )
                )
            """, (
                guild_id,
                guild_id
            )).rowcount

            servers = db.execute("""
                DELETE FROM ontology_objects

                WHERE platform = 'discord'
                AND object_type = 'server'
                AND external_id = ?
            """, (guild_id,)).rowcount

            relationships_after = db.execute("""
                SELECT COUNT(*)
                FROM ontology_relationships
            """).fetchone()[0]

            return {
                "ontology_servers_deleted": servers,
                "ontology_channels_deleted": channels,
                "ontology_relationships_deleted": (
                    relationships_before
                    - relationships_after
                )
            }
