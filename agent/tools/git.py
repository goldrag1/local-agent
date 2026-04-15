"""Git tool — version control operations in the workspace."""

import subprocess

from .base import Tool, validate_string
from .. import config


def _git(args: str, timeout: int = 15) -> tuple[int, str]:
    """Run a git command in the sandbox directory. Args is a single string."""
    result = subprocess.run(
        f"git {args}",
        shell=True,
        capture_output=True, text=True, timeout=timeout,
        cwd=config.FILE_SANDBOX,
    )
    output = result.stdout
    if result.stderr:
        output += ("\n" if output else "") + result.stderr
    return result.returncode, output.strip()


class GitTool(Tool):
    name = "git"
    description = "Run git commands: status, diff, add, commit, log, branch. Works in the agent workspace."
    parameters = {
        "type": "object",
        "properties": {
            "args": {
                "type": "string",
                "description": "Git subcommand and arguments, e.g. 'status', 'diff', 'add .', 'commit -m \"fix bug\"', 'log --oneline -10'",
            },
        },
        "required": ["args"],
    }

    # Allowed subcommands — block destructive ops
    ALLOWED = {
        "status", "diff", "add", "commit", "log", "branch",
        "show", "stash", "checkout", "switch", "restore",
        "init", "rev-parse", "ls-files", "blame",
    }
    BLOCKED = {
        "push", "pull", "fetch", "remote", "clone",
        "reset --hard", "clean -f", "force",
    }

    def execute(self, args: str) -> str:
        validate_string(args, "args", max_len=500)

        parts = args.strip().split()
        if not parts:
            return "No git subcommand provided."

        subcmd = parts[0]

        # Block dangerous commands
        args_lower = args.lower()
        for blocked in self.BLOCKED:
            if blocked in args_lower:
                return f"[blocked] '{blocked}' is not allowed. Git operations are local-only."

        if subcmd not in self.ALLOWED:
            return f"[blocked] Subcommand '{subcmd}' is not allowed. Allowed: {', '.join(sorted(self.ALLOWED))}"

        # Init repo if needed
        code, out = _git("rev-parse --git-dir")
        if code != 0 and subcmd != "init":
            _git("init")
            _git("config user.email agent@local")
            _git("config user.name 'Local Agent'")

        code, output = _git(args)

        if not output:
            return f"git {args} — completed (exit {code}), no output."

        # Colorize diff output for terminal
        colored_lines = []
        for line in output.split("\n"):
            if line.startswith("+") and not line.startswith("+++"):
                colored_lines.append(f"\033[92m{line}\033[0m")
            elif line.startswith("-") and not line.startswith("---"):
                colored_lines.append(f"\033[91m{line}\033[0m")
            elif line.startswith("@@"):
                colored_lines.append(f"\033[96m{line}\033[0m")
            else:
                colored_lines.append(line)

        return "\n".join(colored_lines)
