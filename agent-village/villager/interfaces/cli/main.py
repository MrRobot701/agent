from __future__ import annotations

import asyncio
from pathlib import Path

import typer

from villager.core.config import load_config
from villager.core.context import RunContext
from villager.core.ledger.db import LedgerDB, init_db
from villager.core.ledger.events import create_run, end_run
from villager.core.model_router import ModelRouter
from villager.core.policy.engine import PolicyEngine
from villager.core.tools.builtins import builtin_tools
from villager.core.tools.executor import ToolExecutor
from villager.core.tools.registry import ToolRegistry
from villager.interfaces.cli.commands.runs import runs_app

app = typer.Typer(add_completion=False)
app.add_typer(runs_app, name="runs")

_DEFAULT_CONFIG_PATH = Path("villager.yaml")

_TASK_ARG = typer.Argument(..., help="User task to execute")
_PROFILE_OPT = typer.Option(None, "--profile", help="Config profile name (from villager.yaml)")
_ENGINE_OPT = typer.Option("native", "--engine", help="Agent engine (native|autogen)")
_SANDBOX_DIR_OPT = typer.Option(
    None,
    "--sandbox-dir",
    help="Restrict file tools to this directory (relative to CWD if not absolute)",
)
_ALLOW_SHELL_OPT = typer.Option(
    False,
    "--allow-shell",
    help="Allow run_shell in sandbox (unsafe; enables internet/file escape)",
)
_CONFIG_OPT = typer.Option(_DEFAULT_CONFIG_PATH, "--config", help="Path to YAML config")
_MAX_STEPS_OPT = typer.Option(None, "--max-steps", help="Max agent steps")
_DEBUG_OPT = typer.Option(False, "--debug", help="Debug output")

_DEMO_NAME_ARG = typer.Argument(
    "summarize",
    help="Demo scenario (currently: summarize)",
)
_DEMO_PATH_OPT = typer.Option(Path("."), "--path", help="Folder path")


def _run_impl(
    *,
    task: str,
    profile: str | None,
    engine: str,
    sandbox_dir: Path | None,
    allow_shell: bool,
    config: Path,
    max_steps: int | None,
    debug: bool,
) -> None:
    cfg = load_config(config)

    if engine not in {"native", "autogen"}:
        raise typer.BadParameter(f"Unknown engine: {engine}")

    chosen_profile = profile or cfg.app.default_profile
    if chosen_profile not in cfg.profiles:
        raise typer.BadParameter(f"Unknown profile: {chosen_profile}")

    ledger_db = LedgerDB(path=Path(cfg.app.sqlite_path))
    init_db(ledger_db)

    run_id = create_run(ledger_db, input_text=task, profile=chosen_profile, cwd=str(Path.cwd()))

    sandbox = sandbox_dir is not None
    tool_cwd = Path.cwd()
    if sandbox:
        tool_cwd = sandbox_dir
        if not tool_cwd.is_absolute():
            tool_cwd = (Path.cwd() / tool_cwd).resolve()
        tool_cwd.mkdir(parents=True, exist_ok=True)

    allow_run_shell = (not sandbox) or allow_shell

    reg = ToolRegistry.empty()
    for t in builtin_tools():
        if cfg.tools.allowlist and t.name not in cfg.tools.allowlist:
            continue
        if t.name == "run_shell" and not allow_run_shell:
            continue
        reg.register(t)

    context = RunContext(
        run_id=run_id,
        profile=chosen_profile,
        cwd=tool_cwd,
        max_steps=max_steps or cfg.app.max_steps,
        debug=debug,
        timeout_s=cfg.tools.timeout_s,
        max_output_chars=cfg.tools.max_output_chars,
        sandbox=sandbox,
        allow_run_shell=allow_run_shell,
    )

    router = ModelRouter(ledger_db=ledger_db)
    policy_engine = PolicyEngine(cfg.policy, auto_approve=True)
    executor = ToolExecutor(registry=reg, ledger_db=ledger_db, policy_engine=policy_engine)

    async def _go() -> None:
        try:
            if engine == "native":
                from villager.core.agent_loop import run_agent_loop

                res = await run_agent_loop(
                    cfg=cfg,
                    context=context,
                    model_router=router,
                    tool_executor=executor,
                    user_task=task,
                )
            else:
                from villager.core.autogen_engine import run_autogen_group_chat

                res = await run_autogen_group_chat(
                    cfg=cfg,
                    context=context,
                    model_router=router,
                    tool_executor=executor,
                    user_task=task,
                )
        except Exception as e:  # noqa: BLE001
            end_run(ledger_db, run_id=run_id, ok=False, final_text=str(e), stats={"steps": 0})
            typer.secho(f"ERROR: {e}", fg=typer.colors.RED)
            typer.echo(f"\n[run_id: {run_id}]")
            raise typer.Exit(code=1) from e

        end_run(
            ledger_db, run_id=run_id, ok=res.ok, final_text=res.text, stats={"steps": res.steps}
        )
        typer.echo(res.text)
        typer.echo(f"\n[run_id: {run_id}]")

    asyncio.run(_go())


@app.command()
def run(
    task: str = _TASK_ARG,
    profile: str | None = _PROFILE_OPT,
    engine: str = _ENGINE_OPT,
    sandbox_dir: Path | None = _SANDBOX_DIR_OPT,
    allow_shell: bool = _ALLOW_SHELL_OPT,
    config: Path = _CONFIG_OPT,
    max_steps: int | None = _MAX_STEPS_OPT,
    debug: bool = _DEBUG_OPT,
) -> None:
    _run_impl(
        task=task,
        profile=profile,
        engine=engine,
        sandbox_dir=sandbox_dir,
        allow_shell=allow_shell,
        config=config,
        max_steps=max_steps,
        debug=debug,
    )


@app.command()
def demo(
    name: str = _DEMO_NAME_ARG,
    path: Path = _DEMO_PATH_OPT,
    profile: str | None = _PROFILE_OPT,
    engine: str = _ENGINE_OPT,
    sandbox_dir: Path | None = _SANDBOX_DIR_OPT,
    allow_shell: bool = _ALLOW_SHELL_OPT,
    config: Path = _CONFIG_OPT,
    max_steps: int | None = _MAX_STEPS_OPT,
    debug: bool = _DEBUG_OPT,
) -> None:
    from villager.modules.core_demo.prompts import summarize_folder_task

    if name != "summarize":
        raise typer.BadParameter(f"Unknown demo: {name}")

    task = summarize_folder_task(path)
    _run_impl(
        task=task,
        profile=profile,
        engine=engine,
        sandbox_dir=sandbox_dir,
        allow_shell=allow_shell,
        config=config,
        max_steps=max_steps,
        debug=debug,
    )


@app.command()
def tools(
    config: Path = _CONFIG_OPT,
) -> None:
    cfg = load_config(config)
    reg = ToolRegistry.empty()
    for t in builtin_tools():
        if cfg.tools.allowlist and t.name not in cfg.tools.allowlist:
            continue
        reg.register(t)

    for t in reg.list():
        typer.echo(f"{t.name}: {t.description}")


if __name__ == "__main__":
    app()
