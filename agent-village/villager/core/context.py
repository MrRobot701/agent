from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RunContext:
    run_id: str
    profile: str
    cwd: Path
    max_steps: int
    debug: bool
    timeout_s: int
    max_output_chars: int

    # When enabled, file tools are restricted to `cwd`.
    sandbox: bool = False
    # If False, `run_shell` is disabled (recommended for sandboxed runs).
    allow_run_shell: bool = True
