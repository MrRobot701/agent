# Status 02 — `village` CLI skeleton

## Summary

- Added a new top-level CLI entrypoint `village` (Typer app) as a skeleton for the upcoming
  config-driven multi-agent runtime.
- Exposed the new console script in `agent-village/pyproject.toml`.
- Implemented placeholder command groups matching intended UX:
  - `village up`
  - `village run`
  - `village runs list/show`
  - `village tools list`
  - `village agents list`
- Added a small CLI test to ensure `village --help` works.
- Marked the `village` CLI milestone as complete in `.status/global_status.md`.

## Files

- `agent-village/villager/interfaces/village_cli/main.py`
- `agent-village/pyproject.toml`
- `agent-village/tests/test_village_cli.py`
- `.status/global_status.md`
- `README.md`

## Validation

- `agent-village/.venv/Scripts/python -m pytest` (32 passed)
- `agent-village/.venv/Scripts/python -m ruff check agent-village` (clean)

## Next

- Rich config schema (agents/skills/tools/policies) for the `village` runtime.
