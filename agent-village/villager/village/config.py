from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

_ENV_PATTERN = re.compile(r"\$\{([A-Z0-9_]+)\}")


def _interpolate_env(value: object) -> object:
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


class LlmGatewayConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["litellm_proxy", "openai_compat"] = "litellm_proxy"
    base_url: str
    api_key_env: str | None = None


class LlmModelConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    provider: str
    tier: str | None = None


class LlmRoutingDefaults(BaseModel):
    model_config = ConfigDict(extra="forbid")

    planner: str
    worker: str
    verifier: str


class LlmRoutingOverrideMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_type: str | None = None


class LlmRoutingOverride(BaseModel):
    model_config = ConfigDict(extra="forbid")

    match: LlmRoutingOverrideMatch
    use_tier: str


class LlmRoutingConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    defaults: LlmRoutingDefaults
    overrides: list[LlmRoutingOverride] = Field(default_factory=list)


class LlmSelectionConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategy: Literal["fallback", "round_robin", "weighted"] = "fallback"
    retry_on: list[str] = Field(default_factory=list)
    max_retries_per_model: int = 1


class LlmConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gateway: LlmGatewayConfig
    models: list[LlmModelConfig]
    routing: LlmRoutingConfig | None = None
    selection: LlmSelectionConfig | None = None


class AgentLlmParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    temperature: float | None = None
    max_tokens: int | None = None


class AgentLlmFixed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["fixed"]
    model: str
    params: AgentLlmParams = Field(default_factory=AgentLlmParams)


class AgentLlmPrefer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["prefer"]
    models: list[str]
    params: AgentLlmParams = Field(default_factory=AgentLlmParams)


class AgentLlmTier(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["tier"]
    tier_role: Literal["planner", "worker", "verifier"]
    params: AgentLlmParams = Field(default_factory=AgentLlmParams)


AgentLlmConfig = Annotated[
    AgentLlmFixed | AgentLlmPrefer | AgentLlmTier,
    Field(discriminator="mode"),
]


class AgentPromptsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    system: str | None = None


class AgentConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    role: str
    description: str | None = None
    skills: list[str] = Field(default_factory=list)
    llm: AgentLlmConfig | None = None
    prompts: AgentPromptsConfig | None = None


class SkillConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    tools: list[str]
    policies: list[str] = Field(default_factory=list)


class McpServerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    url: str
    transport: Literal["http_sse"] = "http_sse"


class McpConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    servers: list[McpServerConfig] = Field(default_factory=list)
    tool_allowlist: list[str] = Field(default_factory=list)


class DagArchitectureConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["dag"]
    max_steps: int = 30


class LoopArchitectureConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["loop"]
    max_iters: int = 5
    stop_on: list[str] = Field(default_factory=list)


class ClusterArchitectureConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["cluster"]
    concurrency: int = 6
    map_agent: str
    reduce_agent: str


ArchitecturePreset = Annotated[
    DagArchitectureConfig | LoopArchitectureConfig | ClusterArchitectureConfig,
    Field(discriminator="type"),
]


class ArchitecturesConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    presets: dict[str, ArchitecturePreset] = Field(default_factory=dict)


class PolicyWhenConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool: str | None = None
    output_contains: list[str] | None = None


class PolicyRuleConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    when: PolicyWhenConfig
    action: Literal["allow", "block", "require_approval"]


class ApprovalsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backend: Literal["cli"] = "cli"
    timeout_seconds: int = 600


class VillageConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    llm: LlmConfig
    mcp: McpConfig
    skills: list[SkillConfig] = Field(default_factory=list)
    agents: list[AgentConfig] = Field(default_factory=list)
    architectures: ArchitecturesConfig | None = None
    policies: list[PolicyRuleConfig] = Field(default_factory=list)
    approvals: ApprovalsConfig | None = None


def load_village_config(path: Path) -> VillageConfig:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    raw = _interpolate_env(raw)
    if not isinstance(raw, dict):
        raise ValueError("config root must be a mapping")

    return VillageConfig.model_validate(raw)
