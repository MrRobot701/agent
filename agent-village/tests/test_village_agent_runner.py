from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx

from villager.core.context import RunContext
from villager.core.ledger.db import LedgerDB, init_db
from villager.core.ledger.events import create_run, get_events
from villager.village.agent_runner import run_agent_task
from villager.village.config import load_village_config
from villager.village.mcp_http_sse import McpHttpSseClient
from villager.village.model_gateway import ChatResponse
from villager.village.tool_gateway import McpToolGateway


def _sse(events: list[tuple[str, str]]) -> bytes:
    parts: list[str] = []
    for event, data in events:
        parts.append(f"event: {event}\n")
        for line in data.splitlines() or [""]:
            parts.append(f"data: {line}\n")
        parts.append("\n")
    return "".join(parts).encode("utf-8")


class _DummyModelGateway:
    def __init__(self, *, ledger_db: LedgerDB) -> None:
        self._ledger_db = ledger_db
        self._calls = 0

    async def chat(
        self,
        *,
        run_id: str,
        agent: str,
        node_id: str | None,
        model: str,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> ChatResponse:
        _ = (agent, node_id, model, messages, temperature, max_tokens)
        self._calls += 1

        if self._calls == 1:
            text = json.dumps(
                {"type": "tool_call", "tool": "filesystem.read", "args": {"path": "x"}}
            )
        else:
            text = json.dumps({"type": "final", "text": "done"})

        # Minimal model_called event so the ledger shows the flow.
        from villager.core.ledger.events import append_event

        append_event(
            self._ledger_db,
            run_id=run_id,
            type="model_called",
            payload={"provider": "dummy", "model": model, "response_preview": text[:50]},
        )

        return ChatResponse(text=text, usage=None, raw={})


def test_run_agent_task_calls_mcp_tool(tmp_path: Path) -> None:
    cfg_path = tmp_path / "village.yaml"
    cfg_path.write_text(
        """
llm:
  gateway:
    type: litellm_proxy
    base_url: http://localhost:4000/v1
  models:
    - name: gpt
      provider: openai
      tier: cheap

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
                            "content": [{"type": "text", "text": "file"}],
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
        db = LedgerDB(path=tmp_path / "ledger.sqlite3")
        init_db(db)
        run_id = create_run(db, input_text="agent", profile="village", cwd=str(tmp_path))

        ctx = RunContext(
            run_id=run_id,
            profile="village",
            cwd=tmp_path,
            max_steps=5,
            debug=False,
            timeout_s=10,
            max_output_chars=20000,
        )

        async with httpx.AsyncClient(transport=transport) as http_client:

            def client_factory(url: str) -> McpHttpSseClient:
                return McpHttpSseClient(base_url=url, http_client=http_client)

            tool_gateway = McpToolGateway(cfg=cfg, client_factory=client_factory)
            model_gateway = _DummyModelGateway(ledger_db=db)

            res = await run_agent_task(
                cfg=cfg,
                ledger_db=db,
                context=ctx,
                agent=agent,
                node_id="n1",
                user_task="read something",
                task_type=None,
                model_gateway=model_gateway,  # type: ignore[arg-type]
                tool_gateway=tool_gateway,
            )

            assert res.ok
            assert res.text == "done"

        events = get_events(db, run_id=run_id)
        types = [e.type for e in events]
        assert "model_selected" in types
        assert "tool_called" in types
        assert "tool_result" in types

    asyncio.run(_go())
