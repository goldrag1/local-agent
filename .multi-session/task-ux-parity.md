---
project: /home/long/long/aider/gemma-agent
base_branch: master
---

# Gemma Agent — UX Parity with Claude Code

Close the feature gaps between Gemma Agent and Claude Code (excluding model quality which is inherent to the model itself).

## Context

The agent lives at `/home/long/long/aider/gemma-agent/` with this structure:
```
agent/
├── __init__.py          # version
├── config.py            # all settings (env var overridable)
├── llm.py               # Ollama API client (retry, streaming)
├── cli.py               # REPL loop, startup screen, slash commands
├── context.py           # conversation + auto-compression
├── executor.py          # parallel tool execution
├── diff.py              # colored diff display
├── memory.py            # persistent memory (rules, project, facts, scratchpad)
├── subagent.py          # background subagent system
├── system_prompt.py     # system prompt with memory injection
└── tools/
    ├── __init__.py      # auto-discovery registry
    ├── base.py          # Tool base class + helpers
    ├── filesystem.py    # 8 file tools (sandboxed)
    ├── shell.py         # run_command (sandboxed, blocklist)
    ├── search.py        # regex search across files
    ├── python_eval.py   # safe Python eval
    ├── web.py           # web_fetch (HTML stripping)
    ├── patch.py         # find-and-replace edits with diff
    ├── tree.py          # recursive dir view
    ├── git.py           # git ops (status, diff, commit, log)
    ├── vision.py        # image analysis via vision model
    ├── memory_tool.py   # read/save/overwrite memory
    ├── subagent_tool.py # spawn/check agents
    ├── weather.py       # weather API
    ├── time_tool.py     # timezone API
    ├── news.py          # news API
    └── currency.py      # currency conversion
```

Run with: `gemma-agent` (alias) or `python3 /home/long/long/aider/gemma-agent/run.py`
Sandbox: `~/agent-workspace`
Current tools: 25
Current model: gemma4:e2b via Ollama

## Phases

### Phase 1: Core UX (must-have)

**1.1 Multi-line input**
- Support pasting multi-line text (code blocks, etc.)
- Use `"""` or `<<<` as a delimiter: user types `"""`, enters multi-line mode, types `"""` again to submit
- Show a different prompt in multi-line mode (e.g., `... ` continuation prompt)
- File: `agent/cli.py` — modify the input section

**1.2 Graceful Ctrl+C**
- Ctrl+C during tool execution → cancel current tool, return to prompt
- Ctrl+C during streaming → stop streaming, keep partial response in conversation
- Ctrl+C at empty prompt → ask "Exit? (y/n)" instead of killing instantly
- Double Ctrl+C → force exit
- Use `signal.signal(SIGINT, handler)` and threading events for cancellation
- Files: `agent/cli.py`, `agent/llm.py`, `agent/executor.py`

**1.3 Token tracking**
- Track tokens per request from Ollama response (`prompt_eval_count`, `eval_count` fields)
- Show tokens used after each response (next to elapsed time)
- `/stats` shows cumulative session totals
- Add to config: no cost tracking needed (local model = free), just token counts
- Files: `agent/cli.py`, `agent/llm.py` (extract token counts from response)

**1.4 Conversation persistence**
- Auto-save conversation to `~/agent-workspace/.agent/history/YYYY-MM-DD_HH-MM.json` on exit
- `/save` command to save current conversation with optional name
- `/load` command to list and load previous conversations
- `/history` command to list saved conversations (date, message count, first user message preview)
- On startup, show "Last session: <date> (<n> messages)" if history exists
- Files: new `agent/history.py`, update `agent/cli.py`

### Phase 2: Safety & Control

**2.1 Permission system**
- Config flag: `AGENT_PERMISSION_MODE` = "auto" | "ask" | "safe"
  - `auto`: no prompts (current behavior)
  - `ask`: prompt before write_file, patch_file, delete_file, run_command, git commit
  - `safe`: prompt before ALL tool calls
- Display: `  ⚠ write_file("main.py") — allow? [y/n/always]: `
  - `y` = allow once
  - `n` = deny, return error to model
  - `always` = allow this tool for rest of session
