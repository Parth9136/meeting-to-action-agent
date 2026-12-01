"""Speech-to-text using faster-whisper (runs locally on CPU)."""

from app.config import settings


def transcribe_file(path: str) -> tuple[str, list[dict]]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "faster-whisper is not installed. Run: pip install faster-whisper"
        ) from exc

    model = WhisperModel(
        settings.WHISPER_MODEL,
        device=settings.WHISPER_DEVICE,
        compute_type=settings.WHISPER_COMPUTE,
    )
    segments, _info = model.transcribe(path, vad_filter=True)

    lines: list[str] = []
    segs: list[dict] = []
    for seg in segments:
        text = seg.text.strip()
        if not text:
            continue
        start = round(float(seg.start), 1)
        segs.append({"start": start, "end": round(float(seg.end), 1), "text": text})
        lines.append(f"[{start:06.1f}s] {text}")

    if not lines:
        raise RuntimeError("No speech was detected in the audio.")

    return "\n".join(lines), segs
