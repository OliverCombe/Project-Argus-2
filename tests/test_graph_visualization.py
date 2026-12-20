import matplotlib.pyplot as plt
import pytest

from ontology.graph_visualization import (
    calculate_graph_layout,
    generate_hierarchy_chart,
    prepare_graph_data,
)


@pytest.fixture
def root():

    return {
        "object_id": "root",
        "external_id": "111111",
        "name": "Synthetic Server",
        "object_type": "server",
        "platform": "discord"
    }


@pytest.fixture
def child():

    return {
        "object_id": "child",
        "external_id": "222222",
        "name": "Synthetic Channel",
        "object_type": "channel",
        "platform": "discord"
    }


@pytest.fixture
def result(root, child):

    return {
        "object": root,
        "children": [child],
        "total_children": 1,
        "returned_children": 1,
        "limit": 10,
        "offset": 0,
        "has_more": False
    }


def test_graph_root(result):

    graph = prepare_graph_data(result)

    assert graph["root"]["object_id"] == "root"


def test_graph_node_count(result):

    graph = prepare_graph_data(result)

    assert graph["node_count"] == 2


def test_graph_edge_count(result):

    graph = prepare_graph_data(result)

    assert graph["edge_count"] == 1


def test_empty_graph(result):

    result["children"] = []

    graph = prepare_graph_data(result)

    assert graph["node_count"] == 1

    assert graph["edge_count"] == 0


def test_duplicate_object(result):

    result["children"].append(
        result["children"][0].copy()
    )

    with pytest.raises(ValueError):

        prepare_graph_data(result)


def test_root_as_child(result):

    result["children"] = [
        result["object"]
    ]

    with pytest.raises(ValueError):

        prepare_graph_data(result)


def test_invalid_object_type(result):

    result["children"][0]["object_type"] = (
        "unsupported"
    )

    with pytest.raises(ValueError):

        prepare_graph_data(result)


def test_missing_identifier(result):

    result["children"][0]["object_id"] = ""

    with pytest.raises(ValueError):

        prepare_graph_data(result)


def test_graph_size_limit(result, child):

    result["children"] = [
        {
            **child,
            "object_id": str(index)
        }
        for index in range(11)
    ]

    with pytest.raises(ValueError):

        prepare_graph_data(result)


@pytest.mark.parametrize(
    "count",
    [0, 1, 2, 5, 10]
)
def test_layout_child_count(count):

    _, positions = calculate_graph_layout(
        count
    )

    assert len(positions) == count


@pytest.mark.parametrize(
    "count",
    [-1, 11]
)
def test_invalid_layout_size(count):

    with pytest.raises(ValueError):

        calculate_graph_layout(count)


def test_layout_positions_unique():

    _, positions = calculate_graph_layout(10)

    assert len(set(positions)) == 10


def test_layout_bounds():

    root, positions = calculate_graph_layout(10)

    for x, y in [root, *positions]:

        assert 0 <= x <= 1

        assert 0 <= y <= 1


def test_generate_hierarchy_png(result):

    with generate_hierarchy_chart(result) as chart:

        assert chart.read(8) == b"\x89PNG\r\n\x1a\n"


def test_chart_buffer_position(result):

    with generate_hierarchy_chart(result) as chart:

        assert chart.tell() == 0


def test_chart_nonempty(result):

    with generate_hierarchy_chart(result) as chart:

        assert len(chart.getvalue()) > 1000


def test_empty_hierarchy_chart(result):

    result["children"] = []

    result["total_children"] = 0

    with generate_hierarchy_chart(result) as chart:

        assert chart.read(8) == b"\x89PNG\r\n\x1a\n"


def test_maximum_hierarchy_chart(result, child):

    result["children"] = [
        {
            **child,
            "object_id": str(index),
            "name": f"Synthetic Channel {index}"
        }
        for index in range(10)
    ]

    result["total_children"] = 10

    with generate_hierarchy_chart(result) as chart:

        assert chart.read(8) == b"\x89PNG\r\n\x1a\n"


def test_chart_closes_figure(result):

    existing = set(plt.get_fignums())

    with generate_hierarchy_chart(result):

        pass

    assert set(plt.get_fignums()) == existing


def test_repeated_generation(result):

    existing = set(plt.get_fignums())

    for _ in range(3):

        with generate_hierarchy_chart(result):

            pass

    assert set(plt.get_fignums()) == existing


def test_permanent_graph_legend(
    result,
    monkeypatch
):

    from matplotlib.figure import Figure

    original_legend = Figure.legend

    captured_labels = []

    def capture_legend(self, *args, **kwargs):

        captured_labels.extend(
            handle.get_label()
            for handle in kwargs["handles"]
        )

        return original_legend(
            self,
            *args,
            **kwargs
        )

    monkeypatch.setattr(
        Figure,
        "legend",
        capture_legend
    )

    result["children"] = []

    result["total_children"] = 0

    with generate_hierarchy_chart(result):

        pass

    assert captured_labels == [
        "Platform",
        "Server",
        "Channel",
        "Data Source"
    ]


def test_paginated_hierarchy_chart(result):

    result["offset"] = 10

    result["total_children"] = 25

    result["has_more"] = True

    with generate_hierarchy_chart(result) as chart:

        assert chart.read(8) == b"\x89PNG\r\n\x1a\n"
