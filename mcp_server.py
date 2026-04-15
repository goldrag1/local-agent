#!/usr/bin/env python3
"""MCP Server for Local Agent — exposes local AI agent as Claude Code tool.

Protocol: JSON-RPC 2.0 over stdio (MCP specification)
Zero dependencies — Python stdlib only.

Optimized for Claude Code integration:
  - Health check before each call (fail fast if Ollama is down)
  - Per-call timeout (default 120s, prevents hanging)
  - Clean config per call (no global state leaks)
  - MCP progress notifications (Claude Code sees what's happening)
  - Focused tools: explore (read-only) vs task (full access)
"""

import json
import os
import sys
import threading
import time
import urllib.request
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

# ── MCP Protocol Constants ───────────────────────────────────────────

JSONRPC_VERSION = "2.0"
MCP_PROTOCOL_VERSION = "2024-11-05"

SERVER_INFO = {
    "name": "local-agent",
    "version": "0.3.0",
}

SERVER_CAPABILITIES = {
    "tools": {},
}

# ── Defaults ─────────────────────────────────────────────────────────

DEFAULT_MODEL = os.getenv("AGENT_MODEL", "qwen3:8b")
OLLAMA_BASE = os.getenv("AGENT_OLLAMA_URL", "http://localhost:11434")
# Strip /api/chat suffix if present — we need the base URL for health checks
if OLLAMA_BASE.endswith("/api/chat"):
    OLLAMA_BASE = OLLAMA_BASE[:-9]
CALL_TIMEOUT = int(os.getenv("AGENT_MCP_TIMEOUT", "120"))  # seconds per call
MAX_ROUNDS = int(os.getenv("AGENT_MCP_MAX_ROUNDS", "30"))  # limit rounds in MCP mode

# ── Tool Definitions ─────────────────────────────────────────────────

TOOLS = [
    {
        "name": "local_explore",
        "description": (
            "Use a FREE local AI agent (Gemma 4 on GPU) for READ-ONLY codebase exploration. "
            "The agent can read files, search code, run git log/diff/status, list directories, "
            "and analyze project structure — but CANNOT write or execute commands. "
            "Use this instead of Agent tool for research tasks that don't need Opus reasoning. "
            "Costs $0. Returns a summary of findings."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": {
                    "type": "string",
                    "description": "What to explore/research. Be specific: include file paths, patterns, or questions.",
                },
                "workspace": {
                    "type": "string",
                    "description": "Working directory for the agent (absolute path). Required for cross-project exploration.",
                },
            },
            "required": ["task"],
        },
    },
    {
        "name": "local_task",
        "description": (
            "Use a FREE local AI agent (Gemma 4 on GPU) for tasks that need write access. "
            "The agent can read/write files, run shell commands, git operations, and more. "
            "Use for: boilerplate generation, simple refactoring, file creation, running scripts. "
            "NOT recommended for complex logic — use Claude's own tools for that. "
            "Costs $0."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": {
                    "type": "string",
                    "description": "The task to perform. Be specific and clear about expected output.",
                },
                "workspace": {
                    "type": "string",
                    "description": "Working directory for the agent (absolute path).",
                },
                "model": {
                    "type": "string",
                    "description": "Override model (e.g. 'qwen3:8b' for harder tasks). Default: gemma4:e2b.",
                },
            },
            "required": ["task"],
        },
    },
]

# ── Health Check ─────────────────────────────────────────────────────


