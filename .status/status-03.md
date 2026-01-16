# Status 03 — Rich `village` config schema

## Summary

- Added a pydantic-based YAML schema for the upcoming `village` runtime.
- Added an example config file at `agent-village/configs/village.yaml`.
- Wired `village tools list` and `village agents list` to load the config and print configured items.
- Updated docs to point to the example config.

## Files

- `agent-village/villager/village/config.py`
- `agent-village/villager/village/__init__.py`
- `agent-village/configs/village.yaml`
- `agent-village/villager/interfaces/village_cli/main.py`
- `agent-village/tests/test_village_config.py`
- `.status/global_status.md`
- `.plan/architecture.md`
- `README.md`

## Validation

- `agent-village/.venv/Scripts/python -m pytest` (35 passed)
- `agent-village/.venv/Scripts/python -m ruff check agent-village` (clean)
- Manual sanity:
  - `python -m villager.interfaces.village_cli.main tools list` prints allowlisted tools
  - `python -m villager.interfaces.village_cli.main agents list` prints agents + llm modes

## Next

- Implement per-agent model selection (fixed/prefer/tier) in the runtime execution path.
- Add MCP tool gateway over HTTP/SSE (filesystem + http).
