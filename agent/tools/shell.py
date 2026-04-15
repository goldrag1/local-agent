"""Shell command tool — sandboxed to FILE_SANDBOX with blocklist."""

import subprocess

from .base import Tool, validate_string
from .. import config

# Commands that are never allowed
BLOCKED_COMMANDS = {
    "rm -rf /", "rm -rf ~", "mkfs", "dd if=",
    ":(){ :|:& };:", "shutdown", "reboot", "poweroff",
    "chmod -R 777 /", "chown -R", "> /dev/sda",
    "curl | sh", "wget | sh", "curl | bash", "wget | bash",
}

# Patterns that suggest dangerous ops outside sandbox
DANGEROUS_PATTERNS = [
    "sudo ", "su ", "passwd", "useradd", "userdel",
    "/etc/", "/var/", "/usr/", "/boot/", "/proc/", "/sys/",
    "pip install", "npm install -g", "apt ", "yum ", "dnf ",
]


class RunCommandTool(Tool):
    name = "run_command"
    description = "Run a shell command in the workspace. Sandboxed to the agent workspace directory."
    parameters = {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "Shell command to execute, e.g. 'python3 main.py' or 'ls -la'",
            },
            "timeout": {
                "type": "number",
                "description": "Max seconds to wait (default 30, max 120)",
            },
        },
        "required": ["command"],
    }

    def execute(self, command: str, timeout: float = 30) -> str:
        validate_string(command, "command", max_len=2000)
        timeout = min(max(float(timeout), 1), 120)

        # Safety checks
        cmd_lower = command.lower().strip()
        for blocked in BLOCKED_COMMANDS:
            if blocked in cmd_lower:
                return f"[blocked] Command contains dangerous pattern: {blocked}"

        warnings = []
        for pattern in DANGEROUS_PATTERNS:
            if pattern in cmd_lower:
                warnings.append(pattern.strip())
        if warnings:
            return (
                f"[blocked] Command touches system paths/commands: {', '.join(warnings)}. "
                f"Only commands within the workspace are allowed."
            )

        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=config.FILE_SANDBOX,
                env={"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": config.FILE_SANDBOX},
            )

            output = ""
            if result.stdout:
                output += result.stdout
            if result.stderr:
                if output:
                    output += "\n--- stderr ---\n"
                output += result.stderr

            # Truncate large output
            if len(output) > 10000:
                output = output[:5000] + "\n...[truncated]...\n" + output[-3000:]

            status = f"exit code {result.returncode}"
            if not output.strip():
                return f"Command completed ({status}). No output."
            return f"({status})\n{output}"

        except subprocess.TimeoutExpired:
            return f"[error] Command timed out after {timeout}s."
        except Exception as e:
            return f"[error] Failed to run command: {e}"
