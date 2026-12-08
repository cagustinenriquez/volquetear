"""Database access only (SQLite today, Postgres tomorrow).

No business rules here: callers pass already-computed values.
Dates are stored as ISO 8601 UTC strings (see domain.ISO_FORMAT).
"""

import sqlite3


def _connect(db_path):
    """Open a connection; rows behave like dicts."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path):
    """Create the table and index if they do not exist yet."""
    with _connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS dumpsters (
                id          INTEGER PRIMARY KEY,
                lat         REAL NOT NULL,
                lng         REAL NOT NULL,
                created_at  TEXT NOT NULL,
                expires_at  TEXT NOT NULL
            )
            """
        )
        # Most queries filter by expiration and position.
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_dumpsters_expires ON dumpsters (expires_at)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_dumpsters_lat_lng ON dumpsters (lat, lng)"
        )
    conn.close()


def save_dumpster(db_path, lat, lng, created_at, expires_at):
    """Insert a dumpster and return its new id."""
    conn = _connect(db_path)
    try:
        with conn:  # commits on success, rolls back on error
            cursor = conn.execute(
                "INSERT INTO dumpsters (lat, lng, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (lat, lng, created_at, expires_at),
            )
        return cursor.lastrowid
    finally:
        conn.close()


def list_active_in_bbox(db_path, min_lat, max_lat, min_lng, max_lng, now_iso):
    """Dumpsters inside the box whose expires_at is after now_iso.

    Text comparison works because dates use a fixed-width UTC format.
    """
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT id, lat, lng, created_at, expires_at
            FROM dumpsters
            WHERE expires_at > ?
              AND lat BETWEEN ? AND ?
              AND lng BETWEEN ? AND ?
            ORDER BY created_at DESC
            LIMIT 500
            """,
            (now_iso, min_lat, max_lat, min_lng, max_lng),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()
