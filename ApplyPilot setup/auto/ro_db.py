"""Open the ApplyPilot database read-only, even between pipeline cycles.

2026-12-03: added. The database is in WAL mode; when nothing has it open, its -shm and -wal side
files are gone and a plain read-only open fails with "unable to open database file". If that happens
and there is no pending -wal data, the file on disk is the whole database, so it is opened with
immutable=1 instead.
"""
import os
import sqlite3


def open_ro(db, timeout=5):
    """Return a read-only connection to `db`; falls back to immutable when the WAL side files are missing."""
    db = str(db)
    try:
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=timeout)
        conn.execute("SELECT 1 FROM sqlite_master LIMIT 1")
        return conn
    except sqlite3.OperationalError:
        wal = db + "-wal"
        if os.path.exists(wal) and os.path.getsize(wal) > 0:
            raise  # unsaved changes sit in the -wal file; immutable would read stale data
        return sqlite3.connect(f"file:{db}?mode=ro&immutable=1", uri=True, timeout=timeout)
