"""Headless task runner — non-interactive mode for use as subagent.

Called by: local-agent --task "your task here"
Output: task result to stdout (plain text or JSON)

Use cases:
  - Claude Code calls via Bash tool to offload work to local model
  - CI/CD pipelines
  - Scripting / piping
"""

import json
import sys
import time

from . import config
from . import llm
from .system_prompt import build_system_prompt
from .tools import get_schemas, get_all
from .executor import execute_one

# Tools that are safe in read-only mode
READ_ONLY_TOOLS = {
    "read_file", "list_directory", "tree", "search_files",
    "python_eval", "read_memory", "list_tasks", "check_agent",
    "web_fetch", "get_current_weather", "get_current_time",
    "get_current_news", "convert_currency", "analyze_image",
    "git",  # git status/diff/log are read-only (commit is blocked by git tool itself)
}


def run_task(task: str, json_output: bool = False, read_only: bool = False):
    """Run a single task with tool calling, print result, exit."""
    # Build tool schemas — filter to read-only if requested
    if read_only:
        all_tools = get_all()
        schemas = [t.schema for name, t in all_tools.items() if name in READ_ONLY_TOOLS]
        sys_extra = "\n\nYou are in READ-ONLY mode. You can read, search, and analyze — but CANNOT write, delete, or run commands. Report your findings."
    else:
        schemas = get_schemas()
        sys_extra = ""

    conversation = [
        {"role": "system", "content": build_system_prompt() + sys_extra},
        {"role": "user", "content": task},
    ]

    payload = {
        "model": config.MODEL,
        "messages": conversation,
        "tools": schemas,
    }

    tool_log = []
    start = time.time()

    # Agentic loop — up to MAX_TOOL_ROUNDS
    for round_num in range(1, config.MAX_TOOL_ROUNDS + 1):
        try:
            response = llm.call(payload, stream=False)
        except RuntimeError as e:
            _output(
                task=task, result=f"[error] {e}",
                tools=tool_log, elapsed=time.time() - start,
                json_output=json_output,
            )
            sys.exit(1)

        message = response.get("message", {})

        if not message.get("tool_calls"):
            # Final text response
            result = message.get("content", "")
            _output(
                task=task, result=result,
                tools=tool_log, elapsed=time.time() - start,
                json_output=json_output,
            )
            return

        # Execute tool calls sequentially (headless = no parallel display)
        conversation.append(message)
        for tc in message["tool_calls"]:
            fn_name = tc["function"]["name"]
            fn_args = tc["function"].get("arguments", {})

            # Log to stderr so it doesn't pollute stdout
            print(f"  [tool] {fn_name}({_compact_args(fn_args)})", file=sys.stderr)

            result = execute_one(fn_name, fn_args)
            tool_log.append({"tool": fn_name, "args": fn_args, "result": result[:500]})
            conversation.append({
                "role": "tool",
                "content": result,
                "name": fn_name,
            })

        payload["messages"] = conversation

    # Hit max rounds
    _output(
        task=task, result="[max tool rounds reached without final answer]",
        tools=tool_log, elapsed=time.time() - start,
        json_output=json_output,
    )


def _output(task: str, result: str, tools: list, elapsed: float, json_output: bool):
    """Print the result to stdout."""
    if json_output:
        out = {
            "task": task,
            "result": result,
            "tools_used": [t["tool"] for t in tools],
            "tool_calls": len(tools),
            "elapsed_seconds": round(elapsed, 2),
            "model": config.MODEL,
        }
        print(json.dumps(out, indent=2, ensure_ascii=False))
    else:
        print(result)


def _compact_args(args: dict) -> str:
    """Compact display of args for stderr logging."""
    parts = []
    for k, v in args.items():
        s = repr(v)
        if len(s) > 40:
            s = s[:37] + "..."
        parts.append(f"{k}={s}")
    return ", ".join(parts)
