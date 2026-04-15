"""Interactive CLI — the agent's REPL loop with styled terminal UI."""

import json
import shutil
import signal
import sys
import time
import threading

from . import __version__
from . import config
from . import context
from . import llm
from .system_prompt import build_system_prompt
from . import memory
from . import history
from . import permissions
from . import hooks
from . import checkpoint
from .tools import get_schemas, get_names, get_all
from .executor import execute_parallel
from . import executor
from .subagent import drain_completed

# ── ANSI Colors ──────────────────────────────────────────────────────
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
ITALIC = "\033[3m"
UL = "\033[4m"

# Foreground
BLACK = "\033[30m"
RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
MAGENTA = "\033[95m"
CYAN = "\033[96m"
WHITE = "\033[97m"
GRAY = "\033[90m"

# Background
BG_BLUE = "\033[44m"
BG_CYAN = "\033[46m"
BG_GREEN = "\033[42m"
BG_YELLOW = "\033[43m"
BG_GRAY = "\033[100m"
BG_DEFAULT = "\033[49m"

# ── Box Drawing ──────────────────────────────────────────────────────
TL, TR, BL, BR = "╭", "╮", "╰", "╯"
H, V = "─", "│"
DL, DR = "├", "┤"
HDBL = "═"


def _w() -> int:
    """Get inner width."""
    return min(shutil.get_terminal_size().columns - 4, 76)


def _box_top(w: int) -> str:
    return f"  {GRAY}{TL}{H * w}{TR}{RESET}"


def _box_bot(w: int) -> str:
    return f"  {GRAY}{BL}{H * w}{BR}{RESET}"


def _box_div(w: int, label: str = "") -> str:
    if label:
        pad = w - len(label) - 3
        return f"  {GRAY}{DL}{H}{RESET} {BOLD}{label}{RESET} {GRAY}{H * pad}{DR}{RESET}"
    return f"  {GRAY}{DL}{H * w}{DR}{RESET}"


def _box_line(text: str, w: int) -> str:
    # Strip ANSI for padding calculation
    import re
    clean = re.sub(r'\033\[[0-9;]*m', '', text)
    pad = w - 2 - len(clean)
    if pad < 0:
        pad = 0
    return f"  {GRAY}{V}{RESET} {text}{' ' * pad} {GRAY}{V}{RESET}"


def _box_empty(w: int) -> str:
    return f"  {GRAY}{V}{' ' * w}{V}{RESET}"


# ── Startup Screen ───────────────────────────────────────────────────

