from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
import re
import time
from typing import Any, Optional, Type, TypeVar, Union

import anthropic
from pydantic import BaseModel, ValidationError

from config import (
    AGENT_MAX_TOOL_CALLS,
    AGENT_TIMEOUT_SECONDS,
    API_TIMEOUT_SECONDS,
    get_anthropic_api_key,
)
from schemas import AgentEvent, AgentName
from war_room.tools import WarRoomContext, execute_tavily_tool

T = TypeVar("T", bound=BaseModel)


def extract_json_text(raw: str) -> str:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def build_cached_system(
    role_prompt: str,
    cached_bundle: Optional[str] = None,
) -> Union[str, list[dict[str, Any]]]:
    if not cached_bundle:
        return role_prompt
    return [
        {"type": "text", "text": role_prompt},
        {
            "type": "text",
            "text": cached_bundle,
            "cache_control": {"type": "ephemeral"},
        },
    ]


@dataclass
class AgentRunResult:
    text: str
    thinking: str
    turns: int
    tool_calls: int
    hit_cap: bool


def _create_message_sync(
    *,
    model: str,
    system: Union[str, list[dict[str, Any]]],
    messages: list[dict[str, Any]],
    tools: Optional[list[dict[str, Any]]],
    max_tokens: int,
    thinking_budget: Optional[int],
    timeout: float,
) -> Any:
    client = anthropic.Anthropic(api_key=get_anthropic_api_key(), timeout=timeout)
    kwargs: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": messages,
    }
    if tools:
        kwargs["tools"] = tools
    if thinking_budget and thinking_budget > 0:
        kwargs["thinking"] = {"type": "adaptive"}
        kwargs["output_config"] = {"effort": "high" if thinking_budget >= 5000 else "medium"}
        if max_tokens <= thinking_budget:
            kwargs["max_tokens"] = thinking_budget + 4096
    return client.messages.create(**kwargs)


