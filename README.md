# Agent Village Workspace

This repository is a workspace for **Agent Village** — a CLI-first, local-friendly multi-agent runtime with an append-only run ledger, configurable agents/models/tools, and multiple execution architectures.

The code lives in `agent-village/`.

## What’s in here

There are **two CLIs**:

- `villager` — the original PoC runtime (single-agent tool loop + optional AutoGen engine). Uses built-in tools.
- `village` — the new config-driven runtime (DAG / loop / cluster), using:
  - an OpenAI-compatible model gateway (LiteLLM Proxy, LM Studio, OpenAI, etc.)
  - an MCP tool gateway over HTTP/SSE (optional; not required for the demo configs)

Workspace support directories:

- `.task/` — active tickets (source of truth)
- `.plan/` — RPI scope artifacts (Phase 0), partitioned by `rpi-XX/` (and archived in `legacy/`)
- `.status/` — RPI cycle artifacts (Context/Plan/Result), partitioned by `rpi-XX/` (and archived in `legacy/`)

## Current milestones

Project progress is tracked in `.plan/rpi-01/00-milestones.md`.

As of now:

- `village run` supports `--arch dag`, `--arch loop`, and `--arch cluster`.
- `village up` starts a local LiteLLM Proxy stack via docker compose.
- Postgres ledger backend is still TODO (SQLite is default).

## Tech stack (current)

Core runtime:

- Python 3.10+ (this repo is developed with Python 3.10.11)
- CLI: Typer
- Config: YAML + pydantic (`agent-village/villager/village/config.py`)
- Orchestration: `asyncio` (bounded concurrency)
- Model gateway: OpenAI-compatible `/chat/completions` client (`agent-village/villager/village/model_gateway.py`)
- Tool gateway: MCP over HTTP/SSE (`agent-village/villager/village/mcp_http_sse.py`, `agent-village/villager/village/tool_gateway.py`)
- Ledger: SQLite append-only events (`agent-village/villager/core/ledger/*`)

Local model gateway (optional):

- LiteLLM Proxy via docker compose (`docker-compose.yml`, `litellm.config.yaml`)

## Quickstart

### 1) Setup Python environment

From the repo root:

- Create venv (Windows): `python -m venv agent-village/.venv`
- Install editable:
  - `agent-village/.venv/Scripts/python -m pip install -e agent-village`

Run tests:

- `agent-village/.venv/Scripts/python -m pytest`
- `agent-village/.venv/Scripts/python -m ruff check agent-village`

### 2) Start a model gateway (LiteLLM Proxy)

`village` expects an OpenAI-compatible base URL (typically ending in `/v1`).

To run LiteLLM locally:

- Set env vars (recommended):
  - `LITELLM_MASTER_KEY` (used by `agent-village/configs/*.yaml` via `llm.gateway.api_key_env`)
  - `OPENAI_API_KEY` (needed if the LiteLLM config routes to OpenAI)

Then start the stack from repo root:

- `village up`

By default this runs docker compose using `docker-compose.yml`.

If you want to run it manually:

- `docker compose up -d`

### 3) Run the demo configs

These demo configs do **not** require MCP servers (they set `mcp: {}`), so they are the easiest way to validate the end-to-end flow.

- DAG demo:
  - `village run "Summarize this repo" --arch dag --config agent-village/configs/examples/dag_demo.yaml`
- Loop demo:
  - `village run "Draft a short email asking for a meeting" --arch loop --config agent-village/configs/examples/loop_demo.yaml`
- Cluster demo:
  - `village run "Generate 10 feature ideas for a notes app" --arch cluster --config agent-village/configs/examples/cluster_demo.yaml`

`village run` prints the final text and a `[run_id: ...]`. The ledger is stored at `.villager/ledger.sqlite3` in the current working directory.

## `village` runtime

### Commands

- `village up` — starts docker compose (LiteLLM proxy stack)
  - Options:
    - `--compose-file docker-compose.yml`
    - `--detach/--no-detach`
- `village run <task>` — runs a task using a configured architecture
  - Options:
    - `--arch dag|loop|cluster`
    - `--config agent-village/configs/village.yaml`
