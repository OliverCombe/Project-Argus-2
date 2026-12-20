from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from security.authentication import (
    AuthenticationError,
    CredentialAuthenticator,
    create_authentication_dependency,
)
from security.credentials import CREDENTIAL_VARIABLES, CredentialStore
from security.models import AuthenticatedPrincipal, CredentialRole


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
def authenticator(credentials):

    return CredentialAuthenticator(
        CredentialStore(credentials)
    )


@pytest.fixture
def client(authenticator):

    application = FastAPI()

    authenticate = create_authentication_dependency(
        authenticator
    )

    @application.get("/protected")
    def protected(
        principal: Annotated[
            AuthenticatedPrincipal,
            Depends(authenticate)
        ]
    ):

        return {
            "role": principal.role.value
        }

    with TestClient(application) as test_client:

        yield test_client


@pytest.mark.parametrize(
    "role",
    list(CredentialRole)
)
def test_authenticate_valid_role(
    authenticator,
    credentials,
    role
):

    key = credentials[CREDENTIAL_VARIABLES[role]]

    principal = authenticator.authenticate(key)

    assert isinstance(
        principal,
        AuthenticatedPrincipal
    )

    assert principal.role is role


@pytest.mark.parametrize(
    "credential",
    [
        None,
        "",
        " ",
        "invalid",
        "a" * 63,
        "a" * 65,
        "f" * 64,
        "A" * 64,
        "é" * 64,
        "a" * 63 + " ",
        "a" * 63 + "\n",
        123,
        {},
        [],
        True,
        b"a" * 64,
    ]
)
def test_invalid_credentials(
    authenticator,
    credential
):

    with pytest.raises(
        AuthenticationError,
        match="Invalid API credential"
    ):

        authenticator.authenticate(
            credential
        )


def test_legacy_credential_rejected(
    authenticator,
    credentials
):

    with pytest.raises(AuthenticationError):

        authenticator.authenticate(
            credentials["ARGUS_API_KEY"]
        )


def test_invalid_store():

    with pytest.raises(TypeError):

        CredentialAuthenticator(None)


def test_invalid_dependency():

    with pytest.raises(TypeError):

        create_authentication_dependency(None)


def test_authenticator_redaction(
    authenticator,
    credentials
):

    for value in credentials.values():

        assert value not in repr(authenticator)
        assert value not in str(authenticator)


@pytest.mark.parametrize(
    "role",
    list(CredentialRole)
)
def test_principal_contains_no_credentials(
    authenticator,
    credentials,
    role
):

    key = credentials[CREDENTIAL_VARIABLES[role]]

    principal = authenticator.authenticate(key)

    assert key not in repr(principal)

    assert set(vars(principal)) == {"role"}


def test_error_does_not_disclose_credential(
    authenticator
):

    credential = "f" * 64

    with pytest.raises(AuthenticationError) as error:

        authenticator.authenticate(credential)

    assert credential not in str(error.value)

@pytest.mark.parametrize(
    "role",
    list(CredentialRole)
)
def test_http_authentication(
    client,
    credentials,
    role
):

    key = credentials[CREDENTIAL_VARIABLES[role]]

    response = client.get(
        "/protected",
        headers={"X-API-Key": key}
    )

    assert response.status_code == 200

    assert response.json() == {
        "role": role.value
    }


def test_http_missing_credential(client):

    response = client.get("/protected")

    assert response.status_code == 401

    assert response.json() == {
        "detail": "Invalid API credential."
    }


@pytest.mark.parametrize(
    "credential",
    [
        "",
        "invalid",
        "a" * 63,
        "a" * 65,
        "f" * 64,
        "legacy-test-key",
    ]
)
def test_http_invalid_credential(
    client,
    credential
):

    response = client.get(
        "/protected",
        headers={"X-API-Key": credential}
    )

    assert response.status_code == 401

    assert response.json() == {
        "detail": "Invalid API credential."
    }


def test_http_query_parameter_rejected(
    client,
    credentials
):

    response = client.get(
        "/protected",
        params={
            "x_api_key": credentials["ARGUS_INGESTION_KEY"]
        }
    )

    assert response.status_code == 401


def test_http_authorization_header_rejected(
    client,
    credentials
):

    key = credentials["ARGUS_INGESTION_KEY"]

    response = client.get(
        "/protected",
        headers={
            "Authorization": f"Bearer {key}"
        }
    )

    assert response.status_code == 401


def test_http_error_redaction(client):

    credential = "f" * 64

    response = client.get(
        "/protected",
        headers={"X-API-Key": credential}
    )

    assert response.status_code == 401

    assert credential not in response.text

@pytest.mark.parametrize(
    "role",
    list(CredentialRole)
)
def test_all_credentials_compared(
    authenticator,
    credentials,
    monkeypatch,
    role
):

    import secrets

    original = secrets.compare_digest

    comparisons = []

    def tracked_compare(first, second):

        comparisons.append(True)

        return original(first, second)

    monkeypatch.setattr(
        secrets,
        "compare_digest",
        tracked_compare
    )

    authenticator.authenticate(
        credentials[CREDENTIAL_VARIABLES[role]]
    )

    assert len(comparisons) == len(CredentialRole)


def test_unknown_key_compares_all_roles(
    authenticator,
    monkeypatch
):

    import secrets

    original = secrets.compare_digest

    comparisons = []

    def tracked_compare(first, second):

        comparisons.append(True)

        return original(first, second)

    monkeypatch.setattr(
        secrets,
        "compare_digest",
        tracked_compare
    )

    with pytest.raises(AuthenticationError):

        authenticator.authenticate("f" * 64)

    assert len(comparisons) == len(CredentialRole)
