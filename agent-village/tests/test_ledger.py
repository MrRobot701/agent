from __future__ import annotations

from pathlib import Path

from villager.core.ledger.db import LedgerDB, init_db
from villager.core.ledger.events import append_event, create_run, end_run, get_events, list_runs


def test_ledger_appends_events_monotonically(tmp_path: Path) -> None:
    db = LedgerDB(path=tmp_path / "ledger.sqlite3")
    init_db(db)

    run_id = create_run(db, input_text="hello", profile="local", cwd=str(tmp_path))

    seq2 = append_event(db, run_id=run_id, type="x", payload={"a": 1})
    seq3 = append_event(db, run_id=run_id, type="y", payload={"b": 2})

    assert seq2 == 2
    assert seq3 == 3

    events = get_events(db, run_id=run_id)
    assert [e.seq for e in events] == [1, 2, 3]
    assert events[0].type == "run_started"
    assert events[1].type == "x"
    assert events[2].payload == {"b": 2}


def test_end_run_updates_status(tmp_path: Path) -> None:
    db = LedgerDB(path=tmp_path / "ledger.sqlite3")
    init_db(db)

    run_id = create_run(db, input_text="done", profile="local", cwd=str(tmp_path))
    end_run(db, run_id=run_id, ok=True, final_text="ok", stats={"steps": 1})

    runs = list_runs(db, limit=10)
    row = next(r for r in runs if r["run_id"] == run_id)
    assert row["status"] == "completed"
