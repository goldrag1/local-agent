"""Time tool — current time in any timezone via TimeAPI.io."""

import urllib.parse
from .base import Tool, validate_string, http_get_json


class TimeTool(Tool):
    name = "get_current_time"
    description = "Gets the current time in a given IANA timezone."
    parameters = {
        "type": "object",
        "properties": {
            "timezone": {
                "type": "string",
                "description": "IANA timezone, e.g. America/New_York",
            }
        },
        "required": ["timezone"],
    }

    def execute(self, timezone: str = "UTC") -> str:
        validate_string(timezone, "timezone", max_len=50)
        url = f"https://timeapi.io/api/time/current/zone?timeZone={urllib.parse.quote(timezone)}"
        data = http_get_json(url)
        if "dateTime" in data:
            return f"Current time in {timezone}: {data['dateTime']}."
        return f"Could not get time for: {timezone}."
