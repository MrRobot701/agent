from __future__ import annotations

from pathlib import Path

import pytest

from villager.core.ledger.db import LedgerDB, init_db
from villager.core.ledger.events import create_run, get_events
from villager.village.config import load_village_config
from villager.village.model_selection import (
    ModelSelectionError,
    append_model_selected_event,
    select_model_for_agent,
)


def _write_cfg(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "village.yaml"
    path.write_text(text.strip(), encoding="utf-8")
    return path


def test_select_model_fixed_prefer_tier(tmp_path: Path) -> None:
    cfg_path = _write_cfg(
        tmp_path,
        """
llm:
  gateway:
    type: litellm_proxy
    base_url: http://localhost:4000/v1
  models:
    - name: gpt
      provider: openai
      tier: cheap
    - name: claude
      provider: anthropic
      tier: medium
    - name: gemini
      provider: google
      tier: expensive
  routing:
    defaults:
      planner: cheap
      worker: medium
      verifier: medium
    overrides:
      - match: { task_type: final_synthesis }
        use_tier: expensive

mcp:
  servers: []
  tool_allowlist: []

agents:
  - name: planner
    role: Planner
    skills: []
    llm:
      mode: fixed
      model: gpt

  - name: coder
    role: Builder
    skills: []
    llm:
      mode: prefer
      models: [claude, gemini]

  - name: critic
    role: Verifier
    skills: []
    llm:
      mode: tier
      tier_role: verifier
""",
    )

    cfg = load_village_config(cfg_path)

    planner = next(a for a in cfg.agents if a.name == "planner")
    sel_planner = select_model_for_agent(cfg, agent=planner)
    assert sel_planner.mode == "fixed"
    assert sel_planner.chosen_model == "gpt"

    coder = next(a for a in cfg.agents if a.name == "coder")
    sel_coder = select_model_for_agent(cfg, agent=coder)
    assert sel_coder.mode == "prefer"
    assert sel_coder.chosen_model == "claude"

    critic = next(a for a in cfg.agents if a.name == "critic")
    sel_critic = select_model_for_agent(cfg, agent=critic)
    assert sel_critic.mode == "tier"
    assert sel_critic.tier == "medium"
    assert sel_critic.chosen_model == "claude"

    sel_critic_override = select_model_for_agent(cfg, agent=critic, task_type="final_synthesis")
    assert sel_critic_override.mode == "tier"
    assert sel_critic_override.tier == "expensive"
    assert sel_critic_override.chosen_model == "gemini"


def test_select_model_unknown_fixed_model_raises(tmp_path: Path) -> None:
    cfg_path = _write_cfg(
        tmp_path,
        """
llm:
  gateway:
    type: litellm_proxy
    base_url: http://localhost:4000/v1
  models:
    - name: gpt
      provider: openai
      tier: cheap

mcp:
  servers: []
  tool_allowlist: []

agents:
  - name: planner
    role: Planner
    skills: []
    llm:
      mode: fixed
      model: does-not-exist
""",
    )

    cfg = load_village_config(cfg_path)
    planner = cfg.agents[0]

    with pytest.raises(ModelSelectionError):
        select_model_for_agent(cfg, agent=planner)


def test_model_selected_event_appended(tmp_path: Path) -> None:
    cfg_path = _write_cfg(
        tmp_path,
        """
llm:
  gateway:
    type: litellm_proxy
    base_url: http://localhost:4000/v1
  models:
    - name: gpt
      provider: openai
      tier: cheap

mcp:
  servers: []
  tool_allowlist: []

agents:
  - name: planner
    role: Planner
    skills: []
    llm:
      mode: fixed
      model: gpt
""",
    )

    cfg = load_village_config(cfg_path)
    agent = cfg.agents[0]
    selection = select_model_for_agent(cfg, agent=agent)

    db = LedgerDB(path=tmp_path / "ledger.sqlite3")
    init_db(db)
    run_id = create_run(db, input_text="select", profile="village", cwd=str(tmp_path))

    append_model_selected_event(
        db,
        run_id=run_id,
        agent=agent.name,
        node_id="n1",
        selection=selection,
    )

    events = get_events(db, run_id=run_id)
    model_selected = next(e for e in events if e.type == "model_selected")

    assert model_selected.payload["agent"] == "planner"
    assert model_selected.payload["node_id"] == "n1"
    assert model_selected.payload["mode"] == "fixed"
    assert model_selected.payload["chosen_model"] == "gpt"
    assert model_selected.payload["fallback_index"] == 0
    assert isinstance(model_selected.payload["params"], dict)
