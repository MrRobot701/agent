# Plan 05 — MCP tool gateway (HTTP/SSE)

## Goal

Implement an MCP client/tool gateway using the MCP **HTTP with SSE** transport (protocol rev 2024-11-05),
so the `village` runtime can discover and call tools from MCP servers.

This milestone covers:

- HTTP/SSE connection lifecycle (`initialize` + `notifications/initialized`)
- `tools/list` discovery
- `tools/call` invocation
- Global tool allowlist enforcement (`mcp.tool_allowlist`)
- Per-agent skills enforcement (agent.skills -> skill.tools)

## Changes

- Add `villager.village.mcp_http_sse` client.
- Add `villager.village.tool_gateway` (maps tools to servers, enforces allowlists/skills).
- Add unit tests with a mock HTTP/SSE MCP server.

## Validation

- `agent-village/.venv/Scripts/python -m pytest`
- `agent-village/.venv/Scripts/python -m ruff check agent-village`
