"""Frame sampling + vision descriptions.

Frames are chosen around 'pointing' words (this/that/here/...) and at regular
intervals, so we only spend vision tokens where the speaker is likely referring
to something on screen.
"""

import base64
import re
from pathlib import Path

from app.config import settings

DEICTIC_WORDS = (
    "this ",
    "that ",
    "here",
    "these ",
    "those ",
    "this one",
    "the one",
    "pointing",
    "cursor",
    "on screen",
    "look at",
    "see this",
    "above",
    "below",
)


def _timestamp(line: str) -> float | None:
    match = re.match(r"\s*\[([\d.]+)s\]", line)
    return float(match.group(1)) if match else None


def choose_times(transcript: str, interval: int, max_frames: int) -> list[float]:
    pointing: list[float] = []
    all_times: list[float] = []

    for line in transcript.splitlines():
        t = _timestamp(line)
        if t is None:
            continue
        all_times.append(t)
        lowered = line.lower()
        if any(word in lowered for word in DEICTIC_WORDS):
            pointing.append(t)

    chosen: list[float] = []
    for t in pointing:
        for offset in (-1.0, 0.0, 1.0):
            candidate = round(max(0.0, t + offset), 1)
            if candidate not in chosen:
                chosen.append(candidate)

    if all_times:
        end = max(all_times)
        t = 0.0
        while t <= end and len(chosen) < max_frames:
            candidate = round(t, 1)
            if candidate not in chosen:
                chosen.append(candidate)
            t += interval

    return sorted(chosen)[:max_frames]


def extract_frames(video_path: str, times: list[float], out_dir: Path) -> list[dict]:
    try:
        import cv2
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("opencv is not installed. Run: pip install opencv-python-headless") from exc

    out_dir.mkdir(parents=True, exist_ok=True)
    capture = cv2.VideoCapture(video_path)
    frames: list[dict] = []

    for t in times:
        capture.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, image = capture.read()
        if not ok:
            continue
        name = f"frame_{int(t * 1000):08d}.jpg"
        path = out_dir / name
        cv2.imwrite(str(path), image)
        frames.append({"timestamp_sec": t, "frame_ref": name, "path": str(path)})

    capture.release()
    return frames


def _client():
    from openai import OpenAI

    return OpenAI(api_key=settings.OPENAI_API_KEY, base_url=settings.OPENAI_BASE_URL)


def describe_frames(frames: list[dict]) -> list[dict]:
    """Ask the vision model what is on screen, especially at the cursor."""
    if not settings.has_llm or not frames:
        return [dict(frame, description="") for frame in frames]

    question = (
        "This is a frame from a work meeting screen-share. Describe what is visible. "
        "If code is shown, name the file, the function/class near the mouse cursor, and the line number. "
        "If a Jira ticket, browser tab, URL, document or error message is visible, quote it exactly. "
        "Be brief and factual."
    )
    described: list[dict] = []
    for frame in frames:
        try:
            with open(frame["path"], "rb") as fh:
                b64 = base64.b64encode(fh.read()).decode("utf-8")
            response = _client().chat.completions.create(
                model=settings.VISION_MODEL,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": question},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
                            },
                        ],
                    }
                ],
                max_tokens=180,
            )
            description = response.choices[0].message.content or ""
        except Exception as exc:  # keep going; vision is an enhancement
            description = f"vision unavailable: {exc}"

        described.append(dict(frame, description=description))
    return described
