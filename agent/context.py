"""Conversation context management and compression."""

import json

from . import config
from . import llm


def estimate_tokens(messages: list[dict]) -> int:
    """Rough token estimate: total chars / APPROX_CHARS_PER_TOKEN."""
    total = sum(len(json.dumps(m)) for m in messages)
    return total // config.APPROX_CHARS_PER_TOKEN


def maybe_compress(messages: list[dict]) -> list[dict]:
    """Compress conversation if token usage exceeds threshold."""
    estimated = estimate_tokens(messages)
    threshold = int(config.NUM_CTX * config.CTX_COMPRESS_THRESHOLD)
    if estimated <= threshold:
        return messages

    before_len = len(messages)
    before_tokens = estimated
    messages = compress(messages)
    after_tokens = estimate_tokens(messages)
    print(
        f"  [context compressed: {before_len} msgs / ~{before_tokens} tokens"
        f" -> {len(messages)} msgs / ~{after_tokens} tokens]"
    )
    return messages


def compress(messages: list[dict]) -> list[dict]:
    """Summarize older turns, keep the last 2 user-assistant pairs."""
    if len(messages) < 6:
        return messages

    keep_recent = messages[-4:]
    to_compress = messages[:-4]

    prompt = (
        "Summarize the following conversation history in 2-3 concise paragraphs. "
        "Preserve key facts, decisions, file names, and important context. "
        "Do NOT include tool call details, just outcomes.\n\n"
    )
    for m in to_compress:
        role = m.get("role", "?")
        content = m.get("content", "")
        if role == "tool":
            name = m.get("name", "tool")
            prompt += f"[Tool {name} returned]: {content[:200]}\n"
        elif content:
            prompt += f"[{role}]: {content[:300]}\n"

    payload = {
        "model": config.MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
    }

    try:
        resp = llm.call(payload, stream=False)
        summary = resp.get("message", {}).get("content", "")
    except Exception:
        summary = "[Earlier conversation was trimmed to save memory.]"

    return [
        {
            "role": "system",
            "content": (
                "Summary of earlier conversation:\n\n" + summary
                + "\n\nContinue from here."
            ),
        }
    ] + keep_recent
