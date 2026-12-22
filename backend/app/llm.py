"""Streaming chat completion with tool calls, via OpenRouter."""
from openai import AsyncOpenAI

from . import config


async def complete(messages: list, tools: list):
    """Yields ('text', str) pieces, then ('message', {...}) with tool calls and usage."""
    if not config.LLM_API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY is not set")
    client = AsyncOpenAI(api_key=config.LLM_API_KEY, base_url=config.LLM_BASE_URL, timeout=60)
    stream = await client.chat.completions.create(
        model=config.LLM_MODEL, messages=messages, tools=tools, temperature=0.1,
        stream=True, stream_options={"include_usage": True},
    )
    text, calls, usage = "", {}, {}
    async for chunk in stream:
        if chunk.usage:
            usage = {"prompt_tokens": chunk.usage.prompt_tokens,
                     "completion_tokens": chunk.usage.completion_tokens,
                     "cost": getattr(chunk.usage, "cost", None)}
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta
        if delta.content:
            text += delta.content
            yield "text", delta.content
        for part in delta.tool_calls or []:
            call = calls.setdefault(part.index, {"id": "", "type": "function",
                                                 "function": {"name": "", "arguments": ""}})
            call["id"] = part.id or call["id"]
            if part.function:
                call["function"]["name"] += part.function.name or ""
                call["function"]["arguments"] += part.function.arguments or ""
    yield "message", {"content": text, "tool_calls": [calls[i] for i in sorted(calls)], "usage": usage}
