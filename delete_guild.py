import argparse
import json
import sqlite3
import os
import subprocess

from ontology.lifecycle import delete_guild_ontology

from contextlib import closing

from config import (
    DB_PATH,
    QUEUE_DB_PATH,
    is_authorized_guild
)


def ensure_services_stopped():

    domain = f"gui/{os.getuid()}"

    for label in (
        "com.argus.api",
        "com.argus.bot"
    ):

        result = subprocess.run(
            [
                "launchctl",
                "print",
                f"{domain}/{label}"
            ],
            capture_output=True
        )

        if result.returncode == 0:

            raise RuntimeError(
                f"Service still loaded: {label}"
            )


def delete_guild(guild_id):

    guild_id = str(guild_id)

    ensure_services_stopped()

    if is_authorized_guild(guild_id):

        raise RuntimeError(
            "Remove the guild from DISCORD_GUILD_IDS "
            "before deleting its data."
        )

    results = {}

    with closing(
        sqlite3.connect(QUEUE_DB_PATH, timeout=30)
    ) as db:

        with db:

            results["queued_activity"] = db.execute("""
                DELETE FROM queued_activity
                WHERE guild_id = ?
            """, (guild_id,)).rowcount

            batches = db.execute("""
                SELECT batch_id, payload
                FROM pending_batches
            """).fetchall()

            removed_events = 0
            removed_batches = 0

            for batch_id, payload in batches:

                batch = json.loads(payload)

                remaining = [
                    event
                    for event in batch["events"]
                    if str(event["guild_id"]) != guild_id
                ]

                removed = (
                    len(batch["events"]) - len(remaining)
                )

                if not removed:
                    continue

                removed_events += removed

                if not remaining:

                    db.execute("""
                        DELETE FROM pending_batches
                        WHERE batch_id = ?
                    """, (batch_id,))

                    removed_batches += 1

                else:

                    batch["events"] = remaining

                    db.execute("""
                        UPDATE pending_batches
                        SET payload = ?
                        WHERE batch_id = ?
                    """, (
                        json.dumps(batch),
                        batch_id
                    ))

            results["pending_events"] = removed_events
            results["pending_batches"] = removed_batches

    with closing(
        sqlite3.connect(DB_PATH, timeout=30)
    ) as db:

        with db:

            for table in (
                "discord_activity",
                "collection_coverage",
                "collection_heartbeats"
            ):

                results[table] = db.execute(
                    f"DELETE FROM {table} WHERE guild_id = ?",
                    (guild_id,)
                ).rowcount

    ontology_result = delete_guild_ontology(
    guild_id,
    db_path=DB_PATH
    )

    results.update(ontology_result)
    return results


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="ARGUS server data deletion"
    )

    parser.add_argument("guild_id")

    args = parser.parse_args()

    if not args.guild_id.isdigit():

        raise SystemExit("Invalid guild ID.")

    print(
        f"WARNING: Permanently deleting aggregate "
        f"data for guild {args.guild_id}."
    )

    confirmation = input(
        f"Type DELETE {args.guild_id} to confirm: "
    )

    if confirmation != f"DELETE {args.guild_id}":

        raise SystemExit("Deletion cancelled.")

    results = delete_guild(args.guild_id)

    print(json.dumps(results, indent=4))
