import json
import uuid
from datetime import datetime, timezone

from app.db import Event


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def log_event(db, meeting_id: str, step: str, message: str, payload: dict | None = None) -> None:
    if payload is not None:
        message = f"{message} | {json.dumps(payload, ensure_ascii=False)}"
    db.add(
        Event(
            id=new_id(),
            meeting_id=meeting_id,
            step=step,
            message=message,
            created_at=now_iso(),
        )
    )
    db.flush()