def _startup_screen():
    """Render a styled startup dashboard."""
    w = _w()
    tools = get_all()
    tool_names = get_names()
    compress_pct = int(config.CTX_COMPRESS_THRESHOLD * 100)

    lines = []

    # ── Header ──
    lines.append("")
    lines.append(_box_top(w))
    lines.append(_box_empty(w))

    title = f"⚡ LOCAL AGENT  v{__version__}"
    subtitle = "Local AI Coding Agent · Zero Dependencies · Fully Private"
    lines.append(_box_line(f"{BOLD}{CYAN}{title}{RESET}".center(w + 16), w))
    lines.append(_box_line(f"{DIM}{subtitle}{RESET}".center(w + 8), w))
    lines.append(_box_empty(w))

    # ── Model & Context ──
    lines.append(_box_div(w, f"{YELLOW}MODEL & CONTEXT{RESET}"))
    lines.append(_box_line(
        f"  {BOLD}{WHITE}{config.MODEL}{RESET}  {DIM}via{RESET} {config.OLLAMA_URL}", w))
    lines.append(_box_line(
        f"  {GREEN}▪{RESET} Context: {BOLD}{config.NUM_CTX:,}{RESET} tokens   "
        f"{GREEN}▪{RESET} Compress at {compress_pct}%   "
        f"{GREEN}▪{RESET} Retries: {config.MAX_RETRIES}", w))

    # Workspace & permission info
    ws = config.WORKSPACE or config.FILE_SANDBOX
    perm = config.PERMISSION_MODE
    perm_color = GREEN if perm == "auto" else YELLOW if perm == "ask" else RED
    lines.append(_box_line(
        f"  {GREEN}▪{RESET} Sandbox: {CYAN}{ws}{RESET}   "
        f"{GREEN}▪{RESET} Permissions: {perm_color}{perm}{RESET}", w))

    # ── Memory Status ──
    lines.append(_box_div(w, f"{MAGENTA}MEMORY{RESET}"))
    mem_parts = []
    for mt, info in memory.MEMORY_FILES.items():
        path = memory._path(mt)
        if path.is_file() and path.stat().st_size > len(info["default"]):
            size = path.stat().st_size
            mem_parts.append(f"{GREEN}●{RESET} {mt} ({size}B)")
        else:
            mem_parts.append(f"{DIM}○ {mt}{RESET}")
    lines.append(_box_line("  " + "   ".join(mem_parts), w))

    # ── Last Session ──
    last = history.last_session_info()
    if last:
        lines.append(_box_div(w, f"{BLUE}LAST SESSION{RESET}"))
        preview = last["preview"][:50] + "..." if len(last["preview"]) > 50 else last["preview"]
        lines.append(_box_line(
            f"  {last['timestamp'][:16]}  ({last['message_count']} msgs)  {DIM}{preview}{RESET}", w))

    # ── Tools ──
    lines.append(_box_div(w, f"{BLUE}TOOLS ({len(tool_names)}){RESET}"))

    # Group tools by category
    categories: dict[str, list[str]] = {}
    for name, tool in tools.items():
        module = type(tool).__module__.rsplit(".", 1)[-1]
        cat = module.replace("_", " ").title()
        categories.setdefault(cat, []).append(name)

    # Display as compact columns
    for cat, names in sorted(categories.items()):
        tool_list = "  ".join(f"{CYAN}{n}{RESET}" for n in sorted(names))
        lines.append(_box_line(f"  {BOLD}{cat}{RESET}: {tool_list}", w))

    # ── Commands ──
    lines.append(_box_div(w, f"{YELLOW}COMMANDS{RESET}"))
    cmd_groups = [
        [("/help", "help"), ("/tools", "tools"), ("/model", "model"), ("/memory", "memory")],
        [("/agents", "agents"), ("/stats", "usage"), ("/compact", "compress"), ("/history", "sessions")],
        [("/plan", "plan mode"), ("/tasks", "tasks"), ("/save", "save"), ("/load", "load")],
        [("/permissions", "perms"), ("/hooks", "hooks"), ("/checkpoint", "save state"), ("/workspace", "cwd")],
    ]
    for group in cmd_groups:
        parts = "  ".join(f"{GREEN}{c}{RESET} {DIM}{d}{RESET}" for c, d in group)
        lines.append(_box_line(f"  {parts}", w))

    lines.append(_box_empty(w))
    lines.append(_box_bot(w))
    lines.append("")

    print("\n".join(lines))


# ── Prompt styling ───────────────────────────────────────────────────

def _user_prompt() -> str:
    prefix = ""
    if executor.plan_mode:
        prefix = f"{YELLOW}[PLAN] {RESET}"
    return f"{prefix}{BOLD}{GREEN}You ❯{RESET} "


def _multi_prompt() -> str:
    return f"{BOLD}{GREEN}...   {RESET} "


def _assistant_prefix() -> str:
    return f"\n{BOLD}{BLUE}Agent ❯{RESET} "


def _system_msg(text: str) -> str:
    return f"  {DIM}{text}{RESET}"


def _tool_header(round_num: int, count: int) -> str:
    return f"  {YELLOW}⚙{RESET}  {DIM}round {round_num}: calling {count} tool(s)...{RESET}"


def _tool_result(name: str, result: str) -> str:
    # Truncate long results for display
    preview = result.replace("\n", " ")[:120]
    return f"  {CYAN}→{RESET} {BOLD}{name}{RESET}: {DIM}{preview}{RESET}"


# ── Multi-line Input ─────────────────────────────────────────────────

def _read_input() -> str | None:
    """Read user input with multi-line support.

    If user types '\"\"\"' or '<<<', enters multi-line mode.
    Returns None on EOF/exit signal.
    """
    try:
        first_line = input(_user_prompt()).strip()
    except EOFError:
        return None

    if first_line in ('"""', '<<<'):
        delimiter = first_line
        lines = []
        while True:
            try:
                line = input(_multi_prompt())
            except EOFError:
                break
            if line.strip() == delimiter:
                break
            lines.append(line)
        return "\n".join(lines)

    return first_line


# ── Ctrl+C Handling ──────────────────────────────────────────────────

