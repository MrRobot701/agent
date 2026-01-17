# Status 09 — Docker compose (LiteLLM Proxy) + demo configs

## Summary

- Adds a local `docker-compose.yml` that runs LiteLLM Proxy on `http://localhost:4000/v1`.
- Adds minimal `litellm.config.yaml` and demo `village` configs under `agent-village/configs/examples/`.
- Implements `village up` to start the compose stack.

## Changes

- `docker-compose.yml`: new LiteLLM Proxy service exposing `4000:4000`.
- `litellm.config.yaml`: minimal LiteLLM model list (includes `gpt-4o-mini`).
- `agent-village/configs/examples/dag_demo.yaml`: minimal dag config.
- `agent-village/configs/examples/loop_demo.yaml`: minimal loop config.
- `agent-village/configs/examples/cluster_demo.yaml`: minimal cluster config.
- `agent-village/villager/interfaces/village_cli/main.py`: implements `village up` via `docker compose`.
- `agent-village/tests/test_village_docker_compose.py`: validates compose/config YAML and stubs docker invocation.

## Validation

- `agent-village/.venv/Scripts/python -m pytest` (49 passed)
- `agent-village/.venv/Scripts/python -m ruff check agent-village` (pass)

## Deviations

- None.

## Commit Message

feat: add docker compose LiteLLM proxy stack
