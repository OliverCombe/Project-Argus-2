import discord


OBJECT_TYPE_LABELS = {
    "platform": "Platform",
    "server": "Server",
    "channel": "Channel",
    "data_source": "Data Source"
}

OBJECT_TYPES = tuple(OBJECT_TYPE_LABELS)

EMBED_COLOR = 0x34495E


def format_object_type(object_type):

    return OBJECT_TYPE_LABELS.get(
        object_type,
        "Unknown"
    )


def build_overview_embed(summary):

    embed = discord.Embed(
        title="ARGUS | Ontology Overview",
        description=(
            "Authorized ontology objects "
            "within the current reporting scope."
        ),
        color=EMBED_COLOR
    )

    embed.add_field(
        name="Total Objects",
        value=f"{summary['total_objects']:,}",
        inline=False
    )

    for object_type in OBJECT_TYPES:

        embed.add_field(
            name=format_object_type(object_type),
            value=f"{summary['counts'][object_type]:,}",
            inline=True
        )

    embed.add_field(
        name="Synchronization Status",
        value=summary["status"].capitalize(),
        inline=False
    )

    embed.set_footer(
        text="ARGUS • Authorized aggregate intelligence"
    )

    return embed


def build_search_embed(result):

    embed = discord.Embed(
        title="ARGUS | Object Search",
        description=(
            f"Query: {discord.utils.escape_markdown(result['query'])}\n"
            f"Total matches: {result['total_matches']:,}"
        ),
        color=EMBED_COLOR
    )

    objects = result["objects"][:10]

    if not objects:

        embed.add_field(
            name="Results",
            value="No matching objects found.",
            inline=False
        )

        return embed

    for obj in objects:

        name = discord.utils.escape_markdown(
            obj["name"]
        )[:200]

        embed.add_field(
            name=name,
            value=(
                f"Type: {format_object_type(obj['object_type'])}\n"
                f"Platform: {obj['platform']}\n"
                f"External ID: `{obj['external_id']}`\n"
                f"Object ID: `{obj['object_id']}`"
            ),
            inline=False
        )

    embed.set_footer(
        text=(
            f"Showing {result['offset'] + 1}–"
            f"{result['offset'] + len(objects)} "
            f"of {result['total_matches']} matches"
        )
    )

    return embed
