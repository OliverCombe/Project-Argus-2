from fastapi import Depends

import config  # Loads the project environment before credential validation.
from security.authentication import (
    CredentialAuthenticator,
    create_authentication_dependency,
)
from security.authorization import create_permission_dependency
from security.transport import validate_api_url

API_BASE = validate_api_url(config.API_URL)
authenticate = create_authentication_dependency(
    CredentialAuthenticator(config.load_credentials())
)


def guard(permission):
    return Depends(create_permission_dependency(authenticate, permission))
