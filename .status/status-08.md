# Status 08 — Cluster fanout/merge runner

## Summary

- Implements the `cluster` architecture (plan → bounded map fanout → reduce merge).
- Wires `village run --arch cluster` to config preset `architectures.presets.cluster`.
- Adds a unit test that verifies bounded parallel map execution.

## Changes

- `agent-village/villager/village/cluster_runner.py`
  - Adds `run_cluster(...)` and `ClusterResult`.
  - Planner generates subtasks, map agent runs them with `asyncio.Semaphore`, reduce agent merges.
  - Emits `cluster_*` lifecycle ledger events.
- `agent-village/villager/interfaces/village_cli/main.py`
  - Implements `--arch cluster` using preset fields `concurrency`, `map_agent`, `reduce_agent`.
- `agent-village/tests/test_village_cluster_runner.py`
  - New test with a dummy model gateway that deadlocks unless map tasks run concurrently.

## Validation

- `agent-village/.venv/Scripts/python -m pytest` (45 passed)
- `agent-village/.venv/Scripts/python -m ruff check agent-village` (pass)

## Deviations

- None.

## Commit Message

feat: implement `village` cluster runner
