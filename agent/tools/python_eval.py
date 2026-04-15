"""Python eval tool — run Python code snippets safely."""

import io
import sys
import contextlib

from .base import Tool, validate_string
from .. import config


# Allowed builtins — no file I/O, no imports, no exec
_SAFE_BUILTINS = {
    "abs": abs, "all": all, "any": any, "bin": bin, "bool": bool,
    "chr": chr, "dict": dict, "divmod": divmod, "enumerate": enumerate,
    "filter": filter, "float": float, "format": format, "frozenset": frozenset,
    "hash": hash, "hex": hex, "int": int, "isinstance": isinstance,
    "issubclass": issubclass, "iter": iter, "len": len, "list": list,
    "map": map, "max": max, "min": min, "next": next, "oct": oct,
    "ord": ord, "pow": pow, "print": print, "range": range, "repr": repr,
    "reversed": reversed, "round": round, "set": set, "slice": slice,
    "sorted": sorted, "str": str, "sum": sum, "tuple": tuple, "type": type,
    "zip": zip, "True": True, "False": False, "None": None,
}

# Common safe modules the model can use
_ALLOWED_MODULES = {
    "math", "json", "re", "datetime", "collections", "itertools",
    "functools", "statistics", "textwrap", "string", "decimal",
    "fractions", "random", "hashlib", "base64", "urllib.parse",
}


def _safe_import(name, *args, **kwargs):
    """Import guard: only allow whitelisted modules."""
    if name.split(".")[0] in _ALLOWED_MODULES:
        return __builtins__["__import__"](name, *args, **kwargs) if isinstance(__builtins__, dict) else __import__(name, *args, **kwargs)
    raise ImportError(f"Module '{name}' is not allowed. Allowed: {', '.join(sorted(_ALLOWED_MODULES))}")


class PythonEvalTool(Tool):
    name = "python_eval"
    description = "Execute Python code and return the output. Safe subset: math, json, re, datetime, collections. No file I/O or network."
    parameters = {
        "type": "object",
        "properties": {
            "code": {
                "type": "string",
                "description": "Python code to execute. Use print() for output.",
            },
        },
        "required": ["code"],
    }

    def execute(self, code: str) -> str:
        validate_string(code, "code", max_len=5000)

        # Block dangerous patterns
        blocked = ["open(", "subprocess", "os.system", "os.popen", "shutil",
                    "pathlib", "__import__", "eval(", "exec(", "compile(",
                    "globals(", "locals(", "getattr(", "setattr(", "delattr(",
                    "breakpoint(", "exit(", "quit("]
        code_lower = code.lower()
        for b in blocked:
            if b.lower() in code_lower:
                return f"[blocked] Code contains forbidden pattern: {b}"

        # Capture stdout
        stdout_capture = io.StringIO()
        safe_globals = {"__builtins__": {**_SAFE_BUILTINS, "__import__": _safe_import}}

        try:
            with contextlib.redirect_stdout(stdout_capture):
                exec(code, safe_globals)

            output = stdout_capture.getvalue()
            if len(output) > 10000:
                output = output[:5000] + "\n...[truncated]...\n" + output[-3000:]
            return output if output.strip() else "[no output — use print() to see results]"

        except Exception as e:
            return f"[error] {type(e).__name__}: {e}"
