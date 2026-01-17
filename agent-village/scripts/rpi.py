#!/usr/bin/env python3
from __future__ import annotations

import asyncio
import os
import re
import subprocess
import sys
from pathlib import Path

# Add parent directory to sys.path to import villager
sys.path.append(os.path.join(os.path.dirname(__file__), ".."))

from villager.core.agent_loop import run_agent_loop
from villager.core.config import load_config
from villager.core.context import RunContext
from villager.core.ledger.db import LedgerDB, init_db
from villager.core.ledger.events import create_run, end_run
from villager.core.model_router import ModelRouter
from villager.core.policy.engine import PolicyEngine
from villager.core.tools.builtins import builtin_tools
from villager.core.tools.executor import ToolExecutor
from villager.core.tools.registry import ToolRegistry

# --- Prompts ---

CONTEXT_PROMPT = """
ROLE: Lead Researcher
TASK: Analyze the codebase to answer the user's request: "{user_request}"
INPUT:
- See `.plan/{scope_id}/00-milestones.md` (attached below) for milestone context.
- See `.plan/{scope_id}/00-scope.md` (attached below) for architecture decisions.
- See `Project Context` (attached below) for tech stack and conventions.

CONSTRAINTS:
1. Do NOT write implementation code.
2. Read files to verify assumptions.
3. OUTPUT: You MUST create a file named `.status/{scope_id}/{nn}-context.md` containing:
   - List of relevant files (absolute paths).
   - Key code snippets (existing state).
   - Summary of data flow and dependencies.
   - "Ground Truth" of the current system.

--- .plan/{scope_id}/00-milestones.md ---
{milestones}

--- .plan/{scope_id}/00-scope.md ---
{scope_doc}

--- Project Context ---
{project_context}
"""

PLAN_PROMPT = """
ROLE: Principal Architect
TASK: Create an implementation plan for the request: "{user_request}"
INPUT: Use the content of `.status/{scope_id}/{nn}-context.md` (attached below) as the Ground Truth.
CONSTRAINTS:
1. Rely ONLY on the provided context for codebase knowledge.
2. OUTPUT: You MUST create a file named `.status/{scope_id}/{nn}-plan.md` containing:
   - Step-by-step instructions.
   - Exact file paths to modify.
   - Pseudo-code or signatures for new functions.
   - Verification plan (EXHAUSTIVE AUTOMATED TESTS required).
"""

RESULT_PROMPT = """
ROLE: Senior Developer
TASK: Implement the plan from `.status/{scope_id}/{nn}-plan.md`.
INPUT:
- Use the content of `.status/{scope_id}/{nn}-plan.md` (attached below) as your instructions.
- Reference `.status/{scope_id}/{nn}-context.md` (attached below) if needed.
- Refer to `Project Context` (attached below) for testing commands, style, and conventions.

CONSTRAINTS:
1. Follow `.status/{scope_id}/{nn}-plan.md` strictly.
2. If a step is impossible, stop and report.
3. You MUST write exhaustive automated tests for every new feature or fix.
4. You MUST run the tests using the command specified in Project Context.
5. FINAL OUTPUT: You MUST create a file named `.status/{scope_id}/{nn}-result.md` containing:
   - Summary of changes.
   - Test execution results (Pass/Fail).
   - Any deviations from the plan (with justification).
   - A dedicated section "## Commit Message" with a concise git commit message for these changes.

--- Project Context ---
{project_context}

--- .status/{scope_id}/{nn}-context.md content ---
{context_content}

--- .status/{scope_id}/{nn}-plan.md content ---
{plan_content}
"""


def _parse_flag_value(argv: list[str], flag: str) -> str | None:
    if flag not in argv:
        return None
    try:
        i = argv.index(flag)
        return argv[i + 1]
    except (ValueError, IndexError):
        return None


def get_next_cycle_id(status_scope_dir: Path) -> str:
    status_scope_dir.mkdir(parents=True, exist_ok=True)

    plans = list(status_scope_dir.glob("*-plan.md"))
    if not plans:
        return "01"

    max_idx = 0
    for p in plans:
        match = re.search(r"(\d+)-plan\.md", p.name)
        if not match:
            continue
        idx = int(match.group(1))
        max_idx = max(max_idx, idx)

    return f"{max_idx + 1:02d}"


def extract_commit_message(result_file: Path) -> str | None:
    if not result_file.exists():
        return None
    content = result_file.read_text(encoding="utf-8")
    match = re.search(r"## Commit Message\s*\n\s*(.*?)(?=\n#|\Z)", content, re.DOTALL)
    if match:
        return match.group(1).strip()
    return None


