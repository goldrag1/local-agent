"""Ollama API client with retry, backoff, streaming, and token tracking."""

import json
import signal
import sys
import time
import urllib.request

from . import config

# ── Token tracking ──────────────────────────────────────────────────
_session_prompt_tokens = 0
_session_completion_tokens = 0
_last_prompt_tokens = 0
_last_completion_tokens = 0

# ── Cancellation ────────────────────────────────────────────────────
_cancel_streaming = False


def cancel_stream():
    """Signal the streaming reader to stop."""
    global _cancel_streaming
    _cancel_streaming = True


def get_last_tokens() -> tuple[int, int]:
    """Returns (prompt_tokens, completion_tokens) from last call."""
    return _last_prompt_tokens, _last_completion_tokens


def get_session_tokens() -> tuple[int, int]:
    """Returns cumulative (prompt_tokens, completion_tokens) for session."""
    return _session_prompt_tokens, _session_completion_tokens


def call(payload: dict, stream: bool = False) -> dict:
    """Call the Ollama /api/chat endpoint.

    Returns the parsed response dict. When stream=True, prints tokens
    as they arrive and returns the assembled final message.
    """
    global _last_prompt_tokens, _last_completion_tokens, _cancel_streaming
    _cancel_streaming = False

    payload["stream"] = stream
    payload.setdefault("options", {})["num_ctx"] = config.NUM_CTX
    data = json.dumps(payload).encode("utf-8")

    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            req = urllib.request.Request(
                config.OLLAMA_URL,
                data=data,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                if not stream:
                    result = json.loads(resp.read().decode("utf-8"))
                    _track_tokens(result)
                    return result
                return _read_stream(resp)

        except Exception as e:
            if attempt == config.MAX_RETRIES:
                raise RuntimeError(
                    f"Ollama API failed after {config.MAX_RETRIES} attempts: {e}"
                )
            wait = config.RETRY_BACKOFF * attempt
            print(f"  [retry {attempt}/{config.MAX_RETRIES} in {wait:.1f}s: {e}]")
            time.sleep(wait)


def _track_tokens(result: dict):
    """Extract token counts from Ollama response."""
    global _session_prompt_tokens, _session_completion_tokens
    global _last_prompt_tokens, _last_completion_tokens

    _last_prompt_tokens = result.get("prompt_eval_count", 0)
    _last_completion_tokens = result.get("eval_count", 0)
    _session_prompt_tokens += _last_prompt_tokens
    _session_completion_tokens += _last_completion_tokens


def _read_stream(resp) -> dict:
    """Read streaming line-delimited JSON, print tokens live."""
    global _cancel_streaming
    assembled = []
    final_message = {}
    for line in resp:
        if _cancel_streaming:
            break
        chunk = json.loads(line.decode("utf-8"))
        msg = chunk.get("message", {})
        token = msg.get("content", "")
        if token:
            sys.stdout.write(token)
            sys.stdout.flush()
            assembled.append(token)
        if chunk.get("done"):
            final_message = msg
            final_message["content"] = "".join(assembled)
            _track_tokens(chunk)
            break
    if not final_message:
        final_message = {"content": "".join(assembled)}
    print()
    return {"message": final_message}
