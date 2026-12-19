import pytest

from analytics import analyze_activity


def observation(messages, quality, hour):

    return {
        "timestamp": f"2026-01-01T{hour:02d}:00:00+00:00",
        "messages": messages,
        "quality": quality
    }


def test_reliable_observations():

    timeline = [
        observation(100, "reliable", 1),
        observation(200, "reliable", 2),
        observation(300, "reliable", 3)
    ]

    result = analyze_activity(timeline)

    assert result["total"] == 600
    assert result["mean"] == 200
    assert result["median"] == 200
    assert result["reliable_hours"] == 3

    assert result["standard_deviation"] == pytest.approx(
        81.649658
    )


def test_unreliable_observations_excluded():

    timeline = [
        observation(100, "reliable", 1),
        observation(200, "reliable", 2),
        observation(0, "unknown", 3),
        observation(500, "partial", 4),
        observation(50, "insufficient", 5)
    ]

    result = analyze_activity(timeline)

    assert result["total"] == 850
    assert result["reliable_total"] == 300
    assert result["mean"] == 150
    assert result["reliable_hours"] == 2
    assert result["reliable_percentage"] == 40


def test_reliable_zero_activity():

    timeline = [
        observation(100, "reliable", 1),
        observation(0, "reliable", 2)
    ]

    result = analyze_activity(timeline)

    assert result["mean"] == 50
    assert result["reliable_hours"] == 2


def test_no_reliable_observations():

    timeline = [
        observation(0, "unknown", 1),
        observation(50, "partial", 2)
    ]

    result = analyze_activity(timeline)

    assert result["mean"] is None
    assert result["median"] is None
    assert result["standard_deviation"] is None
    assert result["reliable_hours"] == 0


def test_empty_timeline():

    result = analyze_activity([])

    assert result["total"] == 0
    assert result["reliable_hours"] == 0
    assert result["mean"] is None


def test_peak_activity():

    timeline = [
        observation(100, "reliable", 1),
        observation(300, "reliable", 2),
        observation(500, "partial", 3)
    ]

    result = analyze_activity(timeline)

    assert result["peak_messages"] == 300
    assert result["peak_time"] == (
        "2026-01-01T02:00:00+00:00"
    )
