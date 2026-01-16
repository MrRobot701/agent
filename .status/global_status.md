# Global Status

This file is the “refresh my memory” entrypoint for the next session.

## Milestones

- [x] PoC: `villager` (LM Studio + tools + ledger)
- [x] Optional AutoGen engine
- [x] App-level sandbox support
- [x] `village` CLI skeleton
- [ ] Rich config schema (agents/skills/tools/policies)
- [ ] Per-agent model selection (fixed/prefer/tier)
- [ ] MCP tool gateway (HTTP/SSE) + filesystem/http tools
- [ ] DAG runner
- [ ] Loop runner
- [ ] Cluster fanout/merge runner
- [ ] Docker compose (LiteLLM Proxy) + demo configs
- [ ] Postgres ledger backend (TODO)

## Notes

- SQLite remains the default ledger backend for now.
- `http.get` does NOT require approval by default.
- Safety: sandbox is app-level only; do not enable shell unless needed.
