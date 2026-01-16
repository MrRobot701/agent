from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

from villager.core.ledger.db import LedgerDB
from villager.core.ledger.events import append_event


@dataclass(frozen=True)
class DagNode:
    id: str
    agent: str
    instruction: str
    deps: list[str]
    task_type: str | None = None


class DagError(RuntimeError):
    pass


def _validate_dag(nodes: list[DagNode]) -> dict[str, DagNode]:
    index: dict[str, DagNode] = {}
    for n in nodes:
        if n.id in index:
            raise DagError(f"duplicate node id: {n.id}")
        index[n.id] = n

    for n in nodes:
        for dep in n.deps:
            if dep not in index:
                raise DagError(f"unknown dep {dep!r} for node {n.id!r}")

    return index


async def run_dag(
    *,
    ledger_db: LedgerDB,
    run_id: str,
    nodes: list[DagNode],
    concurrency: int,
    exec_node: Any,
) -> dict[str, str]:
    index = _validate_dag(nodes)

    pending = dict(index)
    running: dict[str, asyncio.Task[str]] = {}
    results: dict[str, str] = {}

    semaphore = asyncio.Semaphore(concurrency)

    async def _run_one(node: DagNode) -> str:
        async with semaphore:
            append_event(
                ledger_db,
                run_id=run_id,
                type="node_started",
                payload={"node_id": node.id, "agent": node.agent, "deps": node.deps},
            )
            try:
                out = await exec_node(node, results)
            except Exception as e:  # noqa: BLE001
                append_event(
                    ledger_db,
                    run_id=run_id,
                    type="node_completed",
                    payload={
                        "node_id": node.id,
                        "agent": node.agent,
                        "ok": False,
                        "error": str(e),
                    },
                )
                raise

            append_event(
                ledger_db,
                run_id=run_id,
                type="node_completed",
                payload={
                    "node_id": node.id,
                    "agent": node.agent,
                    "ok": True,
                    "output_preview": out[:200],
                },
            )
            return out

    while pending or running:
        startable = [n for n in pending.values() if all(dep in results for dep in n.deps)]

        for n in startable:
            if len(running) >= concurrency:
                break
            running[n.id] = asyncio.create_task(_run_one(n))
            pending.pop(n.id, None)

        if not running:
            raise DagError("deadlock: no runnable nodes")

        done, _ = await asyncio.wait(running.values(), return_when=asyncio.FIRST_COMPLETED)
        for t in done:
            node_id = next(k for k, v in running.items() if v is t)
            del running[node_id]
            results[node_id] = await t

    return results
