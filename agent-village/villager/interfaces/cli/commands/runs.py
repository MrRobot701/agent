from __future__ import annotations

import sys
from pathlib import Path

import typer

from villager.core.config import load_config
from villager.core.ledger.db import LedgerDB, init_db
from villager.core.ledger.events import get_events, list_runs

runs_app = typer.Typer(add_completion=False)


def _safe_console_text(text: str) -> str:
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    try:
        return text.encode(encoding, errors="replace").decode(encoding, errors="replace")
    except Exception:  # noqa: BLE001
        return text.encode("utf-8", errors="replace").decode("utf-8", errors="replace")


def _echo_safe(text: str) -> None:
    typer.echo(_safe_console_text(text))


_DEFAULT_CONFIG_PATH = Path("villager.yaml")

_LIMIT_OPT = typer.Option(20, "--limit", help="Max runs")
_CONFIG_OPT = typer.Option(_DEFAULT_CONFIG_PATH, "--config", help="Path to YAML config")
_RUN_ID_ARG = typer.Argument(..., help="Run ID")


@runs_app.command("list")
def list_cmd(
    limit: int = _LIMIT_OPT,
    config: Path = _CONFIG_OPT,
) -> None:
    cfg = load_config(config)
    db = LedgerDB(path=Path(cfg.app.sqlite_path))
    init_db(db)

    for r in list_runs(db, limit=limit):
        preview = (r["input_text"] or "")[:60]
        _echo_safe(f"{r['run_id']}  {r['created_at']}  {r['status']}  {r['profile']}  {preview}")


@runs_app.command("show")
def show_cmd(
    run_id: str = _RUN_ID_ARG,
    config: Path = _CONFIG_OPT,
) -> None:
    cfg = load_config(config)
    db = LedgerDB(path=Path(cfg.app.sqlite_path))
    init_db(db)

    events = get_events(db, run_id=run_id)
    for e in events:
        _echo_safe(f"{e.seq:04d}  {e.ts}  {e.type}")
        payload = e.payload
        if e.type == "model_called":
            provider = payload.get("provider")
            model = payload.get("model")
            temp = payload.get("temperature")
            _echo_safe(f"      {provider} {model} temp={temp}")
            _echo_safe(f"      resp: {str(payload.get('response_preview', ''))}")
        elif e.type in {"tool_called", "tool_result"}:
            _echo_safe(f"      {payload}")
        elif e.type == "run_ended":
            _echo_safe(
                f"      ok={payload.get('ok')} steps={payload.get('stats', {}).get('steps')}"
            )
        else:
            _echo_safe(f"      {payload}")