def _check_ollama() -> str | None:
    """Check if Ollama is running and responsive. Returns error message or None."""
    try:
        req = urllib.request.Request(f"{OLLAMA_BASE}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = [m["name"] for m in data.get("models", [])]
            if not models:
                return "Ollama is running but no models are loaded"
            return None
    except urllib.error.URLError:
        return f"Ollama is not running at {OLLAMA_BASE}"
    except Exception as e:
        return f"Ollama health check failed: {e}"


# ── Agent Runner ─────────────────────────────────────────────────────


def _run_agent(task: str, workspace: str = "", read_only: bool = True,
               model: str = "", progress_cb=None) -> dict:
    """Run a task via local-agent's headless mode. Thread-safe config."""
    start = time.time()

    # Health check first — fail fast
    err = _check_ollama()
    if err:
        return {"result": f"[error] {err}", "tools_used": [], "tool_calls": 0,
                "elapsed_seconds": 0, "model": model or DEFAULT_MODEL}

    # Configure per-call (don't leak state between calls)
    from agent import config
    effective_model = model or DEFAULT_MODEL
    config.MODEL = effective_model
    ws = os.path.abspath(os.path.expanduser(workspace)) if workspace else os.getcwd()
    config.FILE_SANDBOX = ws
    config.WORKSPACE = ws
    config.MAX_TOOL_ROUNDS = MAX_ROUNDS

    from agent import llm
    from agent.system_prompt import build_system_prompt
    from agent.tools import get_schemas, get_all
    from agent.executor import execute_one
    from agent.headless import READ_ONLY_TOOLS

    # Build tool schemas
    if read_only:
        all_tools = get_all()
        schemas = [t.schema for name, t in all_tools.items() if name in READ_ONLY_TOOLS]
        sys_extra = (
            "\n\nYou are in READ-ONLY mode. You can read, search, and analyze "
            "— but CANNOT write, delete, or run commands. "
            "Be concise. Report findings directly, no preamble."
        )
    else:
        schemas = get_schemas()
        sys_extra = "\n\nBe concise. Execute the task, report the result."

    conversation = [
        {"role": "system", "content": build_system_prompt() + sys_extra},
        {"role": "user", "content": task},
    ]

    payload = {
        "model": effective_model,
        "messages": conversation,
        "tools": schemas,
    }

    tool_log = []

    for round_num in range(1, MAX_ROUNDS + 1):
        # Timeout check
        elapsed = time.time() - start
        if elapsed > CALL_TIMEOUT:
            result_text = "[timeout] Agent exceeded time limit."
            if tool_log:
                result_text += f" Partial work: {len(tool_log)} tool calls completed."
            return {"result": result_text, "status": "timeout",
                    "tools_used": [t["tool"] for t in tool_log],
                    "tool_calls": len(tool_log), "elapsed_seconds": round(elapsed, 2),
                    "model": effective_model}

        try:
            response = llm.call(payload, stream=False)
        except RuntimeError as e:
            return {"result": f"[error] {e}", "status": "error",
                    "tools_used": [t["tool"] for t in tool_log],
                    "tool_calls": len(tool_log), "elapsed_seconds": round(time.time() - start, 2),
                    "model": effective_model}

        message = response.get("message", {})

        if not message.get("tool_calls"):
            content = message.get("content", "")
            # Detect empty/failed results
            status = "complete" if content.strip() else "empty"
            return {"result": content, "status": status,
                    "tools_used": [t["tool"] for t in tool_log],
                    "tool_calls": len(tool_log),
                    "elapsed_seconds": round(time.time() - start, 2),
                    "model": effective_model}

        # Execute tool calls
        conversation.append(message)
        for tc in message["tool_calls"]:
            fn_name = tc["function"]["name"]
            fn_args = tc["function"].get("arguments", {})

            _log(f"  [{round_num}] {fn_name}({_compact_args(fn_args)})")
            if progress_cb:
                progress_cb(round_num, fn_name)

            result = execute_one(fn_name, fn_args)
            tool_log.append({"tool": fn_name, "args": fn_args, "result": result[:500]})
            conversation.append({"role": "tool", "content": result, "name": fn_name})

        payload["messages"] = conversation

    return {"result": "[max rounds] Agent hit round limit without final answer.",
            "status": "max_rounds",
            "tools_used": [t["tool"] for t in tool_log],
            "tool_calls": len(tool_log),
            "elapsed_seconds": round(time.time() - start, 2),
            "model": effective_model}


def _compact_args(args: dict) -> str:
    parts = []
    for k, v in args.items():
        s = repr(v)
        if len(s) > 50:
            s = s[:47] + "..."
        parts.append(f"{k}={s}")
    return ", ".join(parts)


# ── MCP JSON-RPC Handler ─────────────────────────────────────────────

# Progress token tracking for notifications
_progress_writer_lock = threading.Lock()


def _send_progress(token, progress: int, total: int, message: str = ""):
    """Send MCP progress notification."""
    notif = {
        "jsonrpc": JSONRPC_VERSION,
        "method": "notifications/progress",
        "params": {
            "progressToken": token,
            "progress": progress,
            "total": total,
        },
    }
    if message:
        notif["params"]["message"] = message
    with _progress_writer_lock:
        sys.stdout.write(json.dumps(notif, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def _handle_request(req: dict) -> dict | None:
    """Handle a single JSON-RPC request."""
    method = req.get("method", "")
    req_id = req.get("id")
    params = req.get("params", {})

    # Notifications (no id) — acknowledge silently
    if req_id is None:
        return None

    if method == "initialize":
        return _success(req_id, {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "capabilities": SERVER_CAPABILITIES,
            "serverInfo": SERVER_INFO,
        })

    elif method == "tools/list":
        return _success(req_id, {"tools": TOOLS})

    elif method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments", {})
        progress_token = params.get("_meta", {}).get("progressToken")

        def on_progress(round_num, tool_name_inner):
            if progress_token:
                _send_progress(progress_token, round_num, MAX_ROUNDS,
                               f"Round {round_num}: {tool_name_inner}")

        if tool_name == "local_explore":
            return _run_tool(req_id, arguments, read_only=True, progress_cb=on_progress)
        elif tool_name == "local_task":
            return _run_tool(req_id, arguments, read_only=False, progress_cb=on_progress)
        else:
            return _error(req_id, -32601, f"Unknown tool: {tool_name}")

    elif method == "ping":
        return _success(req_id, {})

    else:
        return _error(req_id, -32601, f"Method not found: {method}")


def _run_tool(req_id, arguments: dict, read_only: bool, progress_cb=None) -> dict:
    """Execute agent and format MCP response."""
    try:
        result = _run_agent(
            task=arguments.get("task", ""),
            workspace=arguments.get("workspace", ""),
            read_only=read_only,
            model=arguments.get("model", ""),
            progress_cb=progress_cb,
        )

        status = result.get("status", "unknown")
        text_parts = [result["result"]]
        meta = [f"status: {status}"]
        if result["tool_calls"] > 0:
            seen = set()
            unique_tools = []
            for t in result["tools_used"]:
                if t not in seen:
                    seen.add(t)
                    unique_tools.append(t)
            meta.append(f"tools: {', '.join(unique_tools)}")
        meta.append(f"{result['tool_calls']} calls")
        meta.append(f"{result['elapsed_seconds']}s")
        meta.append(result["model"])

        # Add actionable guidance for non-complete results
        if status == "timeout":
            text_parts.append("\n⚠ TIMEOUT: Agent ran out of time. You can retry with a simpler/narrower task, or increase timeout via AGENT_MCP_TIMEOUT env var.")
        elif status == "empty":
            text_parts.append("\n⚠ EMPTY: Agent returned no content. The model may be too small for this task. Retry with model='qwen3:8b' or use Claude's own tools instead.")
        elif status == "max_rounds":
            text_parts.append("\n⚠ MAX ROUNDS: Agent used all rounds without finishing. Break the task into smaller pieces.")
        elif status == "error":
            text_parts.append("\n⚠ ERROR: Agent failed. Check if Ollama is running (curl http://localhost:11434/api/tags).")

        text_parts.append(f"\n[local agent: {' | '.join(meta)}]")

        resp = {"content": [{"type": "text", "text": "\n".join(text_parts)}]}
        if status in ("timeout", "empty", "max_rounds", "error"):
            resp["isError"] = True
        return _success(req_id, resp)
    except Exception as e:
        return _success(req_id, {
            "content": [{"type": "text", "text": f"[error] {e}"}],
            "isError": True,
        })


def _success(req_id, result: dict) -> dict:
    return {"jsonrpc": JSONRPC_VERSION, "id": req_id, "result": result}


def _error(req_id, code: int, message: str) -> dict:
    return {"jsonrpc": JSONRPC_VERSION, "id": req_id, "error": {"code": code, "message": message}}


def _log(msg: str):
    """Log to stderr (never stdout — that's the MCP channel)."""
    print(msg, file=sys.stderr, flush=True)


# ── Main Loop (stdio transport) ──────────────────────────────────────


def main():
    """MCP server main loop — reads JSON-RPC from stdin, writes to stdout."""
    _log(f"local-agent MCP server v{SERVER_INFO['version']} starting...")
    _log(f"  ollama: {OLLAMA_BASE}")
    _log(f"  model: {DEFAULT_MODEL}")
    _log(f"  timeout: {CALL_TIMEOUT}s")
    _log(f"  max_rounds: {MAX_ROUNDS}")

    # Startup health check (non-blocking, just log)
    err = _check_ollama()
    if err:
        _log(f"  [warn] {err}")
    else:
        _log("  ollama: OK")

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        try:
            req = json.loads(line)
        except json.JSONDecodeError as e:
            _log(f"[mcp] invalid JSON: {e}")
            continue

        _log(f"[mcp] ← {req.get('method', '?')} (id={req.get('id', 'notification')})")

        response = _handle_request(req)

        if response is not None:
            with _progress_writer_lock:
                out = json.dumps(response, ensure_ascii=False)
                sys.stdout.write(out + "\n")
                sys.stdout.flush()
            _log(f"[mcp] → response (id={response.get('id')})")


if __name__ == "__main__":
    main()
