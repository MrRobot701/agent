# Context 09 — Docker compose (LiteLLM Proxy) + demo configs (Ground Truth)

Date: 2026-01-17

## Goal

Add a runnable docker compose setup for the `village` runtime’s model gateway (LiteLLM Proxy), plus demo configs.

## Relevant Files (absolute paths)

- `C:\Users\Andrey\projects\agent\agent-village\villager\interfaces\village_cli\main.py`
- `C:\Users\Andrey\projects\agent\agent-village\configs\village.yaml`
- `C:\Users\Andrey\projects\agent\agent-village\villager\village\config.py`
- `C:\Users\Andrey\projects\agent\.status\global_status.md`
- `C:\Users\Andrey\projects\agent\README.md`

## Current State

### No docker compose file exists

Repo has no `docker-compose.yml` / `docker-compose.yaml` currently.

### `village up` is a stub

In `agent-village/villager/interfaces/village_cli/main.py`, the `up` command calls `_not_implemented("village up")`.

### `village` expects an OpenAI-compatible gateway

Example config (`agent-village/configs/village.yaml`) points `llm.gateway.base_url` at LiteLLM-style endpoint:

```yaml
llm:
  gateway:
    type: litellm_proxy
    base_url: http://localhost:4000/v1
    api_key_env: LITELLM_MASTER_KEY
```

This implies a local service at `http://localhost:4000/v1` that accepts `Authorization: Bearer <LITELLM_MASTER_KEY>`.

### MCP servers are configured but not provided via docker

`agent-village/configs/village.yaml` references MCP servers on host ports `9001` and `9002`:

```yaml
mcp:
  servers:
    - name: filesystem
      url: http://localhost:9001
    - name: http
      url: http://localhost:9002
```

No MCP server implementations exist in this repo; tests mock these servers.

### Config examples

`agent-village/configs/` currently contains only `village.yaml` and no demo configs under `configs/examples/`.

## Constraints

- Tests cannot rely on actually running Docker.
- Add minimal unit tests that validate the YAML structure of the new compose and demo config files.
