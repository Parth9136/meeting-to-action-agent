"""Slack notifier with a JSONL mock log."""

import json
from pathlib import Path

import requests

from app.config import settings


def _mock_file() -> Path:
    path = settings.data_path / "mock_slack.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def send_message(text: str, channel: str | None = None) -> dict:
    target = channel or settings.SLACK_CHANNEL

    if settings.SLACK_MOCK:
        entry = {"channel": target, "text": text}
        with _mock_file().open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return {"ok": True, "mode": "mock", "channel": target}

    resp = requests.post(
        "https://slack.com/api/chat.postMessage",
        headers={"Authorization": f"Bearer {settings.SLACK_BOT_TOKEN}"},
        json={"channel": target, "text": text},
        timeout=20,
    )
    data = resp.json()
    return {"ok": bool(data.get("ok")), "mode": "live", "response": data}
