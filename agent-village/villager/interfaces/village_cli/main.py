from __future__ import annotations

from pathlib import Path

import typer

from villager.village.config import VillageConfig, load_village_config
from villager.village.model_selection import ModelSelectionError, select_model_for_agent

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
    _ = (compose_file, detach)
    _not_implemented("village up")


@app.command()
def run(
    task: str = _TASK_ARG,
    config: Path = _CONFIG_OPT,
    arch: str = _ARCH_OPT,
    sandbox_dir: Path | None = _SANDBOX_DIR_OPT,
    allow_shell: bool = _ALLOW_SHELL_OPT,
    debug: bool = _DEBUG_OPT,
) -> None:
    _ = (task, config, arch, sandbox_dir, allow_shell, debug)
    _not_implemented("village run")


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
