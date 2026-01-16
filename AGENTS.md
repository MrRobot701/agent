# AGENTS.md — Agent Village PoC

This repository is currently a PoC workspace. The actual code lives in `agent-village/`.
Follow these instructions when making changes.

## Where to Work

- Project root: `agent-village/`
- Runtime state (do not commit): `agent-village/.villager/`
- Virtual environment: `agent-village/.venv/`

## Setup

- Python: 3.10+ (current environment is 3.10.11)
- Create venv (already created): `python -m venv agent-village/.venv`
- Install package editable:
  - `agent-village/.venv/Scripts/python -m pip install -e agent-village`

If you later switch to `uv`, update these instructions.

## Run / Build

- CLI help:
  - `agent-village/.venv/Scripts/python -m villager --help`
  - After install: `villager --help`

## Lint / Format

If dev deps installed:
- Format:
  - `agent-village/.venv/Scripts/python -m ruff format agent-village`
- Lint:
  - `agent-village/.venv/Scripts/python -m ruff check agent-village`
  - Fix:
    - `agent-village/.venv/Scripts/python -m ruff check agent-village --fix`

## Tests

If tests exist and pytest installed:
- Run all:
  - `agent-village/.venv/Scripts/python -m pytest`
- Run one file:
  - `agent-village/.venv/Scripts/python -m pytest tests/test_ledger.py`
- Run one test:
  - `agent-village/.venv/Scripts/python -m pytest tests/test_ledger.py::test_append_event`
- Keyword filter:
  - `agent-village/.venv/Scripts/python -m pytest -k ledger`

## CLI Usage

- List tools:
  - `villager tools`
- Run a task (Ollama/local):
  - `villager run "summarize this folder" --profile local`
- Run a task (LM Studio / OpenAI-compatible local server):
  - `villager run "summarize this folder" --profile lmstudio`
- Run a task (sandboxed file access):
  - `villager run "summarize this folder" --profile lmstudio --sandbox-dir .villager/sandbox`
  - Shell is disabled by default; add `--allow-shell` to enable it (unsafe)
- Run a task (AutoGen multi-agent engine, optional):
  - Install extra: `agent-village/.venv/Scripts/python -m pip install -e "agent-village[autogen]"`
  - Then: `villager run "summarize this folder" --profile lmstudio --engine autogen`
- Run a task (hosted OpenAI):
  - Set `OPENAI_API_KEY`, then:
  - `villager run "summarize this folder" --profile hosted`

- Inspect runs:
  - `villager runs list`
  - `villager runs show <run_id>`

## Configuration

- Config file: `agent-village/villager.yaml`
- Profiles:
  - `local`: Ollama via `base_url` + `model`
  - `lmstudio`: OpenAI-compatible endpoint (LM Studio) via `base_url` + `model`
  - `hosted`: OpenAI-compatible endpoint (OpenAI) via `base_url` + `model`

Env interpolation:
- Strings like `${OPENAI_API_KEY}` are expanded from environment variables.

## Code Style

- Formatting: `ruff format` (line length 100)
- Imports: prefer stdlib / third-party / local grouping; no star imports.
- Typing:
  - Add type hints for all non-trivial functions.
  - Prefer dataclasses/pydantic models for structured data.
- Naming:
  - `snake_case` for functions/vars/modules
  - `PascalCase` for classes
- Errors:
  - Don’t swallow exceptions.
  - For tool execution, prefer structured errors (`ok`, `error`) over raising.
- Logging:
  - CLI prints user-facing output.
  - Never print or log secrets (API keys, env dumps).

## Architecture Rules (important)

- Keep provider-specific behavior inside `villager/core/model_router.py`.
- Keep tools declarative and registered centrally (`villager/core/tools/*`).
- Keep run ledger append-only (`villager/core/ledger/*`).
- Avoid introducing a web UI until CLI + ledger are stable.

## Cursor / Copilot Rules

- No `.cursor/rules/`, `.cursorrules`, or `.github/copilot-instructions.md` found in this repo snapshot.
- If added later, incorporate them here and treat them as binding.
