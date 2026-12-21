from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class ObservationType(str, Enum):

    MESSAGE_COUNT = "message_count"
    COLLECTION_COVERAGE = "collection_coverage"


class ObservationQuality(str, Enum):

    RELIABLE = "reliable"
    PARTIAL = "partial"
    INSUFFICIENT = "insufficient"
    UNKNOWN = "unknown"


class Observation(BaseModel):

    timestamp: datetime

    value: Optional[float] = None  # noqa: FA100 - runtime annotation on Python 3.9

    coverage: float = Field(
        ge=0,
        le=1
    )

    quality: ObservationQuality


class ObservationSeries(BaseModel):

    object_id: str

    observation_type: ObservationType

    unit: str

    period: str

    interval: str = "1h"

    source: str

    start_time: datetime

    end_time: datetime

    observations: list[Observation] = Field(
        default_factory=list
    )
