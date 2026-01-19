"""End-to-end integration tests using LM Studio as the model backend.

These tests verify that the FastAPI control plane can execute real runs
against a local LM Studio server.

Requirements:
    - LM Studio running with OpenAI-compatible server enabled
    - At least one model loaded in LM Studio

Run with:
    pytest -m integration tests/integration/

Environment variables (optional):
    LMSTUDIO_BASE_URL: LM Studio server URL (default: http://127.0.0.1:1234/v1)
    LMSTUDIO_MODEL: Model name to use (default: auto-detected)
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from villager.services.api.app import create_app


def generate_lmstudio_config(model: str, base_url: str) -> str:
    """Generate a minimal VillageConfig YAML for LM Studio integration tests."""
    return f"""
llm:
  gateway:
    type: openai_compat
    base_url: {base_url}

  models:
    - name: {model}
      provider: lmstudio
      tier: local

mcp: {{}}

skills: []

agents:
  - name: planner
    role: Planner
    description: Creates plans for tasks.
    skills: []
    llm:
      mode: fixed
      model: {model}
      params:
        temperature: 0.2
        max_tokens: 500
    prompts:
      system: |
        You are a helpful assistant. You MUST respond with valid JSON only.
        Use this exact format: {{"type": "final", "text": "your answer here"}}

  - name: coder
    role: Builder
    description: Implements solutions.
    skills: []
    llm:
      mode: fixed
      model: {model}
      params:
        temperature: 0.2
        max_tokens: 500
    prompts:
      system: |
        You are a helpful assistant. You MUST respond with valid JSON only.
        Use this exact format: {{"type": "final", "text": "your answer here"}}

  - name: critic
    role: Verifier
    description: Validates outputs.
    skills: []
    llm:
      mode: fixed
      model: {model}
      params:
        temperature: 0.0
        max_tokens: 500
    prompts:
      system: |
        You are a helpful assistant. You MUST respond with valid JSON only.
        Use this exact format: {{"type": "final", "text": "your answer here"}}

architectures:
  presets:
    dag:
      type: dag
      max_steps: 10
    loop:
      type: loop
      max_iters: 2
    cluster:
      type: cluster
      concurrency: 2
      map_agent: coder
      reduce_agent: critic
