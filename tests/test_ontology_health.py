import pytest

from ontology.service import OntologyService


@pytest.fixture
def health_service(
    api_client,
    test_db,
    monkeypatch
):

    import api

    service = OntologyService(
        db_path=test_db,
        interval=300
    )

    monkeypatch.setattr(
        api.app.state,
        "ontology_service",
        service,
        raising=False
    )

    return service


def test_ontology_health_requires_authentication(
    api_client
):

    response = api_client.get(
        "/system/ontology"
    )

    assert response.status_code == 401


def test_ontology_health_invalid_api_key(
    api_client
):

    response = api_client.get(
        "/system/ontology",
        headers={
            "x-api-key": "invalid-key"
        }
    )

    assert response.status_code == 401


def test_ontology_health_unavailable(
    api_client,
    admin_headers,
    monkeypatch
):

    import api

    monkeypatch.setattr(
        api.app.state,
        "ontology_service",
        None,
        raising=False
    )

    response = api_client.get(
        "/system/ontology",
        headers=admin_headers
    )

    assert response.status_code == 503


def test_ontology_health_initializing(
    api_client,
    admin_headers,
    health_service
):

    response = api_client.get(
        "/system/ontology",
        headers=admin_headers
    )

    assert response.status_code == 200

    assert response.json()["status"] == "initializing"


def test_ontology_health_operational(
    api_client,
    admin_headers,
    health_service
):

    health_service.last_success = (
        "2026-01-01T00:00:00+00:00"
    )

    health_service.successful_runs = 1

    response = api_client.get(
        "/system/ontology",
        headers=admin_headers
    )

    assert response.status_code == 200

    assert response.json()["status"] == "operational"


def test_ontology_health_degraded(
    api_client,
    admin_headers,
    health_service
):

    health_service.last_error = "RuntimeError"

    health_service.failed_runs = 1

    response = api_client.get(
        "/system/ontology",
        headers=admin_headers
    )

    assert response.status_code == 200

    assert response.json()["status"] == "degraded"


def test_ontology_health_active_synchronization(
    api_client,
    admin_headers,
    health_service
):

    health_service.running = True

    response = api_client.get(
        "/system/ontology",
        headers=admin_headers
    )

    assert response.json()["running"] is True


def test_ontology_health_interval(
    api_client,
    admin_headers,
    health_service
):

    response = api_client.get(
        "/system/ontology",
        headers=admin_headers
    )

    assert response.json()["interval_seconds"] == 300


def test_ontology_health_counters(
    api_client,
    admin_headers,
    health_service
):

    health_service.successful_runs = 10
    health_service.failed_runs = 2

    response = api_client.get(
        "/system/ontology",
        headers=admin_headers
    )

    result = response.json()

    assert result["successful_runs"] == 10
    assert result["failed_runs"] == 2


def test_ontology_health_last_result(
    api_client,
    admin_headers,
    health_service
):

    health_service.last_result = {
        "platform": "Discord",
        "servers_synchronized": 2,
        "channels_synchronized": 5,
        "data_sources_synchronized": 1
    }

    response = api_client.get(
        "/system/ontology",
        headers=admin_headers
    )

    assert response.json()["last_result"] == (
        health_service.last_result
    )
