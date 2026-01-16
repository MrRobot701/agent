from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

_ENV_PATTERN = re.compile(r"\$\{([A-Z0-9_]+)\}")


def _interpolate_env(value: Any) -> Any:
    if isinstance(value, str):

        def repl(match: re.Match[str]) -> str:
            key = match.group(1)
            return os.environ.get(key, "")

        return _ENV_PATTERN.sub(repl, value)

    if isinstance(value, list):
        return [_interpolate_env(v) for v in value]

    if isinstance(value, dict):
        return {k: _interpolate_env(v) for k, v in value.items()}

    return value


@dataclass(frozen=True)
class ProfileConfig:
    kind: str
    base_url: str
    model: str
    temperature: float = 0.2
    timeout_s: int = 60
    env: dict[str, str] | None = None


@dataclass(frozen=True)
class ToolsConfig:
    timeout_s: int = 30
    max_output_chars: int = 20000
    allowlist: list[str] | None = None


@dataclass(frozen=True)
class AppConfig:
    data_dir: Path
    sqlite_path: Path
    default_profile: str = "local"
    max_steps: int = 20


@dataclass(frozen=True)
class PolicyConfig:
    mode: str = "permissive"
    require_approval_for: list[str] | None = None


@dataclass(frozen=True)
class Config:
    app: AppConfig
    profiles: dict[str, ProfileConfig]
    tools: ToolsConfig
    policy: PolicyConfig


def load_config(path: Path) -> Config:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    raw = _interpolate_env(raw)

    app_raw = raw.get("app", {})
    data_dir = Path(app_raw.get("data_dir", ".villager"))
    sqlite_path = Path(app_raw.get("sqlite_path", data_dir / "ledger.sqlite3"))

    app = AppConfig(
        data_dir=data_dir,
        sqlite_path=sqlite_path,
        default_profile=app_raw.get("default_profile", "local"),
        max_steps=int(app_raw.get("max_steps", 20)),
    )

    profiles_raw = raw.get("profiles", {})
    profiles: dict[str, ProfileConfig] = {}
    for name, p in profiles_raw.items():
        profiles[name] = ProfileConfig(
            kind=str(p.get("kind", "")),
            base_url=str(p.get("base_url", "")),
            model=str(p.get("model", "")),
            temperature=float(p.get("temperature", 0.2)),
            timeout_s=int(p.get("timeout_s", 60)),
            env=dict(p.get("env", {})) or None,
        )

    tools_raw = raw.get("tools", {})
    defaults = tools_raw.get("defaults", {})
    tools = ToolsConfig(
        timeout_s=int(defaults.get("timeout_s", 30)),
        max_output_chars=int(defaults.get("max_output_chars", 20000)),
        allowlist=list(tools_raw.get("allowlist", [])) or None,
    )

    policy_raw = raw.get("policy", {})
    policy = PolicyConfig(
        mode=str(policy_raw.get("mode", "permissive")),
        require_approval_for=list(policy_raw.get("require_approval_for", [])) or None,
    )

    return Config(app=app, profiles=profiles, tools=tools, policy=policy)
