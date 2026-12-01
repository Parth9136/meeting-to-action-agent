"""Enrich extracted items: normalize dates, resolve likely existing Jira tickets."""

import difflib

from app.config import settings
from app.schemas import RawExtraction
from app.tools import jira


def _parse_due(value: str) -> str:
    try:
        import dateparser
    except ImportError:
        return value
    parsed = dateparser.parse(value, settings={"PREFER_DATES_FROM": "future"})
    return parsed.date().isoformat() if parsed else value


def resolve(raw: RawExtraction, participants: list[str] | None = None) -> list[dict]:
    enriched: list[dict] = []

    for raw_item in raw.items:
        item = raw_item.model_dump()
        notes: list[str] = []

        if item.get("due_date"):
            item["due_date"] = _parse_due(item["due_date"])

        if item["kind"] == "action":
            candidates = jira.search_issues(item["text"][:60])
            best = None
            for candidate in candidates:
                ratio = difflib.SequenceMatcher(
                    None, item["text"].lower(), candidate["summary"].lower()
                ).ratio()
                if ratio >= settings.MATCH_THRESHOLD and (best is None or ratio > best[0]):
                    best = (ratio, candidate)
            if best:
                item["jira_key"] = best[1]["key"]
                notes.append(
                    f"Possible existing ticket {best[1]['key']} matched at {best[0]:.2f} - confirm below"
                )
                item["confidence"] = max(item["confidence"], best[0])

        if not item.get("owner"):
            notes.append("Owner was not stated - assign during review")
            item["confidence"] = min(item["confidence"], 0.65)

        item["notes"] = " ".join(notes) or None
        item["status"] = "proposed"
        item["frame_ref"] = None
        enriched.append(item)

    return enriched
