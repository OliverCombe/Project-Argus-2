
import sqlite3
import random
from datetime import datetime, timedelta


# imports sample data for test - flush before implementing in a real server 

with sqlite3.connect("argus.db") as db:
    for i in range(100):
        timestamp = datetime.now() - timedelta(
            hours=random.randint(0, 720)
        )

        db.execute("""
            INSERT INTO events
            (source, event_type, timestamp, value)
            VALUES (?, ?, ?, ?)
        """, (
            "simulation",
            random.choice([
                "server_population",
                "session_duration",
                "resource_transaction"
            ]),
            timestamp.isoformat(),
            random.randint(1, 100)
        ))

print("100 synthetic events inserted.")