- `/permissions` command to show current mode and always-allowed tools
- Files: new `agent/permissions.py`, update `agent/executor.py`, `agent/config.py`

**2.2 Hooks system**
- Pre/post hooks for tool execution defined in `~/agent-workspace/.agent/hooks.json`
- Format: `{"pre_write_file": "echo 'writing {filepath}'", "post_run_command": "echo 'ran: {command}'"}`
- Hooks run as shell commands with tool args interpolated
- Hook failure (non-zero exit) blocks the tool call
- `/hooks` command to view/edit hooks
- Files: new `agent/hooks.py`, update `agent/executor.py`

### Phase 3: Workflow Features

**3.1 Plan mode**
- `/plan` enters plan mode — model can only read/search, no writes/commands
- Model outputs a numbered plan, user approves/edits
- `/execute` exits plan mode and tells model to execute the approved plan
- Plan is saved to scratchpad automatically
- Files: update `agent/cli.py`, `agent/executor.py`

**3.2 Task tracking**
- Model can create/update/complete tasks via `create_task`, `update_task`, `list_tasks` tools
- Tasks stored in `~/agent-workspace/.agent/tasks.json`
- `/tasks` command shows current task list with status
- Tasks persist across sessions
- Files: new `agent/tools/tasks.py`, update `agent/cli.py`

**3.3 Background agent notifications**
- When a background agent completes, show a notification line before the next prompt
- Format: `  📬 Agent #3 completed (4.2s) — use check_agent(id=3) to see results`
- Don't interrupt streaming — show between turns
- Files: update `agent/subagent.py`, `agent/cli.py`

### Phase 4: Project Integration

**4.1 Project awareness — work in any directory**
- Add `--workspace /path/to/project` CLI arg to set sandbox to any directory
- Auto-detect git repo root when `--workspace .` is used
- Read `CLAUDE.md` / `AGENTS.md` / `README.md` from workspace root and inject into system prompt
- `/workspace` command shows current workspace path
- Files: update `agent/config.py`, `agent/cli.py`, `agent/system_prompt.py`, `run.py`

**4.2 Interrupt-resume with checkpoints**
- `/checkpoint` saves: conversation, memory, git state (if git repo), current task list
- `/resume` loads the latest checkpoint
- Checkpoint saved to `~/agent-workspace/.agent/checkpoints/<name>.json`
- Auto-checkpoint before risky operations (delete, overwrite)
- Files: new `agent/checkpoint.py`, update `agent/cli.py`

## Acceptance Criteria

- [ ] Multi-line input works: user can paste code blocks between `"""` delimiters
- [ ] Ctrl+C cancels current operation without killing the agent
- [ ] Token count shown after each response
- [ ] `/stats` shows cumulative token usage with progress bar
- [ ] Conversations auto-saved on exit, loadable with `/load`
- [ ] `/history` lists past sessions
- [ ] Permission mode configurable via `AGENT_PERMISSION_MODE` env var
- [ ] `ask` mode prompts before write/delete/command tools
- [ ] Hooks can be defined in hooks.json and execute pre/post tool calls
- [ ] `/plan` mode restricts tools to read-only
- [ ] `/execute` exits plan mode with the plan in context
- [ ] Task tools (create/update/list) work and persist
- [ ] `/tasks` shows task list
- [ ] Background agent completion shows notification
- [ ] `--workspace` flag sets sandbox to any directory
- [ ] `CLAUDE.md` from workspace root is injected into system prompt
- [ ] `/checkpoint` and `/resume` save/restore full state
- [ ] All new features have slash commands documented in `/help`
- [ ] Startup screen shows new status indicators (permission mode, workspace, history)

## Verification Commands

```bash
cd /home/long/long/aider/gemma-agent
python3 -c "from agent.cli import run; print('CLI imports OK')"
python3 -c "from agent.tools import get_all; print(f'Tools: {len(get_all())}')"
echo -e '/help\n/stats\nquit' | python3 run.py 2>&1 | head -50
```
