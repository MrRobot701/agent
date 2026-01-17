# Status 07 — Loop runner

## Summary

- Implements the `loop` architecture (plan → build → verify) and wires `village run --arch loop`.
- Adds a unit test to ensure the loop stops on `PASS`.
- Fixes `ruff check agent-village` by formatting `agent-village/scripts/rpi.py`.

## Changes

- `agent-village/villager/village/loop_runner.py`: adds `run_loop(...)` emitting loop lifecycle ledger events.
- `agent-village/villager/interfaces/village_cli/main.py`: supports `--arch loop` and reads `architectures.presets.loop.max_iters`.
- `agent-village/tests/test_village_loop_runner.py`: new test with a scripted dummy model gateway.
- `agent-village/scripts/rpi.py`: import order + type/style fixes so ruff passes.

## Validation

- `agent-village/.venv/Scripts/python -m pytest` (44 passed)
- `agent-village/.venv/Scripts/python -m ruff check agent-village` (pass)

## Deviations

- The plan did not include cleaning up `agent-village/scripts/rpi.py`, but `ruff` was failing on it.

## Commit Message

feat: implement `village` loop runner
