"""Web fetch tool — retrieve and extract text from URLs."""

import json
import re
import urllib.request
import urllib.parse

from .base import Tool, validate_string


class WebFetchTool(Tool):
    name = "web_fetch"
    description = "Fetch a URL and return the text content. Strips HTML tags. Useful for reading documentation, APIs, or web pages."
    parameters = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "Full URL to fetch, e.g. https://example.com/docs",
            },
            "max_length": {
                "type": "number",
                "description": "Max characters to return (default 5000)",
            },
        },
        "required": ["url"],
    }

    def execute(self, url: str, max_length: float = 5000) -> str:
        validate_string(url, "url", max_len=2000)
        max_length = min(int(max_length), 20000)

        if not url.startswith(("http://", "https://")):
            return "URL must start with http:// or https://"

        # Block local/private network access
        parsed = urllib.parse.urlparse(url)
        hostname = parsed.hostname or ""
        if hostname in ("localhost", "127.0.0.1", "0.0.0.0") or hostname.startswith("192.168.") or hostname.startswith("10."):
            return "[blocked] Cannot fetch local/private network URLs."

        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "GemmaAgent/1.0 (Python)",
                    "Accept": "text/html,application/json,text/plain,*/*",
                },
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                content_type = resp.headers.get("Content-Type", "")
                raw = resp.read(500_000).decode("utf-8", errors="replace")

            # JSON response — return formatted
            if "json" in content_type:
                try:
                    data = json.loads(raw)
                    formatted = json.dumps(data, indent=2, ensure_ascii=False)
                    if len(formatted) > max_length:
                        formatted = formatted[:max_length] + "\n...[truncated]"
                    return formatted
                except json.JSONDecodeError:
                    pass

            # HTML — strip tags to get text
            if "html" in content_type or raw.strip().startswith("<"):
                text = _strip_html(raw)
            else:
                text = raw

            # Clean up whitespace
            text = re.sub(r"\n{3,}", "\n\n", text).strip()

            if len(text) > max_length:
                text = text[:max_length] + "\n...[truncated]"

            return text if text else "[empty response]"

        except urllib.error.HTTPError as e:
            return f"[error] HTTP {e.code}: {e.reason}"
        except urllib.error.URLError as e:
            return f"[error] URL error: {e.reason}"
        except Exception as e:
            return f"[error] Fetch failed: {e}"


def _strip_html(html: str) -> str:
    """Remove HTML tags, scripts, styles, and decode entities."""
    # Remove script and style blocks
    html = re.sub(r"<script[^>]*>.*?</script>", " ", html, flags=re.DOTALL | re.IGNORECASE)
    html = re.sub(r"<style[^>]*>.*?</style>", " ", html, flags=re.DOTALL | re.IGNORECASE)
    html = re.sub(r"<!--.*?-->", " ", html, flags=re.DOTALL)
    # Block tags → newlines
    html = re.sub(r"<(?:br|p|div|h[1-6]|li|tr|hr)[^>]*>", "\n", html, flags=re.IGNORECASE)
    # Strip remaining tags
    html = re.sub(r"<[^>]+>", " ", html)
    # Decode common entities
    for entity, char in [("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"),
                          ("&quot;", '"'), ("&#39;", "'"), ("&nbsp;", " ")]:
        html = html.replace(entity, char)
    return html
