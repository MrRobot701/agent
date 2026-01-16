# Agent Village Workspace

This repository is a working workspace for **Agent Village**.

- The current runnable PoC lives in `agent-village/` (Python package: `villager`).
- Tasks for the coding agent live in `.task/`.
- Ongoing architecture notes live in `.plan/`.
- Session-friendly progress logs live in `.status/`.

## Current state

The `villager` PoC already provides:

- OpenAI-compatible model support (LM Studio, OpenAI) and Ollama routing
- A strict JSON tool-call protocol
- Built-in tools (`list_dir`, `glob`, `read_file`, `write_file`, `run_shell`)
- A SQLite run ledger (append-only events)
- Optional AutoGen multi-agent engine (`--engine autogen`)
- Application-level sandboxing for file tools (`--sandbox-dir`, `--allow-shell`)

See `agent-village/README.md` for exact commands.

## Direction (next milestones)

We are evolving this into a **config-driven multi-agent “village” runtime** with:

- Rich YAML config (agents, skills, tools, policies)
- Switchable/mixed LLM backends via LiteLLM Proxy (OpenAI-compatible)
- MCP tool gateway over HTTP/SSE (filesystem + http tools)
- Multiple execution architectures (DAG / loop / cluster fanout+merge)

The new top-level CLI for this runtime is `village` (in progress).

- After installing `agent-village/` editable:
  - `village --help`
  - `village agents list --config agent-village/configs/village.yaml`
  - `village tools list --config agent-village/configs/village.yaml`
  - `village run "hello" --arch dag --config agent-village/configs/village.yaml`

Note: `village run` currently expects an OpenAI-compatible model gateway at `llm.gateway.base_url`
(e.g. LiteLLM Proxy). If it isn’t running yet, the command will fail.

- Example config: `agent-village/configs/village.yaml`
- Architectural plan: `.plan/architecture.md`
- Progress log: `.status/global_status.md`
