from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from villager.core.context import RunContext
from villager.core.tools.schemas import ToolResult, ToolSpec


def _ok(text: str) -> ToolResult:
    return ToolResult(ok=True, output=text)


def _err(msg: str) -> ToolResult:
    return ToolResult(ok=False, output="", error=msg)


def _sandbox_root(context: RunContext) -> Path:
    return context.cwd.resolve(strict=False)


def _resolve_path_in_sandbox(context: RunContext, raw: str) -> Path:
    root = _sandbox_root(context)
    p = Path(raw)
    if not p.is_absolute():
        p = root / p
    resolved = p.resolve(strict=False)
    if not resolved.is_relative_to(root):
        raise ValueError("path is outside sandbox")
    return resolved


def _display_path(context: RunContext, path: Path) -> str:
    if not context.sandbox:
        return str(path)

    root = _sandbox_root(context)
    return str(path.relative_to(root))


def list_dir_handler(context: RunContext, args: dict[str, Any]) -> ToolResult:
    raw = str(args.get("path", "."))
    try:
        path = _resolve_path_in_sandbox(context, raw) if context.sandbox else Path(raw)

        entries = []
        for p in sorted(path.iterdir()):
            suffix = "/" if p.is_dir() else ""
            entries.append(f"{p.name}{suffix}")
        return _ok("\n".join(entries))
    except Exception as e:  # noqa: BLE001
        return _err(str(e))


def glob_handler(context: RunContext, args: dict[str, Any]) -> ToolResult:
    pattern = str(args.get("pattern", "**/*"))
    raw_base = str(args.get("base", "."))
    try:
        base = _resolve_path_in_sandbox(context, raw_base) if context.sandbox else Path(raw_base)

        matches: list[str] = []
        for p in sorted(base.glob(pattern)):
            if context.sandbox:
                resolved = p.resolve(strict=False)
                if not resolved.is_relative_to(_sandbox_root(context)):
                    continue
                matches.append(str(resolved.relative_to(_sandbox_root(context))))
            else:
                matches.append(str(p))

        return _ok("\n".join(matches))
    except Exception as e:  # noqa: BLE001
        return _err(str(e))


def read_file_handler(context: RunContext, args: dict[str, Any]) -> ToolResult:
    raw = str(args.get("path", ""))
    if not raw:
        return _err("path is required")
    try:
        path = _resolve_path_in_sandbox(context, raw) if context.sandbox else Path(raw)
        text = path.read_text(encoding="utf-8", errors="replace")
        return _ok(text)
    except Exception as e:  # noqa: BLE001
        return _err(str(e))


def write_file_handler(context: RunContext, args: dict[str, Any]) -> ToolResult:
    raw = str(args.get("path", ""))
    content = str(args.get("content", ""))
    if not raw:
        return _err("path is required")
    try:
        path = _resolve_path_in_sandbox(context, raw) if context.sandbox else Path(raw)

        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return _ok(f"wrote {len(content)} chars to {_display_path(context, path)}")
    except Exception as e:  # noqa: BLE001
        return _err(str(e))


def run_shell_handler(context: RunContext, args: dict[str, Any]) -> ToolResult:
    if context.sandbox and not context.allow_run_shell:
        return _err("run_shell is disabled in sandbox mode")

    command = args.get("command")
    if command is None:
        command = args.get("cmd")

    if not command:
        return _err("command is required")

    if context.sandbox and not isinstance(command, list):
        return _err("sandbox requires cmd as a list (no shell string)")

    try:
        if isinstance(command, list):
            completed = subprocess.run(
                [str(c) for c in command],
                shell=False,
                cwd=context.cwd,
                capture_output=True,
                text=True,
                timeout=context.timeout_s,
            )
        else:
            completed = subprocess.run(
                str(command),
                shell=True,
                cwd=context.cwd,
                capture_output=True,
                text=True,
                timeout=context.timeout_s,
            )

        stdout = completed.stdout or ""
        stderr = completed.stderr or ""
        output = "".join(
            [
                f"exit_code: {completed.returncode}\n",
                "--- stdout ---\n",
                stdout,
                "\n--- stderr ---\n",
                stderr,
            ]
        )
        return ToolResult(ok=completed.returncode == 0, output=output)
    except subprocess.TimeoutExpired:
        return _err(f"command timed out after {context.timeout_s}s")
    except Exception as e:  # noqa: BLE001
        return _err(str(e))


def builtin_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="list_dir",
            description="List directory entries",
            args_schema={"type": "object", "properties": {"path": {"type": "string"}}},
            handler=list_dir_handler,
        ),
        ToolSpec(
            name="glob",
            description="Glob files with pattern",
            args_schema={
                "type": "object",
                "properties": {"pattern": {"type": "string"}, "base": {"type": "string"}},
            },
            handler=glob_handler,
        ),
        ToolSpec(
            name="read_file",
            description="Read a UTF-8 text file",
            args_schema={"type": "object", "properties": {"path": {"type": "string"}}},
            handler=read_file_handler,
        ),
        ToolSpec(
            name="write_file",
            description="Write a UTF-8 text file",
            args_schema={
                "type": "object",
                "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
            },
            handler=write_file_handler,
        ),
        ToolSpec(
            name="run_shell",
            description="Run a shell command",
            args_schema={
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "cmd": {"type": "array", "items": {"type": "string"}},
                },
            },
            handler=run_shell_handler,
        ),
    ]
