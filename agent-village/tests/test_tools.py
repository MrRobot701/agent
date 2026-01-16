from __future__ import annotations

import sys
from pathlib import Path

from villager.core.context import RunContext
from villager.core.ledger.db import LedgerDB, init_db
from villager.core.ledger.events import create_run, get_events
from villager.core.tools.builtins import run_shell_handler
from villager.core.tools.executor import ToolExecutor
from villager.core.tools.registry import ToolRegistry
from villager.core.tools.schemas import ToolResult, ToolSpec


def test_tool_executor_caps_output_and_logs(tmp_path: Path) -> None:
    db = LedgerDB(path=tmp_path / "ledger.sqlite3")
    init_db(db)
    run_id = create_run(db, input_text="tools", profile="local", cwd=str(tmp_path))

    def big_output_handler(context: RunContext, args: dict[str, object]) -> ToolResult:
        _ = (context, args)
        return ToolResult(ok=True, output="x" * 200)

    reg = ToolRegistry.empty()
    reg.register(
        ToolSpec(
            name="big",
            description="big output",
            args_schema={"type": "object"},
            handler=big_output_handler,
        )
    )

    executor = ToolExecutor(registry=reg, ledger_db=db)
    ctx = RunContext(
        run_id=run_id,
        profile="local",
        cwd=tmp_path,
        max_steps=3,
        debug=False,
        timeout_s=1,
        max_output_chars=50,
    )

    res = executor.run(ctx, tool_name="big", args={})
    assert res.ok
    assert "[truncated to 50 chars]" in res.output

    events = get_events(db, run_id=run_id)
    types = [e.type for e in events]
    assert "tool_called" in types
    assert "tool_result" in types

    tool_result = next(e for e in events if e.type == "tool_result")
    assert isinstance(tool_result.payload.get("latency_ms"), int)


def test_run_shell_accepts_cmd_list(tmp_path: Path) -> None:
    ctx = RunContext(
        run_id="r",
        profile="local",
        cwd=tmp_path,
        max_steps=1,
        debug=False,
        timeout_s=10,
        max_output_chars=10_000,
    )

    res = run_shell_handler(ctx, {"cmd": [sys.executable, "-c", "print('hello')"]})
    assert res.ok
    assert "exit_code: 0" in res.output
    assert "hello" in res.output


def test_run_shell_cmd_list_nonzero_exit_sets_ok_false(tmp_path: Path) -> None:
    ctx = RunContext(
        run_id="r",
        profile="local",
        cwd=tmp_path,
        max_steps=1,
        debug=False,
        timeout_s=10,
        max_output_chars=10_000,
    )

    res = run_shell_handler(ctx, {"cmd": [sys.executable, "-c", "import sys; sys.exit(3)"]})
    assert not res.ok
    assert "exit_code: 3" in res.output
    assert res.error is None


def test_run_shell_accepts_command_string(tmp_path: Path) -> None:
    ctx = RunContext(
        run_id="r",
        profile="local",
        cwd=tmp_path,
        max_steps=1,
        debug=False,
        timeout_s=10,
        max_output_chars=10_000,
    )

    res = run_shell_handler(ctx, {"command": "echo hello"})
    assert res.ok
    assert "hello" in res.output


def test_run_shell_missing_command_returns_error(tmp_path: Path) -> None:
    ctx = RunContext(
        run_id="r",
        profile="local",
        cwd=tmp_path,
        max_steps=1,
        debug=False,
        timeout_s=10,
        max_output_chars=10_000,
    )

    res = run_shell_handler(ctx, {})
    assert not res.ok
    assert res.error == "command is required"