_ctrl_c_count = 0
_ctrl_c_lock = threading.Lock()
_in_tool_execution = False
_in_streaming = False


def _handle_sigint(signum, frame):
    """Handle Ctrl+C gracefully."""
    global _ctrl_c_count
    with _ctrl_c_lock:
        _ctrl_c_count += 1
        count = _ctrl_c_count

    if count >= 2:
        print(f"\n{DIM}Force exit.{RESET}")
        sys.exit(0)

    if _in_streaming:
        llm.cancel_stream()
        print(f"\n  {YELLOW}⚠ Streaming cancelled{RESET}")
        return

    if _in_tool_execution:
        print(f"\n  {YELLOW}⚠ Cancelling current tool...{RESET}")
        raise KeyboardInterrupt

    # At prompt — raise to be caught by input()
    raise KeyboardInterrupt


# ── Agent Notifications ──────────────────────────────────────────────

def _show_agent_notifications():
    """Show notifications for completed background agents."""
    completed = drain_completed()
    for agent in completed:
        elapsed = agent.finished - agent.started
        print(f"  📬 Agent #{agent.id} completed ({elapsed:.1f}s) — use check_agent(id={agent.id}) to see results")


# ── Tasks Display ────────────────────────────────────────────────────

def _show_tasks():
    """Display current task list."""
    from pathlib import Path
    tasks_path = Path(config.FILE_SANDBOX) / ".agent" / "tasks.json"
    if not tasks_path.exists():
        print(_system_msg("No tasks.\n"))
        return
    try:
        tasks = json.loads(tasks_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, FileNotFoundError):
        print(_system_msg("No tasks.\n"))
        return

    if not tasks:
        print(_system_msg("No tasks.\n"))
        return

    icons = {"pending": "○", "in_progress": "◐", "completed": "●"}
    colors = {"pending": GRAY, "in_progress": YELLOW, "completed": GREEN}
    print()
    for t in tasks:
        icon = icons.get(t["status"], "?")
        color = colors.get(t["status"], RESET)
        print(f"  {color}{icon} #{t['id']} [{t['status']}]{RESET} {t['title']}")
        if t.get("details"):
            print(f"    {DIM}{t['details']}{RESET}")
    print()


# ── Main Loop ────────────────────────────────────────────────────────

