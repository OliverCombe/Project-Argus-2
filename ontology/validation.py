from ontology.models import (
    ObjectType,
    RelationshipType
)


ALLOWED_RELATIONSHIPS = frozenset({

    (
        ObjectType.PLATFORM,
        RelationshipType.CONTAINS,
        ObjectType.SERVER
    ),

    (
        ObjectType.SERVER,
        RelationshipType.CONTAINS,
        ObjectType.CHANNEL
    ),

    (
        ObjectType.PLATFORM,
        RelationshipType.CONTAINS,
        ObjectType.DATA_SOURCE
    )

})


def validate_relationship(
    source,
    target,
    relationship_type
):

    if source.object_id == target.object_id:

        raise ValueError(
            "An object cannot reference itself."
        )

    signature = (
        source.object_type,
        relationship_type,
        target.object_type
    )

    if signature not in ALLOWED_RELATIONSHIPS:

        raise ValueError(
            f"Invalid relationship: "
            f"{source.object_type.value} "
            f"{relationship_type.value} "
            f"{target.object_type.value}"
        )

    if source.platform != target.platform:

        raise ValueError(
            "Containment cannot cross platforms."
        )

    return True
