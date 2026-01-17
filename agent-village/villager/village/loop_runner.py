from __future__ import annotations

from dataclasses import dataclass

from villager.core.context import RunContext
from villager.core.ledger.db import LedgerDB
from villager.core.ledger.events import append_event
from villager.village.agent_runner import AgentTaskResult, run_agent_task
from villager.village.config import VillageConfig
from villager.village.model_gateway import OpenAiCompatModelGateway
from villager.village.tool_gateway import McpToolGateway


@dataclass(frozen=True)
class LoopResult:
    ok: bool
    final_text: str
    iters: int


async def run_loop(
    *,
    cfg: VillageConfig,
    ledger_db: LedgerDB,
    context: RunContext,
    model_gateway: OpenAiCompatModelGateway,
    tool_gateway: McpToolGateway,
    task: str,
    max_iters: int,
) -> LoopResult:
    agent_index = {a.name: a for a in cfg.agents}

    planner = agent_index.get("planner")
    coder = agent_index.get("coder")
    critic = agent_index.get("critic")
    if planner is None or coder is None or critic is None:
        raise ValueError("loop runner requires agents named planner/coder/critic")

    append_event(
        ledger_db,
        run_id=context.run_id,
        type="loop_started",
        payload={"max_iters": max_iters},
    )

    plan_res = await run_agent_task(
        cfg=cfg,
        ledger_db=ledger_db,
        context=context,
        agent=planner,
        node_id="plan",
        user_task=f"Create a short plan for: {task}",
        task_type="planning",
        model_gateway=model_gateway,
        tool_gateway=tool_gateway,
    )

    if not plan_res.ok:
        raise RuntimeError(f"planner failed: {plan_res.text}")

    feedback = ""
    last_build: AgentTaskResult | None = None

    for i in range(1, max_iters + 1):
        append_event(
            ledger_db,
            run_id=context.run_id,
            type="loop_iter_started",
            payload={"iter": i},
        )

        build_prompt = (
            f"User task: {task}\n\n"
            f"Plan:\n{plan_res.text}\n\n"
            f"Feedback (if any):\n{feedback}\n\n"
            "Produce the best possible answer now."
        )

        build_res = await run_agent_task(
            cfg=cfg,
            ledger_db=ledger_db,
            context=context,
            agent=coder,
            node_id=f"build_{i}",
            user_task=build_prompt,
            task_type="build",
            model_gateway=model_gateway,
            tool_gateway=tool_gateway,
        )
        if not build_res.ok:
            raise RuntimeError(f"coder failed: {build_res.text}")

        last_build = build_res

        verify_prompt = (
            "Check the candidate answer against the user task.\n\n"
            f"User task: {task}\n\n"
            f"Candidate answer:\n{build_res.text}\n\n"
            "Reply with either:\n"
            "- PASS\n"
            "- FAIL: <short feedback>\n"
        )

        verify_res = await run_agent_task(
            cfg=cfg,
            ledger_db=ledger_db,
            context=context,
            agent=critic,
            node_id=f"verify_{i}",
            user_task=verify_prompt,
            task_type="verify",
            model_gateway=model_gateway,
            tool_gateway=tool_gateway,
        )
        if not verify_res.ok:
            raise RuntimeError(f"critic failed: {verify_res.text}")

        verdict = verify_res.text.strip()
        ok = verdict.upper().startswith("PASS")

        append_event(
            ledger_db,
            run_id=context.run_id,
            type="loop_iter_completed",
            payload={"iter": i, "ok": ok, "verdict_preview": verdict[:200]},
        )

        if ok:
            append_event(
                ledger_db,
                run_id=context.run_id,
                type="loop_completed",
                payload={"iters": i, "ok": True},
            )
            return LoopResult(ok=True, final_text=build_res.text, iters=i)

        feedback = verdict

    append_event(
        ledger_db,
        run_id=context.run_id,
        type="loop_completed",
        payload={"iters": max_iters, "ok": False},
    )

    return LoopResult(ok=False, final_text=(last_build.text if last_build else ""), iters=max_iters)
