import asyncio
from threading import Lock

import matplotlib

matplotlib.use("Agg")


CHART_LOCK = Lock()

MAX_CONCURRENT_RENDER_REQUESTS = 2

RENDER_TIMEOUT_SECONDS = 30


class RenderingBusyError(RuntimeError):
    pass


class RenderingTimeoutError(RuntimeError):
    pass


class RenderingService:

    def __init__(
        self,
        max_concurrent=MAX_CONCURRENT_RENDER_REQUESTS,
        timeout=RENDER_TIMEOUT_SECONDS
    ):

        if max_concurrent < 1:
            raise ValueError("Invalid rendering capacity.")

        if timeout <= 0:
            raise ValueError("Invalid rendering timeout.")

        self.max_concurrent = max_concurrent
        self.timeout = timeout
        self.active_requests = 0

    @staticmethod
    def dispose_result(task):

        try:

            result = task.result()

        except (Exception, asyncio.CancelledError):  # noqa: BLE001 - Consume completed task failures during cleanup.

            return

        if hasattr(result, "close"):

            result.close()

    async def render(self, renderer, *args, **kwargs):

        if self.active_requests >= self.max_concurrent:

            raise RenderingBusyError(
                "Rendering capacity exceeded."
            )

        self.active_requests += 1

        worker = asyncio.create_task(
            asyncio.to_thread(
                renderer,
                *args,
                **kwargs
            )
        )

        def release_capacity(task):

            self.active_requests -= 1

        worker.add_done_callback(
            release_capacity
        )

        try:

            return await asyncio.wait_for(
                asyncio.shield(worker),
                timeout=self.timeout
            )

        except asyncio.TimeoutError as error:

            worker.add_done_callback(
                self.dispose_result
            )

            raise RenderingTimeoutError(
                "Rendering request timed out."
            ) from error

        except asyncio.CancelledError:

            worker.add_done_callback(
                self.dispose_result
            )

            raise
