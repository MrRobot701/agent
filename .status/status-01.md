# Status 01 — Repo hygiene + workflow scaffolding

## Summary

- Moved planning docs from `plan/` to `.plan/`.
- Added workspace-level docs (`README.md`) and a new architecture stub (`.plan/architecture.md`) for the upcoming `village` runtime.
- Added `.status/` conventions:
  - `.status/plan-01.md` (this workflow plan)
  - `.status/global_status.md` (milestone checklist / next-session context)
- Added root `.gitignore` and expanded `agent-village/.gitignore` to ignore `*.egg-info/`.
- Initialized git repo (`git init`); initial commit pending (git user.name/email not set).

## Validation

- `agent-village/.venv/Scripts/python -m pytest` (30 passed)
- `agent-village/.venv/Scripts/python -m ruff check agent-village` (clean)

## Next

- Implement `village` CLI skeleton and start the rich config schema.
