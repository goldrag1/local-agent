"""Subagent tools — spawn, check, and collect results from child agents."""

from .base import Tool, validate_string
from .. import subagent
from .. import config


class SpawnAgentTool(Tool):
    name = "spawn_agent"
    description = "Spawn a subagent to handle a focused task in the background. Returns an agent ID to check later."
    parameters = {
        "type": "object",
        "properties": {
            "task": {
                "type": "string",
                "description": "Clear description of the task for the subagent",
            },
            "model": {
                "type": "string",
                "description": "Model to use (default: same as main agent)",
            },
        },
        "required": ["task"],
    }

    def execute(self, task: str, model: str = "") -> str:
        validate_string(task, "task", max_len=2000)
        agent = subagent.spawn(task, model=model or config.MODEL)
        return f"Spawned agent #{agent.id} for: {task[:100]}. Use check_agent(id={agent.id}) to get results."


class CheckAgentTool(Tool):
    name = "check_agent"
    description = "Check the status and result of a spawned subagent."
    parameters = {
        "type": "object",
        "properties": {
            "id": {
                "type": "number",
                "description": "Agent ID returned by spawn_agent",
            },
            "wait": {
                "type": "boolean",
                "description": "Wait for agent to complete (default true, max 120s)",
            },
        },
        "required": ["id"],
    }

    def execute(self, id: float, wait: bool = True) -> str:
        agent_id = int(id)
        agent = subagent.get_agent(agent_id)
        if not agent:
            return f"No agent found with ID {agent_id}."

        if agent.status == "running" and wait:
            agent = subagent.wait_for(agent_id, timeout=120)

        if agent.status == "running":
            return f"Agent #{agent_id} is still running ({agent.rounds} rounds so far)."

        elapsed = agent.finished - agent.started
        return (
            f"Agent #{agent_id} [{agent.status}] "
            f"({agent.rounds} rounds, {elapsed:.1f}s):\n{agent.result}"
        )
