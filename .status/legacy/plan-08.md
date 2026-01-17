# Plan 08 — Cluster fanout/merge runner

## Goal

Implement the `cluster` architecture preset for the `village` runtime:

- Generate a bounded fanout of subtasks (map phase).
- Execute map tasks with bounded concurrency.
- Merge results with a reduce agent (reduce phase).
- Wire `village run --arch cluster`.

## Scope / Files

- Add: `agent-village/villager/village/cluster_runner.py`
- Edit: `agent-village/villager/interfaces/village_cli/main.py`
- Add: `agent-village/tests/test_village_cluster_runner.py`
- Update: `.status/status-08.md`, `.status/global_status.md`

## Design

### Cluster runner API

Create `run_cluster(...)` similar to `run_loop(...)`:

- Input:
  - `cfg: VillageConfig`
  - `ledger_db: LedgerDB`
  - `context: RunContext`
  - `model_gateway: OpenAiCompatModelGateway`
  - `tool_gateway: McpToolGateway`
  - `task: str`
  - `concurrency: int`
  - `map_agent_name: str`
  - `reduce_agent_name: str`
- Output:
  - `ClusterResult(ok: bool, final_text: str, map_items: int)`

### Behavior (plan → map → reduce)

1. Resolve agents:
   - Require a `planner` agent (for subtask generation).
   - Require `map_agent_name` and `reduce_agent_name` agents.
2. Planner step:
   - Ask planner to generate `concurrency` independent subtasks.
   - Contract: planner’s final JSON must set `text` to a JSON array of strings.
   - Parse planner output with:
     - first attempt: `json.loads(text)` expecting `list[str]`
     - fallback: split lines (strip bullets/numbering)
   - Enforce `1 <= len(tasks) <= concurrency` by slicing/capping.
3. Map phase:
   - Run each subtask via `run_agent_task(...)` using `map_agent_name`.
   - Bounded concurrency via `asyncio.Semaphore(concurrency)`.
4. Reduce phase:
   - Run a single `run_agent_task(...)` using `reduce_agent_name`, giving it all map outputs.
5. Return final reduce text.

### Ledger events

Emit explicit cluster lifecycle events (in addition to model/tool events from `run_agent_task`):

- `cluster_started` `{concurrency, map_agent, reduce_agent}`
- `cluster_plan_completed` `{task_count, tasks_preview}`
- `cluster_map_started` `{task_count}`
- `cluster_map_item_started` `{item}`
- `cluster_map_item_completed` `{item, ok, output_preview}`
- `cluster_map_completed` `{task_count}`
- `cluster_reduce_started` `{task_count}`
- `cluster_reduce_completed` `{ok, output_preview}`
- `cluster_completed` `{ok, task_count}`

## CLI wiring

In `agent-village/villager/interfaces/village_cli/main.py`:

- Add `from villager.village.cluster_runner import run_cluster`.
- Implement `if arch == "cluster":` block similar to loop:
  - Require `cfg.architectures.presets["cluster"]`.
  - Read:
    - `concurrency`
    - `map_agent`
    - `reduce_agent`
  - `asyncio.run(run_cluster(...))`
  - `end_run(...)` with stats including `{arch, concurrency, map_items}`.
  - Print final text and run_id; exit 1 if `ok` is false.

## Tests (exhaustive for MVP)

Add `agent-village/tests/test_village_cluster_runner.py`:

- Use a dummy model gateway keyed by `node_id`:
  - `plan` returns JSON list of 2 subtasks.
  - `map_1` and `map_2` wait on an `asyncio.Event` so the test will deadlock unless both run concurrently (validating concurrency behavior when `concurrency=2`).
  - `reduce` returns final synthesis.
- Assert:
  - `ClusterResult.ok` true
  - `ClusterResult.map_items == 2`
  - expected cluster lifecycle events exist in the ledger via `get_events(...)`.

## Validation

- `agent-village/.venv/Scripts/python -m pytest`
- `agent-village/.venv/Scripts/python -m ruff check agent-village`

## Commit

- Write `.status/status-08.md` including test results and a commit message.
- Update `.status/global_status.md` (check Cluster runner).
- Commit message draft: `feat: implement \`village\` cluster runner`
