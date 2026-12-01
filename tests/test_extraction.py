from app import extraction


def test_heuristic_extraction_without_api_key(monkeypatch):
    monkeypatch.setattr(extraction.settings, "OPENAI_API_KEY", "")
    monkeypatch.setattr(
        extraction.settings, "OPENAI_BASE_URL", "https://api.openai.com/v1"
    )

    transcript = (
        "[12.0s] Sarah: I'll send the revised budget by Friday.\n"
        "[15.0s] John: Let's go with option B.\n"
        "[20.0s] Sarah: Can someone book the venue?"
    )
    result = extraction.extract(transcript)

    assert result.items
    assert any(item.kind == "action" for item in result.items)
    assert any(item.kind == "decision" for item in result.items)
    assert all(item.source_quote for item in result.items)
    assert result.items[0].timestamp_sec == 12.0
    assert result.items[0].owner == "Sarah"
    assert not result.items[0].text.startswith("Sarah:")
