## Session 2026-04-15

### Đã làm
- Built complete local AI coding agent CLI from a MachineLearningMastery article tutorial
- Started with single-file tool_calling_agent.py → restructured into proper `gemma-agent/` project
- 25 auto-discovered tools: filesystem (8), shell, search, python_eval, web_fetch, patch, tree, git, vision, memory (3), subagent (2), weather, time, news, currency
- Styled terminal UI with startup dashboard, colored diffs, progress bars
- Memory system: rules, memory, project, scratchpad (persistent .md files)
- Context management: 16K window, auto-compress at 75%, manual /compact
- Multi-round tool calling (up to 100 rounds), parallel execution
- Model switching at runtime (/model), vision auto-detection (gemma3:4b)
- Subagent system: spawn background agents, check results
- Headless mode: `--task`, `--read-only`, `--json` for use as Claude Code subagent
- Confirmed GPU (RTX 5050 8GB VRAM) is used — 100% GPU offload via Ollama
- Added `gemma-agent` bash alias for quick launch

### Quyết định quan trọng
- Zero dependencies — stdlib only. No pip install needed
- Tool auto-discovery via base class + pkgutil scan — drop a .py file, restart, done
- Sandbox architecture: all file ops locked to ~/agent-workspace
- Vision uses separate model (gemma3:4b) auto-picked smallest-first to avoid OOM on 16GB RAM
- `--read-only` mode for Claude Code integration: local model = reader/scout, Claude = writer
- System prompt has "CRITICAL: USE TOOLS" section because gemma4:e2b defaults to "I can't" without it

### Learnings (cho session sau)
- gemma4:e2b needs aggressive system prompt to use tools — without explicit "NEVER say I cannot", it refuses tool calls for file/image ops
- Ollama `prompt_eval_count` and `eval_count` in response give exact token counts — no estimation needed
- RTX 5050 runs gemma4:e2b at 100% GPU — fast inference, no CPU fallback
- MCP server is the right architecture for Claude Code integration (vs Bash wrapper) — visible as named tool, auto-discovered
- Small models (2B) write mediocre code — headless mode should default to read-only when used as subagent

### Trạng thái hiện tại
Project is functional and usable as both standalone CLI and Claude Code subagent via Bash. Not yet version controlled (no git init in project dir). Multi-session task file exists for UX parity features.

### Next Session Task
**Build MCP server for Claude Code integration + git init the project.**

Files to work in: `/home/long/long/aider/gemma-agent/`

**Part 1: MCP Server**
- Create `agent/mcp_server.py` — MCP stdio transport server exposing 2-3 tools:
  - `local_scout(task, workspace)` — read-only analysis via headless runner
  - `local_eval(code)` — python_eval wrapper
  - `local_vision(filepath, question)` — image analysis
- Use MCP SDK (`pip install mcp`) or implement stdio JSON-RPC manually (prefer manual to keep zero-dep)
- Register in Claude Code: add to `~/.claude/settings.json` under `mcpServers`
- Test: start Claude Code, verify tools appear as `mcp__gemma__local_scout` etc.

**Part 2: Git init + push**
- `cd /home/long/long/aider/gemma-agent && git init && git add -A && git commit -m "initial commit"`
- Create GitHub repo `goldrag1/gemma-agent` and push
- Add `.gitignore` (exclude `__pycache__`, `.agent/` workspace data)

**Part 3: Run UX parity task**
- Task file: `.multi-session/task-ux-parity.md`
- Start with Phase 1 (multi-line input, Ctrl+C, token tracking, conversation persistence)
- Files already modified by user (check git diff before starting): cli.py, llm.py, executor.py, config.py, subagent.py, system_prompt.py, run.py — user made changes during session, some features from Phase 1-4 partially implemented

### Remaining Acceptance Criteria
From task-ux-parity.md — all still unchecked:
- [ ] Multi-line input (""" delimiters) — partially in cli.py, needs testing
- [ ] Ctrl+C graceful cancel — partially in cli.py, needs testing
- [ ] Token tracking — partially in llm.py, needs wiring to /stats display
- [ ] Conversation persistence (auto-save, /save, /load, /history)
- [ ] Permission system (auto/ask/safe modes)
- [ ] Hooks system (pre/post tool hooks)
- [ ] Plan mode (/plan, /execute)
- [ ] Task tracking tools (create/update/list)
- [ ] Background agent notifications
- [ ] --workspace flag + project file injection
- [ ] Checkpoint/resume
- [ ] MCP server for Claude Code integration
