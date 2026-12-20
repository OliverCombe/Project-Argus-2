import sqlite3

from datetime import datetime, timezone

import pytest

from ontology.models import (
    OntologyObject,
    ObjectType,
    PlatformType
)

from ontology.observations import (
    ObservationType,
    ObservationQuality
)

from ontology.schema import initialize_ontology

from ontology.synchronization import (
    OntologySynchronizer
)

from ontology.resolver import ObservationResolver


NOW = datetime(
    2026, 1, 2, 0, 30,
    tzinfo=timezone.utc
)

HOUR = "2026-01-01T23:00:00+00:00"


@pytest.fixture
def resolver(tmp_path):

    db_path = tmp_path / "observations.db"

    with sqlite3.connect(db_path) as db:

        db.execute("""
            CREATE TABLE discord_activity (
                guild_id TEXT NOT NULL,
                channel_id TEXT NOT NULL,
                hour TEXT NOT NULL,
                message_count INTEGER NOT NULL,

                PRIMARY KEY (
                    guild_id,
                    channel_id,
                    hour
                )
            )
        """)

        db.execute("""
            CREATE TABLE collection_coverage (
                guild_id TEXT NOT NULL,
                hour TEXT NOT NULL,
                heartbeat_count INTEGER NOT NULL,

                PRIMARY KEY (
                    guild_id,
                    hour
                )
            )
        """)

        db.executemany("""
            INSERT INTO discord_activity
            VALUES (?, ?, ?, ?)
        """, [

            ("111111", "100001", HOUR, 20),

            ("111111", "100002", HOUR, 30),

            ("222222", "200001", HOUR, 100),

            (
                "111111",
                "100001",
                "2026-01-02T00:00:00+00:00",
                500
            )

        ])

        db.executemany("""
            INSERT INTO collection_coverage
            VALUES (?, ?, ?)
        """, [

            ("111111", HOUR, 60),

            (
                "111111",
                "2026-01-01T22:00:00+00:00",
                60
            ),

            (
                "111111",
                "2026-01-01T21:00:00+00:00",
                30
            ),

            (
                "111111",
                "2026-01-01T20:00:00+00:00",
                10
            )

        ])

    initialize_ontology(db_path)

    synchronizer = OntologySynchronizer(
        db_path=db_path,
        allowed_guilds={111111, 222222},
        reporting_guilds={111111}
    )

    synchronizer.synchronize()

    return ObservationResolver(
        db_path=db_path,
        allowed_guilds={111111, 222222},
        reporting_guilds={111111}
    )


def get_server(resolver, guild_id="111111"):

    return resolver.repository.find_object(
        "discord",
        "server",
        guild_id
    )


def get_channel(resolver, channel_id="100001"):

    return resolver.repository.find_object(
        "discord",
        "channel",
        channel_id
    )


def test_server_activity(resolver):

    server = get_server(resolver)

    series = resolver.get_activity(
        server.object_id,
        "24h",
        NOW
    )

    assert series.observations[-1].value == 50

    assert series.observation_type == (
        ObservationType.MESSAGE_COUNT
    )


def test_channel_activity(resolver):

    channel = get_channel(resolver)

    series = resolver.get_activity(
        channel.object_id,
        "24h",
        NOW
    )

    assert series.observations[-1].value == 20


def test_complete_timeline(resolver):

    server = get_server(resolver)

    series = resolver.get_activity(
        server.object_id,
        "24h",
        NOW
    )

    assert len(series.observations) == 24


def test_reliable_zero(resolver):

    server = get_server(resolver)

    series = resolver.get_activity(
        server.object_id,
        "24h",
        NOW
    )

    assert series.observations[-2].value == 0

    assert series.observations[-2].quality == (
        ObservationQuality.RELIABLE
    )


def test_partial_missing_data(resolver):

    server = get_server(resolver)

    series = resolver.get_activity(
        server.object_id,
        "24h",
        NOW
    )

    assert series.observations[-3].value is None

    assert series.observations[-3].quality == (
        ObservationQuality.PARTIAL
    )


def test_insufficient_coverage(resolver):

    server = get_server(resolver)

    series = resolver.get_activity(
        server.object_id,
        "24h",
        NOW
    )

    assert series.observations[-4].quality == (
        ObservationQuality.INSUFFICIENT
    )


def test_unknown_coverage(resolver):

    server = get_server(resolver)

    series = resolver.get_activity(
        server.object_id,
        "24h",
        NOW
    )

    assert series.observations[0].value is None

    assert series.observations[0].quality == (
        ObservationQuality.UNKNOWN
    )


def test_missing_channel_observation(resolver):

    channel = get_channel(resolver)

    series = resolver.get_activity(
        channel.object_id,
        "24h",
        NOW
    )

    assert series.observations[-2].value is None


def test_current_hour_exclusion(resolver):

    server = get_server(resolver)

    series = resolver.get_activity(
        server.object_id,
        "24h",
        NOW
    )

    assert sum(
        observation.value or 0
        for observation in series.observations
    ) == 50


def test_server_coverage(resolver):

    server = get_server(resolver)

    series = resolver.get_coverage(
        server.object_id,
        "24h",
        NOW
    )

    assert series.observations[-1].value == 1

    assert series.observations[-3].value == 0.5


def test_channel_coverage_rejected(resolver):

    channel = get_channel(resolver)

    with pytest.raises(ValueError):

        resolver.get_coverage(
            channel.object_id,
            "24h",
            NOW
        )


def test_unauthorized_server(resolver):

    server = get_server(
        resolver,
        "222222"
    )

    with pytest.raises(PermissionError):

        resolver.get_activity(
            server.object_id,
            "24h",
            NOW
        )


def test_unauthorized_channel(resolver):

    channel = get_channel(
        resolver,
        "200001"
    )

    with pytest.raises(PermissionError):

        resolver.get_activity(
            channel.object_id,
            "24h",
            NOW
        )


def test_missing_object(resolver):

    with pytest.raises(LookupError):

        resolver.get_activity(
            "nonexistent",
            "24h",
            NOW
        )


def test_invalid_period(resolver):

    server = get_server(resolver)

    with pytest.raises(ValueError):

        resolver.get_activity(
            server.object_id,
            "100d",
            NOW
        )


def test_unsupported_object_type(resolver):

    platform = resolver.repository.find_object(
        "discord",
        "platform",
        "discord"
    )

    with pytest.raises(ValueError):

        resolver.get_activity(
            platform.object_id,
            "24h",
            NOW
        )


def test_unsupported_platform(resolver):

    server = resolver.repository.upsert_object(
        OntologyObject(
            object_type=ObjectType.SERVER,
            name="Simulated Roblox Server",
            external_id="123456",
            platform=PlatformType.ROBLOX
        )
    )

    with pytest.raises(ValueError):

        resolver.get_activity(
            server.object_id,
            "24h",
            NOW
        )


def test_seven_day_timeline(resolver):

    server = get_server(resolver)

    series = resolver.get_activity(
        server.object_id,
        "7d",
        NOW
    )

    assert len(series.observations) == 168


def test_thirty_day_timeline(resolver):

    server = get_server(resolver)

    series = resolver.get_activity(
        server.object_id,
        "30d",
        NOW
    )

    assert len(series.observations) == 720


def test_observation_provenance(resolver):

    server = get_server(resolver)

    series = resolver.get_activity(
        server.object_id,
        "24h",
        NOW
    )

    assert series.source == "discord_activity"

    assert series.unit == "messages"

    assert series.interval == "1h"

    assert series.object_id == server.object_id
