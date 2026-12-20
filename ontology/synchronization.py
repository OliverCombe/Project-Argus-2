import sqlite3

from contextlib import closing

from config import (
    DB_PATH,
    ALLOWED_GUILDS,
    REPORTING_GUILDS
)

from ontology.models import (
    OntologyObject,
    ObjectType,
    PlatformType,
    RelationshipType
)

from ontology.repository import OntologyRepository

from ontology.lifecycle import delete_guild_ontology

class OntologySynchronizer:

    def __init__(
        self,
        db_path=None,
        allowed_guilds=None,
        reporting_guilds=None
    ):

        self.db_path = (
            DB_PATH if db_path is None else db_path
        )

        self.allowed_guilds = frozenset(
            str(guild_id)
            for guild_id in (
                ALLOWED_GUILDS
                if allowed_guilds is None
                else allowed_guilds
            )
        )

        self.reporting_guilds = frozenset(
            str(guild_id)
            for guild_id in (
                REPORTING_GUILDS
                if reporting_guilds is None
                else reporting_guilds
            )
        )

        if not self.reporting_guilds.issubset(
            self.allowed_guilds
        ):

            raise ValueError(
                "Reporting guilds must be authorized."
            )

        self.repository = OntologyRepository(
            self.db_path
        )

    def discover_channels(self):

        if not self.allowed_guilds:
            return []

        guild_ids = sorted(self.allowed_guilds)

        placeholders = ",".join(
            "?" for _ in guild_ids
        )

        with closing(
            sqlite3.connect(
                self.db_path,
                timeout=30
            )
        ) as db:

            rows = db.execute(
                f"""
                SELECT DISTINCT
                    guild_id,
                    channel_id

                FROM discord_activity

                WHERE guild_id IN ({placeholders})

                ORDER BY guild_id, channel_id
                """,
                guild_ids
            ).fetchall()

        return rows

    def register_platform(self):

        return self.repository.upsert_object(
            OntologyObject(
                object_type=ObjectType.PLATFORM,
                name="Discord",
                external_id="discord",
                platform=PlatformType.DISCORD
            )
        )

    def register_data_source(self, platform):

        source = self.repository.upsert_object(
            OntologyObject(
                object_type=ObjectType.DATA_SOURCE,
                name="Discord Activity Collector",
                external_id="discord_activity_collector",
                platform=PlatformType.DISCORD,
                properties={
                    "collection_method": "gateway",
                    "observation_type": "aggregate_activity",
                    "aggregation_interval": "1h"
                }
            )
        )

        self.repository.create_relationship(
            platform.object_id,
            source.object_id,
            RelationshipType.CONTAINS
        )

        return source

    def register_server(
        self,
        platform,
        guild_id
    ):

        guild_id = str(guild_id)

        if guild_id not in self.allowed_guilds:

            raise PermissionError(
                "Server is not authorized."
            )

        existing = self.repository.find_object(
            "discord",
            "server",
            guild_id
        )

        name = (
            existing.name
            if existing is not None
            else f"Discord Server {guild_id}"
        )

        server = self.repository.upsert_object(
            OntologyObject(
                object_type=ObjectType.SERVER,
                name=name,
                external_id=guild_id,
                platform=PlatformType.DISCORD,
                properties={
                    "collection_enabled": True,
                    "reporting_enabled": (
                        guild_id in self.reporting_guilds
                    )
                }
            )
        )

        self.repository.create_relationship(
            platform.object_id,
            server.object_id,
            RelationshipType.CONTAINS
        )

        return server

    def register_channel(
        self,
        server,
        channel_id
    ):

        channel_id = str(channel_id)

        if (
            server.object_type != ObjectType.SERVER
            or server.platform != PlatformType.DISCORD
            or server.external_id not in self.allowed_guilds
        ):

            raise PermissionError(
                "Invalid or unauthorized parent server."
            )

        existing = self.repository.find_object(
            "discord",
            "channel",
            channel_id
        )

        if existing is not None:

            parent = self.repository.get_parent(
                existing.object_id
            )

            if (
                parent is not None
                and parent.object_id != server.object_id
            ):

                raise ValueError(
                    "Channel belongs to another server."
                )

        name = (
            existing.name
            if existing is not None
            else f"Channel {channel_id}"
        )

        channel = self.repository.upsert_object(
            OntologyObject(
                object_type=ObjectType.CHANNEL,
                name=name,
                external_id=channel_id,
                platform=PlatformType.DISCORD,
                properties={
                    "guild_id": server.external_id
                }
            )
        )

        self.repository.create_relationship(
            server.object_id,
            channel.object_id,
            RelationshipType.CONTAINS
        )

        return channel

    def synchronize(self):

        reconciliation = self.reconcile_authorization()

        discovered_channels = self.discover_channels()

        platform = self.register_platform()

        self.register_data_source(platform)

        servers = {}

        for guild_id in sorted(self.allowed_guilds):

            servers[guild_id] = self.register_server(
                platform,
                guild_id
            )

        channels = []

        for guild_id, channel_id in discovered_channels:

            server = servers.get(str(guild_id))

            if server is None:
                continue

            channel = self.register_channel(
                server,
                channel_id
            )

            channels.append(channel)

        return {
            "platform": platform.name,
            "servers_synchronized": len(servers),
            "channels_synchronized": len(channels),
            "data_sources_synchronized": 1,
            **reconciliation
        }

    def reconcile_authorization(self):

        servers = self.repository.list_objects(
            object_type=ObjectType.SERVER,
            platform=PlatformType.DISCORD
        )

        results = {
            "servers_removed": 0,
            "channels_removed": 0,
            "relationships_removed": 0
        }

        for server in servers:

            guild_id = str(server.external_id)

            if guild_id in self.allowed_guilds:

                continue

            deleted = delete_guild_ontology(
                guild_id,
                db_path=self.db_path
            )

            results["servers_removed"] += (
                deleted["ontology_servers_deleted"]
            )

            results["channels_removed"] += (
                deleted["ontology_channels_deleted"]
            )

            results["relationships_removed"] += (
                deleted["ontology_relationships_deleted"]
            )

        return results
