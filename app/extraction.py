"""Turn a transcript (+ optional screen observations) into structured items.

Uses the LLM when configured. Falls back to a deterministic heuristic extractor
so the whole project is runnable with zero API keys.
"""

import json
import re

from app.config import settings
from app.schemas import RawExtraction, RawItem

SYSTEM_PROMPT = """You convert meeting transcripts into precise project records.

Hard rules:
1. NEVER invent a task, owner, deadline or decision. If it is not said, leave it null.
2. Every item MUST include `source_quote`: the exact words from the transcript that justify it.
3. Use `timestamp_sec` from the [123.4s] markers in the transcript.
4. When the speaker says "this / that / here" about something on screen, use the
   screen observations to name the exact file, function, ticket or element.
5. Set `confidence` low (<=0.6) when the owner or referent is ambiguous.
6. Kinds:
   - action: someone will do something ("I'll send...", "can you update...")
   - decision: the group chose something ("we'll go with option B")
   - question: an open question or blocker ("we still need the guest list")
7. Return ONLY JSON matching the requested schema. No markdown."""


ACTION_HINTS = (
    "i'll ",
    "i will ",
    "we'll ",
    "will ",
    "need to ",
    "can you ",
    "could you ",
    "please ",
    "let's ",
    "i can ",
    "i'll take",
    "assign",
    "todo",
    "action item",
)
DECISION_HINTS = ("decided", "we'll go with", "let's go with", "agreed", "approved", "we choose")
QUESTION_HINTS = ("?", "blocked", "unclear", "still need", "open question")


def _client():
    from openai import OpenAI

    return OpenAI(api_key=settings.OPENAI_API_KEY, base_url=settings.OPENAI_BASE_URL)


def _heuristic_extract(transcript: str) -> RawExtraction:
    """Offline fallback so you can test the full pipeline without an API key."""
    items: list[RawItem] = []
    participants: list[str] = []

    for line in transcript.splitlines():
        text = line.strip()
        if not text:
            continue

        speaker_match = re.match(r"\[[\d.]+s\]\s*([A-Za-z][\w .-]{0,30}):", text)
        if speaker_match:
            name = speaker_match.group(1).strip()
            if name not in participants:
                participants.append(name)

        lowered = text.lower()
        body = re.sub(r"^\[[\d.]+s\]\s*", "", text).strip()
        owner = speaker_match.group(1).strip() if speaker_match else None
        body = re.sub(r"^[A-Za-z][\w .-]{0,30}:\s*", "", body).strip()
        if any(h in lowered for h in DECISION_HINTS):
            kind = "decision"
        elif any(h in lowered for h in QUESTION_HINTS):
            kind = "question"
        elif any(h in lowered for h in ACTION_HINTS):
            kind = "action"
        else:
            continue

        timestamp = None
        ts_match = re.match(r"\[([\d.]+)s\]", text)
        if ts_match:
            timestamp = float(ts_match.group(1))

        items.append(
            RawItem(
                kind=kind,
                text=body,
                owner=owner,
                due_date=None,
                source_quote=body,
                timestamp_sec=timestamp,
                confidence=0.55,
            )
        )

    summary = " ".join(
        re.sub(r"^\[[\d.]+s\]\s*", "", line).strip()
        for line in transcript.splitlines()[:3]
        if line.strip()
    )[:400]

    return RawExtraction(summary=summary or "Meeting summary unavailable.", participants=participants, items=items)


def extract(transcript: str, frame_notes: list[dict] | None = None) -> RawExtraction:
    if not settings.has_llm:
        return _heuristic_extract(transcript)

    screen_text = ""
    if frame_notes:
        screen_text = "\n\nScreen observations (timestamp -> visible content):\n" + "\n".join(
            f"[{f['timestamp_sec']:.1f}s] {f.get('description', '')}" for f in frame_notes
        )

    user_prompt = (
        f"Meeting transcript:\n{transcript[:30000]}\n{screen_text}\n\n"
        "Extract the summary, participants, decisions, action items and open questions."
    )

    client = _client()

    # Preferred path: structured outputs.
    try:
        response = client.beta.chat.completions.parse(
            model=settings.MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            response_format=RawExtraction,
        )
        parsed = response.choices[0].message.parsed
        if parsed is not None:
            return parsed
    except Exception:
        pass  # fall through to JSON mode

    # Fallback: JSON mode for models without structured-output support.
    try:
        response = client.chat.completions.create(
            model=settings.MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content or "{}"
        return RawExtraction.model_validate(json.loads(content))
    except Exception:
        return _heuristic_extract(transcript)
