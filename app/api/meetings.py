import json
import shutil
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile

from app.config import settings
from app.db import Event, Item, Meeting, SessionLocal
from app.graph import run_pipeline
from app.schemas import (
    EventOut,
    FinalizeIn,
    ItemOut,
    MeetingBrief,
    MeetingOut,
    TranscriptIn,
    UpdateItemIn,
)
from app.tools import emailer, jira, slack
from app.utils import log_event, new_id, now_iso

router = APIRouter(prefix="/api", tags=["meetings"])

VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv", ".avi"}
MEDIA_EXT = VIDEO_EXT | {".mp3", ".wav", ".m4a", ".ogg", ".flac"}


def _brief(meeting: Meeting) -> MeetingBrief:
    return MeetingBrief(
        id=meeting.id,
        title=meeting.title,
        status=meeting.status,
        created_at=meeting.created_at,
    )


def _item_out(db, meeting: Meeting, row: Item) -> ItemOut:
    payload = json.loads(row.payload)
    frame_ref = payload.get("frame_ref")
    frame_path = None
    if frame_ref and meeting.frame_dir:
        candidate = Path(meeting.frame_dir) / frame_ref
        if candidate.exists():
            frame_path = str(candidate)

    return ItemOut(
        id=row.id,
        meeting_id=row.meeting_id,
        kind=row.kind,
        text=payload.get("text", ""),
        owner=payload.get("owner"),
        due_date=payload.get("due_date"),
        source_quote=payload.get("source_quote", ""),
        timestamp_sec=payload.get("timestamp_sec"),
        confidence=float(payload.get("confidence", 0.5)),
        frame_ref=frame_ref,
        frame_path=frame_path,
        jira_key=row.jira_key,
        status=row.status,
        notes=payload.get("notes"),
    )


def _meeting_out(db, meeting: Meeting) -> MeetingOut:
    rows = (
        db.query(Item)
        .filter(Item.meeting_id == meeting.id)
        .order_by(Item.kind)
        .all()
    )
    return MeetingOut(
        id=meeting.id,
        title=meeting.title,
        status=meeting.status,
        created_at=meeting.created_at,
        summary=meeting.summary or "",
        participants=json.loads(meeting.participants or "[]"),
        transcript=meeting.transcript or "",
        items=[_item_out(db, meeting, row) for row in rows],
        error=meeting.error,
    )


def _new_meeting(title: str, transcript: str = "", audio: str | None = None,
                 video: str | None = None, meeting_id: str | None = None) -> tuple[str, MeetingBrief]:
    meeting_id = meeting_id or new_id()
    with SessionLocal() as db:
        meeting = Meeting(
            id=meeting_id,
            title=title,
            status="queued",
            created_at=now_iso(),
            transcript=transcript,
            audio_path=audio,
            video_path=video,
            frame_dir=str(settings.data_path / "frames" / meeting_id),
        )
        db.add(meeting)
        db.commit()
        return meeting_id, _brief(meeting)


@router.post("/meetings/transcript", response_model=MeetingBrief)
def create_from_transcript(body: TranscriptIn, background: BackgroundTasks) -> MeetingBrief:
    meeting_id, brief = _new_meeting(body.title, transcript=body.text)
    background.add_task(run_pipeline, meeting_id)
    return brief


@router.post("/meetings/upload", response_model=MeetingBrief)
def upload_meeting(background: BackgroundTasks, file: UploadFile = File(...)) -> MeetingBrief:
    extension = Path(file.filename or "").suffix.lower()
    if extension not in MEDIA_EXT:
        raise HTTPException(400, f"Unsupported file type: {extension}")

    meeting_id = new_id()
    destination = settings.data_path / "uploads" / meeting_id / f"meeting{extension}"
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as output:
        shutil.copyfileobj(file.file, output)

    is_video = extension in VIDEO_EXT
    new_meeting_id, brief = _new_meeting(
        file.filename or "Uploaded meeting",
        audio=str(destination),
        video=str(destination) if is_video else None,
        meeting_id=meeting_id,
    )
    background.add_task(run_pipeline, new_meeting_id)
    return brief


@router.get("/meetings", response_model=list[MeetingBrief])
def list_meetings() -> list[MeetingBrief]:
    with SessionLocal() as db:
        meetings = db.query(Meeting).order_by(Meeting.created_at.desc()).all()
        return [_brief(m) for m in meetings]


