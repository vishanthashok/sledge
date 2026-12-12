from __future__ import annotations

import asyncio
import json
import re
from typing import Type, TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

from config import API_TIMEOUT_SECONDS, MODEL, get_anthropic_api_key

T = TypeVar("T", bound=BaseModel)


def _extract_json_text(raw: str) -> str:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def _call_claude_structured_sync(
    system_prompt: str,
    user_prompt: str,
    response_model: Type[T],
    max_tokens: int = 4096,
) -> T:
    client = anthropic.Anthropic(
        api_key=get_anthropic_api_key(),
        timeout=API_TIMEOUT_SECONDS,
    )
    if hasattr(client.messages, "parse"):
        try:
            parsed_msg = client.messages.parse(
                model=MODEL,
                max_tokens=max_tokens,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
                output_format=response_model,
            )
            if parsed_msg.parsed_output is not None:
                return parsed_msg.parsed_output
        except anthropic.BadRequestError:
            # Fall back to standard JSON extraction if a model schema constraint is rejected
            pass

    response = client.messages.create(
        model=MODEL,
        max_tokens=max_tokens,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    )
    parts: list[str] = []
    for block in response.content:
        if getattr(block, "type", None) == "text":
            parts.append(block.text)
    raw_text = "\n".join(parts).strip()
    json_text = _extract_json_text(raw_text)
    data = json.loads(json_text)
    return response_model.model_validate(data)


async def call_claude_json(
    system_prompt: str,
    user_prompt: str,
    response_model: Type[T],
    max_tokens: int = 4096,
) -> T:
    """Call Claude and validate strict JSON against a Pydantic model. Retries once on parse failure."""
    last_error: Exception | None = None
    prompt = user_prompt

    for attempt in range(2):
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(
                    _call_claude_structured_sync,
                    system_prompt,
                    prompt,
                    response_model,
                    max_tokens,
                ),
                timeout=API_TIMEOUT_SECONDS + 2.0,
            )
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            last_error = exc
            if attempt == 0:
                prompt = (
                    f"{user_prompt}\n\n"
                    f"IMPORTANT: Your previous response failed JSON/schema validation with error:\n"
                    f"{exc}\n"
                    f"Return ONLY valid raw JSON matching the exact schema, with no markdown fences or commentary."
                )
            else:
                raise RuntimeError(
                    f"Claude failed to return valid {response_model.__name__} JSON after retry: {last_error}"
                ) from exc

    raise RuntimeError(f"Claude JSON call failed: {last_error}")
