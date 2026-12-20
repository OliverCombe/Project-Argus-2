import pytest

from security.credentials import (
    CREDENTIAL_VARIABLES,
    CredentialConfigurationError,
    CredentialStore,
)
from security.models import CredentialRole


@pytest.fixture
def credentials():

    return {
        "ARGUS_INGESTION_KEY": "a" * 64,
        "ARGUS_LOCAL_ANALYTICS_KEY": "b" * 64,
        "ARGUS_REPORTING_KEY": "c" * 64,
        "ARGUS_ADMINISTRATION_KEY": "d" * 64,
    }


@pytest.mark.parametrize(
    "role",
    list(CredentialRole)
)
def test_valid_credential(credentials, role):

    store = CredentialStore(credentials)

    variable = CREDENTIAL_VARIABLES[role]

    assert store.get_key(role) == credentials[variable]


@pytest.mark.parametrize(
    "role",
    list(CredentialRole)
)
def test_missing_credential(credentials, role):

    del credentials[CREDENTIAL_VARIABLES[role]]

    with pytest.raises(
        CredentialConfigurationError
    ):

        CredentialStore(credentials)


@pytest.mark.parametrize(
    "role",
    list(CredentialRole)
)
@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        " ",
        "short",
        "a" * 63,
        "a" * 65,
        "g" * 64,
        "A" * 64,
        "a" * 63 + " ",
        123
    ]
)
def test_invalid_credential(
    credentials,
    role,
    value
):

    credentials[CREDENTIAL_VARIABLES[role]] = value

    with pytest.raises(
        CredentialConfigurationError
    ):

        CredentialStore(credentials)


def test_duplicate_credentials(credentials):

    credentials["ARGUS_REPORTING_KEY"] = (
        credentials["ARGUS_INGESTION_KEY"]
    )

    with pytest.raises(
        CredentialConfigurationError,
        match="unique"
    ):

        CredentialStore(credentials)


@pytest.mark.parametrize(
    "role",
    list(CredentialRole)
)
def test_legacy_key_reuse(credentials, role):

    credentials["ARGUS_API_KEY"] = (
        credentials[CREDENTIAL_VARIABLES[role]]
    )

    with pytest.raises(
        CredentialConfigurationError,
        match="legacy"
    ):

        CredentialStore(credentials)


@pytest.mark.parametrize(
    "role",
    [
        None,
        "",
        "ingestion",
        "administration",
        123
    ]
)
def test_invalid_role(credentials, role):

    store = CredentialStore(credentials)

    with pytest.raises(TypeError):

        store.get_key(role)


def test_credentials_are_redacted(credentials):

    store = CredentialStore(credentials)

    for value in credentials.values():

        assert value not in repr(store)
        assert value not in str(store)


def test_credentials_are_immutable(credentials):

    store = CredentialStore(credentials)

    with pytest.raises(TypeError):

        store._credentials[
            CredentialRole.INGESTION
        ] = "f" * 64


def test_configuration_error_redaction(credentials):

    secret = "sensitive-invalid-credential"

    credentials["ARGUS_INGESTION_KEY"] = secret

    with pytest.raises(
        CredentialConfigurationError
    ) as error:

        CredentialStore(credentials)

    assert secret not in str(error.value)


def test_all_roles_configured():

    assert set(CREDENTIAL_VARIABLES) == set(
        CredentialRole
    )


def test_environment_changes_do_not_mutate_store(
    credentials
):

    store = CredentialStore(credentials)

    credentials["ARGUS_INGESTION_KEY"] = "f" * 64

    assert store.get_key(
        CredentialRole.INGESTION
    ) == "a" * 64


def test_stale_legacy_key_cannot_authenticate(credentials):
    from security.authentication import AuthenticationError, CredentialAuthenticator

    retired = "e" * 64
    credentials["ARGUS_API_KEY"] = retired
    authenticator = CredentialAuthenticator(CredentialStore(credentials))
    with pytest.raises(AuthenticationError):
        authenticator.authenticate(retired)


def test_legacy_key_alone_cannot_start():
    with pytest.raises(CredentialConfigurationError, match="Missing credential"):
        CredentialStore({"ARGUS_API_KEY": "e" * 64})
