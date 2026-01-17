# The Persistent RPI Framework: A Protocol for AI-Augmented Software Engineering

**Persistent RPI (Research, Plan, Implement)** is a high-discipline, artifact-driven workflow designed to maximize developer productivity and code quality when working with AI agents.

It evolves the ephemeral “chat session” into a **Persistent Development Lifecycle**, treating the AI’s context as a scarce resource and the project’s history as an immutable ledger of intent and execution.

---

## 1. Core Philosophy

### The “Dumb Zone” & Context Rot

LLMs degrade in reasoning quality as their context window fills.

- **Principle:** Never let a session run indefinitely.
- **Action:** **Intentional Compaction**. Restart sessions at milestone boundaries and carry over only compressed, verified artifacts (“Ground Truth”).

### Artifact-Driven Development

We do not rely on chat history. We rely on **Artifacts**.

Every phase must produce a tangible file that becomes the input to the next phase.

### The Audit Trail

We do not just “write code.” We keep a history of *why* changes were made.

- **Scope artifacts** (Phase 0): define “what we are building” and the milestone checklist.
- **Cycle artifacts** (Phases 1–3): record ground truth, intent, and results for each milestone.

---

## 2. Protocol Standards

### 2.1 RPI Scope vs RPI Cycle

Persistent RPI has two layers:

- **RPI Scope** (`rpi-XX`): a long-lived “initiative” tied to a current task (e.g. `.task/prompt-01.md`).
  - Contains scoping/architecture decisions and the milestone checklist.
  - Changes to scope require an explicit scope revision (prefer `rpi-XX+1`).
- **RPI Cycle** (`NN`): one execution loop (Context → Plan → Result), typically delivering one milestone.
  - Cycle numbering resets inside each scope (start at `01`).

### 2.2 Directory Structure

Artifacts are stored under `.plan/` and `.status/` and partitioned by scope.

```text
.plan/
├── legacy/                  # Previous-era planning artifacts (archived)
└── rpi-01/
    ├── 00-scope.md          # Phase 0 output: technical scope/architecture
    └── 00-milestones.md     # Phase 0 output: milestone checklist (DoD + validation)

.status/
├── legacy/                  # Previous-era RPI artifacts (archived)
└── rpi-01/
    ├── 01-context.md        # Phase 1 output: ground truth
    ├── 01-plan.md           # Phase 2 output: implementation plan
    └── 01-result.md         # Phase 3 output: result report + commit message
```

### 2.3 Naming Convention

- **Scope ID:** `rpi-XX` (2-digit)
- **Cycle ID:** `NN` (2-digit, resets per scope)
- **Cycle artifacts:** `{NN}-context.md`, `{NN}-plan.md`, `{NN}-result.md`

---

## 3. The Workflow

### Phase 0: SCOPING (Pre-workflow)

**Goal:** turn messy requirements into a precise technical target and a milestone list.

- **Input:** the active `.task/*.md` task definition (source of truth).
- **Agent action:** deeply analyze, identify gaps, and ask clarifying questions until unambiguous.
- **Outputs:**
  - `.plan/{scope_id}/00-scope.md`
  - `.plan/{scope_id}/00-milestones.md`
- **Human checkpoint:** approve scope + milestones before any cycles.

**Scope lock rule:** once approved, do not silently edit `00-scope.md`. If scope changes, create a new scope folder (e.g. `rpi-02`).

**No scope creep rule:** once scoping is approved, do not introduce new requirements within the same scope. During Phases 1–3, user input is limited to:

- selecting an existing milestone from `.plan/{scope_id}/00-milestones.md`
- confirming/correcting artifacts (context/plan/results)
- proceed/start/continue/confirm-style control commands

If the user provides any prompt that changes or clarifies requirements (anything other than the allowed commands above), stop the cycle and start a new scope (`rpi-XX+1`).

### Phase 1: CONTEXT (Compress Truth)

**Goal:** prevent hallucinations; force the agent to “see” the code before touching it.

- **Input:** an in-scope user request (must map to `.plan/{scope_id}/00-milestones.md`).
- **Agent action:** explore codebase, read files, trace logic.
- **Output:** `.status/{scope_id}/{NN}-context.md` (a compressed, very low entropy, correct snapshot of the project)
- **Human checkpoint:** verify correctness; rerun context if wrong.

