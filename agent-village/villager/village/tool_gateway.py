from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from villager.core.context import RunContext
from villager.core.ledger.db import LedgerDB
from villager.core.ledger.events import append_event
from villager.core.tools.schemas import ToolResult
from villager.village.config import AgentConfig, SkillConfig, VillageConfig
from villager.village.mcp_http_sse import McpCallResult, McpError, McpHttpSseClient, McpTool


class ToolAccessError(ValueError):
    pass


@dataclass(frozen=True)
class DiscoveredTool:
    tool: McpTool
    server_name: str
    server_url: str


def allowed_tools_for_agent(cfg: VillageConfig, *, agent: AgentConfig) -> set[str]:
    skill_index: dict[str, SkillConfig] = {s.name: s for s in cfg.skills}

    allowed: set[str] = set()
    for skill_name in agent.skills:
        skill = skill_index.get(skill_name)
        if skill is None:
            continue
        allowed.update(skill.tools)

    if cfg.mcp.tool_allowlist:
        allowed.intersection_update(cfg.mcp.tool_allowlist)

    return allowed


def _flatten_mcp_content(content: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for item in content:
        if not isinstance(item, dict):
            continue

        if item.get("type") == "text":
            text = item.get("text")
            if isinstance(text, str):
                parts.append(text)
        else:
            # Unknown content type; ignore for MVP.
            continue

    return "\n".join(parts).strip()


def _cap_output(result: ToolResult, *, max_chars: int) -> ToolResult:
    if len(result.output) <= max_chars:
        return result
    truncated = result.output[:max_chars] + f"\n\n[truncated to {max_chars} chars]"
    return ToolResult(ok=result.ok, output=truncated, error=result.error)


class McpToolGateway:
    def __init__(
        self,
        *,
        cfg: VillageConfig,
        timeout_s: float = 30,
        client_factory: Callable[[str], McpHttpSseClient] | None = None,
    ) -> None:
        self._cfg = cfg
        self._timeout_s = timeout_s
        self._client_factory = client_factory or (
            lambda url: McpHttpSseClient(base_url=url, timeout_s=timeout_s)
        )

        self._tool_index: dict[str, DiscoveredTool] = {}

    async def refresh(self) -> None:
        tool_index: dict[str, DiscoveredTool] = {}

        for server in self._cfg.mcp.servers:
            if server.transport != "http_sse":
                continue

            client = self._client_factory(server.url)
            try:
                tools = await client.list_tools()
                for t in tools:
                    if self._cfg.mcp.tool_allowlist and t.name not in self._cfg.mcp.tool_allowlist:
                        continue
                    tool_index[t.name] = DiscoveredTool(
                        tool=t, server_name=server.name, server_url=server.url
                    )
            finally:
                await client.aclose()

        self._tool_index = tool_index

    async def call_tool(
        self,
        *,
        ledger_db: LedgerDB,
        context: RunContext,
        agent: AgentConfig,
        tool_name: str,
        args: dict[str, Any],
        node_id: str | None = None,
    ) -> ToolResult:
        allowed = allowed_tools_for_agent(self._cfg, agent=agent)
        if tool_name not in allowed:
            raise ToolAccessError(f"tool {tool_name!r} not allowed for agent {agent.name!r}")

        if not self._tool_index:
            await self.refresh()

        tool = self._tool_index.get(tool_name)
        if tool is None:
            raise ToolAccessError(f"tool not found (or not allowlisted): {tool_name!r}")

        append_event(
            ledger_db,
            run_id=context.run_id,
            type="tool_called",
            payload={
                "tool_name": tool_name,
                "args": args,
                "agent": agent.name,
                "node_id": node_id,
                "server": tool.server_name,
            },
        )

        start = time.perf_counter()
        try:
            client = self._client_factory(tool.server_url)
            try:
                call_result = await client.call_tool(name=tool_name, arguments=args)
            finally:
                await client.aclose()
        except McpError as e:
            latency_ms = int((time.perf_counter() - start) * 1000)
            res = ToolResult(ok=False, output="", error=str(e))
            return self._finalize(
                ledger_db=ledger_db,
                context=context,
                tool_name=tool_name,
                agent=agent.name,
                node_id=node_id,
                result=res,
                latency_ms=latency_ms,
            )

        latency_ms = int((time.perf_counter() - start) * 1000)
        res = _tool_result_from_call(call_result)
        return self._finalize(
            ledger_db=ledger_db,
            context=context,
            tool_name=tool_name,
            agent=agent.name,
            node_id=node_id,
            result=res,
            latency_ms=latency_ms,
        )

    def _finalize(
        self,
        *,
        ledger_db: LedgerDB,
        context: RunContext,
        tool_name: str,
        agent: str,
        node_id: str | None,
        result: ToolResult,
        latency_ms: int,
    ) -> ToolResult:
        output_preview = result.output[: min(len(result.output), 500)]
        append_event(
            ledger_db,
            run_id=context.run_id,
            type="tool_result",
            payload={
                "tool_name": tool_name,
                "ok": result.ok,
                "output_preview": output_preview,
                "error": result.error,
                "latency_ms": latency_ms,
                "agent": agent,
                "node_id": node_id,
            },
        )
        return _cap_output(result, max_chars=context.max_output_chars)


def _tool_result_from_call(call_result: McpCallResult) -> ToolResult:
    text = _flatten_mcp_content(call_result.content)
    if call_result.is_error:
        return ToolResult(ok=False, output=text, error="tool returned isError=true")
    return ToolResult(ok=True, output=text)
