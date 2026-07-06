"""SAM-GROK-01: _extract_reply must understand every provider shape Sam can route to.

panel_config can flip Sam between providers without a code change (gemini today,
grok planned), so the reply extractor is the seam that decides whether a
provider switch works or silently degrades to the canned fallback line.
"""

from backend.services.sam_service import _extract_reply


def test_extracts_gemini_candidates_shape():
    result = {
        "candidates": [
            {"content": {"parts": [{"text": "High score is 51,510 by GREG."}]}}
        ]
    }
    assert _extract_reply(result) == "High score is 51,510 by GREG."


def test_extracts_grok_openai_choices_shape():
    # Grok (xAI) replies arrive in the OpenAI chat shape.
    result = {
        "choices": [
            {"message": {"role": "assistant", "content": "Leaderboard is ready."}}
        ]
    }
    assert _extract_reply(result) == "Leaderboard is ready."


def test_extracts_anthropic_content_blocks_shape():
    result = {
        "content": [
            {"type": "text", "text": "Bracket updated."},
        ]
    }
    assert _extract_reply(result) == "Bracket updated."


def test_unknown_shape_returns_empty_for_loud_retry_path():
    # Unknown shapes must return "" so chat_with_sam's retry/fallback lane
    # (which logs provider/model/stop_reason) takes over - never a crash.
    assert _extract_reply({"unexpected": True}) == ""