async def run_phase(
    phase_name: str,
    prompt: str,
    config_path: Path,
    profile: str,
    artifacts_to_check: list[str] | None = None,
) -> bool:
    print(f"\n{'=' * 20} STARTING PHASE: {phase_name} {'=' * 20}")
    print(f"Prompt preview:\n{prompt.strip()[:200]}...\n")

    if artifacts_to_check is None:
        artifacts_to_check = []

    cfg = load_config(config_path)
    ledger_db = LedgerDB(path=Path(cfg.app.sqlite_path))
    init_db(ledger_db)

    reg = ToolRegistry.empty()
    for t in builtin_tools():
        if cfg.tools.allowlist and t.name not in cfg.tools.allowlist:
            continue
        reg.register(t)

    run_id = create_run(
        ledger_db,
        input_text=f"RPI-Phase-{phase_name}",
        profile=profile,
        cwd=str(Path.cwd()),
    )
    context = RunContext(
        run_id=run_id,
        profile=profile,
        cwd=Path.cwd(),
        max_steps=cfg.app.max_steps,
        debug=True,
        timeout_s=cfg.tools.timeout_s,
        max_output_chars=cfg.tools.max_output_chars,
    )
    router = ModelRouter(ledger_db=ledger_db)
    policy_engine = PolicyEngine(cfg.policy, auto_approve=True)
    executor = ToolExecutor(registry=reg, ledger_db=ledger_db, policy_engine=policy_engine)

    res = await run_agent_loop(
        cfg=cfg,
        context=context,
        model_router=router,
        tool_executor=executor,
        user_task=prompt,
    )

    end_run(
        ledger_db,
        run_id=run_id,
        ok=res.ok,
        final_text=res.text,
        stats={"steps": res.steps},
    )

    print(f"\nPhase {phase_name} finished. Status: {'OK' if res.ok else 'FAILED'}")

    for artifact in artifacts_to_check:
        if not os.path.exists(artifact):
            print(f"WARNING: Expected artifact '{artifact}' was not created!")
            return False
        print(f"Artifact '{artifact}' found.")

    return res.ok


def read_file_safe(path: str) -> str:
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return f.read()
    return ""


async def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python rpi.py <user_request> [--profile local|hosted] [--scope rpi-01]")
        raise SystemExit(1)

    argv = sys.argv[1:]
    user_request = argv[0]

    profile = _parse_flag_value(argv, "--profile") or "local"
    scope_id = _parse_flag_value(argv, "--scope") or "rpi-01"

    config_path = Path("villager.yaml")

    plan_scope_dir = Path(".plan") / scope_id
    status_scope_dir = Path(".status") / scope_id
    plan_scope_dir.mkdir(parents=True, exist_ok=True)
    status_scope_dir.mkdir(parents=True, exist_ok=True)

    agents_md = Path("AGENTS.md")
    project_context = (
        read_file_safe(str(agents_md)) if agents_md.exists() else "No AGENTS.md found."
    )

    nn = get_next_cycle_id(status_scope_dir)
    print(f"RPI Scope: {scope_id}, Cycle: {nn}")

    milestones = read_file_safe(str(plan_scope_dir / "00-milestones.md"))
    scope_doc = read_file_safe(str(plan_scope_dir / "00-scope.md"))

    context_file = status_scope_dir / f"{nn}-context.md"
    plan_file = status_scope_dir / f"{nn}-plan.md"
    result_file = status_scope_dir / f"{nn}-result.md"

    print(f"\n>>> Phase 1: CONTEXT. Generating {context_file}...")
    success = await run_phase(
        "CONTEXT",
        CONTEXT_PROMPT.format(
            user_request=user_request,
            milestones=milestones,
            scope_doc=scope_doc,
            project_context=project_context,
            scope_id=scope_id,
            nn=nn,
        ),
        config_path,
        profile,
        artifacts_to_check=[str(context_file)],
    )
    if not success:
        print("Context phase failed or artifact missing. Aborting.")
        return

    input(
        f"\n[HUMAN CHECKPOINT] Please review/edit '{context_file}'. "
        "Press Enter to continue to PLAN phase..."
    )

    print(f"\n>>> Phase 2: PLAN. Generating {plan_file}...")
    context_content = read_file_safe(str(context_file))

    plan_prompt_filled = (
        PLAN_PROMPT.format(user_request=user_request, scope_id=scope_id, nn=nn)
        + f"\n\n--- {context_file.as_posix()} ---\n{context_content}"
    )

    success = await run_phase(
        "PLAN",
        plan_prompt_filled,
        config_path,
        profile,
        artifacts_to_check=[str(plan_file)],
    )
    if not success:
        print("Plan phase failed. Aborting.")
        return

    input(
        f"\n[HUMAN CHECKPOINT] Please review/edit '{plan_file}'. "
        "This is your High Leverage moment! "
        "Press Enter to continue to IMPLEMENT phase..."
    )

    print(f"\n>>> Phase 3: IMPLEMENT. Executing code and generating {result_file}...")
    plan_content = read_file_safe(str(plan_file))
    context_content = read_file_safe(str(context_file))

    result_prompt_filled = RESULT_PROMPT.format(
        context_content=context_content,
        plan_content=plan_content,
        project_context=project_context,
        scope_id=scope_id,
        nn=nn,
    )

    success = await run_phase(
        "IMPLEMENT",
        result_prompt_filled,
        config_path,
        profile,
        artifacts_to_check=[str(result_file)],
    )

    if not success:
        print("\nImplementation phase encountered issues.")
        return

    print("\nRPI Workflow Completed Successfully!")

    commit_msg = extract_commit_message(result_file)
    if not commit_msg:
        print(
            f"WARNING: No '## Commit Message' section found in {result_file}. "
            "Skipping auto-commit."
        )
        return

    print(f"\nProposed Commit Message:\n{'-' * 20}\n{commit_msg}\n{'-' * 20}")
    choice = input("Commit these changes? [Y/n] ").strip().lower()
    if choice not in ("", "y", "yes"):
        return

    try:
        subprocess.run(["git", "add", "."], check=True)
        subprocess.run(["git", "commit", "-m", commit_msg], check=True)
        print("Changes committed successfully.")
    except subprocess.CalledProcessError as e:
        print(f"Git commit failed: {e}")


if __name__ == "__main__":
    asyncio.run(main())
