import pytest

from ontology.models import (
    OntologyObject,
    ObjectType,
    PlatformType
)

from ontology.schema import initialize_ontology

from ontology.repository import OntologyRepository


@pytest.fixture
def repository(tmp_path):

    db_path = tmp_path / "ontology_test.db"

    initialize_ontology(db_path)

    return OntologyRepository(db_path)


def make_server(
    external_id="111111",
    name="Test Server"
):

    return OntologyObject(
        object_type=ObjectType.SERVER,
        name=name,
        external_id=external_id,
        platform=PlatformType.DISCORD
    )


def test_create_object(repository):

    obj = repository.upsert_object(
        make_server()
    )

    assert obj.name == "Test Server"

    assert obj.external_id == "111111"

    assert obj.object_type == ObjectType.SERVER


def test_get_object(repository):

    created = repository.upsert_object(
        make_server()
    )

    retrieved = repository.get_object(
        created.object_id
    )

    assert retrieved == created


def test_missing_object(repository):

    assert repository.get_object(
        "nonexistent"
    ) is None


def test_duplicate_prevention(repository):

    first = repository.upsert_object(
        make_server()
    )

    second = repository.upsert_object(
        make_server()
    )

    assert first.object_id == second.object_id

    assert len(repository.list_objects()) == 1


def test_object_update(repository):

    first = repository.upsert_object(
        make_server()
    )

    updated = repository.upsert_object(
        make_server(name="Renamed Server")
    )

    assert updated.object_id == first.object_id

    assert updated.name == "Renamed Server"

    assert updated.created_at == first.created_at


def test_multiple_objects(repository):

    repository.upsert_object(
        make_server("111111")
    )

    repository.upsert_object(
        make_server("222222")
    )

    assert len(repository.list_objects()) == 2


def test_filter_object_type(repository):

    repository.upsert_object(
        make_server()
    )

    repository.upsert_object(
        OntologyObject(
            object_type=ObjectType.CHANNEL,
            name="General",
            external_id="333333",
            platform=PlatformType.DISCORD
        )
    )

    results = repository.list_objects(
        object_type="server"
    )

    assert len(results) == 1

    assert results[0].object_type == ObjectType.SERVER


def test_platform_isolation(repository):

    repository.upsert_object(
        make_server()
    )

    repository.upsert_object(
        OntologyObject(
            object_type=ObjectType.SERVER,
            name="Simulated Roblox Server",
            external_id="111111",
            platform=PlatformType.ROBLOX
        )
    )

    assert len(repository.list_objects()) == 2

    assert len(
        repository.list_objects(platform="discord")
    ) == 1


def test_properties_persistence(repository):

    obj = make_server()

    obj.properties = {
        "collection_enabled": True,
        "reporting_enabled": False
    }

    created = repository.upsert_object(obj)

    retrieved = repository.get_object(
        created.object_id
    )

    assert retrieved.properties == obj.properties


def test_persistence_after_restart(repository):

    created = repository.upsert_object(
        make_server()
    )

    restarted = OntologyRepository(
        repository.db_path
    )

    retrieved = restarted.get_object(
        created.object_id
    )

    assert retrieved == created


def test_schema_initialization_is_idempotent(repository):

    repository.upsert_object(
        make_server()
    )

    initialize_ontology(repository.db_path)

    assert len(repository.list_objects()) == 1

