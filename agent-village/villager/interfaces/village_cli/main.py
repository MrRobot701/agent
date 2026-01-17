from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

import typer

from villager.core.context import RunContext
from villager.core.ledger.db import LedgerDB, init_db
from villager.core.ledger.events import create_run, end_run
from villager.village.agent_runner import run_agent_task
from villager.village.cluster_runner import ClusterResult, run_cluster
from villager.village.config import VillageConfig, load_village_config
from villager.village.dag_runner import DagNode, run_dag
from villager.village.loop_runner import LoopResult, run_loop
from villager.village.model_gateway import OpenAiCompatModelGateway
from villager.village.model_selection import ModelSelectionError, select_model_for_agent
from villager.village.tool_gateway import McpToolGateway

app = typer.Typer(add_completion=False, help="Agent Village multi-agent runtime")

_COMPOSE_FILE_OPT = typer.Option(
    Path("docker-compose.yml"),
    "--compose-file",
    help="Path to docker compose file",
)
_DETACH_OPT = typer.Option(True, "--detach/--no-detach", help="Run containers in background")

_TASK_ARG = typer.Argument(..., help="Task to run")
_CONFIG_OPT = typer.Option(Path("configs/village.yaml"), "--config", help="Village config")
_ARCH_OPT = typer.Option("dag", "--arch", help="Architecture preset (dag|loop|cluster)")
_SANDBOX_DIR_OPT = typer.Option(None, "--sandbox-dir", help="Restrict file tools to this directory")
_ALLOW_SHELL_OPT = typer.Option(False, "--allow-shell", help="Allow shell tool in sandbox (unsafe)")
_DEBUG_OPT = typer.Option(False, "--debug", help="Enable debug output")

_RUN_ID_ARG = typer.Argument(..., help="Run ID")


def _load_config_or_exit(config_path: Path) -> VillageConfig:
    try:
        return load_village_config(config_path)
    except Exception as e:  # noqa: BLE001
        typer.secho(f"Invalid config: {config_path} ({e})", fg=typer.colors.RED)
        raise typer.Exit(code=1) from e


def _not_implemented(feature: str) -> None:
    typer.secho(f"Not implemented yet: {feature}", fg=typer.colors.YELLOW)
    raise typer.Exit(code=1)


@app.command()
def up(
    compose_file: Path = _COMPOSE_FILE_OPT,
    detach: bool = _DETACH_OPT,
) -> None:
    if not compose_file.exists():
        typer.secho(f"Compose file not found: {compose_file}", fg=typer.colors.RED)
        raise typer.Exit(code=1)

    cmd = ["docker", "compose", "-f", str(compose_file), "up"]
    if detach:
        cmd.append("-d")

    try:
        subprocess.run(cmd, check=True)
    except Exception as e:  # noqa: BLE001
        typer.secho(f"ERROR: {e}", fg=typer.colors.RED)
        raise typer.Exit(code=1) from e


