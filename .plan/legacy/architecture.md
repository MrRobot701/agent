# Architecture (WIP) — `village` Runtime

This document captures the *current* intended architecture and near-term plan.

## Goals

- Provide a **config-driven** multi-agent runtime (“village”) that can run different agent
  architectures (DAG / loop / fanout+merge) without code changes.
- Support **mixed model backends** (GPT/Claude/Gemini/local) via a single OpenAI-compatible gateway.
- Support **MCP tools over HTTP/SSE** with per-agent **skills** and **policy** enforcement.
- Keep a **SQLite** append-only run ledger for trace/audit/replay.
- Docker-first developer UX (LiteLLM Proxy + optional services), while keeping the Python runtime
  locally runnable.

## Non-goals (near term)

- Postgres ledger (tracked as a TODO; SQLite remains default).
- Production sandboxing / network egress enforcement beyond app-level checks.

## Components

### CLI (`village`)

- Primary entrypoint for the “village” runtime.
- Commands (initial):
  - `village run ...`
  - `village runs list/show`
  - `village tools list`
  - `village agents list`
  - `village up` (docker compose)

### Config (YAML)

Default example: `agent-village/configs/village.yaml`

A single config file defines:

- Model gateway (LiteLLM Proxy base URL)
- Model registry + routing
- Agent definitions (role, prompts, skills)
- Per-agent model selection:
  - `fixed` (pin a model)
  - `prefer` (fallback list)
  - `tier` (use global tier routing)
- Tool gateway (MCP servers + allowlist)
- Skills (bundles of tools + policies)
- Architectures (DAG/loop/cluster) and defaults

### Model Gateway

- All cloud model calls go through **LiteLLM Proxy** (OpenAI-compatible).
- Local models can be served via LM Studio (OpenAI-compatible) or through LiteLLM if configured.

### Tool Gateway (MCP over HTTP/SSE)

- Manages MCP server connections.
- Discovers tool schemas.
- Invokes tools.
- Enforces:
  - global allowlist
  - per-agent skill allowlist
  - policy gates (approval-required tools, etc.)

MVP: ship filesystem + http MCP servers.

### Orchestrator

Execution architectures:

- **DAG**: execute nodes once deps satisfied.
- **Loop**: iterate plan→execute→verify until stop condition.
- **Cluster**: bounded concurrency map phase + reduce phase.

MVP implementation can be `asyncio` (bounded semaphore) with a clean interface so we can add
LangGraph later without rewriting the whole runtime.

### Ledger (SQLite)

- Append-only events for every model/tool/policy decision.
- Enables: replay, audit trail, debugging.

TODO: add Postgres backend compatibility.

## Relationship to current PoC

- The existing `agent-village/` package (`villager`) remains the runnable PoC and provides a lot of
  the plumbing (ledger, model router, tool executor, sandboxing).
- The `village` runtime will likely reuse core pieces, but will add:
  - richer config models
  - MCP-over-HTTP/SSE tool gateway
  - per-agent model selection
  - DAG/loop/cluster orchestrators

## Next workflows

See `.status/global_status.md`.
