import asyncio
import logging
from datetime import datetime, timezone

from config import DB_PATH, ONTOLOGY_SYNC_INTERVAL_SECONDS
from ontology.synchronization import OntologySynchronizer

logger = logging.getLogger(__name__)


class OntologyService:

    def __init__(
        self,
        db_path=None,
        interval=None
    ):

        self.db_path = (
            DB_PATH if db_path is None else db_path
        )

        self.interval = (
            ONTOLOGY_SYNC_INTERVAL_SECONDS
            if interval is None
            else interval
        )

        if self.interval <= 0:

            raise ValueError(
                "Synchronization interval must be positive."
            )

        self.synchronizer = OntologySynchronizer(
            db_path=self.db_path
        )

        self.lock = None

        self.last_attempt = None
        self.last_success = None
        self.last_result = None
        self.last_error = None

        self.successful_runs = 0
        self.failed_runs = 0

        self.running = False

    async def synchronize(self):

        if self.lock is None:
            
            self.lock = asyncio.Lock()

        async with self.lock:

            self.running = True

            self.last_attempt = datetime.now(
                timezone.utc
            ).isoformat()

            try:

                worker = asyncio.create_task(
                    asyncio.to_thread(
                        self.synchronizer.synchronize
                    )
                )

                try:

                    result = await asyncio.shield(worker)

                except asyncio.CancelledError:

                    try:

                        await worker

                    except Exception:  # noqa: BLE001 - Preserve cancellation and the synchronization retry loop.

                        logger.error(
                            "Synchronization failed during shutdown."
                        )

                    raise

                self.last_result = result

                self.last_success = datetime.now(
                    timezone.utc
                ).isoformat()

                self.last_error = None

                self.successful_runs += 1

                logger.info(
                    "Ontology synchronization completed."
                )

                return result

            except Exception as error:

                self.failed_runs += 1

                self.last_error = type(error).__name__

                logger.error(
                    "Ontology synchronization failed."
                )

                raise

            finally:

                self.running = False

    async def run(self):

        while True:

            try:

                await self.synchronize()

            except asyncio.CancelledError:

                raise

            except Exception:  # noqa: BLE001 - Preserve cancellation and the synchronization retry loop.
                logger.warning("Retrying ontology synchronization after the interval.")

            await asyncio.sleep(self.interval)

    def get_status(self):

        return {
            "running": self.running,
            "interval_seconds": self.interval,
            "last_attempt": self.last_attempt,
            "last_success": self.last_success,
            "last_result": self.last_result,
            "last_error": self.last_error,
            "successful_runs": self.successful_runs,
            "failed_runs": self.failed_runs
        }
