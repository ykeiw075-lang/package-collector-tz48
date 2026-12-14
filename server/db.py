import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "project.db"


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    schema = Path(__file__).parent.parent / "db" / "create_db.sql"
    with get_conn() as conn:
        conn.executescript(schema.read_text(encoding="utf-8"))