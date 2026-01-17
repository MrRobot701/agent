from __future__ import annotations

import asyncio
import json
from pathlib import Path

from villager.core.context import RunContext
from villager.core.ledger.db import LedgerDB, init_db
from villager.core.ledger.events import append_event, create_run, get_events
from villager.village.config import load_village_config
from villager.village.loop_runner import run_loop
from villager.village.model_gateway import ChatResponse
from villager.village.tool_gateway import McpToolGateway


class _DummyModelGateway:
    def __init__(self, *, ledger_db: LedgerDB) -> None:
        self._ledger_db = ledger_db

    async def chat(
        self,
        *,
        run_id: str,
        agent: str,
        node_id: str | None,
        model: str,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> ChatResponse:
        _ = (messages, temperature, max_tokens)

        if node_id == "plan":
            text = json.dumps({"type": "final", "text": "plan"})
        elif node_id == "build_1":
            text = json.dumps({"type": "final", "text": "candidate"})
        elif node_id == "verify_1":
            text = json.dumps({"type": "final", "text": "PASS"})
        else:
            raise AssertionError(f"unexpected node_id: {node_id!r} (agent={agent!r})")

        append_event(
            self._ledger_db,
            run_id=run_id,
            type="model_called",
            payload={"provider": "dummy", "model": model, "agent": agent, "node_id": node_id},
        )

        return ChatResponse(text=text, usage=None, raw={})


def test_run_loop_stops_on_pass(tmp_path: Path) -> None:
    cfg_path = tmp_path / "village.yaml"
    cfg_path.write_text(
        """
llm:
  gateway:
    type: litellm_proxy
    base_url: http://localhost:4000/v1
  models:
    - name: gpt
      provider: openai

mcp: {}

agents:
  - name: planner
    role: Planner
    llm:
      mode: fixed
      model: gpt
  - name: coder
    role: Builder
    llm:
      mode: fixed
      model: gpt
  - name: critic
    role: Verifier
    llm:
      mode: fixed
      model: gpt
""".strip(),
        encoding="utf-8",
    )

    cfg = load_village_config(cfg_path)

    db = LedgerDB(path=tmp_path / "ledger.sqlite3")
    init_db(db)
    run_id = create_run(db, input_text="loop", profile="village", cwd=str(tmp_path))

    ctx = RunContext(
        run_id=run_id,
        profile="village",
        cwd=tmp_path,
        max_steps=10,
        debug=False,
        timeout_s=10,
        max_output_chars=20_000,
    )

    async def _go() -> None:
        tool_gateway = McpToolGateway(cfg=cfg)
        model_gateway = _DummyModelGateway(ledger_db=db)

        res = await run_loop(
            cfg=cfg,
            ledger_db=db,
            context=ctx,
            model_gateway=model_gateway,  # type: ignore[arg-type]
            tool_gateway=tool_gateway,
            task="Say hi",
            max_iters=3,
        )

        assert res.ok
        assert res.final_text == "candidate"
        assert res.iters == 1

    asyncio.run(_go())

    events = get_events(db, run_id=run_id)
    types = [e.type for e in events]
    assert "loop_started" in types
    assert "loop_iter_started" in types
    assert "loop_iter_completed" in types
    assert "loop_completed" in types
