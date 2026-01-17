# Plan 01 — Repo hygiene + workflow scaffolding

## Goal

Make the repository easier to work on as it grows:

- Introduce a consistent workflow (`.status/plan-xx.md` → changes/tests → `.status/status-xx.md` → commit).
- Centralize docs: root README, `.plan/` architecture notes.
- Prepare for git-based iteration.

## Changes

- Rename `plan/` → `.plan/`.
- Add root `README.md` describing the workspace and where to look.
- Add `.plan/architecture.md` for the `village` runtime direction.
- Add `.status/global_status.md` and start tracking milestones.
- Add root `.gitignore` to avoid committing runtime state.
- Initialize git repo and commit current state.

## Validation

- Run `agent-village/.venv/Scripts/python -m pytest`.
- Run `agent-village/.venv/Scripts/python -m ruff check agent-village`.
