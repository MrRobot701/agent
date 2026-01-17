# Status 06 — DAG runner

## Summary

- Implemented the first executable `village run` architecture: a bounded-concurrency DAG scheduler.
- Added an agent task runner that:
  - selects the agent’s model (fixed/prefer/tier)
  - logs `model_selected`
  - runs a JSON tool-call loop using MCP tools
- Added an OpenAI-compatible model gateway client (LiteLLM/OpenAI-style `/chat/completions`).
- Wired `village run --arch dag` to run a small demo DAG with a parallel fan-out stage.

## Files

- `agent-village/villager/village/dag_runner.py`
- `agent-village/villager/village/agent_runner.py`
- `agent-village/villager/village/model_gateway.py`
- `agent-village/villager/interfaces/village_cli/main.py`
- `agent-village/tests/test_village_dag_runner.py`
- `agent-village/tests/test_village_agent_runner.py`
- `.status/global_status.md`
- `.status/plan-06.md`
- `README.md`

## Validation

- `agent-village/.venv/Scripts/python -m pytest` (43 passed)
- `agent-village/.venv/Scripts/python -m ruff check agent-village` (clean)

## Notes

- The demo DAG assumes agent names `planner`, `coder`, `critic` exist in config.
- Real tool execution depends on MCP servers being available at the configured URLs.
