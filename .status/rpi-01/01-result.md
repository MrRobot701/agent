# RPI-01 / Result 01 — Milestone M5 (FastAPI Control Plane)

Date: 2026-01-19

## Summary of Changes

Implemented Milestone M5: FastAPI control plane service for the `village` runtime.

### Files Created

1. **`agent-village/villager/services/__init__.py`**
   - Package marker for services module

2. **`agent-village/villager/services/api/__init__.py`**
   - Package marker for API service module

3. **`agent-village/villager/services/api/schemas.py`**
   - Pydantic request/response models:
     - `RunStartRequest` - POST /runs request body
     - `RunStartResponse` - POST /runs response body
     - `RunItem` - Run metadata for list endpoint
     - `EventItem` - Event data for timeline endpoint
     - `HealthResponse` - Health check response

4. **`agent-village/villager/services/api/runner.py`**
   - `execute_run()` - Async function that mirrors `village run` CLI logic
   - Supports all three architectures: dag, loop, cluster
   - Returns `(ok, final_text, stats)` tuple

5. **`agent-village/villager/services/api/app.py`**
   - `create_app()` - FastAPI app factory with dependency injection
   - Injectable parameters: `ledger_path`, `run_executor` (for testing)
   - Endpoints:
     - `GET /health` - Returns `{"ok": true}`
     - `POST /runs` - Creates and executes a run synchronously
     - `GET /runs?limit=N` - Lists recent runs
     - `GET /runs/{run_id}/events` - Returns run event timeline
   - Default `app` instance for uvicorn

6. **`agent-village/villager/services/api/main.py`**
   - Entry point for running the API with uvicorn
   - Can be run with: `python -m villager.services.api.main`

### Files Modified

1. **`agent-village/pyproject.toml`**
   - Added runtime dependencies: `fastapi>=0.111.0`, `uvicorn>=0.30.0`
   - Added pytest marker for integration tests

### Tests Created

1. **`agent-village/tests/test_control_plane_api.py`**
   - 8 unit test cases using FastAPI TestClient with dependency injection:
     - `test_health_returns_ok`
     - `test_post_runs_creates_run_and_returns_result`
     - `test_post_runs_with_executor_failure`
     - `test_get_runs_returns_list`
     - `test_get_runs_with_limit`
     - `test_get_run_events_includes_run_started_and_ended`
     - `test_get_run_events_for_nonexistent_run`
     - `test_post_runs_with_different_architectures`

2. **`agent-village/tests/integration/`** (new directory)
   - `__init__.py` - Package marker
   - `conftest.py` - Integration test fixtures and auto-skip logic
   - `test_lmstudio_e2e.py` - 7 end-to-end tests against real LM Studio:
     - `TestLMStudioHealthCheck::test_lmstudio_server_is_reachable`
     - `TestLMStudioHealthCheck::test_lmstudio_has_model_loaded`
     - `TestLMStudioDAGRun::test_dag_run_completes_successfully`
     - `TestLMStudioDAGRun::test_dag_run_events_are_recorded`
     - `TestLMStudioLoopRun::test_loop_run_completes`
     - `TestLMStudioRunsList::test_runs_list_shows_completed_runs`
     - `TestLMStudioModelCalls::test_model_called_events_include_usage`

3. **`agent-village/configs/examples/lmstudio_integration.yaml`**
   - Template config for LM Studio integration tests

## Test Results

### Unit Tests

```
============================= test session starts =============================
platform win32 -- Python 3.10.11, pytest-9.0.2, pluggy-1.6.0
collected 57 items

tests/test_control_plane_api.py ........                                 [ 24%]
[... other tests ...]

======================== 4 failed, 53 passed in 5.61s =========================
```

**New unit tests: 8/8 passed**

The 4 failures are pre-existing (unrelated to M5):
- `test_village_run_errors_without_config` - CLI behavior change with default config
- `test_docker_compose_defines_litellm_service` - Missing file when running from agent-village/
- `test_litellm_config_defines_expected_model` - Missing file when running from agent-village/
- `test_demo_configs_validate` - Path issue when running from agent-village/

### Integration Tests (LM Studio)

```
$ pytest -m integration tests/integration/ -v
============================= test session starts =============================
collected 7 items

tests/integration/test_lmstudio_e2e.py::TestLMStudioHealthCheck::test_lmstudio_server_is_reachable PASSED
tests/integration/test_lmstudio_e2e.py::TestLMStudioHealthCheck::test_lmstudio_has_model_loaded PASSED
tests/integration/test_lmstudio_e2e.py::TestLMStudioDAGRun::test_dag_run_completes_successfully PASSED
tests/integration/test_lmstudio_e2e.py::TestLMStudioDAGRun::test_dag_run_events_are_recorded PASSED
tests/integration/test_lmstudio_e2e.py::TestLMStudioLoopRun::test_loop_run_completes PASSED
tests/integration/test_lmstudio_e2e.py::TestLMStudioRunsList::test_runs_list_shows_completed_runs PASSED
tests/integration/test_lmstudio_e2e.py::TestLMStudioModelCalls::test_model_called_events_include_usage PASSED

======================== 7 passed in 98.32s (0:01:38) =========================
```

**New integration tests: 7/7 passed**

Integration tests verify:
- LM Studio connectivity and model detection
- Full DAG run execution against real LLM
- Event recording (run_started, run_ended, model_selected, model_called)
- Loop architecture execution
- Runs list API with real data

## Lint Results

```
$ .venv/Scripts/python -m ruff check .
All checks passed!
```

## Deviations from Plan

Minor addition beyond plan scope:
- Added end-to-end integration tests (`tests/integration/`) that verify the control plane works with a real LM Studio backend. These tests are skipped by default and require `-m integration` flag.

## API Usage Examples

### Start the API server
```bash
python -m villager.services.api.main
```

### Health check
```bash
curl http://127.0.0.1:8000/health
# {"ok":true}
```

### Start a run
```bash
curl -X POST http://127.0.0.1:8000/runs \
  -H "Content-Type: application/json" \
  -d '{"task":"Summarize this repo","arch":"dag","config_path":"configs/village.yaml"}'
```

### List runs
```bash
curl http://127.0.0.1:8000/runs?limit=10
```

### Get run events
```bash
curl http://127.0.0.1:8000/runs/{run_id}/events
```

## Running Integration Tests

Integration tests require LM Studio running locally:

```bash
# Start LM Studio with OpenAI-compatible server enabled
# Load a model in LM Studio

# Run integration tests
pytest -m integration tests/integration/

# Optional: specify model and base URL
LMSTUDIO_BASE_URL=http://127.0.0.1:1234/v1 LMSTUDIO_MODEL=openai/gpt-oss-20b pytest -m integration
```

Integration tests are skipped by default during regular `pytest` runs.

## Commit Message

```
feat(api): add FastAPI control plane service (M5)

Add FastAPI control plane for village runtime with endpoints:
- GET /health (health check)
- POST /runs (create and execute run synchronously)
- GET /runs (list recent runs)
- GET /runs/{run_id}/events (run event timeline)

Includes app factory with dependency injection for testability,
pydantic schemas, run executor module, and uvicorn entry point.

New dependencies: fastapi>=0.111.0, uvicorn>=0.30.0
```

## Commit Message (with integration tests)

```
test(integration): add end-to-end tests with LM Studio

Add integration test suite that verifies control plane works with real
LM Studio backend:
- DAG and loop architecture execution
- Event recording (model_selected, model_called, run lifecycle)
- Runs list API

Tests are skipped by default; run with: pytest -m integration
```
