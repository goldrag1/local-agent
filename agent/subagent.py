"""Subagent system — spawn child agents for focused tasks.

The main agent can dispatch subagents via the `spawn_agent` tool.
Each subagent gets its own conversation, tools, and runs independently.
Results are returned to the main agent's conversation.
"""

import threading
import time
from dataclasses import dataclass, field

from . import config
from . import llm
from .tools import get_schemas, get_all
from .executor import execute_one

# ANSI
DIM = "\033[2m"
CYAN = "\033[96m"
RESET = "\033[0m"

@dataclass
class AgentRun:
    id: int
    task: str
    model: str
    status: str = "running"      # running | completed | failed
    result: str = ""
    started: float = field(default_factory=time.time)
    finished: float = 0.0
    rounds: int = 0

_agents: list[AgentRun] = []
_agent_counter = 0
_lock = threading.Lock()
_completed_queue: list[AgentRun] = []  # agents that completed since last check


def spawn(task: str, model: str = "", max_rounds: int = 20) -> AgentRun:
    """Spawn a subagent that runs in background thread."""
    global _agent_counter

    with _lock:
        _agent_counter += 1
        agent = AgentRun(
            id=_agent_counter,
            task=task,
            model=model or config.MODEL,
        )
        _agents.append(agent)

    thread = threading.Thread(
        target=_run_agent, args=(agent, max_rounds), daemon=True
    )
    thread.start()
    return agent


def _run_agent(agent: AgentRun, max_rounds: int):
    """Execute a subagent's task with tool calling."""
    messages = [
        {
            "role": "system",
            "content": (
                "You are a focused subagent. Complete the task given to you. "
                "Use tools as needed. Be concise. Report your findings clearly."
            ),
        },
        {"role": "user", "content": agent.task},
    ]

    try:
        for round_num in range(1, max_rounds + 1):
            payload = {
                "model": agent.model,
                "messages": messages,
                "tools": get_schemas(),
                "stream": False,
            }

            response = llm.call(payload, stream=False)
            message = response.get("message", {})

            if not message.get("tool_calls"):
                agent.result = message.get("content", "[no response]")
                agent.status = "completed"
                agent.finished = time.time()
                agent.rounds = round_num
                with _lock:
                    _completed_queue.append(agent)
                return

            # Execute tool calls
            messages.append(message)
            for tc in message["tool_calls"]:
                fn_name = tc["function"]["name"]
                fn_args = tc["function"].get("arguments", {})
                print(f"  {DIM}[agent #{agent.id}] {fn_name}({', '.join(f'{k}={v!r}' for k,v in fn_args.items())}){RESET}")
                result = execute_one(fn_name, fn_args)
                messages.append({
                    "role": "tool",
                    "content": result,
                    "name": fn_name,
                })

            agent.rounds = round_num

        # Hit max rounds
        agent.result = "[subagent hit max rounds without final answer]"
        agent.status = "completed"
        agent.finished = time.time()

    except Exception as e:
        agent.result = f"[error] {e}"
        agent.status = "failed"
        agent.finished = time.time()


def get_agent(agent_id: int) -> AgentRun | None:
    """Get agent by ID."""
    for a in _agents:
        if a.id == agent_id:
            return a
    return None


def wait_for(agent_id: int, timeout: float = 120) -> AgentRun | None:
    """Block until agent completes or timeout."""
    start = time.time()
    while time.time() - start < timeout:
        agent = get_agent(agent_id)
        if agent and agent.status != "running":
            return agent
        time.sleep(0.5)
    return get_agent(agent_id)


def drain_completed() -> list[AgentRun]:
    """Return and clear list of agents that completed since last check."""
    with _lock:
        completed = list(_completed_queue)
        _completed_queue.clear()
    return completed


def list_agents():
    """Print all agents and their status."""
    if not _agents:
        print("[no subagents have been spawned]\n")
        return

    print(f"\n  {'ID':<4} {'Status':<10} {'Rounds':<7} {'Time':<8} Task")
    print(f"  {'─'*4} {'─'*10} {'─'*7} {'─'*8} {'─'*30}")
    for a in _agents:
        elapsed = (a.finished or time.time()) - a.started
        status_color = "\033[92m" if a.status == "completed" else "\033[93m" if a.status == "running" else "\033[91m"
        task_preview = a.task[:40] + "..." if len(a.task) > 40 else a.task
        print(f"  {a.id:<4} {status_color}{a.status:<10}{RESET} {a.rounds:<7} {elapsed:<8.1f} {task_preview}")
    print()
