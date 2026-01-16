from __future__ import annotations

import json
from dataclasses import dataclass

from villager.core.agent_loop import _TOOL_PROTOCOL, _parse_one_json
from villager.core.context import RunContext
from villager.core.ledger.db import LedgerDB
from villager.core.tools.schemas import ToolResult
from villager.village.config import AgentConfig, VillageConfig
from villager.village.model_gateway import OpenAiCompatModelGateway
from villager.village.model_selection import append_model_selected_event, select_model_for_agent
from villager.village.tool_gateway import McpToolGateway


@dataclass(frozen=True)
class AgentTaskResult:
    ok: bool
    text: str
    steps: int


def _tool_system_prompt(*, cfg: VillageConfig, agent: AgentConfig) -> str:
    # Keep this in sync with the PoC tool-call protocol.
    allowed_tools: list[str] = []
    skill_index = {s.name: s for s in cfg.skills}
    for skill_name in agent.skills:
        skill = skill_index.get(skill_name)
        if skill is None:
            continue
        allowed_tools.extend(skill.tools)

    if cfg.mcp.tool_allowlist:
        allowed_set = set(cfg.mcp.tool_allowlist)
        allowed_tools = [t for t in allowed_tools if t in allowed_set]

    tool_list = ", ".join(sorted(set(allowed_tools)))
    system = _TOOL_PROTOCOL
    if tool_list:
        system += "\nAvailable tools: " + tool_list

    if agent.prompts and agent.prompts.system:
        system += "\n\n" + agent.prompts.system.strip()

    return system


async def run_agent_task(
    *,
    cfg: VillageConfig,
    ledger_db: LedgerDB,
    context: RunContext,
    agent: AgentConfig,
    node_id: str,
    user_task: str,
    task_type: str | None,
    model_gateway: OpenAiCompatModelGateway,
    tool_gateway: McpToolGateway,
) -> AgentTaskResult:
    selection = select_model_for_agent(cfg, agent=agent, task_type=task_type)
    append_model_selected_event(
        ledger_db,
        run_id=context.run_id,
        agent=agent.name,
        node_id=node_id,
        selection=selection,
        task_type=task_type,
    )

    system = _tool_system_prompt(cfg=cfg, agent=agent)
    messages: list[dict[str, str]] = [
        {"role": "system", "content": system},
        {"role": "user", "content": user_task},
    ]

    for step in range(1, context.max_steps + 1):
        resp = await model_gateway.chat(
            run_id=context.run_id,
            agent=agent.name,
            node_id=node_id,
            model=selection.chosen_model,
            messages=messages,
            temperature=selection.params.get("temperature"),
            max_tokens=selection.params.get("max_tokens"),
        )

        parsed = _parse_one_json(resp.text)
        if not parsed.ok or parsed.value is None:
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
            text = str(obj.get("text", ""))
            return AgentTaskResult(ok=True, text=text, steps=step)

        if obj.get("type") == "tool_call":
            tool_name = str(obj.get("tool", ""))
            tool_args = obj.get("args")
            if not isinstance(tool_args, dict):
                tool_args = {}

            tool_result = await tool_gateway.call_tool(
                ledger_db=ledger_db,
                context=context,
                agent=agent,
                tool_name=tool_name,
                args=tool_args,
                node_id=node_id,
            )

            observation = tool_result.output if tool_result.ok else f"ERROR: {tool_result.error}"

            messages.append({"role": "assistant", "content": json.dumps(obj, ensure_ascii=False)})
            messages.append({"role": "user", "content": "Tool result:\n" + observation})
            continue

        messages.append({"role": "assistant", "content": resp.text})
        messages.append(
            {
                "role": "user",
                "content": "Your JSON must have type=final or type=tool_call. Re-output JSON only.",
            }
        )

    return AgentTaskResult(ok=False, text="Exceeded max_steps", steps=context.max_steps)


def tool_result_to_text(result: ToolResult) -> str:
    return result.output if result.ok else f"ERROR: {result.error}"
