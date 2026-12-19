import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "argus.db"

confirmation = input(
    "Delete all recorded events? Type RESET to confirm: "
)

if confirmation == "RESET":
    with sqlite3.connect(DB_PATH) as db:
        db.execute("DELETE FROM events")
        db.execute("""
            DELETE FROM sqlite_sequence
            WHERE name = 'events'
        """)

    print("ARGUS database successfully reset.")
else:
    print("Reset cancelled.")
