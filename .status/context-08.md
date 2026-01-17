# Context 08 — Cluster fanout/merge runner (Ground Truth)

Date: 2026-01-17

## Goal

Implement the `cluster` architecture for the `village` runtime (`village run --arch cluster`).

## Relevant Files (absolute paths)

- `C:\Users\Andrey\projects\agent\agent-village\villager\village\config.py`
- `C:\Users\Andrey\projects\agent\agent-village\configs\village.yaml`
- `C:\Users\Andrey\projects\agent\agent-village\villager\interfaces\village_cli\main.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\agent_runner.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\dag_runner.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\loop_runner.py`
- `C:\Users\Andrey\projects\agent\agent-village\villager\core\ledger\events.py`

## Current State

### Config schema supports `type: cluster`

`VillageConfig.architectures.presets` can contain a `cluster` preset.

Snippet (`agent-village/villager/village/config.py`):

```py
class ClusterArchitectureConfig(BaseModel):
    type: Literal["cluster"]
    concurrency: int = 6
    map_agent: str
    reduce_agent: str
```

Example config (`agent-village/configs/village.yaml`):

```yaml
architectures:
  presets:
    cluster:
      type: cluster
      concurrency: 6
      map_agent: coder
      reduce_agent: critic
```

### CLI currently blocks `--arch cluster`

`village run` recognizes `cluster` but exits with not-implemented.

Snippet (`agent-village/villager/interfaces/village_cli/main.py`):

```py
if arch == "cluster":
    _not_implemented(f"village run --arch {arch}")
```

### Existing execution building blocks

- `run_agent_task(...)` runs one agent using the strict JSON tool protocol and logs `model_selected` + `model_called` events.
- `run_dag(...)` provides bounded concurrency scheduling and logs `node_started` / `node_completed` events.
- `run_loop(...)` implements a plan→build→verify loop and logs `loop_*` events.

## Existing Test Patterns

- `agent-village/tests/test_village_dag_runner.py` tests concurrency behavior using `asyncio.Event` and validates `node_*` ledger events.
- `agent-village/tests/test_village_agent_runner.py` uses a dummy model gateway that returns scripted JSON responses keyed by call order.

## Gaps / Missing Pieces

- No `cluster_runner.py` module exists yet.
- No CLI wiring exists for `--arch cluster`.
- No unit tests exist for cluster fanout/merge behavior.
