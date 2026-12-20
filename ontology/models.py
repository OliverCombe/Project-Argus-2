from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict
from uuid import uuid4

from pydantic import BaseModel, Field


class ObjectType(str, Enum):

    PLATFORM = "platform"
    SERVER = "server"
    CHANNEL = "channel"
    DATA_SOURCE = "data_source"


class RelationshipType(str, Enum):

    CONTAINS = "contains"
    PRODUCES = "produces"


class PlatformType(str, Enum):

    DISCORD = "discord"
    ROBLOX = "roblox"
    SIMULATION = "simulation"


class OntologyObject(BaseModel):

    object_id: str = Field(
        default_factory=lambda: str(uuid4())
    )

    object_type: ObjectType

    name: str = Field(
        min_length=1,
        max_length=200
    )

    external_id: str = Field(
        min_length=1,
        max_length=200
    )

    platform: PlatformType

    properties: Dict[str, Any] = Field(
        default_factory=dict
    )

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(
            timezone.utc
        )
    )


class OntologyRelationship(BaseModel):

    relationship_id: str = Field(
        default_factory=lambda: str(uuid4())
    )

    source_id: str

    target_id: str

    relationship_type: RelationshipType

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(
            timezone.utc
        )
    )
