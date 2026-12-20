from typing import Optional
from urllib.parse import quote, urlencode

from api_client import get

from ontology.pagination import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE
)


class OntologyClient:

    @staticmethod
    def validate_pagination(limit, offset):

        if not 1 <= limit <= MAX_PAGE_SIZE:

            raise ValueError(
                f"Limit must be between 1 and "
                f"{MAX_PAGE_SIZE}."
            )

        if offset < 0:

            raise ValueError(
                "Offset cannot be negative."
            )

    @staticmethod
    def object_path(object_id):

        object_id = str(object_id).strip()

        if not object_id or object_id in {".", ".."}:

            raise ValueError(
                "Invalid object ID."
            )

        return (
            "/ontology/objects/"
            + quote(object_id, safe="")
        )

    @staticmethod
    def build_endpoint(path, **parameters):

        parameters = {
            key: value
            for key, value in parameters.items()
            if value is not None
        }

        if not parameters:

            return path

        return (
            path
            + "?"
            + urlencode(parameters)
        )

    async def list_objects(
        self,
        object_type: Optional[str] = None,
        platform: Optional[str] = None,
        limit: int = DEFAULT_PAGE_SIZE,
        offset: int = 0
    ):

        self.validate_pagination(
            limit,
            offset
        )

        endpoint = self.build_endpoint(
            "/ontology/objects",
            object_type=object_type,
            platform=platform,
            limit=limit,
            offset=offset
        )

        return await get(endpoint)

    async def get_object(self, object_id):

        return await get(
            self.object_path(object_id)
        )

    async def search(
        self,
        query,
        object_type: Optional[str] = None,
        platform: Optional[str] = None,
        limit: int = DEFAULT_PAGE_SIZE,
        offset: int = 0
    ):

        query = query.strip()

        if not query or len(query) > 200:

            raise ValueError(
                "Search query must contain "
                "between 1 and 200 characters."
            )

        self.validate_pagination(
            limit,
            offset
        )

        endpoint = self.build_endpoint(
            "/ontology/search",
            q=query,
            object_type=object_type,
            platform=platform,
            limit=limit,
            offset=offset
        )

        return await get(endpoint)

    async def get_children(
        self,
        object_id,
        limit=DEFAULT_PAGE_SIZE,
        offset=0
    ):

        self.validate_pagination(
            limit,
            offset
        )

        endpoint = self.build_endpoint(
            self.object_path(object_id)
            + "/children",
            limit=limit,
            offset=offset
        )

        return await get(endpoint)

    async def get_parent(self, object_id):

        return await get(
            self.object_path(object_id)
            + "/parent"
        )

    async def get_descendants(
        self,
        object_id,
        limit=DEFAULT_PAGE_SIZE,
        offset=0
    ):

        self.validate_pagination(
            limit,
            offset
        )

        endpoint = self.build_endpoint(
            self.object_path(object_id)
            + "/descendants",
            limit=limit,
            offset=offset
        )

        return await get(endpoint)

    async def get_relationships(self, object_id):

        return await get(
            self.object_path(object_id)
            + "/relationships"
        )

    async def get_observation_types(
        self,
        object_id
    ):

        return await get(
            self.object_path(object_id)
            + "/observation-types"
        )

    async def get_observations(
        self,
        object_id,
        observation_type="message_count",
        period="7d"
    ):

        if period not in {
            "24h",
            "7d",
            "30d"
        }:

            raise ValueError(
                "Unsupported observation period."
            )

        if observation_type not in {
            "message_count",
            "collection_coverage"
        }:

            raise ValueError(
                "Unsupported observation type."
            )

        endpoint = self.build_endpoint(
            self.object_path(object_id)
            + "/observations",
            observation_type=observation_type,
            period=period
        )

        return await get(endpoint)

    async def get_health(self):

        return await get(
            "/system/ontology"
        )
