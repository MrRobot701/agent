from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any

import httpx

from villager.core.ledger.db import LedgerDB
from villager.core.ledger.events import append_event


@dataclass(frozen=True)
class ChatResponse:
    text: str
    usage: dict[str, Any] | None
    raw: dict[str, Any]


class ModelGatewayError(RuntimeError):
    pass


def _digest_messages(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for m in messages:
        out.append(
            {
                "role": m.get("role", ""),
                "content_preview": (m.get("content", "") or "")[:200],
            }
        )
    return out


class OpenAiCompatModelGateway:
    def __init__(
        self,
        *,
        ledger_db: LedgerDB,
        base_url: str,
        api_key_env: str | None,
        timeout_s: float = 60,
    ) -> None:
        self._ledger_db = ledger_db
        self._base_url = base_url.rstrip("/")
        self._api_key_env = api_key_env
        self._timeout_s = timeout_s

    async def chat(
        self,
        *,
        run_id: str,
        agent: str,
        node_id: str | None,
        model: str,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> ChatResponse:
        url = self._base_url + "/chat/completions"

        headers: dict[str, str] = {}
        if self._api_key_env:
            api_key = os.environ.get(self._api_key_env, "")
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"

        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
        }
        if temperature is not None:
            payload["temperature"] = temperature
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=float(self._timeout_s)) as client:
                resp = await client.post(url, json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()
        except Exception as e:  # noqa: BLE001
            raise ModelGatewayError(str(e)) from e
        latency_ms = int((time.perf_counter() - start) * 1000)

        choice0 = (data.get("choices") or [{}])[0]
        text = ((choice0.get("message") or {}).get("content")) or ""
        usage = data.get("usage")

        append_event(
            self._ledger_db,
            run_id=run_id,
            type="model_called",
            payload={
                "provider": "openai_compat",
                "model": model,
                "agent": agent,
                "node_id": node_id,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "messages_digest": _digest_messages(messages),
                "usage": usage,
                "latency_ms": latency_ms,
                "response_preview": text[:500],
            },
        )

        return ChatResponse(text=text, usage=usage, raw=data)
