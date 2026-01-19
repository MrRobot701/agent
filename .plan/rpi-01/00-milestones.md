# RPI-01 — Milestones (Phase 0)

This is the milestone checklist derived from `.plan/rpi-01/00-scope.md`.

Each milestone includes:
- Definition of Done (DoD)
- Validation commands
- (Optional) link to RPI cycle artifacts + commit SHA

## Milestones

### Already delivered (pre-scope work)

These are real capabilities already implemented in the repo (tracked for completeness).

- [x] M0: `village` runtime skeleton + rich config schema
  - DoD:
    - `VillageConfig` loads from YAML with env interpolation.
    - Schema covers `llm`, `mcp`, `skills`, `agents`, `architectures`, `policies`, `approvals`.
  - Validation:
    - `agent-village/.venv/Scripts/python -m pytest agent-village/tests/test_village_config.py`

- [x] M1: OpenAI-compatible model gateway + per-agent model selection
  - DoD:
    - Model calls go through OpenAI-compatible `/chat/completions`.
    - `fixed|prefer|tier` selection works and emits `model_selected` events.
  - Validation:
    - `agent-village/.venv/Scripts/python -m pytest agent-village/tests/test_village_model_selection.py`

- [x] M2: MCP HTTP/SSE tool gateway + per-agent tool allowlists
  - DoD:
    - MCP tools can be discovered and invoked over HTTP/SSE.
    - Tools are gated by global allowlist + per-agent skills.
    - Tool calls emit `tool_called` and `tool_result` events.
  - Validation:
    - `agent-village/.venv/Scripts/python -m pytest agent-village/tests/test_mcp_http_sse.py agent-village/tests/test_mcp_tool_gateway.py`

- [x] M3: Orchestrators (asyncio): DAG / Loop / Cluster
  - DoD:
    - DAG executes deps + concurrency; loop and cluster run end-to-end.
    - Orchestrators emit lifecycle events (`node_*`, `loop_*`, `cluster_*`).
  - Validation:
    - `agent-village/.venv/Scripts/python -m pytest agent-village/tests/test_village_dag_runner.py agent-village/tests/test_village_loop_runner.py agent-village/tests/test_village_cluster_runner.py`

- [x] M4: Local LiteLLM Proxy stack + demo configs
  - DoD:
    - Root `docker-compose.yml` runs LiteLLM proxy on `http://localhost:4000/v1`.
    - `village up` starts docker compose.
    - Demo configs exist and validate.
  - Validation:
    - `agent-village/.venv/Scripts/python -m pytest agent-village/tests/test_village_docker_compose.py`

### Remaining work (RPI-01 scope: realign to `.task/prompt-01.md`)

- [ ] M5: Add FastAPI control plane service
  - DoD:
    - FastAPI service exists under `agent-village/services/api/` (or equivalent) and can be started locally.
    - API supports: start run, list runs, show run timeline.
  - Validation:
    - Add tests (at least config + basic API endpoint smoke tests).

- [ ] M6: Add Postgres-backed run ledger (append-only)
  - DoD:
    - Postgres schema exists for runs + events (payload JSONB).
    - `village` (or API) can write events to Postgres.
    - SQLite can remain as dev fallback.
  - Validation:
    - Automated tests for event append + run query (can use dockerized Postgres or test container strategy).

- [ ] M7: Migrate orchestration to LangGraph (minimum: DAG + Loop)
  - DoD:
    - DAG and loop implementations use LangGraph.
    - Cluster can remain asyncio for MVP if needed, but should preserve the same event semantics.
  - Validation:
    - Update/extend existing orchestrator tests.

- [ ] M8: Enforce policies + interactive approvals in `village` tool execution
  - DoD:
    - Policy rules are evaluated before tool invocation.
    - Approval requests trigger an interactive CLI prompt and decision is recorded.
    - Ledger includes policy/approval events (`policy_triggered`, `approval_requested`, `approval_decided`).
  - Validation:
    - Tests that assert tool call blocked/allowed based on approval.

- [ ] M9: Implement prefer-list fallback on retryable HTTP/transport errors
  - DoD:
    - `prefer` mode attempts fallback models when the gateway errors in a retryable way.
    - Fallback decisions are visible in ledger (`model_selected` with updated `fallback_index`).
  - Validation:
    - Tests simulate HTTP/transport failure and confirm fallback selection.

- [ ] M10: `village runs list/show` backed by ledger (via API)
  - DoD:
    - `village runs list` and `village runs show <run_id>` are implemented and query via the control plane.
  - Validation:
    - CLI tests (Typer CliRunner) for expected output.

## Global validation

- `agent-village/.venv/Scripts/python -m ruff check agent-village`
- `agent-village/.venv/Scripts/python -m pytest`
