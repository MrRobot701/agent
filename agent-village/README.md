# Agent Village (PoC)

CLI-first agent runtime with:

- SQLite event-sourced run ledger (`.villager/ledger.sqlite3`)
- Tool registry + executor (built-ins: `list_dir`, `glob`, `read_file`, `write_file`, `run_shell`)
- Model routing:
  - `ollama` for local models (Ollama `/api/chat`)
  - `openai_compat` for OpenAI-style servers (OpenAI, LM Studio, LiteLLM, etc.)

The agent loop uses a strict JSON protocol:

- Final: `{"type":"final","text":"..."}`
- Tool call: `{"type":"tool_call","tool":"read_file","args":{...}}`

Some OpenAI-compatible models (notably `gpt-oss` variants) may emit tool calls using extra
wrappers like:

- `<|channel|>... to=repo_browser.list_dir <|message|>{...}`
- `<|channel|>... to=functions.list_dir <|message|>{...}`

Villager normalizes these to the built-in tool names (`list_dir`, `read_file`, etc.).

## Quickstart

From `agent-village/`:

- Install (editable):
  - Windows: `./.venv/Scripts/python -m pip install -e .`
  - macOS/Linux: `./.venv/bin/python -m pip install -e .`

- List tools: `villager tools`
- Run a task: `villager run "summarize this folder" --profile local`

## Profiles

Default config: `agent-village/villager.yaml`

- `local`: Ollama at `http://localhost:11434`
- `lmstudio`: LM Studio OpenAI-compatible server at `http://127.0.0.1:1234/v1`
- `lmstudio_oss`: LM Studio server with `openai/gpt-oss-20b`
- `hosted`: OpenAI at `https://api.openai.com/v1` (requires `OPENAI_API_KEY`)

### LM Studio

1. In LM Studio, start the local server (OpenAI compatibility).
2. Confirm the server is up: `curl http://localhost:1234/v1/models`
3. Pick a model id from the response and set it in `agent-village/villager.yaml`.

Run using the profile:

- `villager run "list files" --profile lmstudio`

If LM Studio is running on another machine, update `profiles.lmstudio.base_url` (e.g.
`http://10.5.0.2:1234/v1`).

## Engines

Villager currently ships with two execution engines:

- `native` (default): single-agent loop using Villager's strict JSON tool-call protocol
- `autogen`: optional AutoGen-powered multi-agent round-robin team (planner/executor/reviewer/finalizer)

To enable the AutoGen engine, install the extra:

- `pip install -e ".[autogen]"`

Then run with:

- `villager run "summarize this folder" --profile lmstudio --engine autogen`

Note: `--engine autogen` currently requires an OpenAI-compatible profile kind (`openai_compat`/`litellm`).

## Sandbox

To limit what the agent can read/write, run with a sandbox directory:

- `villager run "..." --sandbox-dir .villager/sandbox`

When `--sandbox-dir` is set:

- File tools (`list_dir`, `glob`, `read_file`, `write_file`) are restricted to that directory
- `run_shell` is disabled by default (prevents arbitrary internet access / easy sandbox escape)
- To re-enable shell (unsafe): add `--allow-shell`

Important: this is an *application-level* sandbox (path checks in the built-in tools), not an
OS/container sandbox. If you enable `--allow-shell`, a prompt can trivially access the internet and
read/modify files outside the sandbox via system commands.

## Inspecting runs

- `villager runs list`
- `villager runs show <run_id>`

## Recent changes (quick context)

- LM Studio support: OpenAI-compatible profiles in `villager.yaml` (`lmstudio`, `lmstudio_oss`).
- Tool-call robustness: normalizes `gpt-oss` wrappers (e.g. `to=repo_browser.list_dir` / `to=functions.list_dir`) and tolerates some malformed JSON (extra trailing `}`).
- `run_shell` improvements: supports `cmd: [..]` lists (in addition to `command: "..."`), and uses `cwd=context.cwd`.
- AutoGen engine: optional `--engine autogen` (planner/executor/reviewer/finalizer), plus support for `{"action":...,"arguments":...}` tool-call style and cleaner finalizer output.
- Sandbox mode: `--sandbox-dir` restricts file tools to a directory; `run_shell` disabled by default; re-enable with `--allow-shell`.
- Windows console safety: `villager runs show` prints model previews with encoding-safe replacement.

## Development

- Format: `agent-village/.venv/Scripts/python -m ruff format agent-village`
- Lint: `agent-village/.venv/Scripts/python -m ruff check agent-village`
- Tests: `agent-village/.venv/Scripts/python -m pytest`
