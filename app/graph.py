"""The agent pipeline, expressed as explicit steps with a trace event per step.

Steps: ingest -> perceive -> extract -> resolve -> persist -> review
Swap this module for LangGraph later if you want a visual graph; the interfaces
stay the same.
"""

import json
from pathlib import Path

from app.config import settings
from app.db import Item, Meeting, SessionLocal
from app.extraction import extract
from app.resolver import resolve
from app.transcription import transcribe_file
from app.utils import log_event, new_id
from app.vision import choose_times, describe_frames, extract_frames


def run_pipeline(meeting_id: str) -> None:
    db = SessionLocal()
    try:
        meeting = db.get(Meeting, meeting_id)
        if meeting is None:
            return

        try:
            log_event(db, meeting_id, "ingest", "Pipeline started")

            transcript = meeting.transcript or ""
            media_path = meeting.audio_path or meeting.video_path
            if not transcript and media_path:
                transcript, _ = transcribe_file(media_path)
                meeting.transcript = transcript
                log_event(db, meeting_id, "transcribe", f"Transcribed {len(transcript)} characters")

            frames: list[dict] = []
            if meeting.video_path and settings.USE_VISION:
                times = choose_times(
                    transcript, settings.FRAME_INTERVAL_SEC, settings.MAX_FRAMES
                )
                frames = extract_frames(meeting.video_path, times, Path(meeting.frame_dir))
                frames = describe_frames(frames)
                log_event(
                    db,
                    meeting_id,
                    "perceive",
                    f"Sampled {len(frames)} frames (pointing words + intervals)",
                )

            raw = extract(transcript, frames)
            meeting.summary = raw.summary
            meeting.participants = json.dumps(raw.participants, ensure_ascii=False)
            log_event(db, meeting_id, "extract", f"Found {len(raw.items)} raw items")

            enriched = resolve(raw, raw.participants)

            for item in enriched:
                if frames and item.get("timestamp_sec") is not None:
                    nearest = min(
                        frames,
                        key=lambda frame: abs(frame["timestamp_sec"] - item["timestamp_sec"]),
                    )
                    if abs(nearest["timestamp_sec"] - item["timestamp_sec"]) <= 15:
                        item["frame_ref"] = nearest["frame_ref"]

                db.add(
                    Item(
                        id=new_id(),
                        meeting_id=meeting_id,
                        kind=item["kind"],
                        payload=json.dumps(item, ensure_ascii=False),
                        status="proposed",
                        jira_key=item.get("jira_key"),
                    )
                )

            meeting.status = "review"
            log_event(db, meeting_id, "persist", f"Saved {len(enriched)} items for review")

        except Exception as exc:
            meeting.status = "error"
            meeting.error = str(exc)
            log_event(db, meeting_id, "error", str(exc))

        db.commit()
    finally:
        db.close()
