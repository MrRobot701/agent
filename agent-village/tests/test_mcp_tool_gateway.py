from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from villager.core.context import RunContext
from villager.core.ledger.db import LedgerDB, init_db
from villager.core.ledger.events import create_run, get_events
from villager.village.config import load_village_config
from villager.village.mcp_http_sse import McpHttpSseClient
from villager.village.tool_gateway import McpToolGateway, ToolAccessError


def _sse(events: list[tuple[str, str]]) -> bytes:
    parts: list[str] = []
    for event, data in events:
        parts.append(f"event: {event}\n")
        for line in data.splitlines() or [""]:
            parts.append(f"data: {line}\n")
        parts.append("\n")
    return "".join(parts).encode("utf-8")


def test_tool_gateway_enforces_skills_and_logs_events(tmp_path: Path) -> None:
    cfg_path = tmp_path / "village.yaml"
    cfg_path.write_text(
        """
llm:
  gateway:
    type: litellm_proxy
    base_url: http://localhost:4000/v1
  models: []

mcp:
  servers:
    - name: filesystem
      url: http://example.invalid
      transport: http_sse
  tool_allowlist: [filesystem.read]

skills:
  - name: file_ops
    tools: [filesystem.read]

agents:
  - name: coder
    role: Builder
    skills: [file_ops]
    llm:
      mode: fixed
      model: gpt
""".strip(),
        encoding="utf-8",
    )

    cfg = load_village_config(cfg_path)
    agent = cfg.agents[0]

    sse_calls = 0

    list_tools_sse = _sse(
        [
            ("endpoint", "http://example.invalid/messages"),
            (
                "message",
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "result": {
                            "protocolVersion": "2024-11-05",
                            "capabilities": {"tools": {}},
                            "serverInfo": {"name": "mock", "version": "0"},
                        },
                    }
                ),
            ),
            (
                "message",
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "result": {
                            "tools": [
                                {
                                    "name": "filesystem.read",
                                    "description": "read files",
                                    "inputSchema": {"type": "object"},
                                }
                            ]
                        },
                    }
                ),
            ),
        ]
    )

    call_tool_sse = _sse(
        [
            ("endpoint", "http://example.invalid/messages"),
            (
                "message",
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "result": {
                            "protocolVersion": "2024-11-05",
                            "capabilities": {"tools": {}},
                            "serverInfo": {"name": "mock", "version": "0"},
                        },
                    }
                ),
            ),
            (
                "message",
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "result": {
                            "content": [{"type": "text", "text": "hello"}],
                            "isError": False,
                        },
                    }
                ),
            ),
        ]
    )

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal sse_calls
        if request.method == "GET" and request.url.path == "/sse":
            body = list_tools_sse if sse_calls == 0 else call_tool_sse
            sse_calls += 1
            return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})

        if request.method == "POST" and request.url.path == "/messages":
            return httpx.Response(200, content=b"")

        raise AssertionError(f"unexpected request: {request.method} {request.url}")

    transport = httpx.MockTransport(handler)

    async def _go() -> None:
        async with httpx.AsyncClient(transport=transport) as http_client:

            def client_factory(url: str) -> McpHttpSseClient:
                return McpHttpSseClient(base_url=url, http_client=http_client)

            gateway = McpToolGateway(cfg=cfg, client_factory=client_factory)

            db = LedgerDB(path=tmp_path / "ledger.sqlite3")
            init_db(db)
            run_id = create_run(db, input_text="tool", profile="village", cwd=str(tmp_path))
            ctx = RunContext(
                run_id=run_id,
                profile="village",
                cwd=tmp_path,
                max_steps=1,
                debug=False,
                timeout_s=10,
                max_output_chars=20000,
            )

            res = await gateway.call_tool(
                ledger_db=db,
                context=ctx,
                agent=agent,
                tool_name="filesystem.read",
                args={"path": "x"},
                node_id="n1",
            )
            assert res.ok
            assert res.output == "hello"

            events = get_events(db, run_id=run_id)
            assert any(e.type == "tool_called" for e in events)
            assert any(e.type == "tool_result" for e in events)

            tool_called = next(e for e in events if e.type == "tool_called")
            assert tool_called.payload["agent"] == "coder"
            assert tool_called.payload["tool_name"] == "filesystem.read"

            with pytest.raises(ToolAccessError):
                await gateway.call_tool(
                    ledger_db=db,
                    context=ctx,
                    agent=agent,
                    tool_name="http.get",
                    args={"url": "https://example.com"},
                    node_id="n1",
                )

    asyncio.run(_go())
