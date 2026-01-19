# RPI-01 / Plan 01 — Milestone M5 (FastAPI Control Plane)

Date: 2026-01-19

## Goal

Implement a **FastAPI control plane** service that exposes a minimal HTTP API for the `village` runtime:

- Start a run (create run + execute architecture)
- List runs
- Show a run event timeline

This is Milestone **M5** from `.plan/rpi-01/00-milestones.md` and must align with `.plan/rpi-01/00-scope.md`.

## Constraints / Scope Locks

- Approvals UX is interactive CLI prompt (but approvals enforcement is a later milestone; do not implement approvals here unless required by this milestone plan).
- Model fallback/retry applies only to HTTP/transport errors (later milestone).
- MCP server implementations are out of scope.
- Preserve current `village` behavior where possible; M5 introduces an **HTTP boundary** but does not yet require the CLI to call the API (that is M10).

## High-level Design

### API surface (MVP)

Expose these endpoints:

1) `GET /health`
- Returns `{ "ok": true }`

2) `POST /runs`
- Request: `{ "task": "...", "arch": "dag|loop|cluster", "config_path": "..." }`
- Response: `{ "run_id": "...", "ok": true|false, "final_text": "...", "stats": { ... } }`

3) `GET /runs?limit=20`
- Returns list of recent runs from the ledger.

4) `GET /runs/{run_id}/events`
- Returns ordered event timeline (seq/ts/type/payload) from the ledger.

Notes:
- Use SQLite ledger for this milestone (Postgres ledger is M6).
- Keep run execution synchronous for MVP (request blocks until run completes). The API response includes `run_id` either way.

### Testability / dependency injection

Implement the API as an app factory so tests can run without network or LLMs:

- Provide `create_app(...) -> FastAPI` with injectable:
  - `ledger_path` (so tests can use `tmp_path`)
  - `run_executor` callable (so tests can bypass actual model/tool calls)

## Exact Changes

### 1) Add runtime dependencies

Modify:
- `agent-village/pyproject.toml`

Add to `[project].dependencies`:
- `fastapi` (runtime)
- `uvicorn` (runtime; for local start)

(Keep versions loose unless repo policy requires pinning.)

### 2) Add FastAPI service package

Create new package directories/files:

- `agent-village/villager/services/__init__.py`
- `agent-village/villager/services/api/__init__.py`
- `agent-village/villager/services/api/schemas.py`
- `agent-village/villager/services/api/runner.py`
- `agent-village/villager/services/api/app.py`
- `agent-village/villager/services/api/main.py`

#### `schemas.py` (pydantic request/response models)

Pseudo-signatures:

```py
from pydantic import BaseModel
from typing import Any, Literal

class RunStartRequest(BaseModel):
    task: str
    arch: Literal["dag", "loop", "cluster"] = "dag"
    config_path: str
    debug: bool = False

class RunStartResponse(BaseModel):
    run_id: str
    ok: bool
    final_text: str
    stats: dict[str, Any]

class RunItem(BaseModel):
    run_id: str
    created_at: str
    status: str
    profile: str
    input_text: str

class EventItem(BaseModel):
    ts: str
    seq: int
    type: str
    payload: dict[str, Any]

class HealthResponse(BaseModel):
    ok: bool = True
```

#### `runner.py` (reusable run execution function)

This module should encapsulate “do what `village run` currently does” but as an awaitable.

Pseudo-signature:

```py
from typing import Any, Awaitable, Callable

RunExecutor = Callable[[...], Awaitable[tuple[bool, str, dict[str, Any]]]]

async def execute_run(
    *,
    cfg_path: Path,
    task: str,
    arch: Literal["dag", "loop", "cluster"],
    ledger_db: LedgerDB,
    run_id: str,
    debug: bool,
) -> tuple[bool, str, dict[str, Any]]:
    ...
```

Implementation notes:
- Load config via `villager.village.config.load_village_config`.
- Create `RunContext` similar to `villager.interfaces.village_cli.main.run`.
- Instantiate:
  - `McpToolGateway(cfg=cfg, timeout_s=context.timeout_s)`
  - `OpenAiCompatModelGateway(...)`
- Call `run_loop`/`run_cluster`/`run_dag`.
- Return `(ok, final_text, stats)`.

#### `app.py` (FastAPI app factory)

Pseudo-signature:

```py
def create_app(
    *,
    ledger_path: Path | None = None,
    run_executor: RunExecutor | None = None,
) -> FastAPI:
    ...

app = create_app()
```

Endpoint behavior:
- Resolve ledger path:
  - default: `.villager/ledger.sqlite3` relative to process CWD
- Initialize ledger tables: `init_db(LedgerDB(path=...))`.
- `POST /runs`:
  - `create_run(...)` with `profile="api"` (or `"village"`; choose one and keep consistent).
  - `await run_executor(...)` (default: `execute_run` from `runner.py`).
  - Always call `end_run(...)`.
  - Return `RunStartResponse` (do not raise 500; encode failure as `ok=false` so CLI can display error while still returning a `run_id`).
- `GET /runs`:
  - call `list_runs(db, limit=...)` and map to `RunItem`.
- `GET /runs/{run_id}/events`:
  - call `get_events(db, run_id=...)` and map to `EventItem`.

#### `main.py` (local runnable entry)

Provide a simple `__main__` entrypoint for local dev:

```py
if __name__ == "__main__":
    uvicorn.run("villager.services.api.app:app", host="127.0.0.1", port=8000, reload=False)
```

## Tests

Add:
- `agent-village/tests/test_control_plane_api.py`

Test strategy (no network):

- Use `create_app(ledger_path=tmp_path/"ledger.sqlite3", run_executor=fake_executor)`.
- `fake_executor` should return `(True, "hello", {"arch": "dag"})`.
- Assertions:
  - `GET /health` returns ok.
  - `POST /runs` returns `ok=true` and a `run_id`.
  - `GET /runs` includes the created `run_id` with status `completed`.
  - `GET /runs/{run_id}/events` includes at least `run_started` and `run_ended`.

## Verification

1) Install deps (if needed):
- `agent-village/.venv/Scripts/python -m pip install -e agent-village[dev]`

2) Run tests:
- `agent-village/.venv/Scripts/python -m pytest`

3) Run lint:
- `agent-village/.venv/Scripts/python -m ruff check agent-village`

4) (Optional) Manual smoke:
- Start API: `agent-village/.venv/Scripts/python -m villager.services.api.main`
- Call health: `curl http://127.0.0.1:8000/health`

## Deliverable Artifact

At the end of implementation, create:
- `.status/rpi-01/01-result.md`
  - Summary
  - Test output
  - Deviations (if any)
  - `## Commit Message` section
