from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin

import httpx

_PROTOCOL_VERSION = "2024-11-05"


class McpError(RuntimeError):
    pass


@dataclass(frozen=True)
class McpTool:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class McpCallResult:
    content: list[dict[str, Any]]
    is_error: bool


def _sse_event_to_jsonrpc(data: str) -> dict[str, Any]:
    try:
        msg = json.loads(data)
    except Exception as e:  # noqa: BLE001
        raise McpError(f"invalid JSON-RPC message: {data!r}") from e

    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        raise McpError(f"invalid JSON-RPC envelope: {msg!r}")

    return msg


@dataclass
class _SseEvent:
    event: str
    data: str


class _SseReader:
    def __init__(self, response: httpx.Response) -> None:
        self._response = response
        self._line_iter = response.aiter_lines()

    async def read_event(self) -> _SseEvent:
        event_name: str | None = None
        data_lines: list[str] = []

        while True:
            try:
                line = await anext(self._line_iter)
            except StopAsyncIteration as e:
                raise McpError("SSE stream closed") from e

            if line == "":
                if event_name is None and not data_lines:
                    continue
                return _SseEvent(event=event_name or "message", data="\n".join(data_lines))

            if line.startswith("event:"):
                event_name = line[len("event:") :].strip()
                continue

            if line.startswith("data:"):
                data_lines.append(line[len("data:") :].lstrip())
                continue

            # ignore other SSE fields


class McpHttpSseSession:
    def __init__(
        self,
        *,
        base_url: str,
        timeout_s: float,
        http_client: httpx.AsyncClient,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_s = timeout_s
        self._client = http_client

        self._stream_cm: Any | None = None
        self._sse_response: httpx.Response | None = None
        self._reader: _SseReader | None = None

        self._post_url: str | None = None
        self._next_id = 1

    async def __aenter__(self) -> McpHttpSseSession:
        sse_url = self._base_url + "/sse"

        # NOTE: MCP spec requires Origin validation on the server side.
        self._stream_cm = self._client.stream(
            "GET", sse_url, headers={"Accept": "text/event-stream"}
        )
        response = await self._stream_cm.__aenter__()
        self._sse_response = response
        self._reader = _SseReader(response)

        # Wait for endpoint event
        post_endpoint = None
        for _ in range(1000):
            ev = await self._reader.read_event()
            if ev.event == "endpoint":
                post_endpoint = ev.data.strip()
                break

        if not post_endpoint:
            raise McpError("server did not send endpoint event")

        self._post_url = urljoin(self._base_url + "/", post_endpoint)

        await self._initialize()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:  # noqa: ANN001
        if self._stream_cm is not None:
            await self._stream_cm.__aexit__(exc_type, exc, tb)

    async def _initialize(self) -> None:
        init_id = self._next_id
        self._next_id += 1

        await self._post_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": init_id,
                "method": "initialize",
                "params": {
                    "protocolVersion": _PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "village", "version": "0.1.0"},
                },
            }
        )

        resp = await self._wait_response(init_id)
        if "error" in resp:
            raise McpError(f"initialize failed: {resp['error']!r}")

        await self._post_jsonrpc({"jsonrpc": "2.0", "method": "notifications/initialized"})

    async def request(self, *, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        req_id = self._next_id
        self._next_id += 1

        msg: dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            msg["params"] = params

        await self._post_jsonrpc(msg)
        resp = await self._wait_response(req_id)
        return resp

    async def _post_jsonrpc(self, msg: dict[str, Any]) -> None:
        if self._post_url is None:
            raise McpError("session not initialized")

        await self._client.post(self._post_url, json=msg)

    async def _wait_response(self, req_id: int) -> dict[str, Any]:
        if self._reader is None:
            raise McpError("session not initialized")

        start = time.perf_counter()
        while True:
            if (time.perf_counter() - start) > self._timeout_s:
                raise McpError(f"timeout waiting for response id={req_id}")

            ev = await self._reader.read_event()
            if ev.event != "message":
                continue

            msg = _sse_event_to_jsonrpc(ev.data)
            if msg.get("id") != req_id:
                continue

            return msg


class McpHttpSseClient:
    def __init__(
        self,
        *,
        base_url: str,
        timeout_s: float = 30,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url
        self._timeout_s = timeout_s
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(timeout=timeout_s)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def list_tools(self) -> list[McpTool]:
        tools: list[McpTool] = []

        async with McpHttpSseSession(
            base_url=self._base_url,
            timeout_s=self._timeout_s,
            http_client=self._client,
        ) as session:
            cursor: str | None = None
            while True:
                params: dict[str, Any] = {}
                if cursor:
                    params["cursor"] = cursor

                resp = await session.request(method="tools/list", params=params)
                if "error" in resp:
                    raise McpError(f"tools/list error: {resp['error']!r}")

                result = resp.get("result") or {}
                for t in result.get("tools") or []:
                    tools.append(
                        McpTool(
                            name=str(t.get("name", "")),
                            description=str(t.get("description", "")),
                            input_schema=dict(t.get("inputSchema") or {}),
                        )
                    )

                cursor = result.get("nextCursor")
                if not cursor:
                    break

        return tools

    async def call_tool(self, *, name: str, arguments: dict[str, Any]) -> McpCallResult:
        async with McpHttpSseSession(
            base_url=self._base_url,
            timeout_s=self._timeout_s,
            http_client=self._client,
        ) as session:
            resp = await session.request(
                method="tools/call",
                params={"name": name, "arguments": arguments},
            )
            if "error" in resp:
                raise McpError(f"tools/call error: {resp['error']!r}")

            result = resp.get("result") or {}
            content = result.get("content") or []
            if not isinstance(content, list):
                content = []
            is_error = bool(result.get("isError"))
            return McpCallResult(content=list(content), is_error=is_error)
