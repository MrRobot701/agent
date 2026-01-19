"""Pydantic request/response models for the control plane API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel


class RunStartRequest(BaseModel):
    """Request body for POST /runs."""

    task: str
    arch: Literal["dag", "loop", "cluster"] = "dag"
    config_path: str
    debug: bool = False


class RunStartResponse(BaseModel):
    """Response body for POST /runs."""

    run_id: str
    ok: bool
    final_text: str
    stats: dict[str, Any]


class RunItem(BaseModel):
    """A single run item returned by GET /runs."""

    run_id: str
    created_at: str
    status: str
    profile: str
    input_text: str


class EventItem(BaseModel):
    """A single event item returned by GET /runs/{run_id}/events."""

    ts: str
    seq: int
    type: str
    payload: dict[str, Any]


class HealthResponse(BaseModel):
    """Response body for GET /health."""

    ok: bool = True
