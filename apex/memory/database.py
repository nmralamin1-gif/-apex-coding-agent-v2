import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from apex.core.config import settings
from apex.core.errors import DatabaseError


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def get_connection():
    try:
        connection = sqlite3.connect(
            settings.database_path,
            timeout=10,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection
    except sqlite3.Error as exc:
        raise DatabaseError("Unable to connect to database") from exc


@contextmanager
def transaction():
    connection = get_connection()

    try:
        connection.execute("BEGIN")
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database():
    schema_path = (
        settings.database_path.parent.parent
        / "apex"
        / "memory"
        / "schema.sql"
    )

    try:
        settings.prepare_directories()

        schema = schema_path.read_text(encoding="utf-8")

        connection = get_connection()

        try:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(schema)
            # Forward-only, idempotent migration for older project databases.
            columns = {row[1] for row in connection.execute("PRAGMA table_info(project_knowledge)")}
            if "source_json" not in columns:
                connection.execute("ALTER TABLE project_knowledge ADD COLUMN source_json TEXT NOT NULL DEFAULT '{}' ")
            if "stale" not in columns:
                connection.execute("ALTER TABLE project_knowledge ADD COLUMN stale INTEGER NOT NULL DEFAULT 0")
            connection.commit()
        finally:
            connection.close()

    except (OSError, sqlite3.Error) as exc:
        raise DatabaseError("Database initialization failed") from exc


def database_health():
    connection = get_connection()

    try:
        result = connection.execute("PRAGMA quick_check").fetchone()
        return {
            "status": "ok" if result[0] == "ok" else "error",
            "check": result[0],
        }
    finally:
        connection.close()
