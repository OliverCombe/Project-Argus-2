from ontology.models import (
    ObjectType,
    PlatformType
)

from ontology.schemas import (
    PublicOntologyObject,
    PublicOntologyRelationship
)


def serialize_properties(obj):

    if obj.platform != PlatformType.DISCORD:

        return {}

    properties = obj.properties

    if obj.object_type == ObjectType.SERVER:

        return {
            key: properties[key]
            for key in (
                "collection_enabled",
                "reporting_enabled"
            )
            if type(properties.get(key)) is bool
        }

    if obj.object_type == ObjectType.CHANNEL:

        guild_id = properties.get("guild_id")

        if (
            isinstance(guild_id, str)
            and guild_id.isascii()
            and guild_id.isdigit()
            and len(guild_id) <= 20
        ):

            return {
                "guild_id": guild_id
            }

        return {}

    if obj.object_type == ObjectType.DATA_SOURCE:

        approved_values = {
            "collection_method": "gateway",
            "observation_type": "aggregate_activity",
            "aggregation_interval": "1h"
        }

        return {
            key: value
            for key, value in approved_values.items()
            if properties.get(key) == value
        }

    return {}


def serialize_object(obj):

    return PublicOntologyObject(
        object_id=obj.object_id,
        object_type=obj.object_type,
        name=obj.name,
        external_id=obj.external_id,
        platform=obj.platform,
        properties=serialize_properties(obj),
        created_at=obj.created_at
    )


def serialize_objects(objects):

    return [
        serialize_object(obj)
        for obj in objects
    ]


def serialize_relationship(relationship):

    return PublicOntologyRelationship(
        relationship_id=relationship.relationship_id,
        source_id=relationship.source_id,
        target_id=relationship.target_id,
        relationship_type=relationship.relationship_type,
        created_at=relationship.created_at
    )


def serialize_relationships(relationships):

    return [
        serialize_relationship(relationship)
        for relationship in relationships
    ]