@app.command()
def run(
    task: str = _TASK_ARG,
    config: Path = _CONFIG_OPT,
    arch: str = _ARCH_OPT,
    sandbox_dir: Path | None = _SANDBOX_DIR_OPT,
    allow_shell: bool = _ALLOW_SHELL_OPT,
    debug: bool = _DEBUG_OPT,
) -> None:
    cfg = _load_config_or_exit(config)

    if arch not in {"dag", "loop", "cluster"}:
        _not_implemented(f"village run --arch {arch}")

    ledger_path = Path(".villager") / "ledger.sqlite3"
    ledger_path.parent.mkdir(parents=True, exist_ok=True)

    ledger_db = LedgerDB(path=ledger_path)
    init_db(ledger_db)

    run_id = create_run(ledger_db, input_text=task, profile="village", cwd=str(Path.cwd()))

    sandbox = sandbox_dir is not None
    tool_cwd = Path.cwd()
    if sandbox:
        tool_cwd = sandbox_dir
        if not tool_cwd.is_absolute():
            tool_cwd = (Path.cwd() / tool_cwd).resolve()
        tool_cwd.mkdir(parents=True, exist_ok=True)

    max_steps = 20
    if cfg.architectures and arch in cfg.architectures.presets:
        preset = cfg.architectures.presets[arch]
        max_steps = int(getattr(preset, "max_steps", max_steps))

    context = RunContext(
        run_id=run_id,
        profile="village",
        cwd=tool_cwd,
        max_steps=max_steps,
        debug=debug,
        timeout_s=30,
        max_output_chars=20_000,
        sandbox=sandbox,
        allow_run_shell=(not sandbox) or allow_shell,
    )

    tool_gateway = McpToolGateway(cfg=cfg, timeout_s=float(context.timeout_s))
    model_gateway = OpenAiCompatModelGateway(
        ledger_db=ledger_db,
        base_url=cfg.llm.gateway.base_url,
        api_key_env=cfg.llm.gateway.api_key_env,
        timeout_s=float(context.timeout_s),
    )

    if arch == "loop":
        max_iters = 5
        if cfg.architectures and "loop" in cfg.architectures.presets:
            preset = cfg.architectures.presets["loop"]
            max_iters = int(getattr(preset, "max_iters", max_iters))

        async def _go_loop() -> LoopResult:
            return await run_loop(
                cfg=cfg,
                ledger_db=ledger_db,
                context=context,
                model_gateway=model_gateway,
                tool_gateway=tool_gateway,
                task=task,
                max_iters=max_iters,
            )

        try:
            loop_result: LoopResult = asyncio.run(_go_loop())
        except Exception as e:  # noqa: BLE001
            end_run(ledger_db, run_id=run_id, ok=False, final_text=str(e), stats={"arch": arch})
            typer.secho(f"ERROR: {e}", fg=typer.colors.RED)
            typer.echo(f"\n[run_id: {run_id}]")
            raise typer.Exit(code=1) from e

        end_run(
            ledger_db,
            run_id=run_id,
            ok=bool(loop_result.ok),
            final_text=str(loop_result.final_text),
            stats={"arch": arch, "iters": int(loop_result.iters), "max_iters": max_iters},
        )
        typer.echo(str(loop_result.final_text))
        typer.echo(f"\n[run_id: {run_id}]")
        if not loop_result.ok:
            raise typer.Exit(code=1)
        return

    if arch == "cluster":
        if not (cfg.architectures and "cluster" in cfg.architectures.presets):
            raise RuntimeError("cluster arch requires architectures.presets.cluster in config")

        preset = cfg.architectures.presets["cluster"]
        concurrency = int(getattr(preset, "concurrency", 6))
        map_agent = str(getattr(preset, "map_agent", ""))
        reduce_agent = str(getattr(preset, "reduce_agent", ""))

        async def _go_cluster() -> ClusterResult:
            return await run_cluster(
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

        try:
            cluster_result: ClusterResult = asyncio.run(_go_cluster())
        except Exception as e:  # noqa: BLE001
            end_run(ledger_db, run_id=run_id, ok=False, final_text=str(e), stats={"arch": arch})
            typer.secho(f"ERROR: {e}", fg=typer.colors.RED)
            typer.echo(f"\n[run_id: {run_id}]")
            raise typer.Exit(code=1) from e

        end_run(
            ledger_db,
            run_id=run_id,
            ok=bool(cluster_result.ok),
            final_text=str(cluster_result.final_text),
            stats={
                "arch": arch,
                "concurrency": concurrency,
                "map_agent": map_agent,
                "reduce_agent": reduce_agent,
                "map_items": int(cluster_result.map_items),
            },
        )
        typer.echo(str(cluster_result.final_text))
        typer.echo(f"\n[run_id: {run_id}]")
        if not cluster_result.ok:
            raise typer.Exit(code=1)
        return

    agent_index = {a.name: a for a in cfg.agents}

    def _demo_dag_nodes() -> tuple[list[DagNode], str]:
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
        return nodes, "merge"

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

    nodes, final_node_id = _demo_dag_nodes()

    async def _go() -> str:
        results = await run_dag(
            ledger_db=ledger_db,
            run_id=run_id,
            nodes=nodes,
            concurrency=2,
            exec_node=_exec_node,
        )
        return results[final_node_id]

    try:
        final_text = asyncio.run(_go())
    except Exception as e:  # noqa: BLE001
        end_run(ledger_db, run_id=run_id, ok=False, final_text=str(e), stats={"arch": arch})
        typer.secho(f"ERROR: {e}", fg=typer.colors.RED)
        typer.echo(f"\n[run_id: {run_id}]")
        raise typer.Exit(code=1) from e

    end_run(
        ledger_db,
        run_id=run_id,
        ok=True,
        final_text=final_text,
        stats={"arch": arch, "nodes": len(nodes)},
    )
    typer.echo(final_text)
    typer.echo(f"\n[run_id: {run_id}]")


runs_app = typer.Typer(add_completion=False, help="Run history")


@runs_app.command("list")
def runs_list(
    config: Path = _CONFIG_OPT,
) -> None:
    _ = config
    _not_implemented("village runs list")


@runs_app.command("show")
def runs_show(
    run_id: str = _RUN_ID_ARG,
    config: Path = _CONFIG_OPT,
) -> None:
    _ = (run_id, config)
    _not_implemented("village runs show")


tools_app = typer.Typer(add_completion=False, help="Tools")


@tools_app.command("list")
def tools_list(
    config: Path = _CONFIG_OPT,
) -> None:
    cfg = _load_config_or_exit(config)
    for tool_name in cfg.mcp.tool_allowlist:
        typer.echo(tool_name)


agents_app = typer.Typer(add_completion=False, help="Agents")


@agents_app.command("list")
def agents_list(
    config: Path = _CONFIG_OPT,
) -> None:
    cfg = _load_config_or_exit(config)
    for agent in cfg.agents:
        mode = agent.llm.mode if agent.llm else "unset"
        resolved = ""
        if agent.llm is not None:
            try:
                selection = select_model_for_agent(cfg, agent=agent)
                resolved = f" -> {selection.chosen_model}"
                if selection.tier:
                    resolved += f" (tier={selection.tier})"
            except ModelSelectionError as e:
                resolved = f" -> ERROR: {e}"

        typer.echo(f"{agent.name}: {agent.role} ({mode}){resolved}")


app.add_typer(runs_app, name="runs")
app.add_typer(tools_app, name="tools")
app.add_typer(agents_app, name="agents")


if __name__ == "__main__":
    app()
