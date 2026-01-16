from __future__ import annotations

from pathlib import Path

from villager.core.config import load_config


def test_config_env_interpolation(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "secret")

    cfg_path = tmp_path / "villager.yaml"
    cfg_path.write_text(
        """
app:
  data_dir: .villager
  sqlite_path: .villager/ledger.sqlite3

profiles:
  hosted:
    kind: openai_compat
    base_url: https://api.openai.com/v1
    model: gpt-4o-mini
    env:
      OPENAI_API_KEY: ${OPENAI_API_KEY}
""".strip(),
        encoding="utf-8",
    )

    cfg = load_config(cfg_path)
    assert cfg.profiles["hosted"].env is not None
    assert cfg.profiles["hosted"].env["OPENAI_API_KEY"] == "secret"
    # Verify default timeout
    assert cfg.profiles["hosted"].timeout_s == 60


def test_config_timeout(tmp_path: Path) -> None:
    cfg_path = tmp_path / "timeout.yaml"
    cfg_path.write_text(
        """
profiles:
  slow_model:
    kind: ollama
    base_url: http://localhost:11434
    model: llama3
    timeout_s: 300
""".strip(),
        encoding="utf-8",
    )

    cfg = load_config(cfg_path)
    assert cfg.profiles["slow_model"].timeout_s == 300
