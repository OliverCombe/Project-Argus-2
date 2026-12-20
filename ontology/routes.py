from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request

from ontology.models import (
    ObjectType,
    PlatformType,
    OntologyObject,
    OntologyRelationship
)

from ontology.query import OntologyQueryEngine


router = APIRouter(
    prefix="/ontology",
    tags=["Ontology"]
)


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


@router.get("/objects")
def list_objects(
    object_type: Optional[ObjectType] = None,
    platform: Optional[PlatformType] = None,
    engine: OntologyQueryEngine = Depends(
        get_query_engine
    )
):

    objects = engine.list_objects(
        object_type=object_type,
        platform=platform
    )

    return {
        "total_objects": len(objects),
        "objects": objects
    }


@router.get(
    "/objects/{object_id}",
    response_model=OntologyObject
)
def get_object(
    object_id: str,
    engine: OntologyQueryEngine = Depends(
        get_query_engine
    )
):

    try:

        return engine.get_object(object_id)

    except LookupError:

        raise HTTPException(
            status_code=404,
            detail="Ontology object not found."
        )

@router.get("/objects/{object_id}/children")
def get_children(
    object_id: str,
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

    return {
        "object_id": object_id,
        "total_children": len(children),
        "children": children
    }


@router.get("/objects/{object_id}/parent")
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
        "parent": parent
    }


@router.get("/objects/{object_id}/descendants")
def get_descendants(
    object_id: str,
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

    return {
        "object_id": object_id,
        "total_descendants": len(descendants),
        "descendants": descendants
    }


@router.get("/objects/{object_id}/relationships")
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
        "incoming": incoming,
        "outgoing": outgoing
    }
