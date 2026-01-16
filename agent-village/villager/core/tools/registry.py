from __future__ import annotations

from dataclasses import dataclass

from villager.core.tools.schemas import ToolSpec


@dataclass
class ToolRegistry:
    _tools: dict[str, ToolSpec]

    @classmethod
    def empty(cls) -> ToolRegistry:
        return cls(_tools={})

    def register(self, tool: ToolSpec) -> None:
        if tool.name in self._tools:
            raise ValueError(f"tool already registered: {tool.name}")
        self._tools[tool.name] = tool

    def get(self, name: str) -> ToolSpec:
        try:
            return self._tools[name]
        except KeyError as e:
            raise KeyError(f"unknown tool: {name}") from e

    def list(self) -> list[ToolSpec]:
        return list(self._tools.values())
