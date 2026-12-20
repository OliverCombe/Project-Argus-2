import asyncio

from ontology.client import OntologyClient
from ontology.analysis import summarize_observations


OBJECT_TYPES = (
    "platform",
    "server",
    "channel",
    "data_source"
)

SUPPORTED_OBSERVATION_TYPES = frozenset({
    "message_count",
    "collection_coverage"
})


SUPPORTED_OBSERVATION_PERIODS = frozenset({
    "24h",
    "7d",
    "30d"
})

SEARCH_PAGE_SIZE = 10
AUTOCOMPLETE_LIMIT = 25
GRAPH_PAGE_SIZE = 10


class OntologyOperations:

    def __init__(self, client=None):

        self.client = (
            client
            if client is not None
            else OntologyClient()
        )

    async def get_overview(self):

        requests = [
            self.client.list_objects(
                object_type=object_type,
                limit=1
            )
            for object_type in OBJECT_TYPES
        ]

        results = await asyncio.gather(
            self.client.get_health(),
            *requests
        )

        health = results[0]

        counts = {
            object_type: result["total_objects"]
            for object_type, result in zip(
                OBJECT_TYPES,
                results[1:]
            )
        }

        return {
            "total_objects": sum(counts.values()),
            "counts": counts,
            "status": health["status"]
        }

    async def search_objects(
        self,
        query,
        object_type=None,
        page=1
    ):

        if page < 1:

            raise ValueError(
                "Page must be at least 1."
            )

        if (
            object_type is not None
            and object_type not in OBJECT_TYPES
        ):

            raise ValueError(
                "Unsupported object type."
            )

        offset = (
            (page - 1) * SEARCH_PAGE_SIZE
        )

        return await self.client.search(
            query=query,
            object_type=object_type,
            limit=SEARCH_PAGE_SIZE,
            offset=offset
        )
    async def inspect_object(self, object_id):

        obj = await self.client.get_object(
            object_id
        )

        observation_types = (
            await self.client.get_observation_types(
                object_id
            )
        )

        return {
            "object": obj,
            "observation_types": (
                observation_types["observation_types"]
            ),
            "supported_periods": (
                observation_types["supported_periods"]
            ),
            "interval": observation_types["interval"]
        }

    async def autocomplete_objects(self, query):

        query = query.strip()

        if len(query) > 200:

            return []

        if query:

            result = await self.client.search(
                query=query,
                limit=AUTOCOMPLETE_LIMIT
            )

        else:

            result = await self.client.list_objects(
                limit=AUTOCOMPLETE_LIMIT
            )

        return result["objects"][:AUTOCOMPLETE_LIMIT]
    
    @staticmethod
    def graph_offset(page):

        if not 1 <= page <= 10000:

            raise ValueError(
                "Invalid graph page."
            )

        return (page - 1) * GRAPH_PAGE_SIZE

    async def get_children(
        self,
        object_id,
        page=1
    ):

        offset = self.graph_offset(page)

        obj = await self.client.get_object(
            object_id
        )

        result = await self.client.get_children(
            object_id,
            limit=GRAPH_PAGE_SIZE,
            offset=offset
        )

        return {
            "object": obj,
            **result
        }

    async def get_parent(self, object_id):

        obj = await self.client.get_object(
            object_id
        )

        result = await self.client.get_parent(
            object_id
        )

        return {
            "object": obj,
            **result
        }

    async def get_descendants(
        self,
        object_id,
        page=1
    ):

        offset = self.graph_offset(page)

        obj = await self.client.get_object(
            object_id
        )

        result = await self.client.get_descendants(
            object_id,
            limit=GRAPH_PAGE_SIZE,
            offset=offset
        )

        return {
            "object": obj,
            **result
        }
    async def get_observation_types(self, object_id):

        obj = await self.client.get_object(
            object_id
        )

        result = (
            await self.client.get_observation_types(
                object_id
            )
        )

        return {
            "object": obj,
            **result
        }

    async def get_observations(
        self,
        object_id,
        observation_type="message_count",
        period="7d"
    ):

        if observation_type not in SUPPORTED_OBSERVATION_TYPES:

            raise ValueError(
                "Unsupported observation type."
            )

        if period not in SUPPORTED_OBSERVATION_PERIODS:

            raise ValueError(
                "Unsupported observation period."
            )

        capabilities = (
            await self.get_observation_types(
                object_id
            )
        )

        if observation_type not in capabilities[
            "observation_types"
        ]:

            raise ValueError(
                "Object does not support this observation."
            )

        if period not in capabilities[
            "supported_periods"
        ]:

            raise ValueError(
                "Object does not support this period."
            )

        series = await self.client.get_observations(
            object_id,
            observation_type=observation_type,
            period=period
        )

        summary = summarize_observations(
            series
        )

        return {
            "object": capabilities["object"],
            "series": series,
            "summary": summary
        }
