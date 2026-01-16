# Agent Village (PoC) — Architecture + Build Plan

## Goal

Build a local-first “agent village” runtime with a **CLI interface** (`villager`),
**SQLite event ledger**, **tool registry**, and a **model router** that supports both:

- **Local models** (Ollama)
- **OpenAI-compatible servers** (OpenAI, LM Studio, LiteLLM/proxies, etc.)

This PoC should keep hooks for approvals/audit/replay because that becomes the
“Control Tower” backbone later.

## Locked decisions

- CLI-first; command name: `villager`
- Config: YAML (`agent-village/villager.yaml`)
- Ledger: SQLite, append-only events
- Models:
  - Local: Ollama
  - OpenAI-compatible HTTP (works with OpenAI, LM Studio, and many LiteLLM proxies)
- Safety posture: PoC; current dir is safe, but keep timeouts/output caps and never log secrets

## Non-goals (MVP)

- Web UI / Telegram bot
- Multi-tenant auth/RBAC
- Full RAG ingestion + pgvector
- Production sandboxing/network egress controls

---

## Layout

Implementation lives under `agent-village/`.

Recommended project structure:

```
agent-village/
  villager/
    core/
      agent_loop.py
      config.py
      context.py
      model_router.py
      ledger/
        db.py
        events.py
      tools/
        builtins.py
        executor.py
        registry.py
        schemas.py
      policy/
        engine.py
        rules.py
    interfaces/
      cli/
        main.py
        commands/
          runs.py
    modules/
      core_demo/
        workflow.py
  villager.yaml
  pyproject.toml
  .gitignore
```

Notes:
- Core should not import from CLI.
- Modules should be pluggable and not depend on CLI.

---

## CLI UX

MVP commands:

- `villager run "<task>" --profile <profile-name> [--engine native|autogen] [--max-steps N]`
- `villager tools`
- `villager runs list [--limit N]`
- `villager runs show <run_id>`

`run` should print the final answer and the `run_id` for later inspection.

---

## Configuration

YAML supports `${ENV_VAR}` interpolation.

Example (see `agent-village/villager.yaml`):

- `profiles.local`: Ollama `base_url` + `model`
- `profiles.lmstudio`: LM Studio OpenAI-compatible endpoint (no key required)
- `profiles.hosted`: OpenAI-compatible endpoint with `OPENAI_API_KEY`

---

## Core Contracts

### RunContext

Carry run-scoped settings:

- `run_id: str`
- `profile: str`
- `cwd: Path`
- `max_steps: int`
- `timeout_s: int`
- `max_output_chars: int`

### ModelRouter

Unifies chat completion calls across providers and records `model_called` events.

- Local (Ollama): POST `/api/chat`
- Hosted (OpenAI-compatible): POST `/chat/completions`

Normalize response:

- `text: str`
- `provider: str`
- `model: str`
- `usage: dict | None`

### Tool Registry + Executor

Tools are declarative (`ToolSpec`) and executed through `ToolExecutor`, which:

- logs `tool_called` and `tool_result`
- enforces timeouts/output caps

Built-in tools (PoC-friendly):

- `list_dir`
- `glob`
- `read_file`
- `write_file`
- `run_shell`

### Ledger (SQLite, append-only)

Tables:

- `runs(run_id, created_at, status, profile, input_text, cwd)`
- `events(event_id, run_id, ts, seq, type, payload_json)`

Event types:

- `run_started`
- `model_called`
- `tool_called`
- `tool_result`
- `run_ended`

The ledger unlocks: audit timeline, replay later, cost/tool analytics.

---

## Agent Loop (MVP)

Execution engines:

- `native`: single-agent loop using a strict JSON tool-call protocol
- `autogen` (optional): AutoGen-powered multi-agent round-robin team; the executor still uses the JSON tool-call protocol

Use a strict JSON tool-call protocol:

- Final:
  - `{ "type": "final", "text": "..." }`
- Tool call:
  - `{ "type": "tool_call", "tool": "read_file", "args": {"path": "..."} }`

Note: Some models (notably `gpt-oss` variants served via LM Studio) may wrap tool calls in an
extra envelope like:

- `<|channel|>... to=run_shell <|message|>{"cmd":[...]}`

Villager normalizes this into a standard `type=tool_call` internally.

Loop:

1. Ask model for one JSON object
2. If tool call: execute tool, append observation, continue
3. If final: finish
4. Stop at `max_steps`

---

## Implementation Order

1. YAML config loader + env interpolation
2. SQLite ledger init + append/query
3. Tool registry + built-ins + executor
4. Model router (Ollama + OpenAI-compatible)
5. Agent loop
6. CLI commands: run/tools/runs
7. Add unit tests (ledger first)

---

## Success Criteria

- `villager tools` prints available tools
- `villager run "list files" --profile local` logs tool calls + prints answer
- `villager runs show <run_id>` prints ordered timeline
- `villager run ... --profile hosted` works when `OPENAI_API_KEY` is set
