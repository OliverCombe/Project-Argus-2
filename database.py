import sqlite3

connection = sqlite3.connect("argus.db")

connection.execute("""
    CREATE TABLE IF NOT EXISTS events (
        event_id INTEGER PRIMARY KEY AUTOINCREMENT,
        source TEXT NOT NULL,
        event_type TEXT NOT NULL,
        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
        value REAL,
        metadata TEXT
    )
""")

connection.commit()
connection.close()

print("ARGUS database initialized.")