def run():
    """Main agent loop: multi-turn, multi-round tool calling, streaming."""
    global _ctrl_c_count, _in_tool_execution, _in_streaming

    signal.signal(signal.SIGINT, _handle_sigint)

    conversation: list[dict] = [{"role": "system", "content": build_system_prompt()}]
    _startup_screen()

    while True:
        _show_agent_notifications()

        try:
            _ctrl_c_count = 0
            user_input = _read_input()
        except KeyboardInterrupt:
            with _ctrl_c_lock:
                if _ctrl_c_count >= 2:
                    print(f"\n{DIM}Goodbye!{RESET}")
                    break
            try:
                resp = input(f"\n  {YELLOW}Exit? (y/n):{RESET} ").strip().lower()
                if resp in ("y", "yes"):
                    history.save(conversation)
                    print(f"{DIM}Goodbye!{RESET}")
                    break
            except (EOFError, KeyboardInterrupt):
                print(f"\n{DIM}Goodbye!{RESET}")
                break
            continue

        if user_input is None:
            history.save(conversation)
            print(f"\n{DIM}Goodbye!{RESET}")
            break

        if not user_input:
            continue

        # ── Slash commands ──
        cmd = user_input.lower()
        if cmd in ("quit", "exit"):
            history.save(conversation)
            print(f"{DIM}Goodbye!{RESET}")
            break
        if cmd == "clear":
            memory.clear_scratchpad()
            conversation[:] = [{"role": "system", "content": build_system_prompt()}]
            print(_system_msg("conversation + scratchpad cleared\n"))
            continue
        if cmd in ("/compact", "/compress"):
            tokens_before = context.estimate_tokens(conversation)
            if len(conversation) < 6:
                print(_system_msg(f"nothing to compact — {len(conversation)} msgs, ~{tokens_before} tokens\n"))
            else:
                conversation = context.compress(conversation)
                tokens_after = context.estimate_tokens(conversation)
                print(_system_msg(f"compacted: ~{tokens_before} → ~{tokens_after} tokens, {len(conversation)} msgs\n"))
            continue
        if cmd == "/stats":
            tokens = context.estimate_tokens(conversation)
            pct = int(tokens / config.NUM_CTX * 100)
            bar_len = 30
            filled = int(bar_len * pct / 100)
            bar_color = GREEN if pct < 50 else YELLOW if pct < 75 else RED
            bar = f"{bar_color}{'█' * filled}{DIM}{'░' * (bar_len - filled)}{RESET}"
            print(f"\n  {BOLD}Context{RESET}")
            print(f"  {bar}  {BOLD}{pct}%{RESET}  ~{tokens:,}/{config.NUM_CTX:,} tokens  ({len(conversation)} msgs)")

            # Token usage from Ollama
            sp, sc = llm.get_session_tokens()
            total = sp + sc
            print(f"\n  {BOLD}Session Tokens{RESET}")
            print(f"  Prompt:     {CYAN}{sp:,}{RESET}")
            print(f"  Completion: {CYAN}{sc:,}{RESET}")
            print(f"  Total:      {BOLD}{total:,}{RESET}")
            print()
            continue
        if cmd == "/tools":
            tools = get_all()
            categories: dict[str, list[str]] = {}
            for name, tool in tools.items():
                module = type(tool).__module__.rsplit(".", 1)[-1]
                cat = module.replace("_", " ").title()
                categories.setdefault(cat, []).append(name)
            print()
            for cat, names in sorted(categories.items()):
                print(f"  {BOLD}{cat}{RESET}")
                for n in sorted(names):
                    desc = tools[n].description
                    if len(desc) > 55:
                        desc = desc[:52] + "..."
                    print(f"    {CYAN}{n:<22}{RESET} {DIM}{desc}{RESET}")
            print()
            continue
        if cmd.startswith("/model"):
            parts = user_input.split(maxsplit=1)
            if len(parts) < 2:
                print(f"\n  Current: {BOLD}{config.MODEL}{RESET}")
                try:
                    import urllib.request as _ur
                    url = config.OLLAMA_URL.replace("/api/chat", "/api/tags")
                    with _ur.urlopen(url, timeout=5) as r:
                        data = json.loads(r.read())
                    models = data.get("models", [])
                    if models:
                        print(f"  {DIM}Available:{RESET}")
                        for m in models:
                            name = m["name"]
                            size = m.get("size", 0) / 1e9
                            marker = f" {GREEN}◀{RESET}" if name == config.MODEL else ""
                            print(f"    {CYAN}{name:<30}{RESET} {DIM}{size:.1f}GB{RESET}{marker}")
                except Exception:
                    pass
                print(f"\n  {DIM}Usage: /model <name>{RESET}\n")
            else:
                new_model = parts[1].strip()
                config.MODEL = new_model
                print(_system_msg(f"model → {BOLD}{new_model}{RESET}\n"))
            continue
        if cmd == "/agents":
            from .subagent import list_agents
            list_agents()
            continue
        if cmd.startswith("/memory"):
            parts = user_input.split(maxsplit=1)
            arg = parts[1].strip() if len(parts) > 1 else ""
            if arg in memory.MEMORY_FILES:
                content = memory.read(arg)
                print(f"\n  {BOLD}{MAGENTA}{arg.upper()}{RESET}")
                print(f"  {DIM}{'─' * 40}{RESET}")
                for line in content.split("\n"):
                    print(f"  {line}")
                print()
            else:
                print(f"\n  {BOLD}Memory Stores{RESET}")
                print(f"  {DIM}{'─' * 50}{RESET}")
                for name, info in memory.MEMORY_FILES.items():
                    path = memory._path(name)
                    if path.is_file() and path.stat().st_size > len(info["default"]):
                        size = path.stat().st_size
                        icon = f"{GREEN}●{RESET}"
                        status = f"{size} bytes"
                    else:
                        icon = f"{DIM}○{RESET}"
                        status = f"{DIM}empty{RESET}"
                    print(f"  {icon} {BOLD}{name:<12}{RESET} {status:<20} {DIM}{info['description']}{RESET}")
                print(f"\n  {DIM}Usage: /memory <type>{RESET}\n")
            continue

        # ── History commands ──
        if cmd == "/history":
            sessions = history.list_sessions()
            if not sessions:
                print(_system_msg("No saved sessions.\n"))
            else:
                print(f"\n  {BOLD}Saved Sessions{RESET}")
                print(f"  {DIM}{'─' * 60}{RESET}")
                for s in sessions[:15]:
                    preview = s["preview"][:40] + "..." if len(s["preview"]) > 40 else s["preview"]
                    print(f"  {s['timestamp'][:16]}  {DIM}({s['message_count']} msgs){RESET}  {preview}")
                    print(f"    {DIM}{s['file']}{RESET}")
                print()
            continue
        if cmd.startswith("/save"):
            parts = user_input.split(maxsplit=1)
            name = parts[1].strip() if len(parts) > 1 else ""
            fname = history.save(conversation, name)
            print(_system_msg(f"saved → {fname}\n"))
            continue
        if cmd.startswith("/load"):
            parts = user_input.split(maxsplit=1)
            if len(parts) < 2:
                sessions = history.list_sessions()
                if not sessions:
                    print(_system_msg("No saved sessions. Usage: /load <filename>\n"))
                else:
                    print(f"\n  {BOLD}Available sessions:{RESET}")
                    for i, s in enumerate(sessions[:10], 1):
                        print(f"  {i}. {s['file']}  {DIM}({s['message_count']} msgs){RESET}")
                    print(f"\n  {DIM}Usage: /load <filename>{RESET}\n")
            else:
                target = parts[1].strip()
                loaded = history.load(target)
                if loaded:
                    conversation[:] = loaded
                    print(_system_msg(f"loaded {len(loaded)} messages from {target}\n"))
                else:
                    print(f"  {RED}Could not load: {target}{RESET}\n")
            continue

        # ── Permission commands ──
        if cmd == "/permissions":
            mode = permissions.get_mode()
            perm_color = GREEN if mode == "auto" else YELLOW if mode == "ask" else RED
            print(f"\n  {BOLD}Permission Mode:{RESET} {perm_color}{mode}{RESET}")
            always = permissions.get_always_allowed()
            if always:
                print(f"  {BOLD}Always allowed:{RESET} {', '.join(sorted(always))}")
            print(f"  {DIM}Set via AGENT_PERMISSION_MODE env var (auto|ask|safe){RESET}\n")
            continue

        # ── Hooks commands ──
        if cmd == "/hooks":
            h = hooks.list_hooks()
            if not h:
                print(_system_msg("No hooks defined. Create hooks in ~/agent-workspace/.agent/hooks.json\n"))
            else:
                print(f"\n  {BOLD}Active Hooks{RESET}")
                for key, cmd_str in h.items():
                    print(f"  {CYAN}{key}{RESET}: {DIM}{cmd_str}{RESET}")
                print()
            continue

        # ── Plan mode ──
        if cmd == "/plan":
            executor.plan_mode = True
            print(_system_msg(f"{YELLOW}Plan mode ON{RESET} — only read-only tools allowed. Use /execute when ready.\n"))
            continue
        if cmd == "/execute":
            if executor.plan_mode:
                executor.plan_mode = False
                print(_system_msg(f"{GREEN}Plan mode OFF{RESET} — executing. All tools available.\n"))
                # Add instruction to execute the plan
                conversation.append({
                    "role": "user",
                    "content": "Execute the plan we just discussed. Proceed step by step.",
                })
                # Fall through to send to model
                user_input = None  # already appended
            else:
                print(_system_msg("Not in plan mode. Use /plan first.\n"))
                continue

        # ── Task commands ──
        if cmd == "/tasks":
            _show_tasks()
            continue

        # ── Workspace ──
        if cmd == "/workspace":
            ws = config.WORKSPACE or config.FILE_SANDBOX
            print(f"  Workspace: {BOLD}{CYAN}{ws}{RESET}\n")
            continue

        # ── Checkpoint ──
        if cmd.startswith("/checkpoint"):
            parts = user_input.split(maxsplit=1)
            name = parts[1].strip() if len(parts) > 1 else ""
            cp_name = checkpoint.save(conversation, name)
            print(_system_msg(f"checkpoint saved → {cp_name}\n"))
            continue
        if cmd.startswith("/resume"):
            parts = user_input.split(maxsplit=1)
            name = parts[1].strip() if len(parts) > 1 else ""
            data = checkpoint.restore(name)
            if data:
                conversation[:] = data["conversation"]
                print(_system_msg(f"restored checkpoint '{data['name']}' ({len(conversation)} msgs)\n"))
            else:
                print(f"  {RED}No checkpoint found.{RESET}\n")
            continue

        if cmd == "/help":
            print(f"""
  {BOLD}Commands{RESET}
  {DIM}{'─' * 55}{RESET}
  {GREEN}/help{RESET}         Show this help
  {GREEN}/tools{RESET}        List all available tools
  {GREEN}/model{RESET}        Show/switch model
  {GREEN}/memory{RESET}       View/read memory stores
  {GREEN}/agents{RESET}       Show spawned subagents
  {GREEN}/stats{RESET}        Context & token usage with progress bar
  {GREEN}/compact{RESET}      Compress conversation history
  {GREEN}/history{RESET}      List past sessions
  {GREEN}/save{RESET}         Save current conversation
  {GREEN}/load{RESET}         Load a previous conversation
  {GREEN}/plan{RESET}         Enter plan mode (read-only tools)
  {GREEN}/execute{RESET}      Exit plan mode and execute the plan
  {GREEN}/tasks{RESET}        Show current task list
  {GREEN}/permissions{RESET}  Show permission mode & overrides
  {GREEN}/hooks{RESET}        Show active hooks
  {GREEN}/workspace{RESET}    Show current workspace path
  {GREEN}/checkpoint{RESET}   Save full state checkpoint
  {GREEN}/resume{RESET}       Restore from checkpoint
  {GREEN}clear{RESET}         Reset conversation + scratchpad
  {GREEN}quit{RESET}          Exit the agent
""")
            continue

        # ── Send message ──
        if user_input is not None:
            conversation.append({"role": "user", "content": user_input})
        conversation = context.maybe_compress(conversation)

        payload = {
            "model": config.MODEL,
            "messages": conversation,
            "tools": get_schemas(),
        }

        # ── Agentic loop ──
        start_time = time.time()
        for round_num in range(1, config.MAX_TOOL_ROUNDS + 1):
            _ctrl_c_count = 0
            try:
                response = llm.call(payload, stream=False)
            except RuntimeError as e:
                print(f"\n  {RED}Error: {e}{RESET}\n")
                if round_num == 1 and user_input is not None:
                    conversation.pop()
                break
            except KeyboardInterrupt:
                print(_system_msg("cancelled\n"))
                break

            message = response.get("message", {})

            if not message.get("tool_calls"):
                # Stream the final answer
                elapsed = time.time() - start_time
                print(_assistant_prefix(), end="")
                _in_streaming = True
                try:
                    streamed = llm.call(payload, stream=True)
                    content = streamed.get("message", {}).get("content", "")
                except (RuntimeError, KeyboardInterrupt):
                    content = message.get("content", "")
                    if content:
                        print(content)
                finally:
                    _in_streaming = False
                conversation.append({"role": "assistant", "content": content})

                # Show tokens and elapsed time
                pt, ct = llm.get_last_tokens()
                token_info = f" {DIM}[{pt}+{ct} tokens]{RESET}" if (pt or ct) else ""
                print(f"  {DIM}({elapsed:.1f}s){RESET}{token_info}")
                break

            # Tool calls
            conversation.append(message)
            print(_tool_header(round_num, len(message["tool_calls"])))
            _in_tool_execution = True
            try:
                tool_results = execute_parallel(message["tool_calls"])
            except KeyboardInterrupt:
                print(_system_msg("tool execution cancelled\n"))
                tool_results = [{"role": "tool", "content": "[cancelled by user]", "name": "unknown"}]
            finally:
                _in_tool_execution = False
            for tr in tool_results:
                print(_tool_result(tr["name"], tr["content"]))
            conversation.extend(tool_results)
            payload["messages"] = conversation
        else:
            print(_system_msg(f"stopped after {config.MAX_TOOL_ROUNDS} rounds — forcing text"))
            payload["tools"] = []
            try:
                response = llm.call(payload, stream=False)
                content = response.get("message", {}).get("content", "")
                print(_assistant_prefix() + content)
                conversation.append({"role": "assistant", "content": content})
            except RuntimeError as e:
                print(f"\n  {RED}Error: {e}{RESET}")

        print()

    # Auto-save on exit
    if len(conversation) > 1:
        try:
            history.save(conversation)
        except Exception:
            pass
