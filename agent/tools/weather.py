"""Weather tool — current conditions via Open-Meteo (free, no key)."""

import urllib.parse
from .base import Tool, validate_string, http_get_json


class WeatherTool(Tool):
    name = "get_current_weather"
    description = "Gets the current temperature and wind for a given city."
    parameters = {
        "type": "object",
        "properties": {
            "city": {"type": "string", "description": "City name, e.g. Tokyo"},
            "unit": {"type": "string", "enum": ["celsius", "fahrenheit"]},
        },
        "required": ["city"],
    }

    def execute(self, city: str, unit: str = "celsius") -> str:
        validate_string(city, "city", max_len=100)
        if unit not in ("celsius", "fahrenheit"):
            unit = "celsius"

        geo_url = (
            "https://geocoding-api.open-meteo.com/v1/search"
            f"?name={urllib.parse.quote(city)}&count=1"
        )
        geo = http_get_json(geo_url)
        if "results" not in geo or not geo["results"]:
            return f"Could not find coordinates for: {city}."

        loc = geo["results"][0]
        lat, lon = loc["latitude"], loc["longitude"]
        country = loc.get("country", "")

        weather_url = (
            f"https://api.open-meteo.com/v1/forecast"
            f"?latitude={lat}&longitude={lon}"
            f"&current=temperature_2m,wind_speed_10m"
            f"&temperature_unit={unit}"
        )
        w = http_get_json(weather_url)
        if "current" not in w:
            return f"Weather data for {city} is unavailable."

        cur = w["current"]
        u = w["current_units"]
        return (
            f"Weather in {city.title()} ({country}): "
            f"{cur['temperature_2m']}{u['temperature_2m']}, "
            f"wind {cur['wind_speed_10m']}{u['wind_speed_10m']}."
        )
