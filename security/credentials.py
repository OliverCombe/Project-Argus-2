import re
from types import MappingProxyType

from security.models import CredentialRole

CREDENTIAL_VARIABLES = MappingProxyType({

    CredentialRole.INGESTION:
        "ARGUS_INGESTION_KEY",

    CredentialRole.LOCAL_ANALYTICS:
        "ARGUS_LOCAL_ANALYTICS_KEY",

    CredentialRole.REPORTING:
        "ARGUS_REPORTING_KEY",

    CredentialRole.ADMINISTRATION:
        "ARGUS_ADMINISTRATION_KEY"

})


class CredentialConfigurationError(RuntimeError):
    pass


class CredentialStore:

    def __init__(self, environment):

        credentials = {}

        legacy_key = environment.get("ARGUS_API_KEY")

        for role, variable in CREDENTIAL_VARIABLES.items():

            value = environment.get(variable)

            if not isinstance(value, str) or not value:

                raise CredentialConfigurationError(
                    f"Missing credential: {variable}"
                )

            if not re.fullmatch(r"[0-9a-f]{64}", value):

                raise CredentialConfigurationError(
                    f"Invalid credential format: {variable}"
                )

            if value in credentials.values():

                raise CredentialConfigurationError(
                    "Scoped credentials must be unique."
                )

            if value == legacy_key:

                raise CredentialConfigurationError(
                    "Scoped credentials must differ "
                    "from the legacy API key."
                )

            credentials[role] = value

        self._credentials = MappingProxyType(
            credentials
        )

    def get_key(self, role):

        if not isinstance(role, CredentialRole):

            raise TypeError(
                "Invalid credential role."
            )

        return self._credentials[role]

    def __repr__(self):

        return "<CredentialStore: REDACTED>"

    def __str__(self):

        return self.__repr__()
