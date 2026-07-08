import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "factory.db"
SCHEMA_PATH = Path(__file__).parent / "schema.sql"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        # миграции
        shift_cols = [r[1] for r in conn.execute("PRAGMA table_info(shifts)").fetchall()]
        if "closed_by" not in shift_cols:
            conn.execute("ALTER TABLE shifts ADD COLUMN closed_by TEXT")
        box_cols = [r[1] for r in conn.execute("PRAGMA table_info(boxes)").fetchall()]
        if "store" not in box_cols:
            conn.execute("ALTER TABLE boxes ADD COLUMN store TEXT")
