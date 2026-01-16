from __future__ import annotations

from typer.testing import CliRunner

from villager.interfaces.village_cli.main import app


def test_village_help_includes_expected_commands() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "run" in result.stdout
    assert "up" in result.stdout
    assert "runs" in result.stdout
    assert "tools" in result.stdout
    assert "agents" in result.stdout


def test_village_run_is_stubbed() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["run", "hello"])

    assert result.exit_code == 1
    assert "Not implemented yet" in result.stdout
