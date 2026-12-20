import secrets
from hashlib import sha256
from types import MappingProxyType

from fastapi import Header, HTTPException

from security.credentials import CredentialStore
from security.models import AuthenticatedPrincipal, CredentialRole


class AuthenticationError(Exception):
    pass


class CredentialAuthenticator:

    def __init__(self, store):

        if not isinstance(store, CredentialStore):

            raise TypeError(
                "A CredentialStore is required."
            )

        self._digests = MappingProxyType({
            role: sha256(store.get_key(role).encode("ascii")).digest()
            for role in CredentialRole
        })

    def authenticate(self, credential):

        if (
            not isinstance(credential, str)
            or len(credential) != 64
            or not credential.isascii()
        ):

            raise AuthenticationError(
                "Invalid API credential."
            )

        matched_role = None
        candidate = sha256(credential.encode("ascii")).digest()

        for role in CredentialRole:

            if secrets.compare_digest(candidate, self._digests[role]):

                matched_role = role

        if matched_role is None:

            raise AuthenticationError(
                "Invalid API credential."
            )

        return AuthenticatedPrincipal(
            role=matched_role
        )

    def __repr__(self):

        return "<CredentialAuthenticator: REDACTED>"


def create_authentication_dependency(authenticator):

    if not isinstance(
        authenticator,
        CredentialAuthenticator
    ):

        raise TypeError(
            "A CredentialAuthenticator is required."
        )

    def authenticate_request(
        x_api_key: str = Header(default="")
    ):

        try:

            return authenticator.authenticate(
                x_api_key
            )

        except AuthenticationError:

            raise HTTPException(
                status_code=401,
                detail="Invalid API credential."
            ) from None

    return authenticate_request
