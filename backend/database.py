
import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone


DB_PATH = Path(__file__).resolve().parent / "tachyonpulse.db"


def get_connection():
    """Create a connection to the SQLite database."""
    return sqlite3.connect(DB_PATH, timeout=10)


def initialize_database():
    """Create the monitoring samples table if it does not exist."""

    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS monitoring_samples (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                target_pid INTEGER NOT NULL,
                timestamp TEXT NOT NULL,
                stats_json TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_monitoring_pid
            ON monitoring_samples (target_pid, id)
        """)


def save_sample(pid, stats):
    """Save one monitoring sample permanently."""

    timestamp = stats.get(
        "timestamp",
        datetime.now(timezone.utc).isoformat()
    )

    stats_json = json.dumps(stats)

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO monitoring_samples
            (target_pid, timestamp, stats_json)
            VALUES (?, ?, ?)
            """,
            (pid, timestamp, stats_json)
        )


def get_samples(pid, limit=20):
    """Retrieve the latest monitoring samples for a PID."""

    with get_connection() as connection:
        total = connection.execute(
            """
            SELECT COUNT(*)
            FROM monitoring_samples
            WHERE target_pid = ?
            """,
            (pid,)
        ).fetchone()[0]

        rows = connection.execute(
            """
            SELECT stats_json
            FROM monitoring_samples
            WHERE target_pid = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (pid, limit)
        ).fetchall()

    samples = [json.loads(row[0]) for row in reversed(rows)]

    return total, samples
