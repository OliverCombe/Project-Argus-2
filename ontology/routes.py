from typing import Optional, Literal

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Query
)

from ontology.models import (
    ObjectType,
    PlatformType
)

from ontology.pagination import (
    paginate,
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE
)

from ontology.query import OntologyQueryEngine
from ontology.resolver import ObservationResolver

from ontology.observations import (
    ObservationType,
    ObservationSeries
)

from ontology.schemas import (
    PublicOntologyObject,
    ObjectListResponse,
    ChildrenResponse,
    ParentResponse,
    DescendantsResponse,
    RelationshipsResponse,
    SearchResponse
)

from ontology.serialization import (
    serialize_object,
    serialize_objects,
    serialize_relationships
)

router = APIRouter(
    prefix="/ontology",
    tags=["Ontology"]
)

def get_observation_resolver(request: Request):

    resolver = getattr(
        request.app.state,
        "ontology_observation_resolver",
        None
    )

    if resolver is None:

        raise HTTPException(
            status_code=503,
            detail="Observation resolver is unavailable."
        )

    return resolver

def get_query_engine(request: Request):

    engine = getattr(
        request.app.state,
        "ontology_query_engine",
        None
    )

    if engine is None:

        raise HTTPException(
            status_code=503,
            detail="Ontology query engine is unavailable."
        )

    return engine


@router.get(
    "/objects",
    response_model=ObjectListResponse
)
def list_objects(
    object_type: Optional[ObjectType] = None,
    platform: Optional[PlatformType] = None,
    limit: int = Query(
        default=DEFAULT_PAGE_SIZE,
        ge=1,
        le=MAX_PAGE_SIZE
    ),
    offset: int = Query(
        default=0,
        ge=0
    ),
    engine: OntologyQueryEngine = Depends(
        get_query_engine
    )
):

    objects = engine.list_objects(
        object_type=object_type,
        platform=platform
    )

    page, pagination = paginate(
        objects,
        limit=limit,
        offset=offset
    )

    return {
        "total_objects": len(objects),
        "returned_objects": len(page),
        "objects": serialize_objects(
            page,
            engine=engine
        ),
        **pagination
    }


@router.get(
    "/objects/{object_id}",
    response_model=PublicOntologyObject
)
def get_object(
    object_id: str,
    engine: OntologyQueryEngine = Depends(
        get_query_engine
    )
):

    try:

        return serialize_object(
            engine.get_object(object_id),
            engine=engine
        )

    except LookupError:

        raise HTTPException(
            status_code=404,
            detail="Ontology object not found."
        )

@router.get(
    "/objects/{object_id}/children",
    response_model=ChildrenResponse
)
def get_children(
    object_id: str,
    limit: int = Query(
        default=DEFAULT_PAGE_SIZE,
        ge=1,
        le=MAX_PAGE_SIZE
    ),
    offset: int = Query(
        default=0,
        ge=0
    ),
    engine: OntologyQueryEngine = Depends(
        get_query_engine
    )
):

    try:

        children = engine.get_children(object_id)

    except LookupError:

        raise HTTPException(
            status_code=404,
            detail="Ontology object not found."
        )

    page, pagination = paginate(
        children,
        limit=limit,
        offset=offset
    )

    return {
        "object_id": object_id,
        "total_children": len(children),
        "returned_children": len(page),
        "children": serialize_objects(
            page,
            engine=engine
        ),
        **pagination
    }


@router.get(
    "/objects/{object_id}/parent",
    response_model=ParentResponse
)
def get_parent(
    object_id: str,
    engine: OntologyQueryEngine = Depends(
        get_query_engine
    )
):

    try:

        parent = engine.get_parent(object_id)

    except LookupError:

        raise HTTPException(
            status_code=404,
            detail="Ontology object not found."
        )

    return {
        "object_id": object_id,
        "parent": (
            serialize_object(parent, engine=engine)
            if parent is not None
            else None
        )
    }


@router.get(
    "/objects/{object_id}/descendants",
    response_model=DescendantsResponse
)
def get_descendants(
    object_id: str,
    limit: int = Query(
        default=DEFAULT_PAGE_SIZE,
        ge=1,
        le=MAX_PAGE_SIZE
    ),
    offset: int = Query(
        default=0,
        ge=0
    ),
    engine: OntologyQueryEngine = Depends(
        get_query_engine
    )
):

    try:

        descendants = engine.get_descendants(
            object_id
        )

    except LookupError:

        raise HTTPException(
            status_code=404,
            detail="Ontology object not found."
        )

    page, pagination = paginate(
        descendants,
        limit=limit,
        offset=offset
    )

    return {
        "object_id": object_id,
        "total_descendants": len(descendants),
        "returned_descendants": len(page),
        "descendants": serialize_objects(
            page,
            engine=engine
        ),
        **pagination
    }


