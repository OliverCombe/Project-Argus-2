import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from security.authentication import (
    CredentialAuthenticator,
    create_authentication_dependency,
)
from security.authorization import create_permission_dependency
from security.credentials import CREDENTIAL_VARIABLES, CredentialStore
from security.models import CredentialRole, Permission
from security.policy import get_permissions


@pytest.fixture
def credentials():

    return {
        "ARGUS_INGESTION_KEY": "a" * 64,
        "ARGUS_LOCAL_ANALYTICS_KEY": "b" * 64,
        "ARGUS_REPORTING_KEY": "c" * 64,
        "ARGUS_ADMINISTRATION_KEY": "d" * 64,
        "ARGUS_API_KEY": "legacy-test-key",
    }


@pytest.fixture
def authenticate(credentials):

    store = CredentialStore(credentials)

    authenticator = CredentialAuthenticator(store)

    return create_authentication_dependency(
        authenticator
    )


@pytest.fixture
def client(authenticate):

    application = FastAPI()

    def protected():

        return {"status": "authorized"}

    for permission in Permission:

        dependency = create_permission_dependency(
            authenticate,
            permission
        )

        application.add_api_route(
            f"/protected/{permission.value}",
            protected,
            methods=["GET"],
            dependencies=[Depends(dependency)],
            name=permission.value
        )

    with TestClient(application) as test_client:

        yield test_client


@pytest.mark.parametrize(
    "role",
    list(CredentialRole)
)
@pytest.mark.parametrize(
    "permission",
    list(Permission)
)
def test_http_permission_matrix(
    client,
    credentials,
    role,
    permission
):

    key = credentials[CREDENTIAL_VARIABLES[role]]

    response = client.get(
        f"/protected/{permission.value}",
        headers={"X-API-Key": key}
    )

    if permission in get_permissions(role):

        assert response.status_code == 200

        assert response.json() == {
            "status": "authorized"
        }

    else:

        assert response.status_code == 403

        assert response.json() == {
            "detail": "Insufficient permissions."
        }

@pytest.mark.parametrize(
    "permission",
    list(Permission)
)
def test_missing_credentials(
    client,
    permission
):

    response = client.get(
        f"/protected/{permission.value}"
    )

    assert response.status_code == 401

    assert response.json() == {
        "detail": "Invalid API credential."
    }


@pytest.mark.parametrize(
    "permission",
    list(Permission)
)
def test_invalid_credentials(
    client,
    permission
):

    response = client.get(
        f"/protected/{permission.value}",
        headers={"X-API-Key": "f" * 64}
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "permission",
    list(Permission)
)
def test_legacy_credentials_rejected(
    client,
    credentials,
    permission
):

    response = client.get(
        f"/protected/{permission.value}",
        headers={
            "X-API-Key": credentials["ARGUS_API_KEY"]
        }
    )

    assert response.status_code == 401

@pytest.mark.parametrize(
    "permission",
    [
        None,
        "",
        "submit_activity",
        "administration",
        123,
        {},
        [],
    ]
)
def test_invalid_permission_configuration(
    authenticate,
    permission
):

    with pytest.raises(TypeError):

        create_permission_dependency(
            authenticate,
            permission
        )


@pytest.mark.parametrize(
    "authenticate",
    [
        None,
        "",
        "authenticate",
        123,
        {},
        [],
    ]
)
def test_invalid_authentication_dependency(
    authenticate
):

    with pytest.raises(TypeError):

        create_permission_dependency(
            authenticate,
            Permission.SUBMIT_ACTIVITY
        )

def test_denied_request_never_executes_endpoint(
    authenticate,
    credentials
):

    application = FastAPI()

    executions = []

    dependency = create_permission_dependency(
        authenticate,
        Permission.SUBMIT_ACTIVITY
    )

    @application.post(
        "/write",
        dependencies=[Depends(dependency)]
    )
    def write():

        executions.append(True)

        return {"status": "written"}

    with TestClient(application) as client:

        response = client.post(
            "/write",
            headers={
                "X-API-Key":
                    credentials["ARGUS_REPORTING_KEY"]
            }
        )

        assert response.status_code == 403

        assert executions == []


def test_authorized_request_executes_once(
    authenticate,
    credentials
):

    application = FastAPI()

    executions = []

    dependency = create_permission_dependency(
        authenticate,
        Permission.SUBMIT_ACTIVITY
    )

    @application.post(
        "/write",
        dependencies=[Depends(dependency)]
    )
    def write():

        executions.append(True)

        return {"status": "written"}

    with TestClient(application) as client:

        response = client.post(
            "/write",
            headers={
                "X-API-Key":
                    credentials["ARGUS_INGESTION_KEY"]
            }
        )

        assert response.status_code == 200

        assert executions == [True]


def test_denial_does_not_expose_credentials(
    client,
    credentials
):

    response = client.get(
        "/protected/read_database_health",
        headers={
            "X-API-Key":
                credentials["ARGUS_INGESTION_KEY"]
        }
    )

    assert response.status_code == 403

    for credential in credentials.values():

        assert credential not in response.text
