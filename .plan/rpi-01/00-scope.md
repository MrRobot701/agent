# RPI-01 — Scope (Phase 0)

This file is the Phase 0 (Scoping) artifact for **RPI-01**.

**Source of truth for requirements:**
- `.task/prompt-01.md` (original MVP spec: FastAPI + LangGraph + MCP + LiteLLM + Postgres ledger)
- `.task/prompt-02.md` (per-agent model selection + required behaviors)

## Objective

Realign the current repo implementation to the original `.task/prompt-01.md` target stack:

- **Control Plane:** FastAPI API for definitions + run lifecycle + run history queries
- **Data Plane:** orchestrator service that executes runs (DAG / loop / cluster)
- **Model Gateway:** LiteLLM Proxy (OpenAI-compatible) as the only model entrypoint
- **Tool Gateway:** MCP tools over HTTP/SSE with skills + policies + approvals
- **Run Ledger:** Postgres append-only events (SQLite can remain as a local/dev fallback)

This scope is explicitly written with awareness that a sizable asyncio-based `village` runtime already exists.
RPI-01 defines how we bridge from “working local CLI runtime” → “prompt-01 architecture”.

## Locked Decisions (from the Phase 0 checkpoint)

- **Approvals UX:** interactive CLI prompt (not auto-approve).
- **Model fallback:** retry/fallback only on HTTP/transport errors (timeouts, connection errors, non-2xx).
  - Not retryable: model output that violates our internal JSON protocol.
- **MCP server implementations:** out of scope (we consume external MCP servers; tests can mock).
- **Scope direction:** RPI-01 is aligned to `.task/prompt-01.md` stack (FastAPI + LangGraph + Postgres), even if
  it requires refactoring/re-homing existing code.

## Current State (Ground Truth Summary)

What exists today (high signal):

- Two CLIs (both Typer):
  - `villager` (original PoC runtime): built-in tools + SQLite ledger + optional AutoGen engine.
  - `village` (new config-driven runtime): DAG/loop/cluster orchestrators, OpenAI-compatible model gateway,
    MCP HTTP/SSE tool gateway, SQLite ledger events.
- Config schema for `village` (pydantic) already includes much of prompt-01/02:
  - model registry + tier routing + per-agent model selection `fixed|prefer|tier`
  - MCP server registry (by URL) + tool allowlist
  - skills (per-agent tool allowlists)
  - policies + approvals (parsed, but not enforced in `village` execution yet)
- Docker compose exists, but only for LiteLLM Proxy (no API service, no Postgres).

Key gaps vs `.task/prompt-01.md`:

- No FastAPI control plane service.
- No Postgres-backed run ledger.
- `village runs list/show` is stubbed.
- `village` policies/approvals are not enforced.
- “prefer list fallback on retryable error” is not implemented (prefer always picks index 0).
- LangGraph is not used (asyncio orchestrators exist instead).

## Target Architecture (RPI-01 End State)

### A) Control Plane (FastAPI)

A FastAPI app that provides:

- Run start endpoint: create a run + enqueue/execute a run
- Run history endpoints:
  - list runs
  - show run events timeline
- Inspection endpoints:
  - list configured tools
  - list configured agents and resolved model selection

Notes:
- MVP can run orchestrator in-process inside the API service, as long as the boundary from CLI to execution is HTTP.
- API should be responsible for assembling the execution graph, applying policies, and emitting ledger events.

### B) Data Plane (Orchestrator)

Orchestrator executes one run in one of three architectures:

- DAG (with at least one parallel fan-out stage)
- Loop (plan → execute → verify until pass/max)
- Cluster (fan-out/map → reduce with bounded concurrency)

Implementation intent:
- Use **LangGraph** where it genuinely simplifies correctness/structure (at minimum for DAG and loop).
- Keep the existing asyncio runners as a reference and/or fallback during migration.

### C) Model Gateway (LiteLLM Proxy)

All model calls go through an OpenAI-compatible base URL (LiteLLM Proxy), typically `http://localhost:4000/v1`.
Model selection requirements from `.task/prompt-02.md` are in-scope:

- `fixed|prefer|tier` selection modes
- selection precedence: node override > agent config > global tier routing
- ledger event for every decision (`MODEL_SELECTED`/`model_selected`)
- fallback behavior for `prefer` only on retryable HTTP/transport errors

### D) Tool Gateway (MCP)

- MCP tool invocation over HTTP/SSE.
- Enforce:
  - global tool allowlist
  - per-agent skill allowlists
  - policy interception (require approval / block)
- Emit ledger events for tool lifecycle + policy/approval lifecycle.

Explicitly out of scope: shipping MCP server implementations in this repo.

### E) Run Ledger (Postgres)

Implement an append-only Postgres ledger with at least:

- `runs` table
- `events` table with:
  - event id (uuid)
  - run id (uuid)
  - timestamp
  - type (string/enum)
  - actor (planner/coder/critic/tool/model/policy/system)
  - payload (jsonb)
  - optional parent_event_id

SQLite can remain supported for local development (but Postgres is the acceptance target for RPI-01).

### F) CLI UX

`village` remains the primary developer interface:

- `village up` starts docker compose stack (LiteLLM + Postgres + API)
- `village run ...` triggers a run via the API and streams output/events
- `village runs list/show` works via the API/ledger
- `village tools list`, `village agents list`

Approvals:
- CLI prompts on `APPROVAL_REQUESTED` events.
- CLI replies with approve/deny, posted back to API (or direct decision endpoint).

## Non-goals (RPI-01)

- Web UI
- Telegram integration
- Production-grade sandboxing / container security
- MCP server implementations shipped inside this repo
- Full RBAC / multi-tenant auth

## Milestone Derivation

Milestones and DoD are defined in `.plan/rpi-01/00-milestones.md`.
