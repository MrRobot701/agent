# Plan 02 — `village` CLI skeleton

## Goal

Introduce the new top-level CLI entrypoint `village` (the config-driven “village of agents” runtime),
without changing the existing `villager` PoC behavior.

## Changes

- Add a new Typer app exposed as the `village` console script.
- Add placeholder command groups matching the intended UX:
  - `village run`
  - `village up`
  - `village runs list/show`
  - `village tools list`
  - `village agents list`
- Keep commands functional (help works, errors are clear), but defer real execution until the
  “rich config schema” milestone.

## Validation

- Add a small CLI test to ensure `village --help` works and exposes expected commands.
- Run `agent-village/.venv/Scripts/python -m pytest`.
- Run `agent-village/.venv/Scripts/python -m ruff check agent-village`.
