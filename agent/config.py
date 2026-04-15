"""Centralized configuration. Override via environment variables."""

import os

# Ollama
OLLAMA_URL = os.getenv("AGENT_OLLAMA_URL", "http://localhost:11434/api/chat")
MODEL = os.getenv("AGENT_MODEL", "gemma4:e2b")

# Context window
NUM_CTX = int(os.getenv("AGENT_NUM_CTX", "16384"))
CTX_COMPRESS_THRESHOLD = float(os.getenv("AGENT_COMPRESS_THRESHOLD", "0.75"))
APPROX_CHARS_PER_TOKEN = 4

# Reliability
MAX_RETRIES = int(os.getenv("AGENT_MAX_RETRIES", "3"))
RETRY_BACKOFF = 1.5
TOOL_TIMEOUT = int(os.getenv("AGENT_TOOL_TIMEOUT", "15"))
MAX_TOOL_ROUNDS = int(os.getenv("AGENT_MAX_TOOL_ROUNDS", "100"))

# File sandbox
FILE_SANDBOX = os.path.expanduser(os.getenv("AGENT_SANDBOX", "~/agent-workspace"))
MAX_FILE_SIZE = int(os.getenv("AGENT_MAX_FILE_SIZE", "1000000"))

# Permission mode: "auto" | "ask" | "safe"
PERMISSION_MODE = os.getenv("AGENT_PERMISSION_MODE", "auto")

# Workspace (overridable via --workspace CLI arg)
WORKSPACE = os.path.expanduser(os.getenv("AGENT_WORKSPACE", ""))
