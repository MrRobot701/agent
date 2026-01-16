from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from villager.core.context import RunContext
from villager.core.ledger.db import LedgerDB
from villager.core.ledger.events import append_event
from villager.core.policy.engine import PolicyEngine
from villager.core.tools.registry import ToolRegistry
from villager.core.tools.schemas import ToolResult


@dataclass
class ToolExecutor:
    registry: ToolRegistry
    ledger_db: LedgerDB
    policy_engine: PolicyEngine | None = None

    def run(self, context: RunContext, *, tool_name: str, args: dict[str, Any]) -> ToolResult:
        append_event(
            self.ledger_db,
            run_id=context.run_id,
            type="tool_called",
            payload={"tool_name": tool_name, "args": args},
        )

        if self.policy_engine is not None:
            decision = self.policy_engine.check_tool_call(
                tool_name=tool_name, args=args, context=context
            )
            append_event(
                self.ledger_db,
                run_id=context.run_id,
                type="policy_decision",
                payload={
                    "tool_name": tool_name,
                    "action": decision.action,
                    "reason": decision.reason,
                },
            )

            if decision.action == "deny":
                result = ToolResult(ok=False, output="", error=decision.reason or "denied")
                latency_ms = 0
                return self._finalize(
                    context=context, tool_name=tool_name, result=result, latency_ms=latency_ms
                )

            if decision.action == "require_approval":
                append_event(
                    self.ledger_db,
                    run_id=context.run_id,
                    type="approval_requested",
                    payload={"tool_name": tool_name, "args": args, "reason": decision.reason},
                )

                if not self.policy_engine.auto_approve:
                    result = ToolResult(ok=False, output="", error="approval required")
                    latency_ms = 0
                    return self._finalize(
                        context=context, tool_name=tool_name, result=result, latency_ms=latency_ms
                    )

                append_event(
                    self.ledger_db,
                    run_id=context.run_id,
                    type="approval_decided",
                    payload={"tool_name": tool_name, "approved": True},
                )

        start = time.perf_counter()
        try:
            tool = self.registry.get(tool_name)
            result = tool.handler(context, args)
        except Exception as e:  # noqa: BLE001
            result = ToolResult(ok=False, output="", error=str(e))
        latency_ms = int((time.perf_counter() - start) * 1000)

        return self._finalize(
            context=context, tool_name=tool_name, result=result, latency_ms=latency_ms
        )

    def _finalize(
        self, *, context: RunContext, tool_name: str, result: ToolResult, latency_ms: int
    ) -> ToolResult:
        output_preview = result.output[: min(len(result.output), 500)]
        append_event(
            self.ledger_db,
            run_id=context.run_id,
            type="tool_result",
            payload={
                "tool_name": tool_name,
                "ok": result.ok,
                "output_preview": output_preview,
                "error": result.error,
                "latency_ms": latency_ms,
            },
        )
        return _cap_output(result, max_chars=context.max_output_chars)


def _cap_output(result: ToolResult, *, max_chars: int) -> ToolResult:
    if len(result.output) <= max_chars:
        return result
    truncated = result.output[:max_chars] + f"\n\n[truncated to {max_chars} chars]"
    return ToolResult(ok=result.ok, output=truncated, error=result.error)
