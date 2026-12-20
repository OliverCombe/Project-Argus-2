from config import (
    DB_PATH,
    ALLOWED_GUILDS,
    REPORTING_GUILDS
)

from ontology.models import (
    ObjectType,
    PlatformType
)

from ontology.repository import OntologyRepository


class OntologyQueryEngine:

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
            db_path=self.db_path
        )

    def is_canonical_platform(self, obj):

        return (
            obj is not None
            and obj.object_type == ObjectType.PLATFORM
            and obj.platform == PlatformType.DISCORD
            and obj.external_id == "discord"
        )

    def is_visible(self, obj):

        if obj is None:

            return False

        if obj.platform != PlatformType.DISCORD:

            return False

        if obj.object_type == ObjectType.SERVER:

            if obj.external_id not in self.allowed_guilds:

                return False

            if obj.external_id not in self.reporting_guilds:

                return False

            parent = self.repository.get_parent(
                obj.object_id
            )

            return self.is_canonical_platform(parent)

        if obj.object_type == ObjectType.CHANNEL:

            parent = self.repository.get_parent(
                obj.object_id
            )

            if parent is None:

                return False

            if parent.object_type != ObjectType.SERVER:

                return False

            if parent.platform != obj.platform:

                return False

            if obj.properties.get("guild_id") != parent.external_id:

                return False

            return self.is_visible(parent)

        if obj.object_type == ObjectType.PLATFORM:

            if not self.is_canonical_platform(obj):

                return False

            children = self.repository.get_children(
                obj.object_id
            )

            return any(
                child.object_type == ObjectType.SERVER
                and self.is_visible(child)
                for child in children
            )

        if obj.object_type == ObjectType.DATA_SOURCE:

            parent = self.repository.get_parent(
                obj.object_id
            )

            if not self.is_canonical_platform(parent):

                return False

            if obj.external_id != "discord_activity_collector":

                return False

            return self.is_visible(parent)

        return False

    def get_object(self, object_id):

        obj = self.repository.get_object(
            object_id
        )

        if not self.is_visible(obj):

            raise LookupError(
                "Ontology object not found."
            )

        return obj

    def list_objects(
        self,
        object_type=None,
        platform=None
    ):

        objects = self.repository.list_objects(
            object_type=object_type,
            platform=platform
        )

        return [
            obj
            for obj in objects
            if self.is_visible(obj)
        ]

    def get_children(self, object_id):

        self.get_object(object_id)

        children = self.repository.get_children(
            object_id
        )

        return [
            child
            for child in children
            if self.is_visible(child)
        ]

    def get_parent(self, object_id):

        self.get_object(object_id)

        parent = self.repository.get_parent(
            object_id
        )

        if not self.is_visible(parent):

            return None

        return parent

    def get_descendants(self, object_id):

        self.get_object(object_id)

        descendants = []
        visited = {object_id}
        pending = self.get_children(object_id)

        while pending:

            obj = pending.pop(0)

            if obj.object_id in visited:

                continue

            visited.add(obj.object_id)

            descendants.append(obj)

            pending.extend(
                self.get_children(obj.object_id)
            )

        return descendants

    def get_relationships(self, object_id):

        self.get_object(object_id)

        relationships = (
            self.repository.get_outgoing_relationships(
                object_id
            )
            +
            self.repository.get_incoming_relationships(
                object_id
            )
        )

        visible_relationships = []

        for relationship in relationships:

            source = self.repository.get_object(
                relationship.source_id
            )

            target = self.repository.get_object(
                relationship.target_id
            )

            if (
                self.is_visible(source)
                and self.is_visible(target)
            ):

                visible_relationships.append(
                    relationship
                )

        return visible_relationships

    def search(
        self,
        query,
        object_type=None,
        platform=None
    ):

        query = query.strip().casefold()

        if not query:

            raise ValueError(
                "Search query cannot be empty."
            )

        if len(query) > 200:

            raise ValueError(
                "Search query is too long."
            )

        objects = self.list_objects(
            object_type=object_type,
            platform=platform
        )

        return [
            obj
            for obj in objects
            if (
                query in obj.name.casefold()
                or
                query in obj.external_id.casefold()
            )
        ]
