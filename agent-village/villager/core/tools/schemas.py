from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from villager.core.context import RunContext


@dataclass(frozen=True)
class ToolResult:
    ok: bool
    output: str
    error: str | None = None


ToolHandler = Callable[[RunContext, dict[str, Any]], ToolResult]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    args_schema: dict[str, Any]
    handler: ToolHandler
