Yes, exactly. RPI is "Prompt Engineering" elevated to "Context Engineering." It effectively forces the agent to **show its work** and **lock in its logic** before it commits to writing code.

Here is a generic, reusable RPI workflow template you can use with any capable coding agent (Claude, ChatGPT, Cursor, Windsurf, etc.).

---

### **The "No Vibes" RPI Workflow Template**

**Prerequisites:**

* You must be able to save text to files (`context.md`, `plan.md`).
* **Crucial Rule:** You must **start a new chat** (fresh context window) at the start of each phase to prevent the "Dumb Zone."

---

#### **PHASE 1: RESEARCH**

**Goal:** Force the agent to learn the codebase and prove it understands the current state.

**Context Reset:** Start a NEW chat.
**User Input:** (Paste your problem statement/ticket description)
**Prompt:**

> **ROLE:** You are a Lead Researcher. You are NOT allowed to write implementation code yet.
> **TASK:** Investigate the codebase to understand the current state relevant to the problem above.
> 1. Identify all relevant files, data structures, and function signatures.
> 2. Trace the execution flow to understand how the system currently works.
> 3. Identify any edge cases or dependencies ("foot guns").
> 
> 
> **OUTPUT:** Create a file named `context.md`.
> * This file must be a comprehensive "snapshot of truth" of the relevant code.
> * Include file paths, key code snippets (existing code only), and a summary of logic.
> * Do not propose solutions yet. Just describe the problem space.
> 
> 

**🛑 Human Action:** Read `context.md`. Does the agent actually see the right files? If yes, save the file.

---

#### **PHASE 2: PLAN**

**Goal:** Force the agent to "Compress Intent"—getting the logic right before getting the syntax right.

**Context Reset:** Start a NEW chat.
**User Input:** (Upload/Paste `context.md` from Phase 1)
**Prompt:**

> **ROLE:** You are a Principal Architect.
> **TASK:** Based *only* on the provided `context.md`, create a detailed implementation plan.
> 1. Break down the solution into atomic steps.
> 2. For every step, specify exactly which file will be modified.
> 3. Provide "pseudo-code" or specific function signatures for the changes.
> 4. explicitly state how you will verify that the change works.
> 
> 
> **OUTPUT:** Create a file named `plan.md`.
> * The plan must be so clear that a junior developer could implement it without asking questions.
> * Do NOT write the final production code yet. Focus on the architecture and logic.
> 
> 

**🛑 Human Action:** Read `plan.md`. This is your most high-leverage moment.

* *Is this the right approach?*
* *Did it miss a security check?*
* *Is it over-engineering?*
* **Edit the plan manually** if needed. Once satisfied, save it.

---

#### **PHASE 3: IMPLEMENT**

**Goal:** Execution. The agent is now just a "builder," not a "thinker."

**Context Reset:** Start a NEW chat.
**User Input:** (Upload/Paste `plan.md` and `context.md`)
**Prompt:**

> **ROLE:** You are a Senior Developer.
> **TASK:** Execute the instructions in `plan.md` exactly.
> * You have the `context.md` for reference on the codebase state.
> * You have the `plan.md` for your instructions.
> * Do not deviate from the plan. If the plan is impossible to execute, stop and report the error.
> 
> 
> **OUTPUT:** Write the actual code changes (Diffs or full files).

---

### **Why this works (The "Magic" of the Reset)**

By restarting the chat at every phase, you are doing two things:

1. **Purging Noise:** The "umms," "ahhs," and failed attempts of the Research phase do not clutter the prompt for the Plan phase. The Planner sees only the clean, crystallized truth (`context.md`).
2. **Focusing IQ:** When the agent starts Phase 3 (Implement), it isn't wasting tokens remembering *how* it found the files. It has 100% of its attention span available for writing syntax correctly.

**Would you like me to simulate Phase 1 for a specific coding problem you are facing right now?**