# Context 07 — Loop runner (Ground Truth)

Date: 2026-01-17

## Goal

Implement and wire the `loop` architecture for the `village` runtime (`village run --arch loop`).

## Relevant Files (absolute paths)

- `C:\Users\Andrey\projects\agent\agent-village\villager\interfaces\village_cli\main.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\config.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\agent_runner.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\loop_runner.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\dag_runner.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\model_gateway.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\tool_gateway.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\core\ledger\events.py`

## Current Behavior

### Config supports a loop preset

`VillageConfig` has an `architectures.presets` map with a discriminator-based union (`type: dag|loop|cluster`).

Key snippet (`config.py`):

```py
class LoopArchitectureConfig(BaseModel):
    type: Literal["loop"]
    max_iters: int = 5
    stop_on: list[str] = Field(default_factory=list)
```

### `village run` only implements `dag`

In `interfaces/village_cli/main.py`, `run()` currently exits for anything other than `--arch dag`.

Key snippet:

```py
if arch != "dag":
    _not_implemented(f"village run --arch {arch}")
```

`run()` reads the DAG preset’s `max_steps` (default 20) and uses it for `RunContext.max_steps`.

### Agent task execution contract (`run_agent_task`)

`run_agent_task(...)`:

- Chooses model via `select_model_for_agent(...)` and logs `model_selected`.
- Sends a system prompt that includes the JSON tool protocol and allowed tools.
- Expects the model to output a single JSON object:
  - `{ "type": "final", "text": "..." }`
  - `{ "type": "tool_call", "tool": "...", "args": { ... } }`
- Tool calls are executed through `McpToolGateway.call_tool(...)` and returned back as “Tool result:” text.

Key snippet (`agent_runner.py`):

```py
if obj.get("type") == "final":
    return AgentTaskResult(ok=True, text=str(obj.get("text", "")), steps=step)

if obj.get("type") == "tool_call":
    tool_result = await tool_gateway.call_tool(...)
    messages.append({"role": "user", "content": "Tool result:\n" + observation})
```

### Loop runner exists (not wired via CLI yet)

`village/loop_runner.py` already contains `run_loop(...)` which:

- Requires agents named `planner`, `coder`, `critic`.
- Runs:
  1) planner: create plan (`node_id="plan"`)
  2) for iter 1..N: coder build (`node_id=f"build_{i}"`) + critic verify (`node_id=f"verify_{i}"`)
  3) stops early when critic returns text starting with `PASS`.
- Emits ledger events:
  - `loop_started` `{max_iters}`
  - `loop_iter_started` `{iter}`
  - `loop_iter_completed` `{iter, ok, verdict_preview}`
  - `loop_completed` `{iters, ok}`

Key snippet (`loop_runner.py`):

```py
verdict = verify_res.text.strip()
ok = verdict.upper().startswith("PASS")
if ok:
    return LoopResult(ok=True, final_text=build_res.text, iters=i)
feedback = verdict
```

### Ledger events are free-form

`core/ledger/events.py` provides `append_event(db, run_id, type, payload)` and stores events append-only with an incrementing `seq`.

## Existing Test Patterns

- `agent-village/tests/test_village_agent_runner.py` defines a `_DummyModelGateway` that:
  - returns a tool call first, then a final answer
  - appends a minimal `model_called` event so the ledger has an audit trail

This pattern can be reused for loop runner tests by returning scripted JSON outputs for planner/coder/critic nodes.
