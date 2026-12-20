import pytest

from ontology.presentation import (
    build_graph_embed,
    build_parent_embed
)


@pytest.fixture
def source():

    return {
        "object_id": "source",
        "external_id": "111111",
        "name": "Test Server",
        "object_type": "server",
        "platform": "discord"
    }


@pytest.fixture
def child():

    return {
        "object_id": "child",
        "external_id": "222222",
        "name": "Test Channel",
        "object_type": "channel",
        "platform": "discord"
    }


@pytest.fixture
def children_result(source, child):

    return {
        "object": source,
        "total_children": 1,
        "children": [child],
        "limit": 10,
        "offset": 0,
        "has_more": False
    }


@pytest.fixture
def descendants_result(source, child):

    return {
        "object": source,
        "total_descendants": 1,
        "descendants": [child],
        "limit": 10,
        "offset": 0,
        "has_more": False
    }


def test_children_title(children_result):

    embed = build_graph_embed(
        children_result,
        "children"
    )

    assert embed.title == (
        "ARGUS | Immediate Children"
    )


def test_descendants_title(descendants_result):

    embed = build_graph_embed(
        descendants_result,
        "descendants"
    )

    assert embed.title == (
        "ARGUS | All Descendants"
    )


def test_source_name(children_result):

    embed = build_graph_embed(
        children_result,
        "children"
    )

    assert "Test Server" in embed.description


def test_child_name(children_result):

    embed = build_graph_embed(
        children_result,
        "children"
    )

    assert embed.fields[0].name == "Test Channel"


def test_child_identifier(children_result):

    embed = build_graph_embed(
        children_result,
        "children"
    )

    assert "`child`" in embed.fields[0].value


def test_empty_children(children_result):

    children_result["children"] = []

    children_result["total_children"] = 0

    embed = build_graph_embed(
        children_result,
        "children"
    )

    assert embed.fields[0].value == (
        "No related objects found."
    )


def test_empty_page(children_result):

    children_result["children"] = []

    children_result["offset"] = 20

    embed = build_graph_embed(
        children_result,
        "children"
    )

    assert embed.fields[0].value == (
        "No objects found on this page."
    )


def test_pagination_footer(children_result):

    children_result["offset"] = 10

    children_result["total_children"] = 20

    children_result["has_more"] = True

    embed = build_graph_embed(
        children_result,
        "children"
    )

    assert "Page 2" in embed.footer.text

    assert "More results available" in (
        embed.footer.text
    )


def test_graph_result_limit(
    children_result,
    child
):

    children_result["children"] = [
        child.copy()
        for _ in range(30)
    ]

    children_result["total_children"] = 30

    embed = build_graph_embed(
        children_result,
        "children"
    )

    assert len(embed.fields) == 10


def test_invalid_graph_type(children_result):

    with pytest.raises(ValueError):

        build_graph_embed(
            children_result,
            "unsupported"
        )


def test_parent_title(source):

    embed = build_parent_embed({
        "object": source,
        "parent": None
    })

    assert embed.title == "ARGUS | Object Parent"


def test_no_parent(source):

    embed = build_parent_embed({
        "object": source,
        "parent": None
    })

    assert embed.fields[0].value == (
        "No visible parent object."
    )


def test_parent_name(source, child):

    embed = build_parent_embed({
        "object": child,
        "parent": source
    })

    assert embed.fields[0].name == "Test Server"


def test_parent_identifier(source, child):

    embed = build_parent_embed({
        "object": child,
        "parent": source
    })

    assert "`source`" in embed.fields[0].value


def test_parent_source_name(source, child):

    embed = build_parent_embed({
        "object": child,
        "parent": source
    })

    assert "Test Channel" in embed.description