### Phase 2: PLAN (Compress Intent)

**Goal:** architecture & alignment; catching bugs here is cheaper than in code.

- **Input:** `.status/{scope_id}/{NN}-context.md` + the in-scope user request.
- **Agent action:** draft step-by-step instructions.
- **Output:** `.status/{scope_id}/{NN}-plan.md`
- **Human checkpoint:** edit/approve plan (“high leverage moment”).

### Phase 3: IMPLEMENT (Execute & Verify)

**Goal:** high-speed execution with focused “IQ”.

- **Input:** `.status/{scope_id}/{NN}-plan.md` + `.status/{scope_id}/{NN}-context.md`.
- **Agent action:** implement + tests + run validation.
- **Output:** `.status/{scope_id}/{NN}-result.md` containing:
  - summary of changes
  - test results
  - deviations from plan
  - `## Commit Message` section

### Phase 4: COMMIT (Persist)

- **Human action:** review `{NN}-result.md`, then commit using the drafted message.
- **Milestone update:** mark completed milestones in `.plan/{scope_id}/00-milestones.md`.

---

## 4. Agent Prompts (Templates)

Use these to enforce the protocol.

Placeholders:

- `{scope_id}`: e.g. `rpi-01`
- `{NN}`: e.g. `01`

### Context Prompt (Phase 1)

```markdown
ROLE: Lead Researcher
TASK: Analyze the codebase to answer: "{user_request}"
INPUT:
- See `.plan/{scope_id}/00-scope.md` (attached) for scope boundaries.
- See `.plan/{scope_id}/00-milestones.md` (attached) for milestones and current priorities.
- See `Project Context` (attached) for stack details.
CONSTRAINTS:
0. If `{user_request}` changes requirements beyond scope, stop and start a new scope (`rpi-XX+1`).
1. Do NOT write implementation code.
2. Read files to verify assumptions.
3. OUTPUT: You MUST create a file named `.status/{scope_id}/{NN}-context.md` containing:
   - relevant files (absolute paths from project root)
   - key existing code snippets
   - data flow summary
   - “Ground Truth” of the current system
```

### Plan Prompt (Phase 2)

```markdown
ROLE: Principal Architect
TASK: Create an implementation plan for: "{user_request}"
INPUT: Use `.status/{scope_id}/{NN}-context.md` (attached) as Ground Truth.
CONSTRAINTS:
0. If `{user_request}` changes requirements beyond scope, stop and start a new scope (`rpi-XX+1`).
1. Rely ONLY on the provided context for codebase knowledge.
2. OUTPUT: You MUST create `.status/{scope_id}/{NN}-plan.md` containing:
   - step-by-step instructions
   - exact file paths to modify
   - pseudo-code/signatures
   - verification plan (automated tests)
```

### Implement Prompt (Phase 3)

```markdown
ROLE: Senior Developer
TASK: Implement `.status/{scope_id}/{NN}-plan.md`.
INPUT:
- `.status/{scope_id}/{NN}-plan.md` (instructions)
- `.status/{scope_id}/{NN}-context.md` (context)
- `Project Context` (style/testing)
CONSTRAINTS:
1. Follow the plan strictly, making the changes.
2. Write automated tests for new behavior.
3. Run the test command from Project Context.
4. FINAL OUTPUT: Create `.status/{scope_id}/{NN}-result.md` containing:
   - summary of changes
   - test results
   - deviations (if any)
   - `## Commit Message` section
```

---

## 5. Project Context Injection (Dynamic Stack)

RPI is stack-agnostic, but the agent must know the concrete details (test commands, style rules, etc.).

Maintain a project context file (e.g. `AGENTS.md`) describing:

- project structure
- build/test commands
- style conventions

---

## 6. Automation

`agent-village/scripts/rpi.py` implements the cycle loop for the PoC runtime.

It should:

- auto-increment `NN` inside `.status/{scope_id}/`
- inject `.plan/{scope_id}/00-scope.md` + `.plan/{scope_id}/00-milestones.md` + `AGENTS.md` as context
- pause for human checkpoints
- extract commit message from `{NN}-result.md`
