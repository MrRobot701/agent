Based on Dex Horthy's talk, implementing the **RPI (Research, Plan, Implement)** workflow isn't just about prompting an AI once; it is a structured **process of "Context Engineering"** involving specific artifacts (markdown files) and human checkpoints.

Here is the step-by-step implementation guide:

### **1. The Core Mechanic: "Intentional Compaction"**

Before starting the three phases, you must adopt the rule of **clearing your context window**.

* **Don't** let a chat session run forever. As the context window fills (approaching the "Dumb Zone"), the model's intelligence drops.
* **Do** summarize the state of the world into a Markdown file, clear the chat history, and feed that file back into a fresh session.

---

### **Phase 1: Research (Compressing Truth)**

**Goal:** Create a high-fidelity snapshot of the current codebase relevant to the problem.

* **Action:** Ask the agent to explore the codebase to understand *how* the feature currently works or where the bug lives.
* *Prompt example:* "Explore the `auth` module and explain how user sessions are validated. Do not change any code yet."


* **The Output Artifact:** A **`context.md`** (or similar) file.
* This file should contain the "ground truth": file paths, key function signatures, and a summary of the logic.
* **Why?** This prevents "hallucinations" in later steps. The agent won't guess how the code works; it will "know" because it just researched it.



### **Phase 2: Plan (Compressing Intent)**

**Goal:** Define exactly *what* will happen before writing a single line of production code.

* **Input:** Feed the `context.md` from Phase 1 into a fresh context window.
* **Action:** Ask the agent to generate a step-by-step plan.
* *Prompt example:* "Based on `context.md`, create a plan to refactor the session validation. List the exact files to edit and provide code snippets for the changes."


* **The Output Artifact:** A **`plan.md`** file.
* This must include specific file names, function names, and logic changes.


* **The Human Checkpoint (Critical):**
* You (the human) must read the `plan.md`.
* If the plan is wrong, **do not** proceed to implementation. Fix the plan (or the research) first. This is where you catch "bad vibes" or architectural mistakes.



### **Phase 3: Implement (Execution)**

**Goal:** Turn the plan into code with minimal "thinking" required.

* **Input:** Feed the approved `plan.md` (and potentially the `context.md`) into a fresh context window.
* **Action:** Tell the agent to execute the plan.
* *Prompt example:* "Execute the instructions in `plan.md` exactly."


* **Why it works:** Because the "thinking" (planning) was done and verified separately, the agent now acts as a high-speed junior developer simply following a robust spec.

### **Summary of the Workflow**

1. **Research**  Output: `Context.md` (State of the world)
2. **Context Clear**  Review `Context.md`
3. **Plan**  Output: `Plan.md` (Step-by-step instructions)
4. **Context Clear**  **Human Review of Plan** (Iterate here if needed)
5. **Implement**  Output: Code Changes

By strictly separating these concerns, you ensure the AI is never trying to figure out "what is true," "what to do," and "how to write syntax" all at the same time, which is the primary cause of bad code ("slop").