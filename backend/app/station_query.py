"""Read-only station questions, independent of historical workflow routing."""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class StationQuery:
    selector: str | None
    attributes: frozenset[str]
    compare: bool
    explicit: bool


def station_query(text, context):
    text = text.lower()
    stations = (context.get("station_result") or {}).get("stations", [])
    named = any(s["name"].lower() in text for s in stations)
    compare = bool(re.search(r"\b(?:compare|both|those two|which of)\b", text))
    selectors = (
        ("nearest", r"\b(?:nearest|closest|closer|shorter drive|less driving)\b"),
        ("fastest", r"\b(?:fastest|faster|higher.power|more powerful|fast charging)\b"),
        ("first", r"\bfirst (?:option|one|station)\b"),
        ("other", r"\b(?:other|second) (?:station|option|one)\b"),
        ("focus", r"\b(?:it|there|that one|that station|which one)\b"),
    )
    selector = next((name for name, pattern in selectors if re.search(pattern, text)), None)
    attributes = frozenset(name for name, pattern in (
        ("distance", r"\b(?:distance|how far|far away|mileage|miles away|closer|nearest|closest|shorter drive)\b"),
        ("speed", r"\b(?:speed|power|fastest|faster|fast charging|kw)\b"),
        ("cost", r"\b(?:cost|price|pricing|rate|how much|kwh)\b"),
        ("reach", r"\b(?:reach|make it|safely|reachable|enough range)\b"),
    ) if re.search(pattern, text))
    subject = bool(re.search(r"\b(?:station|stations|charging options|another charger)\b", text))
    explicit = named or selector in {"nearest", "fastest", "first", "other"} or (
        bool(stations) and (compare or (selector == "focus" and bool(attributes)))
    ) or (subject and (compare or bool(attributes)))
    return StationQuery(selector, attributes, compare, explicit)
