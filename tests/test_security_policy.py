from dataclasses import FrozenInstanceError

import pytest

from security.models import (
    AuthenticatedPrincipal,
    CredentialRole,
    Permission
)

from security.policy import (
    ROLE_PERMISSIONS,
    get_permissions,
    has_permission,
    require_permission
)


EXPECTED_PERMISSIONS = {

    CredentialRole.INGESTION: {

        Permission.SUBMIT_ACTIVITY,
        Permission.SUBMIT_HEARTBEAT,
        Permission.SUBMIT_EVENTS

    },

    CredentialRole.LOCAL_ANALYTICS: {

        Permission.READ_LOCAL_ACTIVITY,
        Permission.READ_LOCAL_TRENDS,
        Permission.READ_LOCAL_COVERAGE

    },

    CredentialRole.REPORTING: {

        Permission.READ_REPORTING_ACTIVITY,
        Permission.READ_REPORTING_TRENDS,
        Permission.READ_REPORTING_COVERAGE,
        Permission.READ_ONTOLOGY,
        Permission.READ_OBSERVATIONS,
        Permission.READ_STATISTICS

    },

    CredentialRole.ADMINISTRATION: {

        Permission.READ_DATABASE_HEALTH,
        Permission.READ_ONTOLOGY_HEALTH

    }

}


@pytest.mark.parametrize(
    "role",
    list(CredentialRole)
)
def test_exact_role_permissions(role):

    assert get_permissions(role) == (
        EXPECTED_PERMISSIONS[role]
    )


@pytest.mark.parametrize(
    "role",
    list(CredentialRole)
)
@pytest.mark.parametrize(
    "permission",
    list(Permission)
)
def test_permission_matrix(role, permission):

    principal = AuthenticatedPrincipal(
        role=role
    )

    expected = (
        permission in EXPECTED_PERMISSIONS[role]
    )

    assert has_permission(
        principal,
        permission
    ) is expected


@pytest.mark.parametrize(
    "role",
    list(CredentialRole)
)
@pytest.mark.parametrize(
    "permission",
    list(Permission)
)
def test_require_permission_matrix(
    role,
    permission
):

    principal = AuthenticatedPrincipal(
        role=role
    )

    if permission in EXPECTED_PERMISSIONS[role]:

        require_permission(
            principal,
            permission
        )

    else:

        with pytest.raises(
            PermissionError,
            match="Insufficient permissions"
        ):

            require_permission(
                principal,
                permission
            )


def test_every_role_has_policy():

    assert set(ROLE_PERMISSIONS) == (
        set(CredentialRole)
    )


def test_every_permission_is_assigned():

    assigned = set()

    for permissions in ROLE_PERMISSIONS.values():

        assigned.update(permissions)

    assert assigned == set(Permission)


def test_permissions_do_not_overlap():

    assigned = set()

    for permissions in ROLE_PERMISSIONS.values():

        assert assigned.isdisjoint(
            permissions
        )

        assigned.update(permissions)

def test_policy_mapping_is_immutable():

    with pytest.raises(TypeError):

        ROLE_PERMISSIONS[
            CredentialRole.INGESTION
        ] = frozenset()


@pytest.mark.parametrize(
    "role",
    list(CredentialRole)
)
def test_role_permissions_are_immutable(role):

    permissions = get_permissions(role)

    assert isinstance(
        permissions,
        frozenset
    )

    with pytest.raises(AttributeError):

        permissions.add(
            Permission.READ_DATABASE_HEALTH
        )


def test_principal_is_immutable():

    principal = AuthenticatedPrincipal(
        role=CredentialRole.INGESTION
    )

    with pytest.raises(FrozenInstanceError):

        principal.role = (
            CredentialRole.ADMINISTRATION
        )


@pytest.mark.parametrize(
    "role",
    [
        None,
        "",
        "administrator",
        "reporting",
        123
    ]
)
def test_invalid_principal_role(role):

    with pytest.raises(TypeError):

        AuthenticatedPrincipal(
            role=role
        )


@pytest.mark.parametrize(
    "role",
    [
        None,
        "",
        "ingestion",
        "unknown",
        123
    ]
)
def test_invalid_permission_lookup(role):

    with pytest.raises(TypeError):

        get_permissions(role)


@pytest.mark.parametrize(
    "principal",
    [
        None,
        "",
        {},
        "administration",
        123
    ]
)
def test_invalid_principal_denied(principal):

    assert has_permission(
        principal,
        Permission.READ_DATABASE_HEALTH
    ) is False


@pytest.mark.parametrize(
    "permission",
    [
        None,
        "",
        "submit_activity",
        "unknown",
        123
    ]
)
def test_invalid_permission_denied(permission):

    principal = AuthenticatedPrincipal(
        role=CredentialRole.INGESTION
    )

    assert has_permission(
        principal,
        permission
    ) is False


def test_invalid_principal_enforcement():

    with pytest.raises(PermissionError):

        require_permission(
            None,
            Permission.READ_DATABASE_HEALTH
        )


def test_invalid_permission_enforcement():

    principal = AuthenticatedPrincipal(
        role=CredentialRole.INGESTION
    )

    with pytest.raises(PermissionError):

        require_permission(
            principal,
            None
        )
