from __future__ import annotations

import subprocess
from pathlib import Path

import yaml
from typer.testing import CliRunner

from villager.interfaces.village_cli.main import app
from villager.village.config import load_village_config


def test_docker_compose_defines_litellm_service() -> None:
    compose_path = Path("docker-compose.yml")
    data = yaml.safe_load(compose_path.read_text(encoding="utf-8"))

    services = data["services"]
    litellm = services["litellm"]

    ports = litellm.get("ports") or []
    assert "4000:4000" in ports

    volumes = litellm.get("volumes") or []
    assert any("litellm.config.yaml" in v for v in volumes)


def test_litellm_config_defines_expected_model() -> None:
    config_path = Path("litellm.config.yaml")
    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))

    model_list = data["model_list"]
    assert any(m.get("model_name") == "gpt-4o-mini" for m in model_list)


def test_demo_configs_validate() -> None:
    examples_dir = Path("agent-village") / "configs" / "examples"

    for name in ["dag_demo.yaml", "loop_demo.yaml", "cluster_demo.yaml"]:
        cfg = load_village_config(examples_dir / name)
        assert cfg.llm.gateway.base_url.endswith("/v1")


def test_village_up_runs_docker_compose(tmp_path: Path, monkeypatch) -> None:
    compose_file = tmp_path / "docker-compose.yml"
    compose_file.write_text("services: {}", encoding="utf-8")

    calls: list[list[str]] = []

    def fake_run(cmd: list[str], *, check: bool) -> None:
        assert check is True
        calls.append(cmd)

    monkeypatch.setattr(subprocess, "run", fake_run)

    runner = CliRunner()
    result = runner.invoke(app, ["up", "--compose-file", str(compose_file), "--no-detach"])

    assert result.exit_code == 0
    assert calls == [["docker", "compose", "-f", str(compose_file), "up"]]
