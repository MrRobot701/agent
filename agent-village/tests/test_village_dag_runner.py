from __future__ import annotations

import asyncio
from pathlib import Path

from villager.core.ledger.db import LedgerDB, init_db
from villager.core.ledger.events import create_run, get_events
from villager.village.dag_runner import DagNode, run_dag


def test_run_dag_executes_parallel_nodes(tmp_path: Path) -> None:
    db = LedgerDB(path=tmp_path / "ledger.sqlite3")
    init_db(db)
    run_id = create_run(db, input_text="dag", profile="village", cwd=str(tmp_path))

    nodes = [
        DagNode(id="a", agent="x", instruction="a", deps=[]),
        DagNode(id="b", agent="x", instruction="b", deps=[]),
        DagNode(id="c", agent="x", instruction="c", deps=["a", "b"]),
    ]

    started: set[str] = set()
    can_finish = asyncio.Event()

    async def exec_node(node: DagNode, _results: dict[str, str]) -> str:
        started.add(node.id)
        if node.id in {"a", "b"}:
            if started.issuperset({"a", "b"}):
                can_finish.set()
            await can_finish.wait()
        return node.id

    async def _go() -> None:
        results = await run_dag(
            ledger_db=db,
            run_id=run_id,
            nodes=nodes,
            concurrency=2,
            exec_node=exec_node,
        )

        assert results == {"a": "a", "b": "b", "c": "c"}

    asyncio.run(_go())

    events = get_events(db, run_id=run_id)
    assert any(e.type == "node_started" and e.payload["node_id"] == "a" for e in events)
    assert any(e.type == "node_started" and e.payload["node_id"] == "b" for e in events)
    assert any(e.type == "node_started" and e.payload["node_id"] == "c" for e in events)
    assert any(e.type == "node_completed" and e.payload["node_id"] == "c" for e in events)
