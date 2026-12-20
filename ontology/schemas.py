from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from ontology.models import (
    ObjectType,
    PlatformType,
    RelationshipType
)


class PublicOntologyObject(BaseModel):

    object_id: str
    object_type: ObjectType
    name: str
    external_id: str
    platform: PlatformType
    properties: Dict[str, Any] = Field(
        default_factory=dict
    )
    created_at: datetime


class PublicOntologyRelationship(BaseModel):

    relationship_id: str
    source_id: str
    target_id: str
    relationship_type: RelationshipType
    created_at: datetime

class PaginationResponse(BaseModel):

    limit: int
    offset: int
    has_more: bool

class ObjectListResponse(PaginationResponse):

    total_objects: int
    returned_objects: int
    objects: List[PublicOntologyObject]


class ChildrenResponse(PaginationResponse):

    object_id: str
    total_children: int
    returned_children: int
    children: List[PublicOntologyObject]


class ParentResponse(BaseModel):

    object_id: str
    parent: Optional[PublicOntologyObject]


class DescendantsResponse(PaginationResponse):

    object_id: str
    total_descendants: int
    returned_descendants: int
    descendants: List[PublicOntologyObject]


class RelationshipsResponse(BaseModel):

    object_id: str
    total_relationships: int
    incoming: List[PublicOntologyRelationship]
    outgoing: List[PublicOntologyRelationship]


class SearchResponse(PaginationResponse):

    query: str
    total_matches: int
    returned_matches: int
    objects: List[PublicOntologyObject]