- `village tools list` — prints configured tool allowlist (from config)
- `village agents list` — prints configured agents and resolved model selection

Not yet implemented (stubs exist):

- `village runs list`
- `village runs show <run_id>`

### Architectures

All architectures rely on agents defined in config and use a strict JSON contract internally:

- Final output must be JSON: `{ "type": "final", "text": "..." }`
- Tool calls must be JSON: `{ "type": "tool_call", "tool": "...", "args": { ... } }`

Architectures:

- **DAG** (`--arch dag`)
  - Runs a fixed demo DAG (plan → fanout → merge) using `run_dag(...)`.
  - Emits ledger events: `node_started`, `node_completed`.
- **Loop** (`--arch loop`)
  - Runs plan → build → verify until the critic returns `PASS` or `max_iters` is reached.
  - Requires agents named: `planner`, `coder`, `critic`.
  - Emits ledger events: `loop_started`, `loop_iter_started`, `loop_iter_completed`, `loop_completed`.
- **Cluster** (`--arch cluster`)
  - Planner generates subtasks, map agent executes them with bounded concurrency, reduce agent merges.
  - Requires:
    - an agent named `planner`
    - preset fields: `map_agent`, `reduce_agent`
  - Emits ledger events: `cluster_*` lifecycle events.

### Config overview (`VillageConfig`)

Main config file(s):

- Primary example: `agent-village/configs/village.yaml`
- Runnable demos: `agent-village/configs/examples/*.yaml`

High-level sections:

- `llm.gateway`
  - `base_url`: OpenAI-compatible root, typically `http://localhost:4000/v1`
  - `api_key_env`: name of env var containing the bearer token
- `llm.models`: named models (with optional tiers)
- `agents`: per-agent model selection and optional system prompts
  - supported per-agent selection modes:
    - `fixed` (pin a model)
    - `prefer` (ordered fallback list)
    - `tier` (select by tier role)
- `architectures.presets`: `dag`, `loop`, `cluster` settings
- `mcp`: MCP server registry + tool allowlist (optional)
- `skills`: bundles of tools assigned to agents (for tool gating)

Notes / current limitations:

- Policies/approvals are parsed in config, but the `village` MCP gateway currently enforces allowlists/skills only.
- MCP server implementations are not shipped in this repo yet; tests mock them.

## `villager` PoC

The original PoC CLI (`villager`) still exists and is useful for:

- built-in tools (`list_dir`, `glob`, `read_file`, `write_file`, `run_shell`)
- sandboxing (`--sandbox-dir`, `--allow-shell`)
- optional AutoGen engine (`--engine autogen`)

See `agent-village/README.md` for PoC-specific usage and profiles.

## Ledger / Observability

Both runtimes use an append-only SQLite ledger:

- DB path: `.villager/ledger.sqlite3` (relative to where you run the CLI)
- Tables:
  - `runs`
  - `events`

Every model call and tool call records a structured event.

## RPI workflow (how work is tracked)

This repo uses the Persistent RPI (Research / Plan / Implement) workflow:

- Framework doc: `RPI_FRAMEWORK.md`
- Scope artifacts (Phase 0):
  - `.plan/rpi-XX/00-scope.md`
  - `.plan/rpi-XX/00-milestones.md`
- Cycle artifacts (per milestone):
  - `.status/rpi-XX/NN-context.md`
  - `.status/rpi-XX/NN-plan.md`
  - `.status/rpi-XX/NN-result.md`
- Legacy artifacts are archived under `.plan/legacy/` and `.status/legacy/`.

There is also an automation helper:

- `agent-village/scripts/rpi.py` (drives the RPI phases for the original `villager` runtime)

## Contributing / Development

- Format: `agent-village/.venv/Scripts/python -m ruff format agent-village`
- Lint: `agent-village/.venv/Scripts/python -m ruff check agent-village`
- Tests: `agent-village/.venv/Scripts/python -m pytest`

## Safety / Security notes

- This is a PoC and not a hardened sandbox.
- Do not commit secrets. LiteLLM/OpenAI keys must come from env vars.
- MCP servers should enforce their own filesystem/network safety; `village` currently assumes the server is trusted.
