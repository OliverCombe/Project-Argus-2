import pytest

from ontology.models import (
    OntologyObject,
    ObjectType,
    PlatformType,
    RelationshipType
)

from ontology.schema import initialize_ontology
from ontology.repository import OntologyRepository


@pytest.fixture
def repository(tmp_path):

    db_path = tmp_path / "relationships.db"

    initialize_ontology(db_path)

    return OntologyRepository(db_path)


def make_object(
    repository,
    object_type,
    external_id,
    platform=PlatformType.DISCORD
):

    return repository.upsert_object(
        OntologyObject(
            object_type=object_type,
            external_id=external_id,
            name=external_id,
            platform=platform
        )
    )


@pytest.fixture
def hierarchy(repository):

    platform = make_object(
        repository,
        ObjectType.PLATFORM,
        "discord"
    )

    server = make_object(
        repository,
        ObjectType.SERVER,
        "111111"
    )

    channel = make_object(
        repository,
        ObjectType.CHANNEL,
        "222222"
    )

    return platform, server, channel


def test_create_relationship(repository, hierarchy):

    platform, server, _ = hierarchy

    relationship = repository.create_relationship(
        platform.object_id,
        server.object_id,
        RelationshipType.CONTAINS
    )

    assert relationship.source_id == platform.object_id
    assert relationship.target_id == server.object_id


def test_duplicate_relationship(repository, hierarchy):

    platform, server, _ = hierarchy

    first = repository.create_relationship(
        platform.object_id,
        server.object_id,
        "contains"
    )

    second = repository.create_relationship(
        platform.object_id,
        server.object_id,
        "contains"
    )

    assert first.relationship_id == second.relationship_id


def test_missing_source(repository, hierarchy):

    _, server, _ = hierarchy

    with pytest.raises(ValueError):

        repository.create_relationship(
            "nonexistent",
            server.object_id,
            "contains"
        )


def test_missing_target(repository, hierarchy):

    platform, _, _ = hierarchy

    with pytest.raises(ValueError):

        repository.create_relationship(
            platform.object_id,
            "nonexistent",
            "contains"
        )


def test_self_reference(repository, hierarchy):

    platform, _, _ = hierarchy

    with pytest.raises(ValueError):

        repository.create_relationship(
            platform.object_id,
            platform.object_id,
            "contains"
        )


def test_invalid_relationship(repository, hierarchy):

    platform, _, channel = hierarchy

    with pytest.raises(ValueError):

        repository.create_relationship(
            platform.object_id,
            channel.object_id,
            "contains"
        )


def test_cross_platform_relationship(
    repository,
    hierarchy
):

    platform, _, _ = hierarchy

    roblox_server = make_object(
        repository,
        ObjectType.SERVER,
        "roblox-server",
        PlatformType.ROBLOX
    )

    with pytest.raises(ValueError):

        repository.create_relationship(
            platform.object_id,
            roblox_server.object_id,
            "contains"
        )


def test_multiple_parents(repository, hierarchy):

    _, server, channel = hierarchy

    second_server = make_object(
        repository,
        ObjectType.SERVER,
        "333333"
    )

    repository.create_relationship(
        server.object_id,
        channel.object_id,
        "contains"
    )

    with pytest.raises(ValueError):

        repository.create_relationship(
            second_server.object_id,
            channel.object_id,
            "contains"
        )


def test_get_children(repository, hierarchy):

    platform, server, _ = hierarchy

    repository.create_relationship(
        platform.object_id,
        server.object_id,
        "contains"
    )

    assert repository.get_children(
        platform.object_id
    ) == [server]


def test_get_parent(repository, hierarchy):

    _, server, channel = hierarchy

    repository.create_relationship(
        server.object_id,
        channel.object_id,
        "contains"
    )

    assert repository.get_parent(
        channel.object_id
    ) == server


def test_get_descendants(repository, hierarchy):

    platform, server, channel = hierarchy

    repository.create_relationship(
        platform.object_id,
        server.object_id,
        "contains"
    )

    repository.create_relationship(
        server.object_id,
        channel.object_id,
        "contains"
    )

    descendants = repository.get_descendants(
        platform.object_id
    )

    assert {
        obj.object_id for obj in descendants
    } == {
        server.object_id,
        channel.object_id
    }


def test_incoming_relationships(repository, hierarchy):

    _, server, channel = hierarchy

    repository.create_relationship(
        server.object_id,
        channel.object_id,
        "contains"
    )

    assert len(
        repository.get_incoming_relationships(
            channel.object_id
        )
    ) == 1


def test_outgoing_relationships(repository, hierarchy):

    _, server, channel = hierarchy

    repository.create_relationship(
        server.object_id,
        channel.object_id,
        "contains"
    )

    assert len(
        repository.get_outgoing_relationships(
            server.object_id
        )
    ) == 1


def test_delete_relationship(repository, hierarchy):

    _, server, channel = hierarchy

    relationship = repository.create_relationship(
        server.object_id,
        channel.object_id,
        "contains"
    )

    assert repository.delete_relationship(
        relationship.relationship_id
    )

    assert repository.get_children(
        server.object_id
    ) == []


def test_cascade_relationship_deletion(
    repository,
    hierarchy
):

    _, server, channel = hierarchy

    repository.create_relationship(
        server.object_id,
        channel.object_id,
        "contains"
    )

    assert repository.delete_object(
        channel.object_id
    )

    assert repository.get_children(
        server.object_id
    ) == []


def test_find_external_identity(
    repository,
    hierarchy
):

    _, server, _ = hierarchy

    result = repository.find_object(
        "discord",
        "server",
        server.external_id
    )

    assert result == server
