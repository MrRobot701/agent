# The Persistent RPI Framework: A Protocol for AI-Augmented Software Engineering

**Persistent RPI (Research, Plan, Implement)** is a high-discipline, artifact-driven workflow designed to maximize developer productivity and code quality when working with AI agents.

It evolves the ephemeral "chat session" into a **Persistent Development Lifecycle**, treating the AI's context as a scarce resource and the project's history as an immutable ledger of intent and execution.

---

## 1. Core Philosophy

### The "Dumb Zone" & Context Rot
LLMs degrade in reasoning quality as their context window fills.
*   **Principle:** Never let a session run indefinitely.
*   **Action:** **Intentional Compaction**. We purge noise by restarting sessions at specific milestones, carrying over *only* compressed, verified artifacts ("Ground Truth").

### Artifact-Driven Development
We do not rely on chat history. We rely on **Artifacts**.
Every phase of work must produce a tangible, versioned file that serves as the input for the next phase.

### The Audit Trail
We do not just "write code." We build a history of *why* changes were made.
*   **`global_status.md`**: The Project's Long-Term Memory.
*   **`plan-xx.md`**: The Intent.
*   **`status-xx.md`**: The Verification.

---

## 2. Protocol Standards

### Directory Structure
All workflow artifacts live in the `.status/` directory.

```text
.status/
├── global_status.md       # The "Readme" for the Agent. Current state, active milestones.
├── context-01.md          # Research snapshot for cycle 01
├── plan-01.md             # Blueprint for cycle 01
├── status-01.md           # Verification report for cycle 01
├── context-02.md
├── plan-02.md
...
```

### Naming Convention
*   **Cycle ID (`xx`)**: A sequential 2-digit number (e.g., `01`, `02`).
*   **Artifacts**: `{type}-{xx}.md`

---

## 3. The Workflow (Cycle Breakdown)

### Phase 0: INIT (Cycle Start)
1.  **Determine Cycle ID**: Find the next available `xx` (e.g., if `plan-03.md` exists, next is `04`).
2.  **Load Memory**: Read `.status/global_status.md`. This file tells the agent *where we are* in the grand scheme.

### Phase 1: RESEARCH (Compress Truth)
**Goal:** Prevent hallucinations. Force the agent to "see" the code before touching it.
*   **Input:** User Query + `global_status.md`.
*   **Agent Action:** Explore codebase, read files, trace logic.
*   **Output Artifact:** `.status/context-xx.md`
    *   *Must contain:* Absolute file paths, key code snippets, data flow summary.
*   **Human Action:** **Verify.** Does the agent see the right files? If not, restart Research.

### Phase 2: PLAN (Compress Intent)
**Goal:** Architecture & Alignment. Catching bugs here is 100x cheaper than in code.
*   **Input:** User Query + `.status/context-xx.md` (Ground Truth).
*   **Agent Action:** Draft step-by-step instructions.
*   **Output Artifact:** `.status/plan-xx.md`
    *   *Must contain:* Specific steps, file paths to edit, function signatures, **Exhaustive Test Strategy**.
*   **Human Action:** **Edit & Approve.** This is your high-leverage moment. Fix architectural flaws in the Markdown.

### Phase 3: IMPLEMENT (Execute & Verify)
**Goal:** High-speed execution with focused "IQ".
*   **Input:** `.status/plan-xx.md` + `.status/context-xx.md`.
*   **Agent Action:**
    1.  Write/Refactor Code.
    2.  **Write Exhaustive Tests** (Mandatory).
    3.  Run Tests using the project's standard test runner.
*   **Output Artifact:** `.status/status-xx.md`
    *   *Must contain:* Summary of changes, Test Results (Pass/Fail), Deviation Report, and a **Draft Commit Message**.

### Phase 4: COMMIT (Persist)
*   **Human Action:**
    1.  Review `status-xx.md`.
    2.  If tests passed and report is good, **Commit** using the drafted message.
    3.  (Optional) Update `global_status.md` with completion status.

---

## 4. Agent Prompts (The API)

Use these optimized prompts to enforce the protocol. The `{project_context}` placeholder should be injected with your project's specific tech stack, commands, and style guides.

### Research Prompt
```markdown
ROLE: Lead Researcher
TASK: Analyze the codebase to answer: "{user_request}"
INPUT: See `.status/global_status.md` (attached) for project state.
       See `Project Context` (attached) for stack details.
CONSTRAINTS:
1. Do NOT write implementation code.
2. Read files to verify assumptions.
3. OUTPUT: You MUST create a file named `.status/context-{xx}.md` containing:
   - List of relevant files (absolute paths).
   - Key code snippets (existing state).
   - Summary of data flow and dependencies.
   - "Ground Truth" of the current system.
```

### Plan Prompt
```markdown
ROLE: Principal Architect
TASK: Create an implementation plan for: "{user_request}"
INPUT: Use `.status/context-{xx}.md` (attached) as the Ground Truth.
CONSTRAINTS:
1. Rely ONLY on the provided context for codebase knowledge.
2. OUTPUT: You MUST create a file named `.status/plan-{xx}.md` containing:
   - Step-by-step instructions.
   - Exact file paths to modify.
   - Pseudo-code or signatures for new functions.
   - Verification plan (EXHAUSTIVE AUTOMATED TESTS required).
```

### Implement Prompt
```markdown
ROLE: Senior Developer
TASK: Implement the plan from `.status/plan-{xx}.md`.
INPUT: Use `.status/plan-{xx}.md` (attached) as instructions.
       Reference `.status/context-{xx}.md` (attached) for context.
       Refer to `Project Context` for style, testing commands, and conventions.
CONSTRAINTS:
1. Follow the plan strictly.
2. You MUST write exhaustive automated tests for every new feature or fix.
3. You MUST run the tests using the command specified in Project Context.
4. FINAL OUTPUT: Create a file named `.status/status-{xx}.md` containing:
   - Summary of changes.
   - Test execution results (Pass/Fail).
   - Any deviations from the plan (with justification).
   - A dedicated section "## Commit Message" with a concise git commit message.
```

---

## 5. Project Context Injection (Dynamic Stack)

This framework is **Stack Agnostic**. It does not presume Python, Node.js, or Rust.
However, the *Agent* executing the framework needs to know the concrete details of the project (e.g., "Run tests with `pytest`" or "Use `npm test`").

### The Solution
The RPI Orchestrator automatically reads a **Project Context File** (e.g., `AGENTS.md`, `README.md`, or `.rpi/context.md`) and injects it into the prompt during the **Research** and **Implement** phases.

### How it works
1.  **Define Context**: Maintain a file (like `AGENTS.md`) that documents:
    *   Project Structure.
    *   Build/Test Commands.
    *   Code Style & Conventions.
2.  **Orchestrator Injection**: The `rpi.py` script looks for this file and appends it to the System Prompt.
3.  **Agent Adaptation**: The Agent reads "Project Context" and dynamically adjusts its behavior (e.g., writing Pytest tests instead of Jest tests).

---

## 6. Automation

The `agent-village/scripts/rpi.py` script implements this protocol.

**Usage:**
```bash
python agent-village/scripts/rpi.py "Your Task Description" --profile local
```

The script handles:
*   Auto-incrementing `xx`.
*   Injecting artifacts between phases.
*   Pausing for Human Checkpoints.
*   Parsing the commit message and executing `git commit`.
