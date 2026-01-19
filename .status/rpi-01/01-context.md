# RPI-01 / Context 01 — Milestone M5 (FastAPI Control Plane) — Ground Truth

Date: 2026-01-19

## User Request (in-scope)

Proceed with RPI Phase 1 (Context) for RPI-01, aligned to `.task/prompt-01.md`.

Interpreted target milestone: **M5: Add FastAPI control plane service** (from `.plan/rpi-01/00-milestones.md`).

## Scope Locks (from `.plan/rpi-01/00-scope.md`)

- Approvals UX: interactive CLI prompt (no auto-approve).
- Model fallback: retry only on HTTP/transport errors.
- MCP server implementations: out of scope (external MCP servers; tests can mock).
- RPI-01 direction: realign repo to prompt-01 stack (FastAPI + LangGraph + Postgres ledger).

## Repo Layout (current)

- Project workspace root: `C:\Users\Andrey\projects\agent`
- Implementation package root: `agent-village/`

Key observation:
- There is **no** `agent-village/services/` directory today; no FastAPI code present.
- The currently working “new runtime” is the **`village` CLI** (Typer) which executes orchestration locally.

## Relevant Files (absolute paths)

### `village` runtime (new, config-driven)

- `C:\Users\Andrey\projects\agent\agent-village\villager\interfaces\village_cli\main.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\config.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\agent_runner.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\model_gateway.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\model_selection.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\tool_gateway.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\mcp_http_sse.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\dag_runner.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\loop_runner.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\cluster_runner.py`

### Ledger (SQLite, shared)

- `C:\Users\Andrey\projects\agent\agent-village\villager\core\ledger\db.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\core\ledger\events.py`

### `villager` runtime (older PoC, useful reference)

- `C:\Users\Andrey\projects\agent\agent-village\villager\interfaces\cli\main.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\interfaces\cli\commands\runs.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\core\policy\engine.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\core\tools\executor.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\core\model_router.py`

### Config + local stack

- `C:\Users\Andrey\projects\agent\agent-village\pyproject.toml`
- `C:\Users\Andrey\projects\agent\agent-village\configs\village.yaml`
- `C:\Users\Andrey\projects\agent\docker-compose.yml` (LiteLLM Proxy only)
- `C:\Users\Andrey\projects\agent\litellm.config.yaml`

## Current Dependencies / Packaging

`agent-village/pyproject.toml`:

- Core deps: `typer`, `PyYAML`, `httpx`, `pydantic`
- **No** `fastapi` / `uvicorn` / database libs in dependencies today.
- CLI entrypoints:
  - `villager = villager.interfaces.cli.main:app`
  - `village = villager.interfaces.village_cli.main:app`

## Ground Truth: How `village run` works today (local execution)

`agent-village/villager/interfaces/village_cli/main.py`:

- Loads YAML config via `load_village_config`.
- Creates a SQLite ledger at `.villager/ledger.sqlite3` (relative to current working dir).
- Creates a run row + initial `run_started` event via `create_run(...)`.
- Builds a `RunContext` (includes `cwd`, `max_steps`, timeouts, sandbox flags).
- Instantiates:
  - `McpToolGateway(cfg=cfg)`
  - `OpenAiCompatModelGateway(base_url=cfg.llm.gateway.base_url, api_key_env=...)`
- Executes architecture locally:
  - `run_loop(...)` OR `run_cluster(...)` OR `run_dag(...)`
- Calls `end_run(...)` which appends `run_ended` and updates `runs.status`.

Key snippet (shape, not exact line numbers):

```py
ledger_db = LedgerDB(path=Path(".villager") / "ledger.sqlite3")
init_db(ledger_db)
run_id = create_run(ledger_db, input_text=task, profile="village", cwd=str(Path.cwd()))

context = RunContext(...)

tool_gateway = McpToolGateway(cfg=cfg, timeout_s=context.timeout_s)
model_gateway = OpenAiCompatModelGateway(...)

# choose arch and call run_loop/run_cluster/run_dag
# ...
end_run(ledger_db, run_id=run_id, ok=..., final_text=..., stats={...})
```

Implication for M5 (FastAPI control plane):
- Today, the CLI performs orchestration + ledger writes **in-process**.
- A FastAPI control plane milestone requires moving “run lifecycle” behind an HTTP boundary:
  - CLI → API (HTTP)
  - API → orchestrator + ledger

## Ground Truth: Ledger schema today (SQLite)

`agent-village/villager/core/ledger/db.py` defines SQLite schema:

- `runs(run_id TEXT PRIMARY KEY, created_at TEXT, status TEXT, profile TEXT, input_text TEXT, cwd TEXT)`
- `events(event_id INTEGER PK AUTOINCREMENT, run_id TEXT, ts TEXT, seq INTEGER, type TEXT, payload_json TEXT)`

`agent-village/villager/core/ledger/events.py` provides:

- `create_run(...) -> run_id` (uuid hex string)
  - inserts into `runs`
  - appends event `run_started`
- `append_event(...) -> seq`
  - calculates next seq with `MAX(seq)+1` per run
  - inserts into `events`
- `end_run(...)`
  - appends event `run_ended`
  - updates `runs.status` to `completed|failed`
- Query helpers:
  - `get_events(run_id) -> list[Event]`
  - `list_runs(limit) -> list[dict]`

Implication for prompt-01 Postgres ledger:
- Current event records are missing:
  - event UUID
  - actor field
  - parent_event_id
  - JSONB storage (SQLite stores JSON as TEXT)

