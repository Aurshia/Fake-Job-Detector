import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from backend.schemas import Report


@contextmanager
def database():
    path = Path(os.getenv("JOBSHIELD_DB") or "jobshield.sqlite3")
    connection = sqlite3.connect(path)
    try:
        with connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS reports (
                    id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL
                )
            """)
            yield connection
    finally:
        connection.close()


def save(report: Report):
    with database() as connection:
        connection.execute("INSERT INTO reports VALUES (?, ?, ?)",
                           (report.id, report.created_at, report.model_dump_json()))


def get(report_id):
    with database() as connection:
        row = connection.execute("SELECT payload FROM reports WHERE id = ?", (report_id,)).fetchone()
    return Report.model_validate_json(row[0]) if row else None


def history():
    with database() as connection:
        rows = connection.execute("SELECT payload FROM reports ORDER BY created_at DESC LIMIT 250").fetchall()
    return [Report.model_validate_json(row[0]) for row in rows]


def delete(report_id):
    with database() as connection:
        return connection.execute("DELETE FROM reports WHERE id = ?", (report_id,)).rowcount > 0

