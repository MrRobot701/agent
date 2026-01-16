from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from villager.core.ledger.db import LedgerDB


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class Event:
    run_id: str
    ts: str
    seq: int
    type: str
    payload: dict[str, Any]


def create_run(db: LedgerDB, *, input_text: str, profile: str, cwd: str) -> str:
    run_id = uuid.uuid4().hex
    conn = db.connect()
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO runs(run_id, created_at, status, profile, input_text, cwd) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (run_id, _now_iso(), "running", profile, input_text, cwd),
        )
        conn.commit()
    finally:
        conn.close()

    append_event(db, run_id=run_id, type="run_started", payload={"profile": profile, "cwd": cwd})
    return run_id


def end_run(db: LedgerDB, *, run_id: str, ok: bool, final_text: str, stats: dict[str, Any]) -> None:
    append_event(
        db,
        run_id=run_id,
        type="run_ended",
        payload={"ok": ok, "final_text": final_text, "stats": stats},
    )
    conn = db.connect()
    try:
        cur = conn.cursor()
        cur.execute(
            "UPDATE runs SET status = ? WHERE run_id = ?",
            ("completed" if ok else "failed", run_id),
        )
        conn.commit()
    finally:
        conn.close()


def append_event(db: LedgerDB, *, run_id: str, type: str, payload: dict[str, Any]) -> int:
    conn = db.connect()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT COALESCE(MAX(seq), 0) + 1 AS next_seq FROM events WHERE run_id = ?", (run_id,)
        )
        next_seq = int(cur.fetchone()["next_seq"])
        cur.execute(
            "INSERT INTO events(run_id, ts, seq, type, payload_json) VALUES (?, ?, ?, ?, ?)",
            (run_id, _now_iso(), next_seq, type, json.dumps(payload, ensure_ascii=False)),
        )
        conn.commit()
        return next_seq
    finally:
        conn.close()


def get_events(db: LedgerDB, *, run_id: str) -> list[Event]:
    conn = db.connect()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT run_id, ts, seq, type, payload_json FROM events "
            "WHERE run_id = ? ORDER BY seq ASC",
            (run_id,),
        )
        out: list[Event] = []
        for row in cur.fetchall():
            out.append(
                Event(
                    run_id=row["run_id"],
                    ts=row["ts"],
                    seq=int(row["seq"]),
                    type=row["type"],
                    payload=json.loads(row["payload_json"]),
                )
            )
        return out
    finally:
        conn.close()


def list_runs(db: LedgerDB, *, limit: int = 20) -> list[dict[str, Any]]:
    conn = db.connect()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT run_id, created_at, status, profile, input_text FROM runs "
            "ORDER BY created_at DESC LIMIT ?",
            (limit,),
        )
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()