@router.get(
    "/objects/{object_id}/relationships",
    response_model=RelationshipsResponse
)
def get_relationships(
    object_id: str,
    engine: OntologyQueryEngine = Depends(
        get_query_engine
    )
):

    try:

        relationships = engine.get_relationships(
            object_id
        )

    except LookupError:

        raise HTTPException(
            status_code=404,
            detail="Ontology object not found."
        )

    incoming = [
        relationship
        for relationship in relationships
        if relationship.target_id == object_id
    ]

    outgoing = [
        relationship
        for relationship in relationships
        if relationship.source_id == object_id
    ]

    return {
        "object_id": object_id,
        "total_relationships": len(relationships),
        "incoming": serialize_relationships(incoming),
        "outgoing": serialize_relationships(outgoing)
    }

@router.get(
    "/search",
    response_model=SearchResponse
)
def search_objects(
    q: str = Query(
        ...,
        min_length=1,
        max_length=200
    ),
    object_type: Optional[ObjectType] = None,
    platform: Optional[PlatformType] = None,
    limit: int = Query(
        default=DEFAULT_PAGE_SIZE,
        ge=1,
        le=MAX_PAGE_SIZE
    ),
    offset: int = Query(
        default=0,
        ge=0
    ),
    engine: OntologyQueryEngine = Depends(
        get_query_engine
    )
):

    try:

        results = engine.search(
            query=q,
            object_type=object_type,
            platform=platform
        )

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error)
        )

    page, pagination = paginate(
        results,
        limit=limit,
        offset=offset
    )

    return {
        "query": q.strip(),
        "total_matches": len(results),
        "returned_matches": len(page),
        "objects": serialize_objects(
            page,
            engine=engine
        ),
        **pagination
    }

@router.get("/objects/{object_id}/observation-types")
def get_observation_types(
    object_id: str,
    engine: OntologyQueryEngine = Depends(
        get_query_engine
    )
):

    try:

        obj = engine.get_object(object_id)

    except LookupError:

        raise HTTPException(
            status_code=404,
            detail="Ontology object not found."
        )

    observation_types = []

    if obj.object_type == ObjectType.SERVER:

        observation_types = [
            ObservationType.MESSAGE_COUNT,
            ObservationType.COLLECTION_COVERAGE
        ]

    elif obj.object_type == ObjectType.CHANNEL:

        observation_types = [
            ObservationType.MESSAGE_COUNT
        ]

    return {
        "object_id": object_id,
        "observation_types": observation_types,
        "supported_periods": (
            ["24h", "7d", "30d"]
            if observation_types else []
        ),
        "interval": "1h" if observation_types else None
    }

@router.get(
    "/objects/{object_id}/observations",
    response_model=ObservationSeries
)
def get_observations(
    object_id: str,
    observation_type: ObservationType = (
        ObservationType.MESSAGE_COUNT
    ),
    period: Literal["24h", "7d", "30d"] = "7d",
    engine: OntologyQueryEngine = Depends(
        get_query_engine
    ),
    resolver: ObservationResolver = Depends(
        get_observation_resolver
    )
):

    try:

        obj = engine.get_object(object_id)

        if obj.object_type not in {
            ObjectType.SERVER,
            ObjectType.CHANNEL
        }:

            raise ValueError(
                "This object does not support observations."
            )

        if observation_type == ObservationType.MESSAGE_COUNT:

            return resolver.get_activity(
                object_id=object_id,
                period=period
            )

        if observation_type == ObservationType.COLLECTION_COVERAGE:

            if obj.object_type != ObjectType.SERVER:

                raise ValueError(
                    "Collection coverage is only available "
                    "for server objects."
                )

            return resolver.get_coverage(
                object_id=object_id,
                period=period
            )

        raise ValueError(
            "Unsupported observation type."
        )

    except (LookupError, PermissionError):

        raise HTTPException(
            status_code=404,
            detail="Ontology object not found."
        )

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error)
        )