async def run_agent(
    name: AgentName,
    model: str,
    system: Union[str, list[dict[str, Any]]],
    tools: list[dict[str, Any]],
    task: str,
    *,
    ctx: WarRoomContext,
    max_turns: int = 6,
    max_tool_calls: int = AGENT_MAX_TOOL_CALLS,
    agent_timeout: float = AGENT_TIMEOUT_SECONDS,
    max_tokens: int = 4096,
    thinking_budget: Optional[int] = None,
) -> AgentRunResult:
    """Reusable Claude tool-use agent loop with hard caps on turns, tool calls, and wall time."""
    ctx.agents_run.add(name)
    started = time.monotonic()
    messages: list[dict[str, Any]] = [{"role": "user", "content": task}]
    tool_calls_used = 0
    turns = 0
    last_text = ""
    last_thinking = ""
    hit_cap = False

    while turns < max_turns:
        elapsed = time.monotonic() - started
        remaining = agent_timeout - elapsed
        if remaining <= 2.0:
            hit_cap = True
            break

        turns += 1
        call_timeout = min(API_TIMEOUT_SECONDS + 15.0 if thinking_budget else API_TIMEOUT_SECONDS, remaining)

        try:
            response = await asyncio.wait_for(
                asyncio.to_thread(
                    _create_message_sync,
                    model=model,
                    system=system,
                    messages=messages,
                    tools=tools if tool_calls_used < max_tool_calls else [],
                    max_tokens=max_tokens,
                    thinking_budget=thinking_budget,
                    timeout=call_timeout,
                ),
                timeout=call_timeout + 3.0,
            )
        except asyncio.TimeoutError:
            hit_cap = True
            break

        text_parts: list[str] = []
        thinking_parts: list[str] = []
        tool_uses: list[Any] = []
        assistant_blocks: list[dict[str, Any]] = []

        for block in response.content:
            btype = getattr(block, "type", None)
            if btype == "thinking":
                t_text = getattr(block, "thinking", "") or ""
                if t_text:
                    thinking_parts.append(t_text)
                sig = getattr(block, "signature", None)
                entry: dict[str, Any] = {"type": "thinking", "thinking": t_text}
                if sig:
                    entry["signature"] = sig
                assistant_blocks.append(entry)
            elif btype == "text":
                txt = getattr(block, "text", "") or ""
                if txt:
                    text_parts.append(txt)
                assistant_blocks.append({"type": "text", "text": txt})
            elif btype == "tool_use":
                tool_uses.append(block)
                assistant_blocks.append(
                    {
                        "type": "tool_use",
                        "id": block.id,
                        "name": block.name,
                        "input": block.input,
                    }
                )

        if thinking_parts:
            last_thinking = "\n".join(thinking_parts).strip()
            snippet = last_thinking.replace("\n", " ")[:180]
            ctx.emit(AgentEvent(agent=name, action="thinking", detail=snippet, url=None))

        if text_parts:
            last_text = "\n".join(text_parts).strip()

        if response.stop_reason != "tool_use" or not tool_uses:
            break

        messages.append({"role": "assistant", "content": assistant_blocks})

        # Enforce hard cap on tool calls per agent
        allowed_uses = tool_uses[: max(0, max_tool_calls - tool_calls_used)]
        if len(allowed_uses) < len(tool_uses):
            hit_cap = True

        # Execute allowed tool calls in parallel for speed
        tool_results_text = await asyncio.gather(
            *[
                execute_tavily_tool(ctx, name, tu.name, dict(tu.input or {}))
                for tu in allowed_uses
            ]
        )
        tool_calls_used += len(allowed_uses)

        tool_result_blocks: list[dict[str, Any]] = []
        for tu, res_str in zip(allowed_uses, tool_results_text):
            tool_result_blocks.append(
                {
                    "type": "tool_result",
                    "tool_use_id": tu.id,
                    "content": res_str,
                }
            )
        # If some tool_uses were skipped due to cap, still return tool_result blocks so API stays valid
        for skipped_tu in tool_uses[len(allowed_uses) :]:
            tool_result_blocks.append(
                {
                    "type": "tool_result",
                    "tool_use_id": skipped_tu.id,
                    "content": json.dumps(
                        {"error": f"Agent tool call cap ({max_tool_calls}) reached. Summarize your findings as JSON now."}
                    ),
                }
            )

        messages.append({"role": "user", "content": tool_result_blocks})

        if tool_calls_used >= max_tool_calls and turns < max_turns:
            hit_cap = True

    # If the agent hit a turn/tool cap without emitting its final JSON, do one tool-less wrap-up turn
    if (hit_cap or "{" not in last_text) and messages and messages[-1]["role"] == "user":
        wrap_msg = (
            "Research budget reached. Return ONLY your final strict JSON now using ONLY "
            "the tool results already collected above. Do not invent any URLs, numbers, or quotes."
        )
        if isinstance(messages[-1]["content"], list):
            messages[-1]["content"].append({"type": "text", "text": wrap_msg})
        else:
            messages[-1]["content"] = f"{messages[-1]['content']}\n\n{wrap_msg}"
        try:
            final_resp = await asyncio.wait_for(
                asyncio.to_thread(
                    _create_message_sync,
                    model=model,
                    system=system,
                    messages=messages,
                    tools=[],
                    max_tokens=max_tokens,
                    thinking_budget=None,
                    timeout=API_TIMEOUT_SECONDS,
                ),
                timeout=API_TIMEOUT_SECONDS + 3.0,
            )
            final_parts = [
                getattr(b, "text", "") or ""
                for b in final_resp.content
                if getattr(b, "type", None) == "text"
            ]
            if final_parts:
                last_text = "\n".join(final_parts).strip()
        except Exception:
            pass

    return AgentRunResult(
        text=last_text,
        thinking=last_thinking,
        turns=turns,
        tool_calls=tool_calls_used,
        hit_cap=hit_cap,
    )


async def parse_agent_json(
    raw_text: str,
    response_model: Type[T],
    *,
    fallback_model: str,
    schema_hint: str,
) -> T:
    """Validate agent output as strict JSON matching response_model; retry once via Claude if malformed."""
    try:
        data = json.loads(extract_json_text(raw_text))
        return response_model.model_validate(data)
    except (json.JSONDecodeError, ValidationError):
        pass

    # One structured-output repair pass using PARSER (haiku)
    def _repair_sync() -> T:
        client = anthropic.Anthropic(api_key=get_anthropic_api_key(), timeout=API_TIMEOUT_SECONDS)
        prompt = (
            f"Convert the following agent output into STRICT valid JSON matching the schema.\n"
            f"Do NOT invent any numbers, URLs, or quotes; preserve only what is in the input.\n"
            f"Schema hint: {schema_hint}\n\n"
            f"AGENT OUTPUT:\n{raw_text}"
        )
        if hasattr(client.messages, "parse"):
            try:
                parsed = client.messages.parse(
                    model=fallback_model,
                    max_tokens=4096,
                    system="You convert agent notes into strict valid JSON without inventing any facts.",
                    messages=[{"role": "user", "content": prompt}],
                    output_format=response_model,
                )
                if parsed.parsed_output is not None:
                    return parsed.parsed_output
            except anthropic.BadRequestError:
                pass
        resp = client.messages.create(
            model=fallback_model,
            max_tokens=4096,
            system="Return ONLY valid raw JSON matching the schema. No markdown fences.",
            messages=[{"role": "user", "content": prompt}],
        )
        txt = "\n".join(b.text for b in resp.content if getattr(b, "type", None) == "text")
        return response_model.model_validate(json.loads(extract_json_text(txt)))

    return await asyncio.wait_for(asyncio.to_thread(_repair_sync), timeout=API_TIMEOUT_SECONDS + 2.0)
