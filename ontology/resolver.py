import sqlite3

from contextlib import closing
from datetime import datetime, timedelta, timezone

from config import (
    DB_PATH,
    ALLOWED_GUILDS,
    REPORTING_GUILDS,
    RELIABLE_COVERAGE_THRESHOLD,
    PARTIAL_COVERAGE_THRESHOLD
)

from ontology.models import (
    ObjectType,
    PlatformType
)

from ontology.observations import (
    Observation,
    ObservationSeries,
    ObservationType,
    ObservationQuality
)

from ontology.repository import OntologyRepository


PERIOD_HOURS = {
    "24h": 24,
    "7d": 168,
    "30d": 720
}


class ObservationResolver:

    def __init__(
        self,
        db_path=None,
        allowed_guilds=None,
        reporting_guilds=None
    ):

        self.db_path = (
            DB_PATH if db_path is None else db_path
        )

        self.allowed_guilds = frozenset(
            str(guild_id)
            for guild_id in (
                ALLOWED_GUILDS
                if allowed_guilds is None
                else allowed_guilds
            )
        )

        self.reporting_guilds = frozenset(
            str(guild_id)
            for guild_id in (
                REPORTING_GUILDS
                if reporting_guilds is None
                else reporting_guilds
            )
        )

        if not self.reporting_guilds.issubset(
            self.allowed_guilds
        ):

            raise ValueError(
                "Reporting guilds must be authorized."
            )

        self.repository = OntologyRepository(
            self.db_path
        )

    def resolve_object(self, object_id):

        obj = self.repository.get_object(object_id)

        if obj is None:

            raise LookupError(
                "Ontology object not found."
            )

        if obj.platform != PlatformType.DISCORD:

            raise ValueError(
                "Unsupported observation platform."
            )

        if obj.object_type == ObjectType.SERVER:

            server = obj

        elif obj.object_type == ObjectType.CHANNEL:

            server = self.repository.get_parent(
                obj.object_id
            )

            if (
                server is None
                or server.object_type != ObjectType.SERVER
                or server.platform != obj.platform
            ):

                raise PermissionError(
                    "Invalid channel ownership."
                )

            if obj.properties.get("guild_id") != server.external_id:

                raise PermissionError(
                    "Invalid channel ownership."
                )

        else:

            raise ValueError(
                "Unsupported observation object."
            )

        if (
            server.external_id not in self.allowed_guilds
            or server.external_id not in self.reporting_guilds
        ):

            raise PermissionError(
                "Observation access denied."
            )

        platform = self.repository.get_parent(
            server.object_id
        )

        if (
            platform is None
            or platform.object_type != ObjectType.PLATFORM
            or platform.platform != PlatformType.DISCORD
            or platform.external_id != "discord"
        ):

            raise PermissionError(
                "Invalid server hierarchy."
            )

        return obj, server

    @staticmethod
    def get_period_bounds(period, now=None):

        if period not in PERIOD_HOURS:

            raise ValueError(
                "Valid periods: 24h, 7d, 30d."
            )

        if now is None:

            now = datetime.now(timezone.utc)

        if now.tzinfo is None:

            raise ValueError(
                "Timestamp must include timezone."
            )

        end = now.astimezone(
            timezone.utc
        ).replace(
            minute=0,
            second=0,
            microsecond=0
        )

        start = end - timedelta(
            hours=PERIOD_HOURS[period]
        )

        return start, end

    @staticmethod
    def classify_quality(coverage):

        if coverage == 0:

            return ObservationQuality.UNKNOWN

        if coverage >= RELIABLE_COVERAGE_THRESHOLD:

            return ObservationQuality.RELIABLE

        if coverage >= PARTIAL_COVERAGE_THRESHOLD:

            return ObservationQuality.PARTIAL

        return ObservationQuality.INSUFFICIENT

    def get_activity(
        self,
        object_id,
        period="7d",
        now=None
    ):

        obj, server = self.resolve_object(
            object_id
        )

        start, end = self.get_period_bounds(
            period,
            now
        )

        parameters = [
            server.external_id,
            start.isoformat(),
            end.isoformat()
        ]

        query = """
            SELECT
                hour,
                SUM(message_count)

            FROM discord_activity

            WHERE guild_id = ?
            AND hour >= ?
            AND hour < ?
        """

        if obj.object_type == ObjectType.CHANNEL:

            query += " AND channel_id = ?"

            parameters.append(
                obj.external_id
            )

        query += " GROUP BY hour"

        with closing(
            sqlite3.connect(
                self.db_path,
                timeout=30
            )
        ) as db:

            activity = dict(
                db.execute(
                    query,
                    parameters
                ).fetchall()
            )

            coverage = dict(
                db.execute("""
                    SELECT
                        hour,
                        heartbeat_count

                    FROM collection_coverage

                    WHERE guild_id = ?
                    AND hour >= ?
                    AND hour < ?
                """, (
                    server.external_id,
                    start.isoformat(),
                    end.isoformat()
                )).fetchall()
            )

        observations = []

        current = start

        while current < end:

            timestamp = current.isoformat()

            ratio = min(
                max(
                    coverage.get(timestamp, 0) / 60,
                    0
                ),
                1
            )

            quality = self.classify_quality(
                ratio
            )

            recorded = activity.get(timestamp)

            if recorded is not None:

                value = recorded

            elif (
                quality == ObservationQuality.RELIABLE
                and obj.object_type == ObjectType.SERVER
            ):

                value = 0

            else:

                value = None

            observations.append(
                Observation(
                    timestamp=current,
                    value=value,
                    coverage=ratio,
                    quality=quality
                )
            )

            current += timedelta(hours=1)

        return ObservationSeries(
            object_id=obj.object_id,
            observation_type=ObservationType.MESSAGE_COUNT,
            unit="messages",
            period=period,
            source="discord_activity",
            start_time=start,
            end_time=end,
            observations=observations
        )

    def get_coverage(
        self,
        object_id,
        period="7d",
        now=None
    ):

        obj, server = self.resolve_object(
            object_id
        )

        if obj.object_type != ObjectType.SERVER:

            raise ValueError(
                "Coverage is measured at server level."
            )

        start, end = self.get_period_bounds(
            period,
            now
        )

        with closing(
            sqlite3.connect(
                self.db_path,
                timeout=30
            )
        ) as db:

            coverage = dict(
                db.execute("""
                    SELECT
                        hour,
                        heartbeat_count

                    FROM collection_coverage

                    WHERE guild_id = ?
                    AND hour >= ?
                    AND hour < ?
                """, (
                    server.external_id,
                    start.isoformat(),
                    end.isoformat()
                )).fetchall()
            )

        observations = []

        current = start

        while current < end:

            ratio = min(
                max(
                    coverage.get(
                        current.isoformat(),
                        0
                    ) / 60,
                    0
                ),
                1
            )

            observations.append(
                Observation(
                    timestamp=current,
                    value=ratio,
                    coverage=ratio,
                    quality=self.classify_quality(
                        ratio
                    )
                )
            )

            current += timedelta(hours=1)

        return ObservationSeries(
            object_id=obj.object_id,
            observation_type=(
                ObservationType.COLLECTION_COVERAGE
            ),
            unit="ratio",
            period=period,
            source="collection_coverage",
            start_time=start,
            end_time=end,
            observations=observations
        )
