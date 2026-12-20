import asyncio
from io import BytesIO
from threading import Event

import pytest

from rendering import (
    CHART_LOCK,
    RenderingService,
    RenderingBusyError,
    RenderingTimeoutError
)


def synthetic_renderer():

    return BytesIO(b"synthetic-image")


async def wait_for_idle(service):

    for _ in range(200):

        if service.active_requests == 0:

            return

        await asyncio.sleep(0.01)

    pytest.fail("Rendering service did not become idle.")


def test_default_capacity():

    service = RenderingService()

    assert service.max_concurrent == 2


def test_default_timeout():

    service = RenderingService()

    assert service.timeout == 30


@pytest.mark.parametrize(
    "capacity",
    [0, -1]
)
def test_invalid_capacity(capacity):

    with pytest.raises(ValueError):

        RenderingService(
            max_concurrent=capacity
        )


@pytest.mark.parametrize(
    "timeout",
    [0, -1]
)
def test_invalid_timeout(timeout):

    with pytest.raises(ValueError):

        RenderingService(
            timeout=timeout
        )


async def test_successful_render():

    service = RenderingService()

    with await service.render(
        synthetic_renderer
    ) as result:

        assert result.read() == b"synthetic-image"

    assert service.active_requests == 0


async def test_render_arguments():

    service = RenderingService()

    def renderer(value, suffix):

        return BytesIO(
            value + suffix
        )

    with await service.render(
        renderer,
        b"hello",
        suffix=b"-world"
    ) as result:

        assert result.read() == b"hello-world"


async def test_renderer_failure():

    service = RenderingService()

    def renderer():

        raise RuntimeError(
            "Synthetic rendering failure"
        )

    with pytest.raises(RuntimeError):

        await service.render(renderer)

    assert service.active_requests == 0


async def test_capacity_enforcement():

    service = RenderingService(
        max_concurrent=1
    )

    started = Event()

    release = Event()

    def renderer():

        started.set()

        release.wait(timeout=5)

        return BytesIO(b"image")

    first = asyncio.create_task(
        service.render(renderer)
    )

    try:

        assert await asyncio.to_thread(
            started.wait,
            2
        )

        with pytest.raises(RenderingBusyError):

            await service.render(
                synthetic_renderer
            )

    finally:

        release.set()

        result = await first

        result.close()

    assert service.active_requests == 0


async def test_render_timeout():

    service = RenderingService(
        timeout=0.05
    )

    release = Event()

    def renderer():

        release.wait(timeout=5)

        return BytesIO(b"image")

    try:

        with pytest.raises(RenderingTimeoutError):

            await service.render(renderer)

    finally:

        release.set()

        await wait_for_idle(service)


async def test_timeout_retains_capacity():

    service = RenderingService(
        max_concurrent=1,
        timeout=0.05
    )

    release = Event()

    def renderer():

        release.wait(timeout=5)

        return BytesIO(b"image")

    try:

        with pytest.raises(RenderingTimeoutError):

            await service.render(renderer)

        assert service.active_requests == 1

        with pytest.raises(RenderingBusyError):

            await service.render(
                synthetic_renderer
            )

    finally:

        release.set()

        await wait_for_idle(service)


async def test_timeout_disposes_result():

    service = RenderingService(
        timeout=0.05
    )

    release = Event()

    buffer = BytesIO(b"image")

    def renderer():

        release.wait(timeout=5)

        return buffer

    try:

        with pytest.raises(RenderingTimeoutError):

            await service.render(renderer)

    finally:

        release.set()

        await wait_for_idle(service)

        await asyncio.sleep(0)

    assert buffer.closed


async def test_capacity_recovers_after_timeout():

    service = RenderingService(
        max_concurrent=1,
        timeout=0.05
    )

    release = Event()

    def renderer():

        release.wait(timeout=5)

        return BytesIO(b"image")

    try:

        with pytest.raises(RenderingTimeoutError):

            await service.render(renderer)

    finally:

        release.set()

        await wait_for_idle(service)

    with await service.render(
        synthetic_renderer
    ) as result:

        assert result.read() == b"synthetic-image"


async def test_cancelled_render_disposes_result():

    service = RenderingService()

    started = Event()

    release = Event()

    buffer = BytesIO(b"image")

    def renderer():

        started.set()

        release.wait(timeout=5)

        return buffer

    task = asyncio.create_task(
        service.render(renderer)
    )

    try:

        assert await asyncio.to_thread(
            started.wait,
            2
        )

        task.cancel()

        with pytest.raises(asyncio.CancelledError):

            await task

        assert service.active_requests == 1

    finally:

        release.set()

        await wait_for_idle(service)

        await asyncio.sleep(0)

    assert buffer.closed


def test_observation_shared_lock():

    from ontology.visualization import (
        CHART_LOCK as observation_lock
    )

    assert observation_lock is CHART_LOCK


def test_hierarchy_shared_lock():

    from ontology.graph_visualization import (
        CHART_LOCK as hierarchy_lock
    )

    assert hierarchy_lock is CHART_LOCK


def test_activity_shared_lock():

    from analytics import (
        CHART_LOCK as activity_lock
    )

    assert activity_lock is CHART_LOCK
