# Status 05 — MCP tool gateway (HTTP/SSE)

## Summary

- Implemented an MCP client using the MCP **HTTP with SSE** transport (protocol rev `2024-11-05`).
- Supports MCP lifecycle + tools:
  - `initialize` + `notifications/initialized`
  - `tools/list`
  - `tools/call`
- Added a high-level tool gateway that:
  - discovers tools across configured MCP servers
  - enforces global allowlist (`mcp.tool_allowlist`)
  - enforces per-agent skills (agent.skills -> skill.tools)
  - logs `tool_called` / `tool_result` events to the SQLite ledger with agent + node metadata

## Files

- `agent-village/villager/village/mcp_http_sse.py`
- `agent-village/villager/village/tool_gateway.py`
- `agent-village/tests/test_mcp_http_sse.py`
- `agent-village/tests/test_mcp_tool_gateway.py`
- `.status/global_status.md`

## Validation

- `agent-village/.venv/Scripts/python -m pytest` (41 passed)
- `agent-village/.venv/Scripts/python -m ruff check agent-village` (clean)

## Next

- DAG runner (first executable architecture for `village run`).
