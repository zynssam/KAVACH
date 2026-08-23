"""
db.py
-----
Shared SQLite connection helper for kavach.db, the single source of truth
produced by scripts/migrate_to_sqlite.py.

Both ksp_ai/data/data_loader.py and geo_intelligence/geo_cleaner.py go
through this module so there's one place that knows the DB path and one
place that configures the connection (row factory, foreign keys, etc.).
"""

from __future__ import annotations

import os
import sqlite3

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DB_DIR = os.path.join(PROJECT_ROOT, "data")
DB_PATH = os.path.join(DB_DIR, "kavach.db")


def db_exists() -> bool:
    return os.path.exists(DB_PATH)


def get_connection() -> sqlite3.Connection:
    """Open a read-only-by-convention connection to kavach.db.

    Callers should not write through this connection; the database is
    (re)built wholesale by scripts/migrate_to_sqlite.py, not mutated in
    place by the application.
    """
    if not db_exists():
        raise FileNotFoundError(
            f"kavach.db not found at {DB_PATH}. Run "
            f"'python scripts/migrate_to_sqlite.py' first."
        )
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def db_mtime() -> float | None:
    """Modification time of the database file, used for cache invalidation
    by consumers the same way they previously watched the source
    spreadsheet's mtime."""
    try:
        return os.path.getmtime(DB_PATH)
    except OSError:
        return None
