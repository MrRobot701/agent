"""FastAPI control plane application factory."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, Query

from villager.core.ledger.db import LedgerDB, init_db
from villager.core.ledger.events import create_run, end_run, get_events, list_runs
from villager.services.api.runner import execute_run
from villager.services.api.schemas import (
    EventItem,
    HealthResponse,
    RunItem,
    RunStartRequest,
    RunStartResponse,
)

# Type alias for a run executor callable (for dependency injection in tests).
RunExecutor = Callable[
    [Path, str, Literal["dag", "loop", "cluster"], LedgerDB, str, bool],
    Awaitable[tuple[bool, str, dict[str, Any]]],
]


def create_app(
    *,
    ledger_path: Path | None = None,
    run_executor: RunExecutor | None = None,
) -> FastAPI:
    """Create and configure the FastAPI control plane application.

    Args:
        ledger_path: Path to the SQLite ledger database. Defaults to
            `.villager/ledger.sqlite3` relative to the current working directory.
        run_executor: Optional callable to execute runs. If not provided, the
            default `execute_run` function is used. This parameter allows tests
            to inject a fake executor.

    Returns:
        A configured FastAPI application instance.
    """
    if ledger_path is None:
        ledger_path = Path(".villager") / "ledger.sqlite3"

    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    ledger_db = LedgerDB(path=ledger_path)
    init_db(ledger_db)

    executor = run_executor or _default_executor

    api = FastAPI(title="Village Control Plane", version="0.1.0")

    @api.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        """Health check endpoint."""
        return HealthResponse(ok=True)

    @api.post("/runs", response_model=RunStartResponse)
    async def start_run(req: RunStartRequest) -> RunStartResponse:
        """Start a new run.

        Creates a run record, executes the architecture, and returns the result.
        The request blocks until the run completes.
        """
        run_id = create_run(
            ledger_db,
            input_text=req.task,
            profile="api",
            cwd=str(Path.cwd()),
        )

        try:
            ok, final_text, stats = await executor(
                Path(req.config_path),
                req.task,
                req.arch,
                ledger_db,
                run_id,
                req.debug,
            )
        except Exception as e:  # noqa: BLE001
            # Record failure and return ok=false (not HTTP 500).
            end_run(
                ledger_db,
                run_id=run_id,
                ok=False,
                final_text=str(e),
                stats={"arch": req.arch, "error": str(e)},
            )
            return RunStartResponse(
                run_id=run_id,
                ok=False,
                final_text=str(e),
                stats={"arch": req.arch, "error": str(e)},
            )

        end_run(
            ledger_db,
            run_id=run_id,
            ok=ok,
            final_text=final_text,
            stats=stats,
        )

        return RunStartResponse(
            run_id=run_id,
            ok=ok,
            final_text=final_text,
            stats=stats,
        )

    @api.get("/runs", response_model=list[RunItem])
    async def list_runs_endpoint(limit: int = Query(default=20, ge=1, le=100)) -> list[RunItem]:
        """List recent runs from the ledger."""
        rows = list_runs(ledger_db, limit=limit)
        return [
            RunItem(
                run_id=row["run_id"],
                created_at=row["created_at"],
                status=row["status"],
                profile=row["profile"],
                input_text=row["input_text"],
            )
            for row in rows
        ]

    @api.get("/runs/{run_id}/events", response_model=list[EventItem])
    async def get_run_events(run_id: str) -> list[EventItem]:
        """Get the event timeline for a specific run."""
        events = get_events(ledger_db, run_id=run_id)
        if not events:
            # Could be a non-existent run; return empty list or 404.
            # Per plan, we return empty list (caller can check run existence separately).
            pass
        return [
            EventItem(
                ts=ev.ts,
                seq=ev.seq,
                type=ev.type,
                payload=ev.payload,
            )
            for ev in events
        ]

    return api


async def _default_executor(
    cfg_path: Path,
    task: str,
    arch: Literal["dag", "loop", "cluster"],
    ledger_db: LedgerDB,
    run_id: str,
    debug: bool,
) -> tuple[bool, str, dict[str, Any]]:
    """Default run executor that calls the actual execute_run function."""
    return await execute_run(
        cfg_path=cfg_path,
        task=task,
        arch=arch,
        ledger_db=ledger_db,
        run_id=run_id,
        debug=debug,
    )


# Default app instance for running with uvicorn.
app = create_app()
