"""Pytest configuration for integration tests.

Integration tests require external services (LM Studio, etc.) and are skipped
by default. To run them:

    pytest -m integration

Environment variables:
    LMSTUDIO_BASE_URL: LM Studio server URL (default: http://127.0.0.1:1234/v1)
    LMSTUDIO_MODEL: Model name to use (default: auto-detected from /models endpoint)
"""

from __future__ import annotations

import os

import httpx
import pytest


def get_lmstudio_base_url() -> str:
    """Get LM Studio base URL from environment or use default."""
    return os.environ.get("LMSTUDIO_BASE_URL", "http://127.0.0.1:1234/v1")


def get_lmstudio_model() -> str | None:
    """Get LM Studio model from environment or return None for auto-detection."""
    return os.environ.get("LMSTUDIO_MODEL")


def is_lmstudio_available() -> bool:
    """Check if LM Studio server is reachable."""
    base_url = get_lmstudio_base_url()
    try:
        resp = httpx.get(f"{base_url}/models", timeout=5.0)
        return resp.status_code == 200
    except Exception:
        return False


def detect_lmstudio_model() -> str | None:
    """Auto-detect an available model from LM Studio."""
    base_url = get_lmstudio_base_url()
    try:
        resp = httpx.get(f"{base_url}/models", timeout=5.0)
        if resp.status_code != 200:
            return None
        data = resp.json()
        models = data.get("data", [])
        if models:
            return models[0].get("id")
        return None
    except Exception:
        return None


@pytest.fixture(scope="session")
def lmstudio_base_url() -> str:
    """Fixture providing LM Studio base URL."""
    return get_lmstudio_base_url()


@pytest.fixture(scope="session")
def lmstudio_model() -> str:
    """Fixture providing LM Studio model name (from env or auto-detected)."""
    model = get_lmstudio_model()
    if model:
        return model
    detected = detect_lmstudio_model()
    if detected:
        return detected
    pytest.skip("No LM Studio model available or configured")
    return ""  # unreachable, for type checker


@pytest.fixture(scope="session")
def lmstudio_available() -> bool:
    """Fixture that checks LM Studio availability."""
    return is_lmstudio_available()


def pytest_configure(config: pytest.Config) -> None:
    """Register the integration marker."""
    config.addinivalue_line(
        "markers",
        "integration: marks tests as integration tests requiring external services",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip integration tests by default unless explicitly requested."""
    # Check if integration tests were explicitly requested
    markexpr = config.getoption("-m", default="")
    if "integration" in str(markexpr):
        # Integration tests were explicitly requested, don't skip
        return

    skip_integration = pytest.mark.skip(
        reason="Integration test requires -m integration flag and running LM Studio"
    )
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip_integration)
