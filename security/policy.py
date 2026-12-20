from types import MappingProxyType

from security.models import (
    AuthenticatedPrincipal,
    CredentialRole,
    Permission
)


ROLE_PERMISSIONS = MappingProxyType({

    CredentialRole.INGESTION: frozenset({

        Permission.SUBMIT_ACTIVITY,

        Permission.SUBMIT_HEARTBEAT,

        Permission.SUBMIT_EVENTS

    }),

    CredentialRole.LOCAL_ANALYTICS: frozenset({

        Permission.READ_LOCAL_ACTIVITY,

        Permission.READ_LOCAL_TRENDS,

        Permission.READ_LOCAL_COVERAGE

    }),

    CredentialRole.REPORTING: frozenset({

        Permission.READ_REPORTING_ACTIVITY,

        Permission.READ_REPORTING_TRENDS,

        Permission.READ_REPORTING_COVERAGE,

        Permission.READ_ONTOLOGY,

        Permission.READ_OBSERVATIONS,

        Permission.READ_STATISTICS

    }),

    CredentialRole.ADMINISTRATION: frozenset({

        Permission.READ_DATABASE_HEALTH,

        Permission.READ_ONTOLOGY_HEALTH

    })

})


def get_permissions(role):

    if not isinstance(role, CredentialRole):

        raise TypeError(
            "Invalid credential role."
        )

    return ROLE_PERMISSIONS.get(
        role,
        frozenset()
    )


def has_permission(principal, permission):

    if not isinstance(
        principal,
        AuthenticatedPrincipal
    ):

        return False

    if not isinstance(
        permission,
        Permission
    ):

        return False

    return permission in get_permissions(
        principal.role
    )


def require_permission(principal, permission):

    if not has_permission(
        principal,
        permission
    ):

        raise PermissionError(
            "Insufficient permissions."
        )
