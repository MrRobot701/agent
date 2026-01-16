from __future__ import annotations

from pathlib import Path

from villager.core.config import PolicyConfig
from villager.core.context import RunContext
from villager.core.ledger.db import LedgerDB, init_db
from villager.core.ledger.events import create_run, get_events
from villager.core.policy.engine import PolicyEngine
from villager.core.tools.executor import ToolExecutor
from villager.core.tools.registry import ToolRegistry
from villager.core.tools.schemas import ToolResult, ToolSpec


def test_policy_requires_approval_when_configured(tmp_path: Path) -> None:
    db = LedgerDB(path=tmp_path / "ledger.sqlite3")
    init_db(db)
    run_id = create_run(db, input_text="policy", profile="local", cwd=str(tmp_path))

    def handler(context: RunContext, args: dict[str, object]) -> ToolResult:
        _ = (context, args)
        return ToolResult(ok=True, output="ok")

    reg = ToolRegistry.empty()
    reg.register(
        ToolSpec(name="big", description="", args_schema={"type": "object"}, handler=handler)
    )

    policy = PolicyEngine(
        PolicyConfig(mode="gated", require_approval_for=["big"]), auto_approve=False
    )
    executor = ToolExecutor(registry=reg, ledger_db=db, policy_engine=policy)

    ctx = RunContext(
        run_id=run_id,
        profile="local",
        cwd=tmp_path,
        max_steps=1,
        debug=False,
        timeout_s=1,
        max_output_chars=100,
    )

    res = executor.run(ctx, tool_name="big", args={})
    assert not res.ok
    assert res.error == "approval required"

    events = get_events(db, run_id=run_id)
    types = [e.type for e in events]
    assert "policy_decision" in types
    assert "approval_requested" in types
    assert "tool_result" in types
