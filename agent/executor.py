"""Tool executor — parallel execution with sandboxing, permissions, hooks."""

import concurrent.futures
import inspect

from . import config
from .tools import get_all
from . import permissions
from . import hooks

# Plan mode flag — when True, only read-only tools are allowed
plan_mode = False

READ_ONLY_TOOLS = {
    "read_file", "list_directory", "tree", "search_files", "file_info",
    "python_eval", "read_memory", "list_tasks", "check_agent",
    "web_fetch", "get_weather", "get_time", "get_news", "convert_currency",
    "analyze_image", "git_status", "git_diff", "git_log",
}


def execute_one(name: str, arguments: dict) -> str:
    """Execute a single tool by name with validated arguments."""
    registry = get_all()
    if name not in registry:
        return f"[error] Unknown tool: {name}"

    # Plan mode check
    if plan_mode and name not in READ_ONLY_TOOLS:
        return f"[blocked] Plan mode active — '{name}' is not read-only. Use /execute to exit plan mode."

    # Permission check
    if not permissions.check(name):
        return f"[denied] Permission denied for '{name}'. User declined."

    # Pre-hook
    ok, output = hooks.run_hook("pre", name, arguments)
    if not ok:
        return f"[blocked] Pre-hook failed for '{name}': {output}"

    tool = registry[name]

    # Filter to only accepted parameter names
    sig = inspect.signature(tool.execute)
    valid_keys = set(sig.parameters.keys())
    filtered = {k: v for k, v in arguments.items() if k in valid_keys}

    try:
        result = str(tool.execute(**filtered))
    except (ValueError, TypeError) as e:
        result = f"[error] Tool '{name}' failed: {e}"
    except Exception as e:
        result = f"[error] Unexpected error in '{name}': {e}"

    # Post-hook
    hooks.run_hook("post", name, arguments)

    return result


def execute_parallel(tool_calls: list[dict]) -> list[dict]:
    """Execute multiple tool calls concurrently. Returns tool-role messages."""
    results = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = {}
        for tc in tool_calls:
            fn_name = tc["function"]["name"]
            fn_args = tc["function"].get("arguments", {})
            future = pool.submit(execute_one, fn_name, fn_args)
            futures[future] = fn_name

        for future in concurrent.futures.as_completed(futures):
            fn_name = futures[future]
            try:
                result = future.result(timeout=config.TOOL_TIMEOUT)
            except concurrent.futures.TimeoutError:
                result = f"[error] Tool '{fn_name}' timed out ({config.TOOL_TIMEOUT}s)."
            except Exception as e:
                result = f"[error] Tool '{fn_name}' raised: {e}"

            results.append({
                "role": "tool",
                "content": result,
                "name": fn_name,
            })

    return results
