from dataclasses import dataclass
from enum import Enum


class CredentialRole(str, Enum):

    INGESTION = "ingestion"

    LOCAL_ANALYTICS = "local_analytics"

    REPORTING = "reporting"

    ADMINISTRATION = "administration"


class Permission(str, Enum):

    SUBMIT_ACTIVITY = "submit_activity"

    SUBMIT_HEARTBEAT = "submit_heartbeat"

    SUBMIT_EVENTS = "submit_events"

    READ_LOCAL_ACTIVITY = "read_local_activity"

    READ_LOCAL_TRENDS = "read_local_trends"

    READ_LOCAL_COVERAGE = "read_local_coverage"

    READ_REPORTING_ACTIVITY = "read_reporting_activity"

    READ_REPORTING_TRENDS = "read_reporting_trends"

    READ_REPORTING_COVERAGE = "read_reporting_coverage"

    READ_ONTOLOGY = "read_ontology"

    READ_OBSERVATIONS = "read_observations"

    READ_STATISTICS = "read_statistics"

    READ_DATABASE_HEALTH = "read_database_health"

    READ_ONTOLOGY_HEALTH = "read_ontology_health"


@dataclass(frozen=True)
class AuthenticatedPrincipal:

    role: CredentialRole

    def __post_init__(self):

        if not isinstance(self.role, CredentialRole):

            raise TypeError(
                "Principal role must be a CredentialRole."
            )
