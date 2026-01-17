# Plan 06 — DAG runner (first executable `village run`)

## Goal

Implement the first executable architecture for the `village` runtime:

- A generic DAG scheduler (deps + bounded concurrency)
- An agent task runner that can:
  - select a model per agent (fixed/prefer/tier)
  - call the model via an OpenAI-compatible gateway (LiteLLM Proxy or similar)
  - execute MCP tools via the MCP tool gateway
- Wire `village run --arch dag` to execute a small demo DAG.

## Notes

- This milestone is intentionally minimal; it establishes the runner plumbing.
- Demo DAG should include at least one parallel fan-out stage.

## Validation

- Unit tests for DAG scheduling and for agent-runner loop using mocked model + mocked tool gateway.
- `agent-village/.venv/Scripts/python -m pytest`
- `agent-village/.venv/Scripts/python -m ruff check agent-village`
