from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import dataclass
from pathlib import Path

from villager.core.agent_loop import run_agent_loop
from villager.core.config import AppConfig, Config, PolicyConfig, ProfileConfig, ToolsConfig
from villager.core.context import RunContext
from villager.core.ledger.db import LedgerDB, init_db
from villager.core.ledger.events import create_run, get_events
from villager.core.model_router import ModelResponse
from villager.core.tools.builtins import builtin_tools
from villager.core.tools.executor import ToolExecutor
from villager.core.tools.registry import ToolRegistry


@dataclass
class _Call:
    messages: list[dict[str, str]]


class _DummyModelRouter:
    def __init__(self, *, tool_envelope: str, final_text: str) -> None:
        self._tool_envelope = tool_envelope
        self._final_text = final_text
        self.calls: list[_Call] = []

    async def complete(
        self,
        *,
        run_id: str,
        profile_name: str,
        profile: ProfileConfig,
        messages: list[dict[str, str]],
    ) -> ModelResponse:
        _ = (run_id, profile_name, profile)
        self.calls.append(_Call(messages=list(messages)))

        if len(self.calls) == 1:
            return ModelResponse(text=self._tool_envelope, provider="openai_compat", model="dummy")

        return ModelResponse(
            text=json.dumps({"type": "final", "text": self._final_text}),
            provider="openai_compat",
            model="dummy",
        )


def test_agent_loop_parses_lmstudio_tool_envelope_and_executes_tool(tmp_path: Path) -> None:
    db = LedgerDB(path=tmp_path / "ledger.sqlite3")
    init_db(db)

    run_id = create_run(db, input_text="agent loop", profile="local", cwd=str(tmp_path))

    cfg = Config(
        app=AppConfig(
            data_dir=tmp_path,
            sqlite_path=tmp_path / "ledger.sqlite3",
            default_profile="local",
            max_steps=3,
        ),
        profiles={
            "local": ProfileConfig(
                kind="openai_compat",
                base_url="http://example.invalid/v1",
                model="dummy",
                temperature=0.0,
                timeout_s=5,
            )
        },
        tools=ToolsConfig(timeout_s=5, max_output_chars=20_000),
        policy=PolicyConfig(mode="permissive", require_approval_for=[]),
    )

    reg = ToolRegistry.empty()
    reg.register(next(t for t in builtin_tools() if t.name == "run_shell"))
    executor = ToolExecutor(registry=reg, ledger_db=db)

    cmd = [sys.executable, "-c", "print('pong')"]
    tool_envelope = "<|channel|>commentary to=run_shell <|constrain|>json<|message|>" + json.dumps(
        {"cmd": cmd}
    )
    router = _DummyModelRouter(tool_envelope=tool_envelope, final_text="done")

    ctx = RunContext(
        run_id=run_id,
        profile="local",
        cwd=tmp_path,
        max_steps=3,
        debug=False,
        timeout_s=5,
        max_output_chars=20_000,
    )

    async def _go() -> None:
        res = await run_agent_loop(
            cfg=cfg,
            context=ctx,
            model_router=router,  # type: ignore[arg-type]
            tool_executor=executor,
            user_task="run a tool",
        )

        assert res.ok
        assert res.text == "done"
        assert res.steps == 2

    asyncio.run(_go())

    assert len(router.calls) == 2
    last_msg = router.calls[1].messages[-1]
    assert last_msg["role"] == "user"
    assert last_msg["content"].startswith("Tool result:\n")
    assert "pong" in last_msg["content"]

    events = get_events(db, run_id=run_id)
    types = [e.type for e in events]
    assert "tool_called" in types
    assert "tool_result" in types

    tool_called = next(e for e in events if e.type == "tool_called")
    assert tool_called.payload["tool_name"] == "run_shell"
    assert tool_called.payload["args"] == {"cmd": cmd}
