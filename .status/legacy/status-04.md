# Status 04 — Per-agent model selection

## Summary

- Implemented deterministic per-agent model selection for the `village` runtime:
  - `fixed`: pin a specific model
  - `prefer`: ordered fallback list (selects first for now)
  - `tier`: select tier from `llm.routing.defaults` with optional `task_type` overrides
- Added a `model_selected` ledger event helper so runs can record selection decisions.
- Updated `village agents list` to display the resolved model per agent.
- Marked the milestone complete in `.status/global_status.md`.

## Files

- `agent-village/villager/village/model_selection.py`
- `agent-village/villager/interfaces/village_cli/main.py`
- `agent-village/tests/test_village_model_selection.py`
- `.status/global_status.md`

## Validation

- `agent-village/.venv/Scripts/python -m pytest` (38 passed)
- `agent-village/.venv/Scripts/python -m ruff check agent-village` (clean)

## Notes

- `prefer` currently uses the first model in the list (fallback strategy); retry/fallback on provider errors will be implemented once `village run` performs real model calls.
