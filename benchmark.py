#!/usr/bin/env python3
"""Benchmark: compare local agent vs direct tool calls for exploration tasks.

Usage: python3 benchmark.py [--model MODEL]

Runs the same exploration task via:
  1. Direct file reads (simulates Claude Code's Glob+Read approach)
  2. Local agent (headless mode, read-only)

Reports: time, tokens consumed, result quality, and projected cost savings.
"""

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

WORKSPACE = str(Path(__file__).parent)
TASK = (
    "List every tool class in agent/tools/*.py (exclude base.py and __init__.py). "
    "For each, give: tool name, one-line description. Format as markdown table."
)


def method_direct() -> dict:
    """Simulate Claude Code's native approach: read all files, count tokens."""
    start = time.time()
    tools_dir = Path(WORKSPACE) / "agent" / "tools"
    total_chars = 0
    files_read = 0

    for f in sorted(tools_dir.glob("*.py")):
        if f.name in ("__init__.py", "base.py"):
            continue
        content = f.read_text(encoding="utf-8")
        total_chars += len(content)
        files_read += 1

    elapsed = time.time() - start
    est_tokens = total_chars // 4  # rough char-to-token ratio

    return {
        "method": "Direct (Glob+Read)",
        "files_read": files_read,
        "chars_in_context": total_chars,
        "est_tokens_in_context": est_tokens,
        "elapsed_seconds": round(elapsed, 3),
        "api_cost_per_turn": f"${est_tokens * 3 / 1_000_000:.4f}",
        "api_cost_10_turns": f"${est_tokens * 10 * 3 / 1_000_000:.4f}",
    }


def method_local_agent(model: str = "") -> dict:
    """Run via local agent headless mode, measure compressed output."""
    os.environ["AGENT_WORKSPACE"] = WORKSPACE
    os.environ["AGENT_SANDBOX"] = WORKSPACE

    from agent import config
    config.FILE_SANDBOX = WORKSPACE
    config.WORKSPACE = WORKSPACE
    if model:
        config.MODEL = model
        os.environ["AGENT_MODEL"] = model

    from agent import llm
    from agent.system_prompt import build_system_prompt
    from agent.tools import get_schemas, get_all
    from agent.executor import execute_one
    from agent.headless import READ_ONLY_TOOLS

    all_tools = get_all()
    schemas = [t.schema for name, t in all_tools.items() if name in READ_ONLY_TOOLS]

    conversation = [
        {"role": "system", "content": build_system_prompt() + "\n\nREAD-ONLY mode. Be concise."},
        {"role": "user", "content": TASK},
    ]
    payload = {"model": config.MODEL, "messages": conversation, "tools": schemas}

    tool_log = []
    start = time.time()

    for _ in range(30):
        response = llm.call(payload, stream=False)
        message = response.get("message", {})

        if not message.get("tool_calls"):
            result_text = message.get("content", "")
            break

        conversation.append(message)
        for tc in message["tool_calls"]:
            fn_name = tc["function"]["name"]
            fn_args = tc["function"].get("arguments", {})
            result = execute_one(fn_name, fn_args)
            tool_log.append(fn_name)
            conversation.append({"role": "tool", "content": result, "name": fn_name})
        payload["messages"] = conversation
    else:
        result_text = "[max rounds]"

    elapsed = time.time() - start
    result_chars = len(result_text)
    est_tokens = result_chars // 4

    return {
        "method": f"Local Agent ({config.MODEL})",
        "tool_calls": len(tool_log),
        "tools_used": list(dict.fromkeys(tool_log)),  # unique, ordered
        "result_chars": result_chars,
        "est_tokens_in_context": est_tokens,
        "elapsed_seconds": round(elapsed, 2),
        "api_cost_per_turn": f"${est_tokens * 3 / 1_000_000:.4f}",
        "api_cost_10_turns": f"${est_tokens * 10 * 3 / 1_000_000:.4f}",
        "result_preview": result_text[:500] if result_text else "[empty]",
    }


def main():
    model = ""
    if "--model" in sys.argv:
        idx = sys.argv.index("--model")
        model = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else ""

    print(f"Task: {TASK}")
    print(f"Workspace: {WORKSPACE}")
    print()

    # Method 1: Direct
    print("=" * 60)
    print("Method 1: Direct file reads (simulates Claude Code)")
    print("=" * 60)
    r1 = method_direct()
    for k, v in r1.items():
        print(f"  {k}: {v}")
    print()

    # Method 2: Local agent
    print("=" * 60)
    print(f"Method 2: Local agent ({model or 'default'})")
    print("=" * 60)
    r2 = method_local_agent(model)
    for k, v in r2.items():
        if k == "result_preview":
            print(f"  {k}:")
            for line in str(v).split("\n")[:10]:
                print(f"    {line}")
        else:
            print(f"  {k}: {v}")
    print()

    # Comparison
    print("=" * 60)
    print("COMPARISON")
    print("=" * 60)
    t1 = r1["est_tokens_in_context"]
    t2 = r2["est_tokens_in_context"]
    ratio = t1 / t2 if t2 > 0 else float("inf")
    savings = t1 - t2
    print(f"  Context tokens — direct: {t1:,} vs local: {t2:,}")
    print(f"  Compression ratio: {ratio:.1f}x")
    print(f"  Tokens saved per turn: {savings:,}")
    print(f"  Over 10 turns: {savings * 10:,} tokens = ${savings * 10 * 3 / 1_000_000:.4f}")
    print(f"  Time tradeoff: {r1['elapsed_seconds']}s (direct) vs {r2['elapsed_seconds']}s (local)")
    print()
    print("  Verdict: Local agent saves tokens in exchange for latency.")
    print("  Best for: multi-file exploration where you need a summary, not raw code.")
    print("  Not for: when you need exact code to edit (use Read directly).")


if __name__ == "__main__":
    main()
