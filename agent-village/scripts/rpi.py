#!/usr/bin/env python3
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

RESEARCH_PROMPT = """
ROLE: Lead Researcher
TASK: Analyze the codebase to answer the user's request: "{user_request}"
INPUT: 
- See `.status/global_status.md` (attached below) for project status.
- See `Project Context` (attached below) for tech stack and conventions.

CONSTRAINTS:
1. Do NOT write implementation code.
2. Read files to verify assumptions.
3. OUTPUT: You MUST create a file named `.status/context-{xx}.md` containing:
   - List of relevant files (absolute paths).
   - Key code snippets (existing state).
   - Summary of data flow and dependencies.
   - "Ground Truth" of the current system.

--- .status/global_status.md ---
{global_status}

--- Project Context ---
{project_context}
"""

PLAN_PROMPT = """
ROLE: Principal Architect
TASK: Create an implementation plan for the request: "{user_request}"
INPUT: Use the content of `.status/context-{xx}.md` (attached below) as the Ground Truth.
CONSTRAINTS:
1. Rely ONLY on the provided context for codebase knowledge.
2. OUTPUT: You MUST create a file named `.status/plan-{xx}.md` containing:
   - Step-by-step instructions.
   - Exact file paths to modify.
   - Pseudo-code or signatures for new functions.
   - Verification plan (EXHAUSTIVE AUTOMATED TESTS required).
"""

IMPLEMENT_PROMPT = """
ROLE: Senior Developer
TASK: Implement the plan from `.status/plan-{xx}.md`.
INPUT: 
- Use the content of `.status/plan-{xx}.md` (attached below) as your instructions.
- Reference `.status/context-{xx}.md` (attached below) if needed.
- Refer to `Project Context` (attached below) for testing commands, style, and conventions.

CONSTRAINTS:
1. Follow `.status/plan-{xx}.md` strictly.
2. If a step is impossible, stop and report.
3. You MUST write exhaustive automated tests for every new feature or fix.
4. You MUST run the tests using the command specified in Project Context.
5. FINAL OUTPUT: You MUST create a file named `.status/status-{xx}.md` containing:
   - Summary of changes.
   - Test execution results (Pass/Fail).
   - Any deviations from the plan (with justification).
   - A dedicated section "## Commit Message" with a concise git commit message for these changes.

--- Project Context ---
{project_context}

--- .status/context-{xx}.md content ---
{context_content}

--- .status/plan-{xx}.md content ---
{plan_content}
"""

def get_next_index(status_dir: Path) -> str:
    if not status_dir.exists():
        status_dir.mkdir(parents=True)
        return "01"
    
    # glob for plan-XX.md to find the highest number
    plans = list(status_dir.glob("plan-*.md"))
    if not plans:
        return "01"
    
    max_idx = 0
    for p in plans:
        try:
            # Extract number from plan-XX.md
            match = re.search(r"plan-(\d+).md", p.name)
            if match:
                idx = int(match.group(1))
                if idx > max_idx:
                    max_idx = idx
        except ValueError:
            continue
    
    return f"{max_idx + 1:02d}"

def extract_commit_message(status_file: Path) -> str | None:
    if not status_file.exists():
        return None
    content = status_file.read_text(encoding="utf-8")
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
    print(f"\n{'='*20} STARTING PHASE: {phase_name} {'='*20}")
    print(f"Prompt preview:\n{prompt.strip()[:200]}...\n")

    if artifacts_to_check is None:
        artifacts_to_check = []

    cfg = load_config(config_path)
    ledger_db = LedgerDB(path=Path(cfg.app.sqlite_path))
    init_db(ledger_db)

    # Initialize Tools
    reg = ToolRegistry.empty()
    for t in builtin_tools():
        if cfg.tools.allowlist and t.name not in cfg.tools.allowlist:
            continue
        reg.register(t)

    # Initialize Components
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

    # Run Loop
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

    # Check artifacts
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

