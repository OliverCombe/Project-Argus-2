
from collections import defaultdict
from datetime import datetime, timezone
from uuid import uuid4

import httpx

from api_client import post


class ActivityBuffer:

    def __init__(self):
        self.counters = defaultdict(int)
        self.pending_batch = None

    def record(self, guild_id, channel_id):

        hour = datetime.now(timezone.utc).replace(
            minute=0,
            second=0,
            microsecond=0
        ).isoformat()

        key = (
            str(guild_id),
            str(channel_id),
            hour
        )

        self.counters[key] += 1

    async def flush(self):

        if self.pending_batch is None:

            if not self.counters:
                return

            keys = list(self.counters)[:5000]
            events = []

            for key in keys:

                guild, channel, hour = key

                count = min(
                    self.counters[key], 1000000
                )

                events.append({
                    "guild_id": guild,
                    "channel_id": channel,
                    "hour": hour,
                    "message_count": count
                })

                self.counters[key] -= count

                if self.counters[key] == 0:
                    del self.counters[key]

            self.pending_batch = {
                "batch_id": str(uuid4()),
                "events": events
            }

        try:

            result = await post(
                "/discord/activity/batch",
                self.pending_batch
            )

            if result["status"] in (
                "recorded",
                "already_processed"
            ):

                print(
                    f"ARGUS batch: {result['status']}"
                )

                self.pending_batch = None

        except httpx.HTTPError as error:

            print(f"Batch submission failed: {error}")
            print("Batch retained for retry.")
