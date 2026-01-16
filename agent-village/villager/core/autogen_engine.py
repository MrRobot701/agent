from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from villager.core.agent_loop import _TOOL_PROTOCOL, LoopResult, _parse_one_json
from villager.core.config import Config, ProfileConfig
from villager.core.context import RunContext
from villager.core.model_router import ModelRouter
from villager.core.tools.executor import ToolExecutor

_AUTOGEN_INSTALL_HELP = (
    "AutoGen engine requires optional dependencies. "
    'Install with: `pip install -e ".[autogen]"` (from `agent-village/`).'
)


def _strip_model_envelope(text: str) -> str:
    text = (text or "").strip()
    if "<|message|>" in text:
        _, _, msg = text.partition("<|message|>")
        text = msg.strip()
    return text


def _strip_terminate(text: str) -> str:
    text = _strip_model_envelope(text)
    lines = text.splitlines()
    cleaned = [ln for ln in lines if ln.strip() != "TERMINATE"]
    return "\n".join(cleaned).strip()


def _require_autogen() -> None:
    try:
        import autogen_agentchat  # noqa: F401
        import autogen_core  # noqa: F401
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(_AUTOGEN_INSTALL_HELP) from e


def _validate_profile_for_autogen(profile: ProfileConfig) -> None:
    if profile.kind not in {"openai_compat", "litellm"}:
        raise ValueError(
            "AutoGen engine currently supports OpenAI-compatible profiles only "
            f"(got kind={profile.kind!r})."
        )