@router.get("/meetings/{meeting_id}", response_model=MeetingOut)
def get_meeting(meeting_id: str) -> MeetingOut:
    with SessionLocal() as db:
        meeting = db.get(Meeting, meeting_id)
        if meeting is None:
            raise HTTPException(404, "Meeting not found")
        return _meeting_out(db, meeting)


@router.get("/meetings/{meeting_id}/events", response_model=list[EventOut])
def get_events(meeting_id: str) -> list[EventOut]:
    with SessionLocal() as db:
        rows = (
            db.query(Event)
            .filter(Event.meeting_id == meeting_id)
            .order_by(Event.created_at)
            .all()
        )
        return [
            EventOut(id=r.id, step=r.step, message=r.message, created_at=r.created_at)
            for r in rows
        ]


def _decide_and_execute(payload: dict) -> tuple[str, str, str]:
    """Create a ticket or update an existing one, based on the wording."""
    text = (payload.get("text") or "").lower()
    completed = any(
        word in text for word in ("done", "completed", "finished", "closed", "shipped", "submitted")
    )
    if payload.get("jira_key"):
        result = jira.update_status(payload["jira_key"], "Done" if completed else "In Progress")
        return result["key"], result["status"], "updated"
    result = jira.create_issue(payload)
    return result["key"], result["status"], "created"


@router.post("/items/{item_id}/approve", response_model=ItemOut)
def approve_item(item_id: str) -> ItemOut:
    with SessionLocal() as db:
        row = db.get(Item, item_id)
        if row is None:
            raise HTTPException(404, "Item not found")
        meeting = db.get(Meeting, row.meeting_id)
        payload = json.loads(row.payload)

        if payload.get("kind") == "action":
            key, status, action = _decide_and_execute(payload)
            payload["jira_key"] = key
            payload["status"] = status
            payload["execution"] = action
            row.jira_key = key
        else:
            payload["execution"] = "recorded"

        row.status = "approved"
        row.payload = json.dumps(payload, ensure_ascii=False)
        log_event(db, row.meeting_id, "approve", f"{payload['kind']}: {payload.get('text', '')[:60]}")
        db.commit()
        return _item_out(db, meeting, row)


@router.post("/items/{item_id}/reject", response_model=ItemOut)
def reject_item(item_id: str) -> ItemOut:
    with SessionLocal() as db:
        row = db.get(Item, item_id)
        if row is None:
            raise HTTPException(404, "Item not found")
        meeting = db.get(Meeting, row.meeting_id)
        payload = json.loads(row.payload)
        payload["status"] = "rejected"
        row.status = "rejected"
        row.payload = json.dumps(payload, ensure_ascii=False)
        log_event(db, row.meeting_id, "reject", payload.get("text", "")[:60])
        db.commit()
        return _item_out(db, meeting, row)


@router.post("/items/{item_id}/update", response_model=ItemOut)
def update_item(item_id: str, body: UpdateItemIn) -> ItemOut:
    with SessionLocal() as db:
        row = db.get(Item, item_id)
        if row is None:
            raise HTTPException(404, "Item not found")
        meeting = db.get(Meeting, row.meeting_id)
        payload = json.loads(row.payload)
        for field, value in body.model_dump(exclude_none=True).items():
            payload[field] = value
        row.payload = json.dumps(payload, ensure_ascii=False)
        db.commit()
        return _item_out(db, meeting, row)


@router.post("/meetings/{meeting_id}/finalize")
def finalize_meeting(meeting_id: str, body: FinalizeIn) -> dict:
    with SessionLocal() as db:
        meeting = db.get(Meeting, meeting_id)
        if meeting is None:
            raise HTTPException(404, "Meeting not found")

        rows = db.query(Item).filter(Item.meeting_id == meeting_id).all()
        approved = [json.loads(r.payload) for r in rows if r.status == "approved"]
        lines = [
            f"- {p.get('text', '')} | owner: {p.get('owner') or 'Unassigned'} | {p.get('jira_key', '')}"
            for p in approved
            if p.get("kind") == "action"
        ]
        recap = (
            f"Meeting recap: {meeting.title}\n\n"
            f"Summary: {meeting.summary}\n\n"
            f"Approved actions:\n" + ("\n".join(lines) if lines else "- none")
        )

        results = {}
        if body.channel in ("slack", "both"):
            results["slack"] = slack.send_message(recap)
        if body.channel in ("email", "both"):
            results["email"] = emailer.send_email(
                f"Recap: {meeting.title}", recap, body.recipients
            )

        meeting.status = "done"
        log_event(db, meeting_id, "finalize", f"Recap sent via {body.channel}")
        db.commit()
        return {"ok": True, "channel": body.channel, "results": results}
