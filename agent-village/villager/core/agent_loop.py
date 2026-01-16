from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from villager.core.config import Config
from villager.core.context import RunContext
from villager.core.model_router import ModelRouter
from villager.core.tools.executor import ToolExecutor

_TOOL_PROTOCOL = """You are an agent that can either:
1) return a final answer as JSON: {"type":"final","text":"..."}
2) call a tool as JSON: {"type":"tool_call","tool":"<name>","args":{...}}

Rules:
- Output exactly one JSON object.
- Never include extra text outside JSON.
"""


@dataclass(frozen=True)
class LoopResult:
    ok: bool
    text: str
    steps: int


async def run_agent_loop(
    *,
    cfg: Config,
    context: RunContext,
    model_router: ModelRouter,
    tool_executor: ToolExecutor,
    user_task: str,
) -> LoopResult:
    profile = cfg.profiles[context.profile]

    tool_list = [t.name for t in tool_executor.registry.list()]
    system = _TOOL_PROTOCOL + "\nAvailable tools: " + ", ".join(tool_list)

    messages: list[dict[str, str]] = [
        {"role": "system", "content": system},
        {"role": "user", "content": user_task},
    ]

    for step in range(1, context.max_steps + 1):
        resp = await model_router.complete(
            run_id=context.run_id,
            profile_name=context.profile,
            profile=profile,
            messages=messages,
        )

        parsed = _parse_one_json(resp.text)
        if not parsed.ok:
            # ask the model to re-emit valid JSON
            messages.append({"role": "assistant", "content": resp.text})
            messages.append(
                {
                    "role": "user",
                    "content": "Re-output ONLY one valid JSON object (no prose).",
                }
            )
            continue

        if parsed.value is None:
            messages.append({"role": "assistant", "content": resp.text})
            messages.append(
                {
                    "role": "user",
                    "content": "Re-output ONLY one valid JSON object (no prose).",
                }
            )
            continue

        obj = parsed.value
        if obj.get("type") == "final":
            return LoopResult(ok=True, text=str(obj.get("text", "")), steps=step)

        if obj.get("type") == "tool_call":
            tool_name = str(obj.get("tool", ""))
            args = obj.get("args")
            if not isinstance(args, dict):
                args = {}

            tool_result = tool_executor.run(context, tool_name=tool_name, args=args)
            observation = tool_result.output if tool_result.ok else f"ERROR: {tool_result.error}"

            messages.append({"role": "assistant", "content": json.dumps(obj, ensure_ascii=False)})
            messages.append(
                {
                    "role": "user",
                    "content": "Tool result:\n" + observation,
                }
            )
            continue

        # Unknown response type; ask to correct.
        messages.append({"role": "assistant", "content": resp.text})
        messages.append(
            {
                "role": "user",
                "content": "Your JSON must have type=final or type=tool_call. Re-output JSON only.",
            }
        )

    return LoopResult(ok=False, text="Exceeded max_steps", steps=context.max_steps)


@dataclass(frozen=True)
class _Parsed:
    ok: bool
    value: dict[str, Any] | None = None


def _parse_one_json(text: str) -> _Parsed:
    text = (text or "").strip()

    # Some models emit tool calls with an envelope like:
    # <|channel|>... to=run_shell <|message|>{...}
    tool_name: str | None = None
    if "<|message|>" in text:
        prefix, _, msg = text.partition("<|message|>")
        text = msg.strip()

        import re

        match = re.search(r"to=([a-zA-Z0-9_.]+)", prefix)
        if match:
            tool_name = match.group(1).rsplit(".", 1)[-1]

    # Handle markdown code blocks common in LLM outputs
    if "```" in text:
        # Try to find the first JSON block
        import re

        # Match content between ```json (optional) and ```
        match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
        if match:
            text = match.group(1)
        else:
            # Fallback: sometimes models just output ``` ... ``` without 'json'
            # or the regex might be too strict.
            # Try simple stripping if it starts/ends with fences.
            if text.startswith("```") and text.endswith("```"):
                lines = text.splitlines()
                # Remove first and last lines (fences)
                if len(lines) >= 2:
                    text = "\n".join(lines[1:-1]).strip()

    if not text.startswith("{"):
        return _Parsed(ok=False)

    try:
        value = json.loads(text)
    except Exception:  # noqa: BLE001
        if tool_name is None:
            return _Parsed(ok=False)
        # Some tool-call envelopes include trailing junk (e.g. an extra `}`)
        # after the JSON object. Try to decode the first object.
        try:
            value, _ = json.JSONDecoder().raw_decode(text)
        except Exception:  # noqa: BLE001
            return _Parsed(ok=False)

    if not isinstance(value, dict):
        return _Parsed(ok=False)

    if tool_name and "type" not in value:
        tool_value = value.get("tool")
        args_value = value.get("args")
        if isinstance(tool_value, str):
            tool_value = tool_value.rsplit(".", 1)[-1]
            if not isinstance(args_value, dict):
                args_value = {}
            return _Parsed(
                ok=True,
                value={"type": "tool_call", "tool": tool_value, "args": args_value},
            )

        return _Parsed(ok=True, value={"type": "tool_call", "tool": tool_name, "args": value})

    return _Parsed(ok=True, value=value)