async def main():
    if len(sys.argv) < 2:
        print("Usage: python rpi.py <user_request> [--profile local|hosted]")
        sys.exit(1)

    user_request = sys.argv[1]
    profile = "local"
    if "--profile" in sys.argv:
        try:
            idx = sys.argv.index("--profile")
            profile = sys.argv[idx+1]
        except IndexError:
            pass

    config_path = Path("villager.yaml")
    status_dir = Path(".status")
    
    # Read Project Context (Stack/Tech details) from AGENTS.md
    # This keeps the RPI script logic agnostic, but injects the concrete details for THIS project.
    agents_md = Path("AGENTS.md")
    project_context = (
        read_file_safe(str(agents_md)) if agents_md.exists() else "No AGENTS.md found."
    )

    # 0. Init
    next_idx = get_next_index(status_dir)
    print(f"RPI Cycle: {next_idx}")
    
    global_status = read_file_safe(str(status_dir / "global_status.md"))
    context_file = status_dir / f"context-{next_idx}.md"
    plan_file = status_dir / f"plan-{next_idx}.md"
    status_file = status_dir / f"status-{next_idx}.md"

    # --- PHASE 1: RESEARCH ---
    print(f"\n>>> Phase 1: RESEARCH. Generating {context_file}...")
    success = await run_phase(
        "RESEARCH", 
        RESEARCH_PROMPT.format(
            user_request=user_request, 
            global_status=global_status, 
            project_context=project_context,
            xx=next_idx
        ), 
        config_path, 
        profile, 
        artifacts_to_check=[str(context_file)]
    )
    if not success:
        print("Research phase failed or artifact missing. Aborting.")
        return

    input(
        f"\n[HUMAN CHECKPOINT] Please review/edit '{context_file}'. "
        "Press Enter to continue to PLAN phase..."
    )

    # --- PHASE 2: PLAN ---
    print(f"\n>>> Phase 2: PLAN. Generating {plan_file}...")
    context_content = read_file_safe(str(context_file))
    
    plan_prompt_filled = (
        PLAN_PROMPT.format(user_request=user_request, xx=next_idx)
        + f"\n\n--- .status/context-{next_idx}.md ---\n{context_content}"
    )
    
    success = await run_phase(
        "PLAN", 
        plan_prompt_filled, 
        config_path, 
        profile, 
        artifacts_to_check=[str(plan_file)]
    )
    if not success:
        print("Plan phase failed. Aborting.")
        return

    input(
        f"\n[HUMAN CHECKPOINT] Please review/edit '{plan_file}'. "
        "This is your High Leverage moment! "
        "Press Enter to continue to IMPLEMENT phase..."
    )

    # --- PHASE 3: IMPLEMENT ---
    print(f"\n>>> Phase 3: IMPLEMENT. Executing code and generating {status_file}...")
    plan_content = read_file_safe(str(plan_file))
    context_content = read_file_safe(str(context_file))
    
    implement_prompt_filled = IMPLEMENT_PROMPT.format(
        context_content=context_content,
        plan_content=plan_content,
        project_context=project_context,
        xx=next_idx
    )
    
    success = await run_phase(
        "IMPLEMENT", 
        implement_prompt_filled, 
        config_path, 
        profile,
        artifacts_to_check=[str(status_file)]
    )
    
    if success:
        print("\nRPI Workflow Completed Successfully!")
        
        # --- PHASE 4: COMMIT ---
        commit_msg = extract_commit_message(status_file)
        if commit_msg:
            print(f"\nProposed Commit Message:\n{'-'*20}\n{commit_msg}\n{'-'*20}")
            choice = input("Commit these changes? [Y/n] ").strip().lower()
            if choice in ("", "y", "yes"):
                try:
                    subprocess.run(["git", "add", "."], check=True)
                    subprocess.run(["git", "commit", "-m", commit_msg], check=True)
                    print("Changes committed successfully.")
                except subprocess.CalledProcessError as e:
                    print(f"Git commit failed: {e}")
        else:
            print(
                f"WARNING: No '## Commit Message' section found in {status_file}. "
                "Skipping auto-commit."
            )

    else:
        print("\nImplementation phase encountered issues.")

if __name__ == "__main__":
    asyncio.run(main())
