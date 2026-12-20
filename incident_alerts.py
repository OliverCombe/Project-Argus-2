"""Deliver ARGUS incident transitions to an explicitly selected control channel."""
import argparse
import fcntl
import os
import secrets
import sqlite3
import stat
from contextlib import closing

import httpx

from monitor_incidents import STATE, private_fd
from security.bot_token import read_token
from security.storage import private_creation


class AlertError(Exception):
    pass


def destination():
    from config import CONTROL_GUILD_ID

    channel = os.getenv("ARGUS_ALERT_CHANNEL_ID", "").strip()
    if not (CONTROL_GUILD_ID > 0 and channel.isascii() and channel.isdigit()
            and 0 < int(channel) < 2**64):
        raise AlertError("Check control guild and ARGUS_ALERT_CHANNEL_ID.")
    return str(CONTROL_GUILD_ID), channel


def response_data(response):
    if response.status_code != 200:
        raise AlertError(f"Discord HTTP {response.status_code}. Delivery stopped.")
    data = response.json()
    if not isinstance(data, dict):
        raise AlertError("Unexpected Discord response.")
    return data


def validate(client, guild, channel):
    data = response_data(client.get(f"channels/{channel}"))
    if data.get("guild_id") != guild or data.get("id") != channel or data.get("type") != 0:
        raise AlertError("Expected a text channel in the control guild.")


def send(client, channel, message, nonce):
    data = response_data(client.post(f"channels/{channel}/messages", json={
        "content": message, "allowed_mentions": {"parse": []},
        "nonce": nonce, "enforce_nonce": True,
    }))
    if data.get("channel_id") != channel or not data.get("id"):
        raise AlertError("Delivery unconfirmed.")


def prepare(db, guild, channel):
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS alert_target (
            id INTEGER PRIMARY KEY CHECK(id=1), guild TEXT, channel TEXT
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS alert_events (
            incident INTEGER, transition TEXT, nonce TEXT, delivered INTEGER DEFAULT 0,
            PRIMARY KEY(incident, transition)
        )""")
        target = db.execute("SELECT guild, channel FROM alert_target").fetchone()
        if target is None:
            db.execute("INSERT INTO alert_target VALUES (1, ?, ?)", (guild, channel))
            # Skip incidents already closed before the first live run.
            db.execute("""INSERT INTO alert_events (incident, transition, delivered)
                SELECT id, 'SKIP', 1 FROM incidents WHERE resolved IS NOT NULL""")
        elif target != (guild, channel):
            raise AlertError("Destination changed. Delivery blocked.")
        rows = db.execute("""SELECT id, resolved FROM incidents i WHERE NOT EXISTS
            (SELECT 1 FROM alert_events e WHERE e.incident=i.id
             AND e.transition IN ('SKIP','RESOLVED')) ORDER BY id""").fetchall()
        for key, end in rows:
            for event in (("OPENED", "RESOLVED") if end else ("OPENED",)):
                db.execute("""INSERT OR IGNORE INTO alert_events
                    (incident, transition, nonce) VALUES (?, ?, ?)""",
                           (key, event, secrets.token_hex(12)))


def deliver(db, client, guild, channel):
    prepare(db, guild, channel)
    rows = db.execute("""SELECT i.id, i.monitor, e.transition, e.nonce,
        CASE WHEN e.transition='OPENED' THEN i.opened ELSE i.resolved END AS stamp
        FROM alert_events e JOIN incidents i ON e.incident=i.id
        WHERE e.delivered=0 ORDER BY stamp, i.id, e.transition LIMIT 10""").fetchall()
    for key, name, event, nonce, stamp in rows:
        if name not in ("runtime", "storage", "delivery") or event not in ("OPENED", "RESOLVED"):
            raise AlertError("Unexpected incident record.")
        message = f"ARGUS | {event} | {name} | incident #{key}\n{stamp}"
        send(client, channel, message, nonce)
        with db:
            db.execute("""UPDATE alert_events SET delivered=1
                WHERE incident=? AND transition=?""", (key, event))
        print(f"Sent {event} #{key}")
    remaining = db.execute("SELECT COUNT(*) FROM alert_events WHERE delivered=0").fetchone()[0]
    print(f"Delivered {len(rows)} | Pending {remaining}")
    return int(remaining > 0)


def dispatch(folder, client, guild, channel):
    info = folder.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise PermissionError
    fd = private_fd(folder / "alerts.lock")
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = folder / "incidents.db"
        if not path.exists():
            raise AlertError("Run monitor_incidents.py first.")
        os.close(private_fd(path))
        with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db:
            return deliver(db, client, guild, channel)
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--test", action="store_true", help="Send one test message")
    mode.add_argument("--send", action="store_true", help="Deliver pending transitions")
    args = parser.parse_args()
    private_creation()
    try:
        guild, channel = destination()
        token = os.getenv("DISCORD_TOKEN") or read_token()
        with httpx.Client(
            base_url="https://discord.com/api/v10/", trust_env=False,
            follow_redirects=False, timeout=8,
            headers={"Authorization": f"Bot {token}"},
        ) as client:
            validate(client, guild, channel)
            if args.send:
                return dispatch(STATE, client, guild, channel)
            if args.test:
                send(client, channel, "ARGUS | TEST | Operational alerts connected", secrets.token_hex(12))
                print("PASS | Test delivered")
            else:
                print("PASS | Control channel verified. No message sent.")
        return 0
    except AlertError as error:
        print("REVIEW |", error)
    except (OSError, ValueError, RuntimeError, sqlite3.Error, httpx.HTTPError) as error:
        print("INCOMPLETE |", type(error).__name__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