async def run_autogen_group_chat(
    *,
    cfg: Config,
    context: RunContext,
    model_router: ModelRouter,
    tool_executor: ToolExecutor,
    user_task: str,
) -> LoopResult:
    """Run a small AutoGen-style multi-agent group chat.

    This is an optional engine that uses AutoGen's round-robin group chat orchestration,
    while keeping Villager's model routing, tool execution, and ledger logging.
    """

    _require_autogen()

    from autogen_agentchat.agents import BaseChatAgent
    from autogen_agentchat.base import Response
    from autogen_agentchat.conditions import TextMentionTermination
    from autogen_agentchat.messages import BaseChatMessage, TextMessage
    from autogen_agentchat.teams import RoundRobinGroupChat
    from autogen_core import CancellationToken

    profile = cfg.profiles[context.profile]
    _validate_profile_for_autogen(profile)

    available_tools = {t.name for t in tool_executor.registry.list()}

    def _normalize_tool_call(
        tool_name: str, args: dict[str, Any]
    ) -> tuple[str, dict[str, Any]] | None:
        if tool_name in available_tools:
            return tool_name, args

        # Some models emit an agentchat-style protocol like:
        # {"action":"write_file","arguments":{...}} (often wrapped as to=executor)
        action = args.get("action")
        if action is None:
            action = args.get("name")
        if action is None:
            action = args.get("tool")

        arguments = args.get("arguments")
        if arguments is None:
            arguments = args.get("args")

        if isinstance(action, str):
            action = action.rsplit(".", 1)[-1]
            if action in available_tools:
                if isinstance(arguments, dict):
                    return action, arguments

                extra_args = {
                    k: v
                    for k, v in args.items()
                    if k not in {"action", "name", "tool", "arguments", "args"}
                }
                return action, extra_args

        return None

    class _VillagerTextAgent(BaseChatAgent):
        def __init__(
            self,
            *,
            name: str,
            description: str,
            system_message: str,
        ) -> None:
            super().__init__(name=name, description=description)
            self._system_message = system_message
            self._messages: list[dict[str, str]] = [{"role": "system", "content": system_message}]

        @property
        def produced_message_types(self) -> Sequence[type[BaseChatMessage]]:
            return (TextMessage,)

        async def on_reset(self, cancellation_token: CancellationToken) -> None:
            _ = cancellation_token
            self._messages = [{"role": "system", "content": self._system_message}]

        async def on_messages(
            self, messages: Sequence[BaseChatMessage], cancellation_token: CancellationToken
        ) -> Response:
            _ = cancellation_token

            for m in messages:
                content = getattr(m, "content", "")
                if not isinstance(content, str):
                    content = str(content)
                src = getattr(m, "source", "user")

                if src and src != "user":
                    content = f"{src}: {content}"

                self._messages.append({"role": "user", "content": content})

            resp = await model_router.complete(
                run_id=context.run_id,
                profile_name=context.profile,
                profile=profile,
                messages=self._messages,
            )

            text = _strip_model_envelope(resp.text)
            self._messages.append({"role": "assistant", "content": text})
            return Response(chat_message=TextMessage(source=self.name, content=text))

    class _VillagerToolAgent(BaseChatAgent):
        def __init__(
            self,
            *,
            name: str,
            description: str,
            system_message: str,
        ) -> None:
            super().__init__(name=name, description=description)
            self._system_message = system_message
            self._messages: list[dict[str, str]] = [{"role": "system", "content": system_message}]

        @property
        def produced_message_types(self) -> Sequence[type[BaseChatMessage]]:
            return (TextMessage,)

        async def on_reset(self, cancellation_token: CancellationToken) -> None:
            _ = cancellation_token
            self._messages = [{"role": "system", "content": self._system_message}]

        async def on_messages(
            self, messages: Sequence[BaseChatMessage], cancellation_token: CancellationToken
        ) -> Response:
            _ = cancellation_token

            for m in messages:
                content = getattr(m, "content", "")
                if not isinstance(content, str):
                    content = str(content)
                src = getattr(m, "source", "user")

                if src and src != "user":
                    content = f"{src}: {content}"

                self._messages.append({"role": "user", "content": content})

            for _step in range(1, context.max_steps + 1):
                resp = await model_router.complete(
                    run_id=context.run_id,
                    profile_name=context.profile,
                    profile=profile,
                    messages=self._messages,
                )

                parsed = _parse_one_json(resp.text)
                if not parsed.ok or parsed.value is None:
                    raw_text = _strip_model_envelope(resp.text)
                    self._messages.append({"role": "assistant", "content": raw_text})
                    self._messages.append(
                        {
                            "role": "user",
                            "content": "Re-output ONLY one valid JSON object (no prose).",
                        }
                    )
                    continue

                obj = parsed.value
                if obj.get("type") == "final":
                    text = _strip_terminate(str(obj.get("text", "")))
                    self._messages.append({"role": "assistant", "content": json.dumps(obj)})
                    return Response(
                        chat_message=TextMessage(source=self.name, content=text),
                        inner_messages=None,
                    )

                if obj.get("type") == "tool_call":
                    tool_name = str(obj.get("tool", ""))
                    args = obj.get("args")
                    if not isinstance(args, dict):
                        args = {}

                    normalized = _normalize_tool_call(tool_name, args)
                    if normalized is None:
                        raw_text = _strip_model_envelope(resp.text)
                        self._messages.append({"role": "assistant", "content": raw_text})
                        self._messages.append(
                            {
                                "role": "user",
                                "content": (
                                    "Tool calls must use type=tool_call with tool one of: "
                                    + ", ".join(sorted(available_tools))
                                ),
                            }
                        )
                        continue

                    tool_name, args = normalized

                    tool_result = tool_executor.run(context, tool_name=tool_name, args=args)
                    observation = (
                        tool_result.output if tool_result.ok else f"ERROR: {tool_result.error}"
                    )

                    self._messages.append(
                        {
                            "role": "assistant",
                            "content": json.dumps(
                                {"type": "tool_call", "tool": tool_name, "args": args},
                                ensure_ascii=False,
                            ),
                        }
                    )
                    self._messages.append(
                        {"role": "user", "content": "Tool result:\n" + observation}
                    )
                    continue

                raw_text = _strip_model_envelope(resp.text)
                self._messages.append({"role": "assistant", "content": raw_text})
                self._messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Your JSON must have type=final or type=tool_call. Re-output JSON only."
                        ),
                    }
                )

            return Response(
                chat_message=TextMessage(source=self.name, content="Exceeded max_steps"),
                inner_messages=None,
            )

    tool_list = [t.name for t in tool_executor.registry.list()]
    executor_system = (
        _TOOL_PROTOCOL
        + "\nAvailable tools: "
        + ", ".join(tool_list)
        + "\nYou are the executor agent. Use tools to gather facts."
        + "\nWhen finished, output type=final with a concise plain-English report in `text`."
        + "\nDo NOT include TERMINATE."
    )

    planner = _VillagerTextAgent(
        name="planner",
        description="Plans an approach and delegates to executor.",
        system_message=(
            "You are the planner agent. Propose a short plan in plain text (no JSON). "
            "Do not call tools. Address the executor."
        ),
    )

    executor = _VillagerToolAgent(
        name="executor",
        description="Executes tools and reports findings.",
        system_message=executor_system,
    )

    reviewer = _VillagerTextAgent(
        name="reviewer",
        description="Reviews the executor output for correctness.",
        system_message=(
            "You are the reviewer agent. In plain text (no JSON), check the executor's report for "
            "correctness and completeness. If something is missing, ask for a specific follow-up."
        ),
    )

    finalizer = _VillagerTextAgent(
        name="finalizer",
        description="Produces the final user answer.",
        system_message=(
            "You are the finalizer agent. Write the final answer for the user.\n"
            "Rules:\n"
            "- Respond in plain text (Markdown ok).\n"
            "- Do not output JSON or tool-call wrappers.\n"
            "- Do not mention internal agent roles (planner/executor/reviewer).\n"
            "- Summarize any tool results succinctly.\n"
            "- End with a final line containing exactly TERMINATE."
        ),
    )

    termination = TextMentionTermination("TERMINATE", sources=["finalizer"])
    team = RoundRobinGroupChat(
        [planner, executor, reviewer, finalizer],
        termination_condition=termination,
        max_turns=context.max_steps,
    )

    result = await team.run(task=user_task)

    def _latest_nonempty(source: str) -> str | None:
        for m in reversed(result.messages):
            if isinstance(m, TextMessage) and m.source == source:
                text = _strip_terminate(m.content)
                if text:
                    return text
        return None

    ok = any(
        isinstance(m, TextMessage) and m.source == "finalizer" and "TERMINATE" in m.content
        for m in result.messages
    )

    final_text = _latest_nonempty("finalizer")
    if final_text is None:
        final_text = _latest_nonempty("executor")

    if final_text is None:
        for m in reversed(result.messages):
            if isinstance(m, TextMessage) and m.source != "user":
                text = _strip_terminate(m.content)
                if text:
                    final_text = text
                    break

    turns = sum(1 for m in result.messages if isinstance(m, TextMessage) and m.source != "user")

    return LoopResult(ok=ok, text=final_text or "", steps=turns)
