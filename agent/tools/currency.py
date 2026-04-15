"""Currency conversion tool — live rates via ExchangeRate-API."""

import urllib.parse
from .base import Tool, validate_string, http_get_json


class CurrencyTool(Tool):
    name = "convert_currency"
    description = "Converts an amount from one currency to another using live rates."
    parameters = {
        "type": "object",
        "properties": {
            "amount": {"type": "number", "description": "Amount to convert"},
            "from_currency": {"type": "string", "description": "ISO code, e.g. USD"},
            "to_currency": {"type": "string", "description": "ISO code, e.g. EUR"},
        },
        "required": ["amount", "from_currency", "to_currency"],
    }

    def execute(self, amount: float, from_currency: str, to_currency: str) -> str:
        if not isinstance(amount, (int, float)) or amount < 0:
            return "Amount must be a non-negative number."
        validate_string(from_currency, "from_currency", max_len=5)
        validate_string(to_currency, "to_currency", max_len=5)

        src = from_currency.upper().strip()
        dst = to_currency.upper().strip()
        url = f"https://open.er-api.com/v6/latest/{urllib.parse.quote(src)}"
        data = http_get_json(url)

        if data.get("result") != "success":
            return f"Could not fetch rates for {src}."
        rates = data.get("rates", {})
        if dst not in rates:
            return f"Unknown currency: {dst}."

        converted = round(amount * rates[dst], 2)
        return f"{amount} {src} = {converted} {dst} (rate: {rates[dst]})."