"""


@pytest.fixture
def lmstudio_config(lmstudio_model: str, lmstudio_base_url: str, tmp_path: Path) -> Path:
    """Create a temporary config file for LM Studio integration tests."""
    config_content = generate_lmstudio_config(lmstudio_model, lmstudio_base_url)
    config_path = tmp_path / "lmstudio_test_config.yaml"
    config_path.write_text(config_content, encoding="utf-8")
    return config_path


@pytest.fixture
def integration_test_client(tmp_path: Path) -> TestClient:
    """Create a test client with a temporary ledger (no fake executor)."""
    ledger_path = tmp_path / "integration_ledger.sqlite3"
    # Note: We pass run_executor=None to use the real executor
    app = create_app(ledger_path=ledger_path, run_executor=None)
    return TestClient(app)


@pytest.mark.integration
class TestLMStudioHealthCheck:
    """Basic connectivity tests for LM Studio."""

    def test_lmstudio_server_is_reachable(self, lmstudio_available: bool) -> None:
        """Verify LM Studio server is running and reachable."""
        if not lmstudio_available:
            pytest.skip("LM Studio server not available")
        assert lmstudio_available is True

    def test_lmstudio_has_model_loaded(self, lmstudio_model: str) -> None:
        """Verify a model is loaded in LM Studio."""
        assert lmstudio_model, "No model detected in LM Studio"
        assert len(lmstudio_model) > 0


@pytest.mark.integration
class TestLMStudioDAGRun:
    """Test DAG architecture execution against LM Studio."""

    def test_dag_run_completes_successfully(
        self,
        integration_test_client: TestClient,
        lmstudio_config: Path,
        lmstudio_available: bool,
    ) -> None:
        """Execute a simple DAG run and verify it completes."""
        if not lmstudio_available:
            pytest.skip("LM Studio server not available")

        response = integration_test_client.post(
            "/runs",
            json={
                "task": "What is 2 + 2? Reply with just the number.",
                "arch": "dag",
                "config_path": str(lmstudio_config),
            },
        )

        assert response.status_code == 200
        data = response.json()

        assert "run_id" in data
        assert len(data["run_id"]) == 32  # uuid hex
        assert data["stats"]["arch"] == "dag"

        # The run might fail if the model doesn't follow JSON protocol,
        # but we should at least get a response
        if data["ok"]:
            assert len(data["final_text"]) > 0
        else:
            # Even on failure, we should have captured the error
            assert len(data["final_text"]) > 0

    def test_dag_run_events_are_recorded(
        self,
        integration_test_client: TestClient,
        lmstudio_config: Path,
        lmstudio_available: bool,
    ) -> None:
        """Verify that run events are properly recorded in the ledger."""
        if not lmstudio_available:
            pytest.skip("LM Studio server not available")

        # Create a run
        create_response = integration_test_client.post(
            "/runs",
            json={
                "task": "Say hello",
                "arch": "dag",
                "config_path": str(lmstudio_config),
            },
        )
        run_id = create_response.json()["run_id"]

        # Fetch events
        events_response = integration_test_client.get(f"/runs/{run_id}/events")
        assert events_response.status_code == 200

        events = events_response.json()
        event_types = [ev["type"] for ev in events]

        # Should have run lifecycle events
        assert "run_started" in event_types
        assert "run_ended" in event_types

        # Should have model selection events (from the DAG nodes)
        assert "model_selected" in event_types

        # Verify event ordering
        seqs = [ev["seq"] for ev in events]
        assert seqs == sorted(seqs), "Events should be ordered by sequence number"


@pytest.mark.integration
class TestLMStudioLoopRun:
    """Test Loop architecture execution against LM Studio."""

    def test_loop_run_completes(
        self,
        integration_test_client: TestClient,
        lmstudio_config: Path,
        lmstudio_available: bool,
    ) -> None:
        """Execute a loop run and verify it completes (may not pass verification)."""
        if not lmstudio_available:
            pytest.skip("LM Studio server not available")

        response = integration_test_client.post(
            "/runs",
            json={
                "task": "Write a haiku about coding",
                "arch": "loop",
                "config_path": str(lmstudio_config),
            },
        )

        assert response.status_code == 200
        data = response.json()

        assert "run_id" in data
        assert data["stats"]["arch"] == "loop"

        # Check that we tracked iterations
        if "iters" in data["stats"]:
            assert data["stats"]["iters"] >= 1


@pytest.mark.integration
class TestLMStudioRunsList:
    """Test that runs are properly listed after real executions."""

    def test_runs_list_shows_completed_runs(
        self,
        integration_test_client: TestClient,
        lmstudio_config: Path,
        lmstudio_available: bool,
    ) -> None:
        """Create a run and verify it appears in the runs list."""
        if not lmstudio_available:
            pytest.skip("LM Studio server not available")

        # Create a run
        create_response = integration_test_client.post(
            "/runs",
            json={
                "task": "Count to 3",
                "arch": "dag",
                "config_path": str(lmstudio_config),
            },
        )
        created_run_id = create_response.json()["run_id"]

        # List runs
        list_response = integration_test_client.get("/runs")
        assert list_response.status_code == 200

        runs = list_response.json()
        run_ids = [r["run_id"] for r in runs]

        assert created_run_id in run_ids

        # Find our run and check its status
        our_run = next(r for r in runs if r["run_id"] == created_run_id)
        assert our_run["status"] in ("completed", "failed")
        assert our_run["input_text"] == "Count to 3"


@pytest.mark.integration
class TestLMStudioModelCalls:
    """Test that model calls are properly recorded."""

    def test_model_called_events_include_usage(
        self,
        integration_test_client: TestClient,
        lmstudio_config: Path,
        lmstudio_available: bool,
    ) -> None:
        """Verify that model_called events are recorded with proper metadata."""
        if not lmstudio_available:
            pytest.skip("LM Studio server not available")

        # Create a run
        create_response = integration_test_client.post(
            "/runs",
            json={
                "task": "What is the capital of France?",
                "arch": "dag",
                "config_path": str(lmstudio_config),
            },
        )
        run_id = create_response.json()["run_id"]

        # Fetch events
        events_response = integration_test_client.get(f"/runs/{run_id}/events")
        events = events_response.json()

        # Find model_called events
        model_called_events = [ev for ev in events if ev["type"] == "model_called"]

        # Should have at least some model calls for DAG nodes
        assert len(model_called_events) > 0

        # Check structure of a model_called event
        first_call = model_called_events[0]
        payload = first_call["payload"]

        assert "agent" in payload
        assert "model" in payload
        assert "messages_digest" in payload or "response_preview" in payload
