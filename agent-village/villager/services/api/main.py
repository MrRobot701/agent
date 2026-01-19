"""Entry point for running the control plane API with uvicorn."""

from __future__ import annotations

import uvicorn


def main() -> None:
    """Run the API server."""
    uvicorn.run(
        "villager.services.api.app:app",
        host="127.0.0.1",
        port=8000,
        reload=False,
    )


if __name__ == "__main__":
    main()
