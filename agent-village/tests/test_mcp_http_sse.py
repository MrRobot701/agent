from __future__ import annotations

import asyncio
import json

import httpx

from villager.village.mcp_http_sse import McpHttpSseClient


def _sse(events: list[tuple[str, str]]) -> bytes:
    parts: list[str] = []
    for event, data in events:
        parts.append(f"event: {event}\n")
        for line in data.splitlines() or [""]:
            parts.append(f"data: {line}\n")
        parts.append("\n")
    return "".join(parts).encode("utf-8")


def test_mcp_http_sse_list_tools() -> None:
    sent: list[dict] = []

    sse_body = _sse(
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
                            ],
                            "nextCursor": None,
                        },
                    }
                ),
            ),
        ]
    )

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal sent
        if request.method == "GET" and request.url.path == "/sse":
            return httpx.Response(
                200, content=sse_body, headers={"content-type": "text/event-stream"}
            )

        if request.method == "POST" and request.url.path == "/messages":
            sent.append(json.loads(request.read()))
            return httpx.Response(200, content=b"")

        raise AssertionError(f"unexpected request: {request.method} {request.url}")

    transport = httpx.MockTransport(handler)

    async def _go() -> None:
        async with httpx.AsyncClient(transport=transport) as http_client:
            client = McpHttpSseClient(base_url="http://example.invalid", http_client=http_client)
            tools = await client.list_tools()
            assert [t.name for t in tools] == ["filesystem.read"]

        methods = [m.get("method") for m in sent]
        assert methods == ["initialize", "notifications/initialized", "tools/list"]

    asyncio.run(_go())


def test_mcp_http_sse_call_tool() -> None:
    sse_body = _sse(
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
                            "content": [{"type": "text", "text": "ok"}],
                            "isError": False,
                        },
                    }
                ),
            ),
        ]
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/sse":
            return httpx.Response(
                200, content=sse_body, headers={"content-type": "text/event-stream"}
            )
        if request.method == "POST" and request.url.path == "/messages":
            return httpx.Response(200, content=b"")
        raise AssertionError(f"unexpected request: {request.method} {request.url}")

    transport = httpx.MockTransport(handler)

    async def _go() -> None:
        async with httpx.AsyncClient(transport=transport) as http_client:
            client = McpHttpSseClient(base_url="http://example.invalid", http_client=http_client)
            res = await client.call_tool(name="filesystem.read", arguments={"path": "x"})
            assert res.is_error is False
            assert res.content == [{"type": "text", "text": "ok"}]

    asyncio.run(_go())
