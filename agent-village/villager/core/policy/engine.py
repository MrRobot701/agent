from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from villager.core.config import PolicyConfig
from villager.core.context import RunContext

DecisionAction = Literal["allow", "deny", "require_approval"]


@dataclass(frozen=True)
class PolicyDecision:
    action: DecisionAction
    reason: str | None = None


class PolicyEngine:
    def __init__(self, cfg: PolicyConfig, *, auto_approve: bool = True) -> None:
        self._cfg = cfg
        self._auto_approve = auto_approve

    @property
    def auto_approve(self) -> bool:
        return self._auto_approve

    def check_tool_call(
        self, *, tool_name: str, args: dict[str, Any], context: RunContext
    ) -> PolicyDecision:
        _ = (args, context)

        require = set(self._cfg.require_approval_for or [])
        if tool_name in require:
            return PolicyDecision(action="require_approval", reason="tool requires approval")

        mode = (self._cfg.mode or "permissive").strip().lower()
        if mode == "permissive":
            return PolicyDecision(action="allow")

        if mode == "deny_all":
            return PolicyDecision(action="deny", reason="policy deny_all")

        if mode == "gated":
            return PolicyDecision(action="allow")

        raise ValueError(f"unknown policy mode: {self._cfg.mode}")
