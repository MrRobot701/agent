from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

_SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS runs (
      run_id TEXT PRIMARY KEY,
      created_at TEXT NOT NULL,
      status TEXT NOT NULL,
      profile TEXT NOT NULL,
      input_text TEXT NOT NULL,
      cwd TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS events (
      event_id INTEGER PRIMARY KEY AUTOINCREMENT,
      run_id TEXT NOT NULL,
      ts TEXT NOT NULL,
      seq INTEGER NOT NULL,
      type TEXT NOT NULL,
      payload_json TEXT NOT NULL
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_events_run_seq ON events(run_id, seq);",
    "CREATE INDEX IF NOT EXISTS idx_events_run_type ON events(run_id, type);",
]


@dataclass(frozen=True)
class LedgerDB:
    path: Path

    def connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.path))
        conn.row_factory = sqlite3.Row
        return conn


def init_db(db: LedgerDB) -> None:
    conn = db.connect()
    try:
        cur = conn.cursor()
        for stmt in _SCHEMA:
            cur.execute(stmt)
        conn.commit()
    finally:
        conn.close()
