from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest

from villager.core.autogen_engine import run_autogen_group_chat
from villager.core.config import AppConfig, Config, PolicyConfig, ProfileConfig, ToolsConfig
from villager.core.context import RunContext
from villager.core.ledger.db import LedgerDB, init_db
from villager.core.ledger.events import create_run, get_events
from villager.core.model_router import ModelResponse
from villager.core.tools.builtins import builtin_tools
from villager.core.tools.executor import ToolExecutor
from villager.core.tools.registry import ToolRegistry

pytest.importorskip("autogen_agentchat")
pytest.importorskip("autogen_core")


class _DummyRouter:
    def __init__(self, *, tool_call_style: str) -> None:
        self._executor_calls = 0
        self._tool_call_style = tool_call_style

    async def complete(
        self,
        *,
        run_id: str,
        profile_name: str,
        profile: ProfileConfig,
        messages: list[dict[str, str]],
    ) -> ModelResponse:
        _ = (run_id, profile_name, profile)

        system = (messages[0].get("content") or "").lower()
        if "planner agent" in system:
            return ModelResponse(
                text="Plan: use tools, then summarize.", provider="dummy", model="dummy"
            )

        if "reviewer agent" in system:
            return ModelResponse(
                text="Looks consistent. Finalizer can answer.", provider="dummy", model="dummy"
            )

        if "finalizer agent" in system:
            return ModelResponse(text="Final answer\nTERMINATE", provider="dummy", model="dummy")

        # Executor: first call triggers a tool call, second returns final.
        self._executor_calls += 1
        if self._executor_calls == 1:
            if self._tool_call_style == "action_arguments":
                payload = {
                    "action": "run_shell",
                    "arguments": {"cmd": [sys.executable, "-c", "print('pong')"]},
                }
                return ModelResponse(
                    text=(
                        "<|channel|>commentary to=executor <|constrain|>json<|message|>"
                        + json.dumps(payload)
                    ),
                    provider="dummy",
                    model="dummy",
                )

            return ModelResponse(
                text=json.dumps(
                    {
                        "type": "tool_call",
                        "tool": "run_shell",
                        "args": {"cmd": [sys.executable, "-c", "print('pong')"]},
                    }
                ),
                provider="dummy",
                model="dummy",
            )

        return ModelResponse(
            text=json.dumps({"type": "final", "text": "Executor report"}),
            provider="dummy",
            model="dummy",
        )


def test_autogen_engine_group_chat_runs_and_executes_tools(tmp_path: Path) -> None:
    db = LedgerDB(path=tmp_path / "ledger.sqlite3")
    init_db(db)
    run_id = create_run(db, input_text="autogen", profile="lmstudio", cwd=str(tmp_path))

    cfg = Config(
        app=AppConfig(
            data_dir=tmp_path,
            sqlite_path=tmp_path / "ledger.sqlite3",
            default_profile="lmstudio",
            max_steps=10,
        ),
        profiles={
            "lmstudio": ProfileConfig(
                kind="openai_compat",
                base_url="http://127.0.0.1:1234/v1",
                model="dummy",
                temperature=0.0,
                timeout_s=10,
            )
        },
        tools=ToolsConfig(timeout_s=10, max_output_chars=20_000),
        policy=PolicyConfig(mode="permissive", require_approval_for=[]),
    )

    ctx = RunContext(
        run_id=run_id,
        profile="lmstudio",
        cwd=tmp_path,
        max_steps=10,
        debug=False,
        timeout_s=10,
        max_output_chars=20_000,
    )

    reg = ToolRegistry.empty()
    reg.register(next(t for t in builtin_tools() if t.name == "run_shell"))
    tool_executor = ToolExecutor(registry=reg, ledger_db=db)

    router = _DummyRouter(tool_call_style="tool_call")

    async def _go() -> None:
        res = await run_autogen_group_chat(
            cfg=cfg,
            context=ctx,
            model_router=router,  # type: ignore[arg-type]
            tool_executor=tool_executor,
            user_task="do the thing",
        )

        assert res.ok
        assert res.text == "Final answer"

    asyncio.run(_go())

    events = get_events(db, run_id=run_id)
    assert any(e.type == "tool_called" for e in events)
    assert any(e.type == "tool_result" for e in events)

    tool_result = next(e for e in events if e.type == "tool_result")
    assert tool_result.payload.get("ok") is True
