# Plan 04 — Per-agent model selection (fixed / prefer / tier)

## Goal

Implement deterministic per-agent model selection for the `village` runtime:

- `fixed`: pin a specific model
- `prefer`: ordered fallback list
- `tier`: select a tier based on `llm.routing.defaults` (+ optional `task_type` overrides)

This workflow focuses on the **selection algorithm + validation + ledger event payload**, without
building the full orchestrator yet.

## Changes

- Add `villager.village.model_selection`:
  - resolve models against `llm.models`
  - select a model given `AgentConfig` + optional `task_type`
  - produce a stable `model_selected` ledger event payload
- Update `village agents list` to show the resolved model for each agent.

## Validation

- Unit tests for fixed/prefer/tier selection and override behavior.
- Unit test that `model_selected` event is appended to the SQLite ledger.
- `agent-village/.venv/Scripts/python -m pytest`
- `agent-village/.venv/Scripts/python -m ruff check agent-village`
