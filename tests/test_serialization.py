import pytest

from ontology.models import (
    ObjectType,
    OntologyObject,
    OntologyRelationship,
    PlatformType,
    RelationshipType,
)
from ontology.serialization import (
    serialize_object,
    serialize_objects,
    serialize_relationship,
    serialize_relationships,
)


def make_object(
    object_type,
    properties,
    platform=PlatformType.DISCORD
):

    return OntologyObject(
        object_type=object_type,
        name="Test Object",
        external_id="111111",
        platform=platform,
        properties=properties
    )


def test_server_approved_properties():

    obj = make_object(
        ObjectType.SERVER,
        {
            "collection_enabled": True,
            "reporting_enabled": False
        }
    )

    assert serialize_object(obj).properties == {
        "collection_enabled": True,
        "reporting_enabled": False
    }


def test_server_unapproved_properties_removed():

    obj = make_object(
        ObjectType.SERVER,
        {
            "collection_enabled": True,
            "internal_notes": "private",
            "internal_token": "synthetic-secret"
        }
    )

    assert serialize_object(obj).properties == {
        "collection_enabled": True
    }


@pytest.mark.parametrize(
    "value",
    [
        "true",
        1,
        None,
        {"internal": "private"},
        ["private"]
    ]
)
def test_invalid_server_property_types(value):

    obj = make_object(
        ObjectType.SERVER,
        {"collection_enabled": value}
    )

    assert serialize_object(obj).properties == {}


def test_channel_approved_properties():

    obj = make_object(
        ObjectType.CHANNEL,
        {
            "guild_id": "111111",
            "internal_notes": "private"
        }
    )

    assert serialize_object(obj).properties == {
        "guild_id": "111111"
    }


@pytest.mark.parametrize(
    "value",
    [
        None,
        111111,
        "",
        "private",
        {"guild_id": "111111"},
        "1" * 21
    ]
)
def test_invalid_channel_property(value):

    obj = make_object(
        ObjectType.CHANNEL,
        {"guild_id": value}
    )

    assert serialize_object(obj).properties == {}


def test_platform_properties_removed():

    obj = make_object(
        ObjectType.PLATFORM,
        {"internal_metadata": "private"}
    )

    assert serialize_object(obj).properties == {}


def test_data_source_approved_properties():

    obj = make_object(
        ObjectType.DATA_SOURCE,
        {
            "collection_method": "gateway",
            "observation_type": "aggregate_activity",
            "aggregation_interval": "1h",
            "internal_notes": "private"
        }
    )

    assert serialize_object(obj).properties == {
        "collection_method": "gateway",
        "observation_type": "aggregate_activity",
        "aggregation_interval": "1h"
    }


def test_data_source_invalid_values():

    obj = make_object(
        ObjectType.DATA_SOURCE,
        {
            "collection_method": "unexpected",
            "observation_type": {"private": True},
            "aggregation_interval": "unexpected"
        }
    )

    assert serialize_object(obj).properties == {}


def test_unsupported_platform_properties_removed():

    obj = make_object(
        ObjectType.SERVER,
        {"collection_enabled": True},
        platform=PlatformType.ROBLOX
    )

    assert serialize_object(obj).properties == {}


def test_object_identity_preserved():

    obj = make_object(
        ObjectType.SERVER,
        {}
    )

    result = serialize_object(obj)

    assert result.object_id == obj.object_id
    assert result.object_type == obj.object_type
    assert result.name == obj.name
    assert result.external_id == obj.external_id
    assert result.platform == obj.platform
    assert result.created_at == obj.created_at


def test_serialization_does_not_modify_original():

    obj = make_object(
        ObjectType.SERVER,
        {"internal_notes": "private"}
    )

    serialize_object(obj)

    assert obj.properties == {
        "internal_notes": "private"
    }


def test_serialize_multiple_objects():

    objects = [
        make_object(ObjectType.SERVER, {}),
        make_object(ObjectType.CHANNEL, {})
    ]

    result = serialize_objects(objects)

    assert len(result) == 2

    assert [
        obj.object_id for obj in result
    ] == [
        obj.object_id for obj in objects
    ]


def test_serialize_empty_objects():

    assert serialize_objects([]) == []


def test_serialize_relationship():

    relationship = OntologyRelationship(
        source_id="source",
        target_id="target",
        relationship_type=RelationshipType.CONTAINS
    )

    result = serialize_relationship(relationship)

    assert result.relationship_id == (
        relationship.relationship_id
    )

    assert result.source_id == "source"
    assert result.target_id == "target"

    assert result.relationship_type == (
        RelationshipType.CONTAINS
    )

    assert result.created_at == relationship.created_at


def test_serialize_multiple_relationships():

    relationship = OntologyRelationship(
        source_id="source",
        target_id="target",
        relationship_type=RelationshipType.CONTAINS
    )

    result = serialize_relationships(
        [relationship]
    )

    assert len(result) == 1

    assert result[0].relationship_id == (
        relationship.relationship_id
    )


def test_serialize_empty_relationships():

    assert serialize_relationships([]) == []
