## ADDITION: Per-agent backend/model selection (fixed / preferred / mixed)

### Goal
Allow choosing the LLM backend per agent, independently of global routing tiers.
Example:
- planner uses OpenAI GPT model
- coder uses Claude (fallback Gemini)
- critic uses local model
Also allow agent-level overrides (temperature, max_tokens) and role/system prompts.

### Model naming convention
All model calls MUST go through LiteLLM Proxy (OpenAI-compatible).
Models are referenced by a **logical name** that maps to a provider in `llm.models`.
Agent config can reference:
- exact model name (e.g., "gpt-4o-mini")
- or a list of preferred models with fallback strategy.

---

## UPDATED CONFIG DESIGN (replace the “LLM routing” + “Agents” sections)

### 1) LLM routing (global registry + default tier routing)
llm:
  gateway:
    type: litellm_proxy
    base_url: "http://localhost:4000"
    api_key_env: "LITELLM_MASTER_KEY"

  # Registry of available models (can include cloud + local)
  models:
    - name: "gpt-4o-mini"
      provider: "openai"
      tier: "cheap"
    - name: "gpt-4.1"
      provider: "openai"
      tier: "expensive"
    - name: "claude-3.5-sonnet"
      provider: "anthropic"
      tier: "medium"
    - name: "gemini-1.5-pro"
      provider: "google"
      tier: "expensive"
    - name: "llama3.1:8b"
      provider: "ollama"
      tier: "local"

  # Global routing by tier (used when an agent does NOT pin models explicitly)
  routing:
    defaults:
      planner: "cheap"
      worker: "medium"
      verifier: "medium"

    # Optional: task-type overrides when agent isn’t pinned
    overrides:
      - match: { task_type: "final_synthesis" }
        use_tier: "expensive"
      - match: { task_type: "quick_classify" }
        use_tier: "cheap"

  # Selection strategy for fallback lists
  selection:
    strategy: "fallback"          # "fallback" or "round_robin" or "weighted"
    retry_on:
      - "rate_limit"
      - "timeout"
      - "5xx"
    max_retries_per_model: 1

---

### 4) Agents (role + skills + backend/model preferences)
agents:
  - name: "planner"
    role: "Planner"
    description: "Decompose the task into an executable DAG with schemas and budgets."
    skills: ["basic_research"]
    llm:
      mode: "fixed"               # fixed | prefer | tier
      model: "gpt-4o-mini"        # fixed model
      params:
        temperature: 0.2
        max_tokens: 1200
    prompts:
      system: |
        You are the Planner. Output executable JSON plans only. No prose.

  - name: "coder"
    role: "Builder"
    description: "Generate code, configs, and repo changes. Prefer tools over pure text."
    skills: ["file_ops"]
    llm:
      mode: "prefer"
      models: ["claude-3.5-sonnet", "gemini-1.5-pro"]   # fallback list
      params:
        temperature: 0.3
        max_tokens: 2000
    prompts:
      system: |
        You are the Builder. Produce minimal, runnable code. Prefer explicit diffs.

  - name: "critic"
    role: "Verifier"
    description: "Check outputs against constraints; produce patch tasks if needed."
    skills: ["basic_research"]
    llm:
      mode: "tier"                # uses global tier routing
      tier_role: "verifier"       # planner|worker|verifier
      params:
        temperature: 0.0
        max_tokens: 1200
    prompts:
      system: |
        You are the Verifier. Be strict. Fail fast if constraints are violated.

---

## REQUIRED IMPLEMENTATION BEHAVIOR (add to orchestrator requirements)

### Model selection precedence (MUST implement)
When a node is executed by agent A:
1) If agent.llm.mode == "fixed": use agent.llm.model
2) If agent.llm.mode == "prefer": use agent.llm.models according to selection.strategy
   - on retryable error, fallback to next model
3) If agent.llm.mode == "tier": choose tier from llm.routing.defaults[agent.llm.tier_role]
   then pick the “best” model matching that tier from llm.models (prefer local? configurable)
4) Apply llm.routing.overrides only when mode == "tier" (or when explicitly enabled)
5) Apply agent.llm.params to the model call (temperature, max_tokens, etc.)

Every selection decision MUST emit a ledger event:
- MODEL_SELECTED { agent, node_id, mode, chosen_model, fallback_index, params }

### Role/skills enforcement (MUST implement)
- An agent may invoke only tools included in its assigned skills (and allowlisted globally).
- If a node requests a tool outside of agent skills → POLICY_TRIGGERED + block (or require approval if policy says so).

### Node-level override (optional but recommended)
Allow a DAG node to override the executing agent or model:
nodes:
  - id: "write_code"
    task_type: "code"
    agent: "coder"
    llm_override:
      mode: "fixed"
      model: "gemini-1.5-pro"

Node-level override precedence:
node.llm_override > agent.llm > global tier routing

---

## UPDATED DEMO REQUIREMENT (so it’s proven, not theoretical)
In the DAG demo:
- Planner step MUST run on GPT model
- Code generation MUST run on Claude (fallback Gemini if Claude errors)
- Verifier step MUST run via tier routing

Ledger timeline must show MODEL_SELECTED + MODEL_CALLED events reflecting this.
