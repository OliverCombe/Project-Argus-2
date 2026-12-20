from io import BytesIO
from textwrap import shorten

import matplotlib.pyplot as plt

from matplotlib.patches import Patch, FancyBboxPatch

from ontology.visualization import CHART_LOCK


OBJECT_COLORS = {
    "platform": "#8E44AD",
    "server": "#2980B9",
    "channel": "#27AE60",
    "data_source": "#D35400"
}


OBJECT_LABELS = {
    "platform": "Platform",
    "server": "Server",
    "channel": "Channel",
    "data_source": "Data Source"
}


MAX_GRAPH_CHILDREN = 10

def prepare_graph_data(result):

    root = result["object"]

    children = result["children"]

    if len(children) > MAX_GRAPH_CHILDREN:

        raise ValueError(
            "Graph exceeds maximum child count."
        )

    nodes = [root, *children]

    identifiers = set()

    for node in nodes:

        if node["object_type"] not in OBJECT_COLORS:

            raise ValueError(
                "Unsupported ontology object type."
            )

        object_id = node["object_id"]

        if not object_id:

            raise ValueError(
                "Missing object identifier."
            )

        if object_id in identifiers:

            raise ValueError(
                "Duplicate graph object."
            )

        identifiers.add(object_id)

    return {
        "root": root,
        "children": children,
        "node_count": len(nodes),
        "edge_count": len(children)
    }

def calculate_graph_layout(child_count):

    if not 0 <= child_count <= MAX_GRAPH_CHILDREN:

        raise ValueError(
            "Invalid graph size."
        )

    root_position = (0.22, 0.5)

    if child_count == 0:

        return root_position, []

    if child_count == 1:

        return root_position, [
            (0.75, 0.5)
        ]

    upper = 0.9

    lower = 0.1

    spacing = (
        upper - lower
    ) / (child_count - 1)

    child_positions = [
        (
            0.75,
            upper - index * spacing
        )
        for index in range(child_count)
    ]

    return root_position, child_positions

def draw_graph_node(
    axis,
    node,
    position,
    width=0.36,
    height=0.065
):

    x, y = position

    object_type = node["object_type"]

    color = OBJECT_COLORS[object_type]

    name = shorten(
        node["name"],
        width=36,
        placeholder="..."
    )

    classification = OBJECT_LABELS[
        object_type
    ]

    box = FancyBboxPatch(
        (
            x - width / 2,
            y - height / 2
        ),
        width,
        height,
        boxstyle="round,pad=0.008",
        facecolor=color,
        edgecolor=color,
        linewidth=1.2,
        zorder=3
    )

    axis.add_patch(box)

    axis.text(
        x,
        y,
        f"{name}\n{classification}",
        horizontalalignment="center",
        verticalalignment="center",
        fontsize=9,
        color="white",
        zorder=4,
        parse_math=False
    )

def draw_graph_edge(
    axis,
    source_position,
    target_position
):

    source_x, source_y = source_position

    target_x, target_y = target_position

    axis.annotate(
        "",
        xy=(
            target_x - 0.19,
            target_y
        ),
        xytext=(
            source_x + 0.19,
            source_y
        ),
        arrowprops={
            "arrowstyle": "-|>",
            "color": "#7F8C8D",
            "linewidth": 1.3,
            "shrinkA": 0,
            "shrinkB": 0
        },
        zorder=2
    )

def generate_hierarchy_chart(result):

    graph = prepare_graph_data(result)

    root = graph["root"]

    children = graph["children"]

    root_position, child_positions = (
        calculate_graph_layout(
            len(children)
        )
    )

    figure_height = max(
        6,
        len(children) * 0.8
    )

    with CHART_LOCK:

        fig, axis = plt.subplots(
            figsize=(12, figure_height)
        )

        try:

            axis.set_xlim(0, 1)

            axis.set_ylim(0, 1)

            axis.axis("off")

            fig.suptitle(
                "ARGUS | Ontology Hierarchy",
                fontsize=16,
                fontweight="bold"
            )

            axis.set_title(
                shorten(
                    root["name"],
                    width=80,
                    placeholder="..."
                ),
                fontsize=11,
                parse_math=False
            )

            for child_position in child_positions:

                draw_graph_edge(
                    axis,
                    root_position,
                    child_position
                )

            draw_graph_node(
                axis,
                root,
                root_position
            )

            for child, position in zip(
                children,
                child_positions
            ):

                draw_graph_node(
                    axis,
                    child,
                    position
                )

            if not children:

                axis.text(
                    0.75,
                    0.5,
                    "No visible children on this page",
                    horizontalalignment="center",
                    verticalalignment="center",
                    fontsize=11,
                    color="#7F8C8D"
                )

            legend_handles = [
                Patch(
                    facecolor=OBJECT_COLORS[
                        object_type
                    ],
                    label=OBJECT_LABELS[
                        object_type
                    ]
                )
                for object_type in OBJECT_COLORS
            ]

            fig.legend(
                handles=legend_handles,
                title="Ontology Object Types",
                loc="lower center",
                bbox_to_anchor=(0.5, 0.045),
                ncol=4,
                frameon=True,
                fontsize=9
            )

            page = (
                result["offset"] // result["limit"]
            ) + 1

            footer = (
                f"Page {page} | "
                f"{len(children)} of "
                f"{result['total_children']} "
                f"immediate children displayed"
            )

            if result["has_more"]:

                footer += " | More results available"

            fig.text(
                0.5,
                0.015,
                footer,
                horizontalalignment="center",
                fontsize=9
            )

            fig.tight_layout(
                rect=[0, 0.15, 1, 0.93]
            )

            buffer = BytesIO()

            try:

                fig.savefig(
                    buffer,
                    format="png",
                    dpi=140,
                    bbox_inches="tight"
                )

                buffer.seek(0)

                return buffer

            except Exception:

                buffer.close()

                raise

        finally:

            plt.close(fig)
