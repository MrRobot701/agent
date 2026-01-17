# The RPI Framework: Context Engineering for High-Leverage AI Coding

**RPI (Research, Plan, Implement)** is a structured workflow designed to eliminate "slop" (low-quality code) and "context rot" when using AI agents in complex codebases. It treats the AI's context window as a scarce resource that must be aggressively managed through **Intentional Compaction**.

---

## 1. Core Principles

### The "Dumb Zone" & Context Rot
*   **The Problem:** As an LLM's context window fills (beyond ~40%), its reasoning ability degrades. It "forgets" instructions, hallucinates file contents, and produces buggy code.
*   **The Solution:** Never let a chat session run forever. **Purge noise** by restarting the session at specific milestones, carrying over *only* the compressed "truth" (artifacts).

### Artifact-Driven Development
Instead of a continuous chat, RPI produces tangible artifacts at each stage. These artifacts act as **Context Checkpoints**.

| Phase | Artifact | Purpose |
| :--- | :--- | :--- |
| **1. Research** | `context.md` | **Compression of Truth**: A verified snapshot of *how the code currently works*. |
| **2. Plan** | `plan.md` | **Compression of Intent**: A step-by-step architectural blueprint with code snippets. |
| **3. Implement** | `(Code Changes)` | **Execution**: Pure coding based on the approved plan. |

---

## 2. The Workflow (Step-by-Step)

### Phase 1: RESEARCH (Discover & Verify)
**Goal:** Prevent hallucinations by forcing the agent to prove it sees the code.
1.  **Start Fresh:** New context window.
2.  **Prompt:** "Investigate the codebase to understand [Problem]. Identify relevant files, trace execution flow, and find edge cases. Output a `context.md` file summarizing the 'Ground Truth'."
3.  **Human Verification:** Read `context.md`. Does it cite the correct files? Is the logic description accurate?
    *   *If no:* Reject and refine search.
    *   *If yes:* **Save & Clear Context.**

### Phase 2: PLAN (Architect & Align)
**Goal:** Align on *intent* before writing syntax. Catching a bad plan is 100x cheaper than fixing bad code.
1.  **Start Fresh:** New context window.
2.  **Input:** Inject `context.md`.
3.  **Prompt:** "Based *only* on `context.md`, create a detailed implementation plan (`plan.md`). Include specific file paths, function signatures, and verification steps."
4.  **Human Verification:** Read `plan.md`.
    *   *Crucial Step:* **Edit the plan yourself.** If the agent missed a security check or used a wrong pattern, fix it in the Markdown. This is your high-leverage "thinking" moment.
    *   **Save & Clear Context.**

### Phase 3: IMPLEMENT (Execute)
**Goal:** High-speed execution with focused "IQ".
1.  **Start Fresh:** New context window.
2.  **Input:** Inject `plan.md` (and `context.md` if read-only reference is needed).
3.  **Prompt:** "Execute the instructions in `plan.md` exactly."
4.  **Result:** The agent acts as a diligent junior developer, strictly following the spec without needing to "figure out" the architecture simultaneously.

---

## 3. Implementation: "Automated Workflow Stack"

To operationalize this, we need an **Orchestrator** that:
1.  Enforces the "Fresh Session" rule.
2.  Manages the artifacts (`context.md`, `plan.md`).
3.  (Optional) Monitors token usage to suggest compaction if a phase drags on.

### Generic Optimized Prompts

#### Research Prompt
```markdown
ROLE: Lead Researcher
TASK: Analyze the codebase for [User Query].
CONSTRAINTS:
1. Do NOT write implementation code.
2. Read files to verify assumptions.
3. OUTPUT: A file `context.md` containing:
   - List of relevant files (absolute paths).
   - Key code snippets (existing state).
   - Summary of data flow and dependencies.
```

#### Plan Prompt
```markdown
ROLE: Principal Architect
INPUT: context.md (Attached)
TASK: Create an implementation plan for [User Query].
CONSTRAINTS:
1. Rely ONLY on `context.md` for codebase knowledge.
2. OUTPUT: A file `plan.md` containing:
   - Step-by-step instructions.
   - Exact file paths to modify.
   - Pseudo-code or signatures for new functions.
   - Verification plan (tests to run).
```

#### Implement Prompt
```markdown
ROLE: Senior Developer
INPUT: plan.md (Attached)
TASK: Implement the plan.
CONSTRAINTS:
1. Follow `plan.md` strictly.
2. If a step is impossible, stop and report.
3. Run verification steps if possible.
```
