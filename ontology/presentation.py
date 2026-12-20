import discord
from datetime import datetime
from discord import app_commands


OBJECT_TYPE_LABELS = {
    "platform": "Platform",
    "server": "Server",
    "channel": "Channel",
    "data_source": "Data Source"
}

OBJECT_TYPES = tuple(OBJECT_TYPE_LABELS)

EMBED_COLOR = 0x34495E

PROPERTY_LABELS = {
    "collection_enabled": "Collection Enabled",
    "reporting_enabled": "Reporting Enabled",
    "guild_id": "Parent Server ID",
    "collection_method": "Collection Method",
    "observation_type": "Observation Type",
    "aggregation_interval": "Aggregation Interval"
}


OBSERVATION_LABELS = {
    "message_count": "Message Count",
    "collection_coverage": "Collection Coverage"
}


def format_property_value(value):

    if isinstance(value, bool):

        return "Yes" if value else "No"

    return discord.utils.escape_markdown(
        str(value)
    )[:200]

def build_object_embed(result):

    obj = result["object"]

    name = discord.utils.escape_markdown(
        obj["name"]
    )[:200]

    embed = discord.Embed(
        title=f"ARGUS | {name}",
        description="Ontology object inspection",
        color=EMBED_COLOR
    )

    embed.add_field(
        name="Object Type",
        value=format_object_type(
            obj["object_type"]
        ),
        inline=True
    )

    embed.add_field(
        name="Platform",
        value=obj["platform"].capitalize(),
        inline=True
    )

    embed.add_field(
        name="Object ID",
        value=f"`{obj['object_id']}`",
        inline=False
    )

    embed.add_field(
        name="External ID",
        value=f"`{obj['external_id']}`",
        inline=False
    )

    created_at = datetime.fromisoformat(
        obj["created_at"].replace(
            "Z",
            "+00:00"
        )
    )

    embed.add_field(
        name="Registered",
        value=discord.utils.format_dt(
            created_at,
            style="F"
        ),
        inline=False
    )

    properties = []

    for key, value in obj.get(
        "properties", {}
    ).items():

        if key not in PROPERTY_LABELS:

            continue

        properties.append(
            f"**{PROPERTY_LABELS[key]}:** "
            f"{format_property_value(value)}"
        )

    embed.add_field(
        name="Properties",
        value=(
            "\n".join(properties)[:1024]
            if properties
            else "No additional properties."
        ),
        inline=False
    )

    observation_types = result[
        "observation_types"
    ]

    observations = [
        OBSERVATION_LABELS[item]
        for item in observation_types
        if item in OBSERVATION_LABELS
    ]

    embed.add_field(
        name="Available Observations",
        value=(
            "\n".join(observations)
            if observations
            else "No supported observations."
        ),
        inline=False
    )

    if observations:

        embed.add_field(
            name="Supported Periods",
            value=(
                ", ".join(
                    result["supported_periods"]
                ) or "None"
            ),
            inline=True
        )

        embed.add_field(
            name="Observation Interval",
            value=result["interval"] or "Unknown",
            inline=True
        )

    embed.set_footer(
        text="ARGUS • Ontology Object Registry"
    )

    return embed

def build_object_choices(objects):

    choices = []

    for obj in objects[:25]:

        object_type = format_object_type(
            obj["object_type"]
        )

        label = (
            f"{object_type} | "
            f"{obj['name']} | "
            f"{obj['external_id']}"
        )

        choices.append(
            app_commands.Choice(
                name=label[:100],
                value=obj["object_id"]
            )
        )

    return choices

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
