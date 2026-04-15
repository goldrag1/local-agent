"""News tool — top headlines via NewsData.io."""

import urllib.parse
from .base import Tool, validate_string, http_get_json


class NewsTool(Tool):
    name = "get_current_news"
    description = "Gets top news headlines for a topic."
    parameters = {
        "type": "object",
        "properties": {
            "topic": {"type": "string", "description": "News topic to search"}
        },
        "required": ["topic"],
    }

    def execute(self, topic: str) -> str:
        validate_string(topic, "topic", max_len=100)
        url = (
            "https://newsdata.io/api/1/latest"
            f"?q={urllib.parse.quote(topic)}&language=en&size=3&apikey=pub_demo"
        )
        try:
            data = http_get_json(url)
            articles = data.get("results", [])
            if not articles:
                return f"No news found for '{topic}'."
            lines = [f"- {a.get('title', 'No title')}" for a in articles[:3]]
            return f"Top headlines for '{topic}':\n" + "\n".join(lines)
        except Exception:
            return f"News service unavailable for '{topic}'."
