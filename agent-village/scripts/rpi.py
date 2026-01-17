#!/usr/bin/env python3
import asyncio
import sys
import os
from pathlib import Path
from typing import Optional

# Add parent directory to sys.path to import villager
sys.path.append(os.path.join(os.path.dirname(__file__), ".."))

from villager.core.config import load_config
from villager.core.context import RunContext
from villager.core.ledger.db import LedgerDB, init_db
from villager.core.ledger.events import create_run, end_run
from villager.core.model_router import ModelRouter
from villager.core.policy.engine import PolicyEngine
from villager.core.tools.builtins import builtin_tools
from villager.core.tools.executor import ToolExecutor
from villager.core.tools.registry import ToolRegistry
from villager.core.agent_loop import run_agent_loop

# --- Prompts ---

RESEARCH_PROMPT = """
ROLE: Lead Researcher
TASK: Analyze the codebase to answer the user's request: "{user_request}"
CONSTRAINTS:
1. Do NOT write implementation code.
2. Read files to verify assumptions.
3. OUTPUT: You MUST create a file named `context.md` containing:
   - List of relevant files (absolute paths).
   - Key code snippets (existing state).
   - Summary of data flow and dependencies.
   - "Ground Truth" of the current system.
"""

PLAN_PROMPT = """
ROLE: Principal Architect
TASK: Create an implementation plan for the request: "{user_request}"
INPUT: Use the content of `context.md` (which I have read) as the Ground Truth.
CONSTRAINTS:
1. Rely ONLY on `context.md` for codebase knowledge.
2. OUTPUT: You MUST create a file named `plan.md` containing:
   - Step-by-step instructions.
   - Exact file paths to modify.
   - Pseudo-code or signatures for new functions.
   - Verification plan (tests to run).
"""

IMPLEMENT_PROMPT = """
ROLE: Senior Developer
TASK: Implement the plan.
INPUT: Use the content of `plan.md` (attached below) as your instructions.
       Reference `context.md` (attached below) if needed for existing code context.
CONSTRAINTS:
1. Follow `plan.md` strictly.
2. If a step is impossible, stop and report.
3. Run verification steps if possible.

--- context.md content ---
{context_content}

--- plan.md content ---
{plan_content}
"""

async def run_phase(
    phase_name: str,
    prompt: str,
    config_path: Path,
    profile: str,
    artifacts_to_check: list[str] = []
):
    print(f"\n{'='*20} STARTING PHASE: {phase_name} {'='*20}")
    print(f"Prompt:\n{prompt.strip()[:200]}...\n")
    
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
    run_id = create_run(ledger_db, input_text=f"RPI-Phase-{phase_name}", profile=profile, cwd=str(Path.cwd()))
    context = RunContext(
        run_id=run_id,
        profile=profile,
        cwd=Path.cwd(),
        max_steps=cfg.app.max_steps,
        debug=True, # Enable debug to see what's happening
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

    end_run(ledger_db, run_id=run_id, ok=res.ok, final_text=res.text, stats={"steps": res.steps})
    
    print(f"\nPhase {phase_name} finished. Status: {'OK' if res.ok else 'FAILED'}")
    
    # Check artifacts
    for artifact in artifacts_to_check:
        if not os.path.exists(artifact):
            print(f"WARNING: Expected artifact '{artifact}' was not created!")
            return False
        else:
            print(f"Artifact '{artifact}' found.")
            
    return res.ok

def read_file_safe(path: str) -> str:
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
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
    
    # --- PHASE 1: RESEARCH ---
    print("\n>>> Phase 1: RESEARCH. Generating context.md...")
    success = await run_phase(
        "RESEARCH", 
        RESEARCH_PROMPT.format(user_request=user_request), 
        config_path, 
        profile, 
        artifacts_to_check=["context.md"]
    )
    if not success:
        print("Research phase failed or artifact missing. Aborting.")
        return

    input("\n[HUMAN CHECKPOINT] Please review/edit 'context.md'. Press Enter to continue to PLAN phase...")

    # --- PHASE 2: PLAN ---
    print("\n>>> Phase 2: PLAN. Generating plan.md...")
    # Note: We don't necessarily need to inject context.md content into the prompt text if the agent can read files.
    # However, forcing it into context is safer if we want to ensure it sees it immediately.
    # But RPI says "Start Fresh". If we just say "read context.md", it has to spend a step reading it.
    # Let's inject it to save a step and ensure "Smart Zone" usage.
    context_content = read_file_safe("context.md")
    
    # Actually, let's keep the prompt simple: "Use context.md". 
    # If we inject it, we might blow the context window if it's huge.
    # But RPI principle is "Compressed Truth". context.md should be compressed. 
    # Let's try injecting it for maximum "IQ focus".
    
    plan_prompt_filled = PLAN_PROMPT.format(user_request=user_request) + f"\n\n--- context.md ---\n{context_content}"
    
    success = await run_phase(
        "PLAN", 
        plan_prompt_filled, 
        config_path, 
        profile, 
        artifacts_to_check=["plan.md"]
    )
    if not success:
        print("Plan phase failed. Aborting.")
        return

    input("\n[HUMAN CHECKPOINT] Please review/edit 'plan.md'. This is your High Leverage moment! Press Enter to continue to IMPLEMENT phase...")

    # --- PHASE 3: IMPLEMENT ---
    print("\n>>> Phase 3: IMPLEMENT. Executing code...")
    plan_content = read_file_safe("plan.md")
    # Re-read context in case it changed (unlikely)
    context_content = read_file_safe("context.md")
    
    implement_prompt_filled = IMPLEMENT_PROMPT.format(
        context_content=context_content,
        plan_content=plan_content
    )
    
    success = await run_phase(
        "IMPLEMENT", 
        implement_prompt_filled, 
        config_path, 
        profile
    )
    
    if success:
        print("\nRPI Workflow Completed Successfully!")
    else:
        print("\nImplementation phase encountered issues.")

if __name__ == "__main__":
    asyncio.run(main())