## Ground Truth: Orchestration (asyncio-based)

### DAG
`agent-village/villager/village/dag_runner.py`:

- Validates DAG node ids + deps.
- Executes nodes when deps satisfied, bounded by an `asyncio.Semaphore(concurrency)`.
- Emits ledger events:
  - `node_started {node_id, agent, deps}`
  - `node_completed {node_id, agent, ok, output_preview|error}`

### Loop
`agent-village/villager/village/loop_runner.py`:

- Requires agents named `planner`, `coder`, `critic`.
- Emits:
  - `loop_started`
  - `loop_iter_started`
  - `loop_iter_completed`
  - `loop_completed`

### Cluster
`agent-village/villager/village/cluster_runner.py`:

- Planner produces subtasks; map phase runs in parallel; reduce merges.
- Emits:
  - `cluster_started`
  - `cluster_plan_completed`
  - `cluster_map_started`, `cluster_map_item_started`, `cluster_map_item_completed`, `cluster_map_completed`
  - `cluster_reduce_started`, `cluster_reduce_completed`
  - `cluster_completed`

Implication for LangGraph milestone:
- There is already a clear event vocabulary and node lifecycle expectations.
- Any LangGraph migration should preserve the same event semantics.

## Ground Truth: Agent execution protocol (strict JSON)

`agent-village/villager/village/agent_runner.py`:

- Builds a system prompt that embeds the strict JSON protocol (reused from `villager.core.agent_loop._TOOL_PROTOCOL`).
- Expects responses to be exactly one JSON object:
  - `{ "type": "final", "text": "..." }`
  - `{ "type": "tool_call", "tool": "...", "args": { ... } }`
- On tool call, it invokes MCP tool gateway and feeds tool result back as a “Tool result:\n...” message.

Important: JSON protocol violations are currently handled by asking the model to re-output valid JSON.
Per scope lock, these violations are **not** retryable model errors for fallback.

## Ground Truth: Model selection (per-agent)

`agent-village/villager/village/model_selection.py`:

- `select_model_for_agent(cfg, agent, task_type)` supports:
  - `fixed`: uses `agent.llm.model`
  - `prefer`: validates list, chooses **first** model (`models[0]`) (no fallback today)
  - `tier`: uses `cfg.llm.routing.defaults[agent.llm.tier_role]` and picks first model matching tier
    - optional `task_type` overrides via `cfg.llm.routing.overrides`
- Records `model_selected` event via `append_model_selected_event(...)`.

Gaps vs `.task/prompt-02.md`:
- Prefer fallback on retryable errors is not implemented.
- No node-level llm override support in DAG nodes today.

## Ground Truth: Model gateway

`agent-village/villager/village/model_gateway.py`:

- Calls `{base_url}/chat/completions` using `httpx.AsyncClient`.
- Adds bearer token from `cfg.llm.gateway.api_key_env` if set.
- Emits `model_called` event including:
  - agent, node_id, model, temperature, max_tokens
  - messages_digest preview
  - usage (if present)
  - response_preview

Error behavior:
- On any request exception, raises `ModelGatewayError(str(e))`.
- There is no structured classification of retryable vs non-retryable errors yet.

## Ground Truth: Tool gateway (MCP over HTTP/SSE)

`agent-village/villager/village/tool_gateway.py` + `mcp_http_sse.py`:

- Discovery:
  - uses MCP `tools/list` over SSE session
  - caches discovered tools in `_tool_index`
- Invocation:
  - enforces per-agent skill allowlist (intersection with global allowlist)
  - emits `tool_called` and `tool_result` events

Notably missing for RPI-01 scope:
- Policy/approval enforcement is not implemented for `village` tool calls.
  - `VillageConfig` has `policies` and `approvals` fields but `McpToolGateway.call_tool(...)` does not consult them.

Reference implementation exists in the older PoC:
- `agent-village/villager/core/tools/executor.py` emits:
  - `policy_decision`
  - `approval_requested`
  - `approval_decided`

…but that logic is tied to built-in tools, not MCP.

## Ground Truth: Docker compose today

`C:\Users\Andrey\projects\agent\docker-compose.yml`:

- Only runs LiteLLM proxy (`services.litellm`) exposing port `4000:4000`.
- No Postgres, no API service.

## Tests (current coverage relevant to M5)

There are tests confirming current `village` runtime pieces:

- Config parse: `agent-village/tests/test_village_config.py`
- CLI structure: `agent-village/tests/test_village_cli.py`
- Orchestrators: `agent-village/tests/test_village_dag_runner.py`, `test_village_loop_runner.py`, `test_village_cluster_runner.py`
- MCP client/gateway: `agent-village/tests/test_mcp_http_sse.py`, `test_mcp_tool_gateway.py`
- Model selection: `agent-village/tests/test_village_model_selection.py`
- Docker compose YAML shape: `agent-village/tests/test_village_docker_compose.py`

There are **no** tests for FastAPI (no FastAPI implementation exists).

## Summary: Ground Truth Answer to “Where are we for M5?”

- Today: `village` is a local CLI that executes orchestration and writes SQLite ledger events directly.
- Missing: any FastAPI control plane / HTTP boundary.
- Dependencies: FastAPI/uvicorn are not installed/configured.
- Closest reusable primitives for an API:
  - orchestrators (`villager/village/*_runner.py`)
  - ledger append/query helpers (`villager/core/ledger/events.py`)
  - model/tool gateways and selection

This context should be used as the single source of truth for Phase 2 (Plan).
