from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any

import httpx

from villager.core.config import ProfileConfig
from villager.core.ledger.db import LedgerDB
from villager.core.ledger.events import append_event


@dataclass(frozen=True)
class ModelResponse:
    text: str
    provider: str
    model: str
    usage: dict[str, Any] | None = None
    raw: dict[str, Any] | None = None


class ModelRouter:
    def __init__(self, *, ledger_db: LedgerDB) -> None:
        self._ledger_db = ledger_db

    async def complete(
        self,
        *,
        run_id: str,
        profile_name: str,
        profile: ProfileConfig,
        messages: list[dict[str, str]],
    ) -> ModelResponse:
        if profile.env:
            for k, v in profile.env.items():
                if v:
                    os.environ.setdefault(k, v)

        if profile.kind == "ollama":
            return await _ollama_chat(
                self._ledger_db,
                run_id=run_id,
                profile_name=profile_name,
                profile=profile,
                messages=messages,
            )

        # Generic OpenAI-compatible endpoint (works with OpenAI and many proxies)
        if profile.kind in {"openai_compat", "litellm"}:
            return await _openai_compat_chat(
                self._ledger_db,
                run_id=run_id,
                profile_name=profile_name,
                profile=profile,
                messages=messages,
            )

        raise ValueError(f"unknown profile kind: {profile.kind}")


async def _ollama_chat(
    ledger_db: LedgerDB,
    *,
    run_id: str,
    profile_name: str,
    profile: ProfileConfig,
    messages: list[dict[str, str]],
) -> ModelResponse:
    url = profile.base_url.rstrip("/") + "/api/chat"
    payload = {
        "model": profile.model,
        "messages": messages,
        "options": {"temperature": profile.temperature},
        "stream": False,
    }

    start = time.perf_counter()
    async with httpx.AsyncClient(timeout=float(profile.timeout_s)) as client:
        resp = await client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
    latency_ms = int((time.perf_counter() - start) * 1000)

    text = (data.get("message") or {}).get("content") or ""
    append_event(
        ledger_db,
        run_id=run_id,
        type="model_called",
        payload={
            "profile": profile_name,
            "provider": "ollama",
            "model": profile.model,
            "temperature": profile.temperature,
            "messages_digest": _digest_messages(messages),
            "latency_ms": latency_ms,
            "response_preview": text[:500],
        },
    )
    return ModelResponse(text=text, provider="ollama", model=profile.model, raw=data)


async def _openai_compat_chat(
    ledger_db: LedgerDB,
    *,
    run_id: str,
    profile_name: str,
    profile: ProfileConfig,
    messages: list[dict[str, str]],
) -> ModelResponse:
    base = profile.base_url.rstrip("/")
    url = base + "/chat/completions"

    headers = {}
    # OpenAI-compatible auth; if using a proxy, it may ignore this.
    api_key = os.environ.get("OPENAI_API_KEY", "")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {
        "model": profile.model,
        "messages": messages,
        "temperature": profile.temperature,
        "stream": False,
    }

    start = time.perf_counter()
    async with httpx.AsyncClient(timeout=float(profile.timeout_s)) as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()
    latency_ms = int((time.perf_counter() - start) * 1000)

    choice0 = (data.get("choices") or [{}])[0]
    text = ((choice0.get("message") or {}).get("content")) or ""
    usage = data.get("usage")

    append_event(
        ledger_db,
        run_id=run_id,
        type="model_called",
        payload={
            "profile": profile_name,
            "provider": "openai_compat",
            "model": profile.model,
            "temperature": profile.temperature,
            "messages_digest": _digest_messages(messages),
            "usage": usage,
            "latency_ms": latency_ms,
            "response_preview": text[:500],
        },
    )
    return ModelResponse(
        text=text, provider="openai_compat", model=profile.model, usage=usage, raw=data
    )


def _digest_messages(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    # Avoid logging entire prompts; keep small previews.
    out: list[dict[str, str]] = []
    for m in messages:
        out.append(
            {
                "role": m.get("role", ""),
                "content_preview": (m.get("content", "") or "")[:200],
            }
        )
    return out
