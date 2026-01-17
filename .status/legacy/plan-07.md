# Plan 07 — Loop runner

## Goal

Implement the `loop` architecture preset for the `village` runtime:

- Iterate plan → build → verify until verifier passes or `max_iters` reached.
- Wire `village run --arch loop`.

## Validation

- Unit test with mocked model gateway to ensure the loop stops on PASS.
- `agent-village/.venv/Scripts/python -m pytest`
- `agent-village/.venv/Scripts/python -m ruff check agent-village`
