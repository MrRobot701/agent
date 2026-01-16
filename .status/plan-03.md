# Plan 03 — Rich `village` config schema (YAML + pydantic)

## Goal

Introduce a validated, future-proof YAML schema for the upcoming `village` runtime, covering:

- LLM gateway + model registry + routing knobs
- Agents + skills + per-agent LLM preferences
- MCP server registry + tool allowlist
- Policies + approvals
- Architecture presets (dag/loop/cluster)

This workflow focuses on **schema + loading + docs/examples** (not on executing runs yet).

## Changes

- Add `villager.village.config` (pydantic models + `load_village_config`).
- Add an example config file at `agent-village/configs/village.yaml`.
- Wire `village tools list` and `village agents list` to load config and print configured items.
- Keep SQLite as the ledger backend (add TODO for Postgres support later).

## Validation

- Add unit tests for config loading + env interpolation.
- Run `agent-village/.venv/Scripts/python -m pytest`.
- Run `agent-village/.venv/Scripts/python -m ruff check agent-village`.
