"""Run execution for the control plane API.

This module encapsulates the logic from `village run` CLI as an async function
that can be called by the API endpoints.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from villager.core.context import RunContext
from villager.core.ledger.db import LedgerDB
from villager.village.agent_runner import run_agent_task
from villager.village.cluster_runner import run_cluster
from villager.village.config import VillageConfig, load_village_config
from villager.village.dag_runner import DagNode, run_dag
from villager.village.loop_runner import run_loop
from villager.village.model_gateway import OpenAiCompatModelGateway
from villager.village.tool_gateway import McpToolGateway


async def execute_run(
    *,
    cfg_path: Path,
    task: str,
    arch: Literal["dag", "loop", "cluster"],
    ledger_db: LedgerDB,
    run_id: str,
    debug: bool,
) -> tuple[bool, str, dict[str, Any]]:
    """Execute a run using the specified architecture.

    This mirrors the logic in `village run` CLI but is designed to be called
    from the API layer.

    Args:
        cfg_path: Path to village config YAML.
        task: The user task/prompt.
        arch: Architecture preset (dag, loop, cluster).
        ledger_db: The ledger database to record events.
        run_id: The run ID (already created in ledger).
        debug: Enable debug output.

    Returns:
        A tuple of (ok, final_text, stats).
    """
    cfg = load_village_config(cfg_path)

    max_steps = 20
    if cfg.architectures and arch in cfg.architectures.presets:
        preset = cfg.architectures.presets[arch]
        max_steps = int(getattr(preset, "max_steps", max_steps))

    context = RunContext(
        run_id=run_id,
        profile="api",
        cwd=Path.cwd(),
        max_steps=max_steps,
        debug=debug,
        timeout_s=30,
        max_output_chars=20_000,
        sandbox=False,
        allow_run_shell=True,
    )

    tool_gateway = McpToolGateway(cfg=cfg, timeout_s=float(context.timeout_s))
    model_gateway = OpenAiCompatModelGateway(
        ledger_db=ledger_db,
        base_url=cfg.llm.gateway.base_url,
        api_key_env=cfg.llm.gateway.api_key_env,
        timeout_s=float(context.timeout_s),
    )

    if arch == "loop":
        return await _run_loop_arch(
            cfg=cfg,
            ledger_db=ledger_db,
            context=context,
            model_gateway=model_gateway,
            tool_gateway=tool_gateway,
            task=task,
        )

    if arch == "cluster":
        return await _run_cluster_arch(
            cfg=cfg,
            ledger_db=ledger_db,
            context=context,
            model_gateway=model_gateway,
            tool_gateway=tool_gateway,
            task=task,
        )

    # Default: DAG
    return await _run_dag_arch(
        cfg=cfg,
        ledger_db=ledger_db,
        context=context,
        model_gateway=model_gateway,
        tool_gateway=tool_gateway,
        task=task,
    )


async def _run_loop_arch(
    *,
    cfg: VillageConfig,
    ledger_db: LedgerDB,
    context: RunContext,
    model_gateway: OpenAiCompatModelGateway,
    tool_gateway: McpToolGateway,
    task: str,
) -> tuple[bool, str, dict[str, Any]]:
    """Run using the loop architecture."""
    max_iters = 5
    if cfg.architectures and "loop" in cfg.architectures.presets:
        preset = cfg.architectures.presets["loop"]
        max_iters = int(getattr(preset, "max_iters", max_iters))

    result = await run_loop(
        cfg=cfg,
        ledger_db=ledger_db,
        context=context,
        model_gateway=model_gateway,
        tool_gateway=tool_gateway,
        task=task,
        max_iters=max_iters,
    )

    stats = {"arch": "loop", "iters": result.iters, "max_iters": max_iters}
    return (result.ok, result.final_text, stats)


async def _run_cluster_arch(
    *,
    cfg: VillageConfig,
    ledger_db: LedgerDB,
    context: RunContext,
    model_gateway: OpenAiCompatModelGateway,
    tool_gateway: McpToolGateway,
    task: str,
) -> tuple[bool, str, dict[str, Any]]:
    """Run using the cluster architecture."""
    if not (cfg.architectures and "cluster" in cfg.architectures.presets):
        raise RuntimeError("cluster arch requires architectures.presets.cluster in config")

    preset = cfg.architectures.presets["cluster"]
    concurrency = int(getattr(preset, "concurrency", 6))
    map_agent = str(getattr(preset, "map_agent", ""))
    reduce_agent = str(getattr(preset, "reduce_agent", ""))

    result = await run_cluster(
        cfg=cfg,
        ledger_db=ledger_db,
        context=context,
        model_gateway=model_gateway,
        tool_gateway=tool_gateway,
        task=task,
        concurrency=concurrency,
        map_agent_name=map_agent,
        reduce_agent_name=reduce_agent,
    )

    stats = {
        "arch": "cluster",
        "concurrency": concurrency,
        "map_agent": map_agent,
        "reduce_agent": reduce_agent,
        "map_items": result.map_items,
    }
    return (result.ok, result.final_text, stats)


async def _run_dag_arch(
    *,
    cfg: VillageConfig,
    ledger_db: LedgerDB,
    context: RunContext,
    model_gateway: OpenAiCompatModelGateway,
    tool_gateway: McpToolGateway,
    task: str,
) -> tuple[bool, str, dict[str, Any]]:
    """Run using the DAG architecture."""
    agent_index = {a.name: a for a in cfg.agents}

    nodes = [
        DagNode(
            id="plan",
            agent="planner",
            instruction=f"Create a short plan for: {task}",
            deps=[],
            task_type="planning",
        ),
        DagNode(
            id="fanout_a",
            agent="coder",
            instruction=(
                "Generate 3 key points based on the plan.\n\n"
                f"User task: {task}\n\nPlan:\n{{plan}}"
            ),
            deps=["plan"],
            task_type="research",
        ),
        DagNode(
            id="fanout_b",
            agent="coder",
            instruction=(
                "Generate 3 risks or edge cases based on the plan.\n\n"
                f"User task: {task}\n\nPlan:\n{{plan}}"
            ),
            deps=["plan"],
            task_type="research",
        ),
        DagNode(
            id="merge",
            agent="critic",
            instruction=(
                "Synthesize a final answer.\n\n"
                f"User task: {task}\n\nKey points:\n{{fanout_a}}\n\nRisks:\n{{fanout_b}}"
            ),
            deps=["fanout_a", "fanout_b"],
            task_type="final_synthesis",
        ),
    ]
    final_node_id = "merge"

    async def _exec_node(node: DagNode, dep_results: dict[str, str]) -> str:
        agent = agent_index.get(node.agent)
        if agent is None:
            raise RuntimeError(f"unknown agent: {node.agent!r}")

        instruction = node.instruction.format(**dep_results)
        res = await run_agent_task(
            cfg=cfg,
            ledger_db=ledger_db,
            context=context,
            agent=agent,
            node_id=node.id,
            user_task=instruction,
            task_type=node.task_type,
            model_gateway=model_gateway,
            tool_gateway=tool_gateway,
        )
        if not res.ok:
            raise RuntimeError(res.text)
        return res.text

    results = await run_dag(
        ledger_db=ledger_db,
        run_id=context.run_id,
        nodes=nodes,
        concurrency=2,
        exec_node=_exec_node,
    )

    final_text = results[final_node_id]
    stats = {"arch": "dag", "nodes": len(nodes)}
    return (True, final_text, stats)
