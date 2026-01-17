# Plan 09 — Docker compose (LiteLLM Proxy) + demo configs

## Goal

Ship a local docker-compose stack that provides the OpenAI-compatible model gateway expected by `village` (`http://localhost:4000/v1`), plus runnable demo configs.

## Changes (files)

- Add: `docker-compose.yml` (repo root)
- Add: `litellm.config.yaml` (repo root)
- Add: `agent-village/configs/examples/dag_demo.yaml`
- Add: `agent-village/configs/examples/loop_demo.yaml`
- Add: `agent-village/configs/examples/cluster_demo.yaml`
- Edit: `agent-village/villager/interfaces/village_cli/main.py` (`village up` implementation)
- Add: `agent-village/tests/test_village_docker_compose.py` (YAML validation)
- Update: `.status/status-09.md`, `.status/global_status.md`

## Compose design

### LiteLLM Proxy service

- Service name: `litellm`
- Image: `ghcr.io/berriai/litellm:main-latest` (standard LiteLLM Proxy image)
- Ports: `4000:4000`
- Mount: `./litellm.config.yaml:/app/config.yaml:ro`
- Env:
  - `LITELLM_MASTER_KEY` (must match `agent-village/configs/village.yaml:5`)
  - `OPENAI_API_KEY` (optional; allows OpenAI models)
- Command: run proxy on port 4000 using the mounted config.

### LiteLLM config (`litellm.config.yaml`)

- Define `model_list` with at least one model name that matches `agent-village/configs/village.yaml` (e.g. `gpt-4o-mini`).
- Keep keys/env placeholders (e.g. `os.environ/OPENAI_API_KEY`) rather than hardcoding secrets.

## Demo configs

Add `agent-village/configs/examples/*_demo.yaml`:

- Each demo config should validate with `load_village_config`.
- Keep them minimal but runnable:
  - `llm.gateway.base_url: http://localhost:4000/v1`
  - `llm.gateway.api_key_env: LITELLM_MASTER_KEY`
  - Agents: `planner`, `coder`, `critic` (as required by `dag`, `loop`, `cluster` runners)
  - Architectures presets:
    - dag demo: smaller `max_steps`
    - loop demo: smaller `max_iters`
    - cluster demo: `concurrency` + `map_agent` + `reduce_agent`

## `village up` command

Implement `village up` to run docker compose:

- Use `subprocess.run([...], check=True)` to run:
  - detached: `docker compose -f <compose_file> up -d`
  - non-detached: `docker compose -f <compose_file> up`
- On failure, print a red error and exit 1.

## Tests

Add `agent-village/tests/test_village_docker_compose.py`:

- Parse `docker-compose.yml` using `yaml.safe_load` and assert:
  - `services.litellm` exists
  - port `4000:4000` is exposed
  - the config file mount contains `litellm.config.yaml`
- Validate demo configs via `load_village_config(Path(...))`.

## Validation

- `agent-village/.venv/Scripts/python -m pytest`
- `agent-village/.venv/Scripts/python -m ruff check agent-village`

## Commit

- Update `.status/global_status.md` (check Docker compose milestone).
- Write `.status/status-09.md` including test results.
- Commit message draft: `feat: add docker compose LiteLLM proxy stack`
