from __future__ import annotations

from pathlib import Path

from villager.village.config import load_village_config


def test_example_village_yaml_loads() -> None:
    cfg_path = Path(__file__).resolve().parents[1] / "configs" / "village.yaml"
    cfg = load_village_config(cfg_path)

    assert cfg.llm.gateway.base_url
    assert cfg.mcp.tool_allowlist


def test_load_village_config_interpolates_env(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("BASE_URL", "http://example.invalid/v1")

    cfg_path = tmp_path / "village.yaml"
    cfg_path.write_text(
        """
llm:
  gateway:
    type: litellm_proxy
    base_url: ${BASE_URL}
  models: []

mcp:
  servers: []
  tool_allowlist: []
""".strip(),
        encoding="utf-8",
    )

    cfg = load_village_config(cfg_path)
    assert cfg.llm.gateway.base_url == "http://example.invalid/v1"


def test_load_village_config_parses_agent_llm_modes(tmp_path: Path) -> None:
    cfg_path = tmp_path / "village.yaml"
    cfg_path.write_text(
        """
llm:
  gateway:
    type: litellm_proxy
    base_url: http://localhost:4000/v1
  models: []

mcp:
  servers: []
  tool_allowlist: []

agents:
  - name: planner
    role: Planner
    skills: []
    llm:
      mode: fixed
      model: gpt-4o-mini

  - name: coder
    role: Builder
    skills: []
    llm:
      mode: prefer
      models: [claude-3.5-sonnet, gemini-1.5-pro]

  - name: critic
    role: Verifier
    skills: []
    llm:
      mode: tier
      tier_role: verifier
""".strip(),
        encoding="utf-8",
    )

    cfg = load_village_config(cfg_path)
    assert cfg.agents[0].llm is not None
    assert cfg.agents[0].llm.mode == "fixed"
    assert cfg.agents[1].llm is not None
    assert cfg.agents[1].llm.mode == "prefer"
    assert cfg.agents[2].llm is not None
    assert cfg.agents[2].llm.mode == "tier"
