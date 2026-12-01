from typing import Literal, Optional

from pydantic import BaseModel, Field


class RawItem(BaseModel):
    """A single thing the extractor found in the meeting."""

    kind: Literal["action", "decision", "question"]
    text: str
    owner: Optional[str] = None
    due_date: Optional[str] = None
    source_quote: str
    timestamp_sec: Optional[float] = None
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class RawExtraction(BaseModel):
    summary: str
    participants: list[str] = Field(default_factory=list)
    items: list[RawItem] = Field(default_factory=list)


class ItemOut(BaseModel):
    id: str
    meeting_id: str
    kind: str
    text: str
    owner: Optional[str] = None
    due_date: Optional[str] = None
    source_quote: str
    timestamp_sec: Optional[float] = None
    confidence: float
    frame_ref: Optional[str] = None
    frame_path: Optional[str] = None
    jira_key: Optional[str] = None
    status: str
    notes: Optional[str] = None


class MeetingBrief(BaseModel):
    id: str
    title: str
    status: str
    created_at: str


class MeetingOut(MeetingBrief):
    summary: str
    participants: list[str]
    transcript: str
    items: list[ItemOut]
    error: Optional[str] = None


class EventOut(BaseModel):
    id: str
    step: str
    message: str
    created_at: str


class TranscriptIn(BaseModel):
    text: str
    title: str = "Untitled meeting"


class UpdateItemIn(BaseModel):
    text: Optional[str] = None
    owner: Optional[str] = None
    due_date: Optional[str] = None
    status: Optional[str] = None
    notes: Optional[str] = None


class FinalizeIn(BaseModel):
    channel: str = "slack"  # slack | email | both
    recipients: list[str] = []
