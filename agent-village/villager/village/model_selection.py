from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from villager.core.ledger.db import LedgerDB
from villager.core.ledger.events import append_event
from villager.village.config import (
    AgentConfig,
    AgentLlmFixed,
    AgentLlmPrefer,
    AgentLlmTier,
    VillageConfig,
)


class ModelSelectionError(ValueError):
    pass


@dataclass(frozen=True)
class ModelSelection:
    mode: str
    chosen_model: str
    provider: str | None
    tier: str | None
    fallback_index: int
    params: dict[str, Any]


def _llm_params_dict(agent: AgentConfig) -> dict[str, Any]:
    if agent.llm is None:
        return {}

    params = getattr(agent.llm, "params", None)
    if params is None:
        return {}

    out: dict[str, Any] = {}
    if params.temperature is not None:
        out["temperature"] = params.temperature
    if params.max_tokens is not None:
        out["max_tokens"] = params.max_tokens
    return out


def _model_registry(cfg: VillageConfig) -> dict[str, tuple[str | None, str | None]]:
    # name -> (provider, tier)
    reg: dict[str, tuple[str | None, str | None]] = {}
    for m in cfg.llm.models:
        reg[m.name] = (m.provider, m.tier)
    return reg


def select_model_for_agent(
    cfg: VillageConfig,
    *,
    agent: AgentConfig,
    task_type: str | None = None,
) -> ModelSelection:
    if agent.llm is None:
        raise ModelSelectionError(f"agent {agent.name!r} has no llm config")

    registry = _model_registry(cfg)
    params = _llm_params_dict(agent)

    if isinstance(agent.llm, AgentLlmFixed):
        if agent.llm.model not in registry:
            raise ModelSelectionError(f"unknown model: {agent.llm.model!r}")
        provider, tier = registry[agent.llm.model]
        return ModelSelection(
            mode="fixed",
            chosen_model=agent.llm.model,
            provider=provider,
            tier=tier,
            fallback_index=0,
            params=params,
        )

    if isinstance(agent.llm, AgentLlmPrefer):
        if not agent.llm.models:
            raise ModelSelectionError(f"agent {agent.name!r} prefer list is empty")
        for m in agent.llm.models:
            if m not in registry:
                raise ModelSelectionError(f"unknown model in prefer list: {m!r}")

        chosen = agent.llm.models[0]
        provider, tier = registry[chosen]
        return ModelSelection(
            mode="prefer",
            chosen_model=chosen,
            provider=provider,
            tier=tier,
            fallback_index=0,
            params=params,
        )

    if isinstance(agent.llm, AgentLlmTier):
        if cfg.llm.routing is None:
            raise ModelSelectionError("tier mode requires llm.routing")

        tier_role = agent.llm.tier_role
        chosen_tier = getattr(cfg.llm.routing.defaults, tier_role)

        if task_type:
            for override in cfg.llm.routing.overrides:
                if override.match.task_type and override.match.task_type == task_type:
                    chosen_tier = override.use_tier
                    break

        for m in cfg.llm.models:
            if m.tier == chosen_tier:
                return ModelSelection(
                    mode="tier",
                    chosen_model=m.name,
                    provider=m.provider,
                    tier=chosen_tier,
                    fallback_index=0,
                    params=params,
                )

        raise ModelSelectionError(f"no model found for tier: {chosen_tier!r}")

    raise ModelSelectionError(f"unsupported llm mode: {agent.llm.mode!r}")


def append_model_selected_event(
    db: LedgerDB,
    *,
    run_id: str,
    agent: str,
    node_id: str | None,
    selection: ModelSelection,
    task_type: str | None = None,
) -> int:
    payload: dict[str, Any] = {
        "agent": agent,
        "node_id": node_id,
        "mode": selection.mode,
        "chosen_model": selection.chosen_model,
        "fallback_index": selection.fallback_index,
        "params": selection.params,
    }
    if selection.provider is not None:
        payload["provider"] = selection.provider
    if selection.tier is not None:
        payload["tier"] = selection.tier
    if task_type is not None:
        payload["task_type"] = task_type

    return append_event(db, run_id=run_id, type="model_selected", payload=payload)
