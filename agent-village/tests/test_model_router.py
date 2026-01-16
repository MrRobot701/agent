from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path

import villager.core.model_router as mr
from villager.core.config import ProfileConfig
from villager.core.ledger.db import LedgerDB, init_db
from villager.core.ledger.events import create_run, get_events
from villager.core.model_router import ModelRouter


@dataclass
class _CapturedRequest:
    url: str
    headers: dict[str, str]
    json: dict


class _DummyResponse:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:  # noqa: D401
        return None

    def json(self) -> dict:
        return self._payload


class _DummyAsyncClient:
    captured: _CapturedRequest | None = None

    def __init__(self, *args, **kwargs) -> None:  # noqa: ANN001, D401
        _ = (args, kwargs)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):  # noqa: ANN001
        return False

    async def post(self, url: str, json: dict, headers: dict | None = None):  # noqa: A002
        _DummyAsyncClient.captured = _CapturedRequest(url=url, headers=headers or {}, json=json)
        return _DummyResponse(
            {
                "choices": [{"message": {"content": '{"type":"final","text":"ok"}'}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            }
        )


def test_model_router_openai_compat_adds_auth_and_logs(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setattr(mr.httpx, "AsyncClient", _DummyAsyncClient)

    db = LedgerDB(path=tmp_path / "ledger.sqlite3")
    init_db(db)
    run_id = create_run(db, input_text="router", profile="hosted", cwd=str(tmp_path))

    router = ModelRouter(ledger_db=db)
    profile = ProfileConfig(
        kind="openai_compat",
        base_url="https://api.openai.com/v1",
        model="gpt-4o-mini",
        temperature=0.2,
        env={"OPENAI_API_KEY": "${OPENAI_API_KEY}"},
    )

    async def _go() -> None:
        await router.complete(
            run_id=run_id,
            profile_name="hosted",
            profile=profile,
            messages=[{"role": "user", "content": "hi"}],
        )

    asyncio.run(_go())

    assert _DummyAsyncClient.captured is not None
    assert _DummyAsyncClient.captured.url.endswith("/chat/completions")
    assert _DummyAsyncClient.captured.headers.get("Authorization") == "Bearer k"

    events = get_events(db, run_id=run_id)
    model_called = next(e for e in events if e.type == "model_called")
    assert isinstance(model_called.payload.get("latency_ms"), int)
