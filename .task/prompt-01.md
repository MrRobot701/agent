# AGENT PROMPT — “Agent Village” Implementation Kickoff (LangGraph + MCP + LiteLLM Proxy)

You are a senior software engineer building a **local-first AgentOps platform** called **Agent Village**.
This is NOT just an agent framework. It’s an **agent runtime + control plane** that can host multiple agent architectures (DAG / loop / “cluster-like” parallel map-reduce), with rich configuration, tools, skills, MCP integration, and switchable/mixed LLM backends.

Your job: produce a working repo with an MVP that proves:
1) **Multi-LLM routing** (OpenAI/Claude/Gemini + local Ollama) through a single gateway
2) **MCP-native tooling** (tools are plug-ins via MCP servers)
3) **LangGraph orchestration** supporting:
   - DAG execution
   - Loop/iterate patterns
   - “Cluster-like” parallel task fan-out + merge (Spark-ish)
4) **Rich config** (YAML) for agents, tools, skills, policies, model routing
5) **Run Ledger** (event-sourced logs) for tracing/audit/replay
6) Interfaces: CLI (required), minimal Web UI (optional), Telegram (nice-to-have)

You must implement incrementally with runnable demos at each milestone.

---

## Product definition (what “done” means)

### Core outcomes
- **One command** starts the whole local stack (API + DB + LiteLLM Proxy + optional Redis) via `docker compose up`.
- **Config-driven**: changing YAML changes which models/tools/agents run, with no code edits.
- A demo command (CLI) runs a multi-step agent workflow:
  - Uses retrieval or tool calls via MCP
  - Routes different steps to different models (cheap vs expensive)
  - Executes a DAG with a parallel fan-out stage
  - Produces an audit log with step-by-step events

### Constraints
- Local-first, self-hosted friendly.
- No vendor lock-in at the orchestration layer: treat agent frameworks as **plugins**, not the spine.
- Safety: add a policy mechanism that can require approval for “dangerous” tools.

---

## Recommended stack (use these unless impossible)
- Language: **Python 3.11+**
- API: **FastAPI**
- Orchestration: **LangGraph**
- Tooling: **MCP** (use MCP servers/clients; integrate with `fast-agent` patterns for config & MCP glue where practical)
- Model gateway: **LiteLLM Proxy** (OpenAI-compatible endpoint)
- Local models: **Ollama** (optional) behind the same LiteLLM gateway if possible
- Storage:
  - **Postgres** for event ledger + configs
  - optional **pgvector** for RAG later (keep hooks)
- Jobs/parallelism:
  - MVP: `asyncio` + worker pool (bounded concurrency)
  - Later extension point: Ray/Temporal/Celery (design for it)
- Observability:
  - MVP: structured JSON logs + run ledger queries
  - Extension: OpenTelemetry export hooks

---

## Architecture (must implement this separation)

### A) Control Plane (definitions)
- Agent registry (from config)
- Tool registry (from MCP discovery)
- Policy rules (from config)
- Architecture presets (DAG/Loop/Cluster)
- Run history query endpoints

### B) Data Plane (execution)
- Orchestrator service executes a “Run”
- Worker pool executes nodes
- Model calls go ONLY through the Model Gateway (LiteLLM Proxy)
- Tool calls go ONLY through the Tool Gateway (MCP)

---

## Repo layout (create this)
agent-village/
  README.md
  docker-compose.yml
  configs/
    village.yaml
    examples/
      dag_demo.yaml
      loop_demo.yaml
      cluster_demo.yaml
  services/
    api/                     # FastAPI: control plane + run start/query
    orchestrator/            # LangGraph runner + worker pool + policy gates
    model_gateway/           # LiteLLM proxy config (mounted)
    tool_gateway/            # MCP client wrapper, tool discovery, tool invocation
    ledger/                  # Postgres models + migrations
    interfaces/
      cli/
      telegram/              # optional
  modules/
    examples/
      hello_tools/           # “tool call” example
      aeo_tracker_stub/      # placeholder module
      company_brain_stub/    # placeholder module
  scripts/
    dev.sh
    seed_demo_data.py
  tests/
    test_config_load.py
    test_ledger_events.py
    test_orchestrator_dag.py

---

## Config design (MUST be rich but sane)

Implement `configs/village.yaml` schema with these sections:

### 1) LLM routing
llm:
  gateway:
    type: litellm_proxy
    base_url: "http://localhost:4000"
    api_key_env: "LITELLM_MASTER_KEY"
  models:
    - name: "gpt-4o-mini"
      provider: "openai"
      tier: "cheap"
    - name: "claude-3.5-sonnet"
      provider: "anthropic"
      tier: "medium"
    - name: "gemini-1.5-pro"
      provider: "google"
      tier: "expensive"
    - name: "llama3.1:8b"
      provider: "ollama"
      tier: "local"
  routing:
    defaults:
      planner: "cheap"
      worker: "medium"
      verifier: "medium"
    overrides:
      - match:
          task_type: "code"
        use_tier: "medium"
      - match:
          task_type: "final_synthesis"
        use_tier: "expensive"

### 2) MCP tools
mcp:
  servers:
    - name: "filesystem"
      command: ["node", "mcp-filesystem-server.js"]
      args: ["--root", "./sandbox"]
    - name: "http"
      command: ["python", "-m", "mcp_http_server"]
  tool_allowlist:
    - "filesystem.read"
    - "filesystem.write"
    - "http.get"

### 3) Skills (capabilities bundles)
skills:
  - name: "basic_research"
    tools: ["http.get"]
    policies: ["no_secrets"]
  - name: "file_ops"
    tools: ["filesystem.read", "filesystem.write"]
    policies: ["needs_approval_for_write"]

