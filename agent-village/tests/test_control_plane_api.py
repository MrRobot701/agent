"""Tests for the FastAPI control plane API."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import pytest
from fastapi.testclient import TestClient

from villager.core.ledger.db import LedgerDB
from villager.services.api.app import create_app


async def fake_executor(
    cfg_path: Path,
    task: str,
    arch: Literal["dag", "loop", "cluster"],
    ledger_db: LedgerDB,
    run_id: str,
    debug: bool,
) -> tuple[bool, str, dict[str, Any]]:
    """Fake run executor for testing (does not call any models)."""
    return (True, f"Fake result for: {task}", {"arch": arch, "fake": True})


async def failing_executor(
    cfg_path: Path,
    task: str,
    arch: Literal["dag", "loop", "cluster"],
    ledger_db: LedgerDB,
    run_id: str,
    debug: bool,
) -> tuple[bool, str, dict[str, Any]]:
    """Fake executor that raises an exception."""
    raise RuntimeError("Simulated executor failure")


@pytest.fixture
def test_app(tmp_path: Path) -> TestClient:
    """Create a test client with a temporary ledger database."""
    ledger_path = tmp_path / "ledger.sqlite3"
    app = create_app(ledger_path=ledger_path, run_executor=fake_executor)
    return TestClient(app)


@pytest.fixture
def failing_app(tmp_path: Path) -> TestClient:
    """Create a test client with a failing executor."""
    ledger_path = tmp_path / "ledger.sqlite3"
    app = create_app(ledger_path=ledger_path, run_executor=failing_executor)
    return TestClient(app)


def test_health_returns_ok(test_app: TestClient) -> None:
    """GET /health should return ok=true."""
    response = test_app.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True


def test_post_runs_creates_run_and_returns_result(test_app: TestClient) -> None:
    """POST /runs should create a run and return run_id + ok + final_text."""
    response = test_app.post(
        "/runs",
        json={
            "task": "Test task",
            "arch": "dag",
            "config_path": "configs/village.yaml",
        },
    )
    assert response.status_code == 200
    data = response.json()

    assert "run_id" in data
    assert len(data["run_id"]) == 32  # uuid hex
    assert data["ok"] is True
    assert "Fake result for: Test task" in data["final_text"]
    assert data["stats"]["arch"] == "dag"
    assert data["stats"]["fake"] is True


def test_post_runs_with_executor_failure(failing_app: TestClient) -> None:
    """POST /runs should return ok=false when executor fails (not HTTP 500)."""
    response = failing_app.post(
        "/runs",
        json={
            "task": "Test task",
            "arch": "dag",
            "config_path": "configs/village.yaml",
        },
    )
    assert response.status_code == 200
    data = response.json()

    assert "run_id" in data
    assert data["ok"] is False
    assert "Simulated executor failure" in data["final_text"]


def test_get_runs_returns_list(test_app: TestClient) -> None:
    """GET /runs should return a list of runs."""
    # Create a run first.
    test_app.post(
        "/runs",
        json={
            "task": "First task",
            "arch": "dag",
            "config_path": "configs/village.yaml",
        },
    )

    response = test_app.get("/runs")
    assert response.status_code == 200
    data = response.json()

    assert isinstance(data, list)
    assert len(data) >= 1

    run = data[0]
    assert "run_id" in run
    assert "created_at" in run
    assert run["status"] == "completed"
    assert run["profile"] == "api"
    assert run["input_text"] == "First task"


def test_get_runs_with_limit(test_app: TestClient) -> None:
    """GET /runs?limit=N should respect the limit."""
    # Create multiple runs.
    for i in range(3):
        test_app.post(
            "/runs",
            json={
                "task": f"Task {i}",
                "arch": "dag",
                "config_path": "configs/village.yaml",
            },
        )

    response = test_app.get("/runs?limit=2")
    assert response.status_code == 200
    data = response.json()

    assert isinstance(data, list)
    assert len(data) == 2


def test_get_run_events_includes_run_started_and_ended(test_app: TestClient) -> None:
    """GET /runs/{run_id}/events should include run_started and run_ended events."""
    # Create a run.
    create_response = test_app.post(
        "/runs",
        json={
            "task": "Event test task",
            "arch": "dag",
            "config_path": "configs/village.yaml",
        },
    )
    run_id = create_response.json()["run_id"]

    response = test_app.get(f"/runs/{run_id}/events")
    assert response.status_code == 200
    data = response.json()

    assert isinstance(data, list)
    assert len(data) >= 2

    event_types = [ev["type"] for ev in data]
    assert "run_started" in event_types
    assert "run_ended" in event_types

    # Check event structure.
    for ev in data:
        assert "ts" in ev
        assert "seq" in ev
        assert "type" in ev
        assert "payload" in ev
        assert isinstance(ev["payload"], dict)


def test_get_run_events_for_nonexistent_run(test_app: TestClient) -> None:
    """GET /runs/{run_id}/events for a non-existent run should return empty list."""
    response = test_app.get("/runs/nonexistent_run_id/events")
    assert response.status_code == 200
    data = response.json()
    assert data == []


def test_post_runs_with_different_architectures(test_app: TestClient) -> None:
    """POST /runs should accept different architecture values."""
    for arch in ["dag", "loop", "cluster"]:
        response = test_app.post(
            "/runs",
            json={
                "task": f"Test {arch}",
                "arch": arch,
                "config_path": "configs/village.yaml",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["stats"]["arch"] == arch
