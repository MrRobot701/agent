from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass

from villager.core.context import RunContext
from villager.core.ledger.db import LedgerDB
from villager.core.ledger.events import append_event
from villager.village.agent_runner import run_agent_task
from villager.village.config import VillageConfig
from villager.village.model_gateway import OpenAiCompatModelGateway
from villager.village.tool_gateway import McpToolGateway

_TASK_PREFIX_RE = re.compile(r"^\s*(?:[-*]|\d+[.)])\s*")


@dataclass(frozen=True)
class ClusterResult:
    ok: bool
    final_text: str
    map_items: int


def _strip_code_fences(text: str) -> str:
    lines = text.strip().splitlines()
    if not lines:
        return ""

    if lines[0].strip().startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip().startswith("```"):
        lines = lines[:-1]

    return "\n".join(lines).strip()


def _parse_map_tasks(text: str) -> list[str]:
    cleaned = _strip_code_fences(text)
    if not cleaned:
        return []

    try:
        obj = json.loads(cleaned)
    except json.JSONDecodeError:
        obj = None

    if isinstance(obj, list):
        tasks = [t.strip() for t in obj if isinstance(t, str) and t.strip()]
        return tasks

    if isinstance(obj, dict) and isinstance(obj.get("tasks"), list):
        tasks = [t.strip() for t in obj["tasks"] if isinstance(t, str) and t.strip()]
        return tasks

    out: list[str] = []
    for line in cleaned.splitlines():
        line = line.strip()
        if not line:
            continue
        line = _TASK_PREFIX_RE.sub("", line).strip()
        if line:
            out.append(line)
    return out


async def run_cluster(
    *,
    cfg: VillageConfig,
    ledger_db: LedgerDB,
    context: RunContext,
    model_gateway: OpenAiCompatModelGateway,
    tool_gateway: McpToolGateway,
    task: str,
    concurrency: int,
    map_agent_name: str,
    reduce_agent_name: str,
) -> ClusterResult:
    if concurrency < 1:
        raise ValueError("concurrency must be >= 1")

    agent_index = {a.name: a for a in cfg.agents}
    planner = agent_index.get("planner")
    map_agent = agent_index.get(map_agent_name)
    reduce_agent = agent_index.get(reduce_agent_name)
    if planner is None:
        raise ValueError("cluster runner requires an agent named 'planner'")
    if map_agent is None:
        raise ValueError(f"cluster runner requires map agent {map_agent_name!r}")
    if reduce_agent is None:
        raise ValueError(f"cluster runner requires reduce agent {reduce_agent_name!r}")

    append_event(
        ledger_db,
        run_id=context.run_id,
        type="cluster_started",
        payload={
            "concurrency": concurrency,
            "map_agent": map_agent_name,
            "reduce_agent": reduce_agent_name,
        },
    )

    try:
        plan_prompt = (
            f"Break the user task into {concurrency} independent subtasks.\n\n"
            f"User task: {task}\n\n"
            "Return a JSON array of strings in your final JSON's `text` field."
        )

        plan_res = await run_agent_task(
            cfg=cfg,
            ledger_db=ledger_db,
            context=context,
            agent=planner,
            node_id="plan",
            user_task=plan_prompt,
            task_type="planning",
            model_gateway=model_gateway,
            tool_gateway=tool_gateway,
        )
        if not plan_res.ok:
            raise RuntimeError(f"planner failed: {plan_res.text}")

        tasks = _parse_map_tasks(plan_res.text)[:concurrency]
        if not tasks:
            raise RuntimeError("planner produced no subtasks")

        append_event(
            ledger_db,
            run_id=context.run_id,
            type="cluster_plan_completed",
            payload={"task_count": len(tasks), "tasks_preview": tasks[:10]},
        )

        append_event(
            ledger_db,
            run_id=context.run_id,
            type="cluster_map_started",
            payload={"task_count": len(tasks)},
        )

        semaphore = asyncio.Semaphore(concurrency)

        async def _run_map_item(item: int, subtask: str) -> str:
            async with semaphore:
                append_event(
                    ledger_db,
                    run_id=context.run_id,
                    type="cluster_map_item_started",
                    payload={"item": item, "subtask_preview": subtask[:200]},
                )

                try:
                    map_prompt = (
                        f"User task: {task}\n\n"
                        f"Subtask ({item}/{len(tasks)}): {subtask}\n\n"
                        "Complete this subtask and return your output."
                    )
                    res = await run_agent_task(
                        cfg=cfg,
                        ledger_db=ledger_db,
                        context=context,
                        agent=map_agent,
                        node_id=f"map_{item}",
                        user_task=map_prompt,
                        task_type="map",
                        model_gateway=model_gateway,
                        tool_gateway=tool_gateway,
                    )
                    if not res.ok:
                        raise RuntimeError(res.text)
                except Exception as e:  # noqa: BLE001
                    append_event(
                        ledger_db,
                        run_id=context.run_id,
                        type="cluster_map_item_completed",
                        payload={"item": item, "ok": False, "error": str(e)},
                    )
                    raise

                append_event(
                    ledger_db,
                    run_id=context.run_id,
                    type="cluster_map_item_completed",
                    payload={"item": item, "ok": True, "output_preview": res.text[:200]},
                )
                return res.text

        map_outputs = await asyncio.gather(
            *[asyncio.create_task(_run_map_item(i, t)) for i, t in enumerate(tasks, start=1)]
        )

        append_event(
            ledger_db,
            run_id=context.run_id,
            type="cluster_map_completed",
            payload={"task_count": len(map_outputs)},
        )

        append_event(
            ledger_db,
            run_id=context.run_id,
            type="cluster_reduce_started",
            payload={"task_count": len(map_outputs)},
        )

        merged_inputs = "\n\n".join(
            [f"Item {i}:\n{out}" for i, out in enumerate(map_outputs, start=1)]
        )
        reduce_prompt = (
            f"User task: {task}\n\n"
            f"Subtask outputs:\n{merged_inputs}\n\n"
            "Synthesize a final answer for the user."
        )

        reduce_res = await run_agent_task(
            cfg=cfg,
            ledger_db=ledger_db,
            context=context,
            agent=reduce_agent,
            node_id="reduce",
            user_task=reduce_prompt,
            task_type="reduce",
            model_gateway=model_gateway,
            tool_gateway=tool_gateway,
        )
        if not reduce_res.ok:
            raise RuntimeError(f"reduce failed: {reduce_res.text}")

        append_event(
            ledger_db,
            run_id=context.run_id,
            type="cluster_reduce_completed",
            payload={"ok": True, "output_preview": reduce_res.text[:200]},
        )

        append_event(
            ledger_db,
            run_id=context.run_id,
            type="cluster_completed",
            payload={"ok": True, "task_count": len(map_outputs)},
        )

        return ClusterResult(ok=True, final_text=reduce_res.text, map_items=len(map_outputs))
    except Exception as e:  # noqa: BLE001
        append_event(
            ledger_db,
            run_id=context.run_id,
            type="cluster_completed",
            payload={"ok": False, "error": str(e)},
        )
        raise