### 4) Agents
agents:
  - name: "planner"
    role: "Planner"
    model_tier: "cheap"
    skills: ["basic_research"]
  - name: "coder"
    role: "Builder"
    model_tier: "medium"
    skills: ["file_ops"]
  - name: "critic"
    role: "Verifier"
    model_tier: "medium"
    skills: ["basic_research"]

### 5) Architectures
architectures:
  presets:
    dag:
      type: "langgraph_dag"
      max_steps: 30
    loop:
      type: "langgraph_loop"
      max_iters: 5
      stop_on: ["verifier_pass"]
    cluster:
      type: "fanout_merge"
      concurrency: 6
      map_agent: "coder"
      reduce_agent: "critic"

### 6) Policies / approvals
policies:
  - name: "needs_approval_for_write"
    when:
      tool: "filesystem.write"
    action: "require_approval"
  - name: "no_secrets"
    when:
      output_contains:
        - "AWS_SECRET"
        - "PRIVATE_KEY"
    action: "block"

approvals:
  backend: "cli"   # later: telegram/web
  timeout_seconds: 600

---

## Run Ledger (event-sourcing) — REQUIRED

Create an append-only event table in Postgres.

### Event schema (minimum)
RunEvent:
- id (uuid)
- run_id (uuid)
- ts (timestamp)
- type (enum string)
- actor (planner/coder/critic/tool/model/policy/system)
- payload (jsonb)
- parent_event_id (nullable uuid)

Define event types:
- RUN_STARTED
- PLAN_CREATED
- NODE_STARTED
- MODEL_CALLED
- MODEL_RETURNED
- TOOL_CALLED
- TOOL_RETURNED
- POLICY_TRIGGERED
- APPROVAL_REQUESTED
- APPROVAL_GRANTED / APPROVAL_DENIED
- NODE_COMPLETED
- RUN_COMPLETED
- RUN_FAILED

Acceptance criteria:
- Every model call and tool call produces events.
- Replaying a run prints a readable timeline.

---

## Orchestrator requirements (LangGraph)

Implement three internal execution modes:

### 1) DAG
- Planner produces a DAG (JSON) with nodes + deps + assigned agent
- Scheduler executes nodes when deps satisfied

### 2) Loop
- Worker iterates “plan → execute → verify” until verifier passes or max_iters hit

### 3) Cluster-like fanout/merge (“AgentSpark lite”)
- Create N independent subtasks (map phase)
- Execute in parallel with bounded concurrency
- Merge outputs with a reduce agent
- Emit stage boundaries to ledger (“STAGE_MAP”, “STAGE_REDUCE” events)

Critical: enforce budgets:
- max steps
- max tool calls
- max tokens/cost (approx; you can track by provider response metadata)

---

## Tool Gateway requirements (MCP)

Implement:
- MCP server process manager (start/stop servers)
- Tool discovery: list tools and schemas per server
- Invocation: call tool by name with args
- Policy interception before invocation
- Ledger events for tool calls + results

Use `fast-agent` patterns where it helps:
- load MCP servers from YAML
- treat tools as first-class workflow building blocks

---

## Model Gateway requirements (LiteLLM Proxy)

Implement:
- docker service for LiteLLM Proxy
- config mounted so it can route to OpenAI/Anthropic/Google and optionally Ollama
- orchestrator calls ONLY the proxy (OpenAI-compatible API)
- per-task model selection based on tier rules

---

## Interfaces

### CLI (required)
Commands:
- `village up` (runs compose)
- `village run --arch dag --config configs/examples/dag_demo.yaml`
- `village runs list`
- `village runs show <run_id>`
- `village tools list`
- `village agents list`

### Telegram (optional but aligned with “ping my AIs while away”)
- `/run <task>` triggers a run
- approvals can be done by “Approve/Deny” buttons
- keep it behind a config toggle

---

## Milestones (deliver in order, runnable each time)

### M0: Scaffold + config loader
- YAML schema validation
- CLI skeleton
- docker compose boots Postgres + API

### M1: LiteLLM proxy wired
- proxy runs locally
- orchestrator makes a test model call through proxy

### M2: MCP tool gateway wired
- start 1 MCP server (filesystem)
- tool discovery + tool invocation works

### M3: Run Ledger events
- run creates events and persists
- CLI can show run timeline

### M4: LangGraph DAG orchestrator
- execute a 5-node DAG demo
- include 1 parallel fanout stage

### M5: Policies + approvals
- filesystem.write requires approval
- approval backend: CLI prompt

### M6: “Cluster” architecture preset
- map/reduce style fanout/merge
- bounded concurrency

---

## Demo scenarios (must ship)
1) **DAG demo**: “Create a project README + a TODO list + a config file”
2) **Loop demo**: “Draft an email → critique → rewrite until passes”
3) **Cluster demo**: “Generate 10 feature ideas in parallel → dedupe and rank”

---

## Engineering rules
- Use typed models for config (pydantic)
- All service boundaries via HTTP/async calls
- All steps are logged to ledger
- Determinism: store prompts + tool args + tool results in events
- Keep secrets in env vars only
- Provide a README that lets a developer run everything in <10 minutes

---

## Output required from you (the agent)
1) A working repo implementing milestones M0–M4 minimum
2) Clear README with run instructions and example commands
3) Config schema + example configs
4) Tests for config load + event logging + one orchestration run

Proceed with reasonable defaults; do not ask the user for clarification unless a hard blocker exists.
