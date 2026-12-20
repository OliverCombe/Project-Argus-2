import asyncio

import pytest

from ontology.service import OntologyService


@pytest.fixture
def service(tmp_path):

    return OntologyService(
        db_path=tmp_path / "service.db",
        interval=1
    )


@pytest.fixture
def successful_result():

    return {
        "platform": "Discord",
        "servers_synchronized": 2,
        "channels_synchronized": 5,
        "data_sources_synchronized": 1
    }


def test_initial_status(service):

    status = service.get_status()

    assert status["running"] is False
    assert status["last_attempt"] is None
    assert status["last_success"] is None
    assert status["successful_runs"] == 0
    assert status["failed_runs"] == 0


def test_configured_interval(service):

    assert service.interval == 1


def test_invalid_interval(tmp_path):

    with pytest.raises(ValueError):

        OntologyService(
            db_path=tmp_path / "test.db",
            interval=0
        )


@pytest.mark.asyncio
async def test_successful_synchronization(
    service,
    monkeypatch,
    successful_result
):

    monkeypatch.setattr(
        service.synchronizer,
        "synchronize",
        lambda: successful_result
    )

    result = await service.synchronize()

    assert result == successful_result
    assert service.successful_runs == 1
    assert service.failed_runs == 0


@pytest.mark.asyncio
async def test_success_timestamp(
    service,
    monkeypatch,
    successful_result
):

    monkeypatch.setattr(
        service.synchronizer,
        "synchronize",
        lambda: successful_result
    )

    await service.synchronize()

    assert service.last_attempt is not None
    assert service.last_success is not None


@pytest.mark.asyncio
async def test_failed_synchronization(
    service,
    monkeypatch
):

    def fail():

        raise RuntimeError("Test failure")

    monkeypatch.setattr(
        service.synchronizer,
        "synchronize",
        fail
    )

    with pytest.raises(RuntimeError):

        await service.synchronize()

    assert service.failed_runs == 1
    assert service.successful_runs == 0
    assert service.last_error == "RuntimeError"


@pytest.mark.asyncio
async def test_failure_resets_running(
    service,
    monkeypatch
):

    def fail():

        raise RuntimeError("Test failure")

    monkeypatch.setattr(
        service.synchronizer,
        "synchronize",
        fail
    )

    with pytest.raises(RuntimeError):

        await service.synchronize()

    assert service.running is False


@pytest.mark.asyncio
async def test_recovery_after_failure(
    service,
    monkeypatch,
    successful_result
):

    def fail():

        raise RuntimeError("Test failure")

    monkeypatch.setattr(
        service.synchronizer,
        "synchronize",
        fail
    )

    with pytest.raises(RuntimeError):

        await service.synchronize()

    monkeypatch.setattr(
        service.synchronizer,
        "synchronize",
        lambda: successful_result
    )

    await service.synchronize()

    assert service.failed_runs == 1
    assert service.successful_runs == 1
    assert service.last_error is None


@pytest.mark.asyncio
async def test_repeated_synchronization(
    service,
    monkeypatch,
    successful_result
):

    monkeypatch.setattr(
        service.synchronizer,
        "synchronize",
        lambda: successful_result
    )

    for _ in range(3):

        await service.synchronize()

    assert service.successful_runs == 3


@pytest.mark.asyncio
async def test_status_result(
    service,
    monkeypatch,
    successful_result
):

    monkeypatch.setattr(
        service.synchronizer,
        "synchronize",
        lambda: successful_result
    )

    await service.synchronize()

    status = service.get_status()

    assert status["last_result"] == successful_result
    assert status["last_error"] is None
    assert status["running"] is False


@pytest.mark.asyncio
async def test_concurrent_synchronization(
    service,
    monkeypatch,
    successful_result
):

    import threading
    import time

    active = 0
    maximum_active = 0

    counter_lock = threading.Lock()

    def synchronize():

        nonlocal active
        nonlocal maximum_active

        with counter_lock:

            active += 1

            maximum_active = max(
                maximum_active,
                active
            )

        try:

            time.sleep(0.05)

            return successful_result

        finally:

            with counter_lock:

                active -= 1

    monkeypatch.setattr(
        service.synchronizer,
        "synchronize",
        synchronize
    )

    await asyncio.gather(
        service.synchronize(),
        service.synchronize(),
        service.synchronize()
    )

    assert maximum_active == 1
    assert service.successful_runs == 3

@pytest.mark.asyncio
async def test_graceful_synchronization_cancellation(
    service,
    monkeypatch,
    successful_result
):

    import threading

    started = threading.Event()
    release = threading.Event()
    finished = threading.Event()

    def synchronize():

        started.set()

        try:

            release.wait(timeout=5)

            return successful_result

        finally:

            finished.set()

    monkeypatch.setattr(
        service.synchronizer,
        "synchronize",
        synchronize
    )

    task = asyncio.create_task(
        service.synchronize()
    )

    try:

        assert await asyncio.to_thread(
            started.wait,
            2
        )

        task.cancel()

        await asyncio.sleep(0.05)

        assert not task.done()

    finally:

        release.set()

        with pytest.raises(asyncio.CancelledError):

            await task

    assert finished.is_set()
    assert service.running is False
