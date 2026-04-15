#!/usr/bin/env python3
"""Launch Local Agent. Run from anywhere: python3 /path/to/run.py"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

# Add project root to path so 'agent' package is importable
sys.path.insert(0, str(Path(__file__).parent))


def main():
    parser = argparse.ArgumentParser(description="Local Agent — local AI coding agent")
    parser.add_argument(
        "--workspace", "-w",
        help="Set workspace directory (default: ~/agent-workspace)",
    )
    parser.add_argument(
        "--task", "-t",
        help="Run a single task non-interactively and print the result (for piping/subagent use)",
    )
    parser.add_argument(
        "--model", "-m",
        help="Override the model (e.g. gemma4:e2b, qwen3:8b)",
    )
    parser.add_argument(
        "--json", action="store_true",
        help="Output result as JSON (for programmatic consumption)",
    )
    parser.add_argument(
        "--read-only", action="store_true",
        help="Read-only mode: disable write/delete/command tools (safe for subagent use)",
    )
    args = parser.parse_args()

    # Apply workspace
    if args.workspace:
        ws = os.path.abspath(os.path.expanduser(args.workspace))
        if args.workspace == ".":
            try:
                result = subprocess.run(
                    ["git", "rev-parse", "--show-toplevel"],
                    capture_output=True, text=True, timeout=5,
                )
                if result.returncode == 0:
                    ws = result.stdout.strip()
            except Exception:
                pass
        os.environ["AGENT_SANDBOX"] = ws
        os.environ["AGENT_WORKSPACE"] = ws
        from agent import config
        config.FILE_SANDBOX = ws
        config.WORKSPACE = ws

    # Apply model override
    if args.model:
        os.environ["AGENT_MODEL"] = args.model
        from agent import config
        config.MODEL = args.model

    # Apply read-only mode
    if args.read_only:
        os.environ["AGENT_READ_ONLY"] = "1"

    # Non-interactive task mode (for use as subagent)
    if args.task:
        from agent.headless import run_task
        run_task(args.task, json_output=args.json, read_only=args.read_only)
        return

    # Interactive mode
    from agent.cli import run
    run()


if __name__ == "__main__":
    main()
