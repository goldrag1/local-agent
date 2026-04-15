"""Vision tool — analyze images using a multimodal model.

Requires a vision-capable model (gemma3:4b, gemma3:12b, gemma4:12b+).
Auto-switches model for the vision call, then switches back.
"""

import base64
import json
import pathlib
import urllib.request

from .base import Tool, validate_string
from .filesystem import _safe_path
from .. import config

# Models known to support vision (multimodal)
VISION_MODELS = {
    "gemma3:4b", "gemma3:12b", "gemma3:27b",
    "gemma4:12b", "gemma4:27b",
    "llava", "llava:13b", "llava:34b",
    "moondream", "bakllava",
}

# Default vision model — small enough to not crash 16GB RAM
DEFAULT_VISION_MODEL = "gemma3:4b"

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
MAX_IMAGE_SIZE = 10_000_000  # 10MB


class AnalyzeImageTool(Tool):
    name = "analyze_image"
    description = "Analyze an image file using a vision model. Describe contents, read text, identify elements."
    parameters = {
        "type": "object",
        "properties": {
            "filepath": {
                "type": "string",
                "description": "Relative path to the image in the workspace",
            },
            "question": {
                "type": "string",
                "description": "What to analyze, e.g. 'describe this screenshot' or 'what text is in this image'",
            },
        },
        "required": ["filepath"],
    }

    def execute(self, filepath: str, question: str = "Describe this image in detail.") -> str:
        validate_string(filepath, "filepath", max_len=500)

        # Validate file
        try:
            target = _safe_path(filepath)
        except ValueError as e:
            return str(e)

        if not target.is_file():
            return f"Image not found: {filepath}"

        suffix = target.suffix.lower()
        if suffix not in IMAGE_EXTENSIONS:
            return f"Not an image file ({suffix}). Supported: {', '.join(IMAGE_EXTENSIONS)}"

        size = target.stat().st_size
        if size > MAX_IMAGE_SIZE:
            return f"Image too large ({size // 1_000_000}MB, limit 10MB)."

        # Encode to base64
        with open(target, "rb") as f:
            image_b64 = base64.b64encode(f.read()).decode("ascii")

        # Pick vision model
        vision_model = _pick_vision_model()
        if not vision_model:
            return (
                f"No vision model available. Install one with: ollama pull {DEFAULT_VISION_MODEL}\n"
                f"Vision models: {', '.join(sorted(VISION_MODELS))}"
            )

        label = f"[using {vision_model} for vision]"
        print(f"  {label}")

        # Call Ollama with image
        payload = {
            "model": vision_model,
            "messages": [
                {
                    "role": "user",
                    "content": question,
                    "images": [image_b64],
                }
            ],
            "stream": False,
            "options": {"num_ctx": 4096},  # keep small to save RAM
        }

        try:
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                config.OLLAMA_URL,
                data=data,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                result = json.loads(resp.read().decode("utf-8"))

            content = result.get("message", {}).get("content", "")
            return content if content else "[no response from vision model]"

        except Exception as e:
            return f"[error] Vision analysis failed: {e}"


def _pick_vision_model() -> str | None:
    """Find an available vision model on this Ollama instance."""
    try:
        url = config.OLLAMA_URL.replace("/api/chat", "/api/tags")
        with urllib.request.urlopen(url, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        available = {m["name"] for m in data.get("models", [])}

        # Prefer smaller models first to save RAM
        preference = ["gemma3:4b", "moondream", "gemma3:12b", "gemma4:12b", "llava", "gemma3:27b"]
        for model in preference:
            if model in available:
                return model

        # Check any vision model
        for model in available:
            base = model.split(":")[0]
            if base in {"gemma3", "gemma4", "llava", "moondream", "bakllava"}:
                return model

    except Exception:
        pass

    return None
