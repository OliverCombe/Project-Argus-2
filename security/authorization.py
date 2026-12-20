from typing import Annotated

from fastapi import Depends, HTTPException

from security.models import AuthenticatedPrincipal, Permission
from security.policy import require_permission


def create_permission_dependency(
    authenticate,
    permission
):

    if not callable(authenticate):

        raise TypeError(
            "A callable authentication dependency is required."
        )

    if not isinstance(permission, Permission):

        raise TypeError(
            "A valid permission is required."
        )

    def authorize(
        principal: Annotated[
            AuthenticatedPrincipal,
            Depends(authenticate)
        ]
    ):

        try:

            require_permission(
                principal,
                permission
            )

        except PermissionError:

            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions."
            ) from None

        return principal

    return authorize

