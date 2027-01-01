

import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone


DB_PATH = Path(__file__).resolve().parent / "tachyonpulse.db"


def get_connection():
    """Create a connection to the SQLite database."""
    return sqlite3.connect(DB_PATH, timeout=10)


def initialize_database():
    """Initialize monitoring and performance alert tables."""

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

        connection.execute("""
            CREATE TABLE IF NOT EXISTS performance_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                target_pid INTEGER NOT NULL,
                metric TEXT NOT NULL,
                severity TEXT NOT NULL,
                value REAL NOT NULL,
                threshold REAL NOT NULL,
                message TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active'
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_alerts_pid
            ON performance_alerts (target_pid, id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_alerts_status
            ON performance_alerts (status)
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


def save_alert(pid, metric, severity, value, threshold, message):
    """Save a performance alert permanently."""

    timestamp = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO performance_alerts
            (
                target_pid,
                metric,
                severity,
                value,
                threshold,
                message,
                timestamp
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                pid,
                metric,
                severity,
                value,
                threshold,
                message,
                timestamp
            )
        )

        return cursor.lastrowid


def get_alerts(pid=None, limit=100):
    """Retrieve recent performance alerts."""

    with get_connection() as connection:

        if pid is not None:
            rows = connection.execute(
                """
                SELECT *
                FROM performance_alerts
                WHERE target_pid = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (pid, limit)
            ).fetchall()

        else:
            rows = connection.execute(
                """
                SELECT *
                FROM performance_alerts
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,)
            ).fetchall()

    columns = [
        "id",
        "target_pid",
        "metric",
        "severity",
        "value",
        "threshold",
        "message",
        "timestamp",
        "status"
    ]

    return [
        dict(zip(columns, row))
        for row in rows
    ]


def acknowledge_alert(alert_id):
    """Mark a performance alert as acknowledged."""

    with get_connection() as connection:
        cursor = connection.execute(
            """
            UPDATE performance_alerts
            SET status = 'acknowledged'
            WHERE id = ?
            """,
            (alert_id,)
        )

        return cursor.rowcount > 0
