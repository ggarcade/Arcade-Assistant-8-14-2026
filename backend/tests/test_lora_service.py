from backend.services.lora_service import _extract_reply


def test_extract_reply_reads_grok_openai_choices_message_content():
    result = {
        "choices": [
            {
                "message": {
                    "content": "Grok response is ready.",
                }
            }
        ]
    }

    assert _extract_reply(result) == "Grok response is ready."


def test_extract_reply_reads_gemini_candidate_part_text():
    result = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": "Gemini response is ready.",
                        }
                    ]
                }
            }
        ]
    }

    assert _extract_reply(result) == "Gemini response is ready."


def test_extract_reply_reads_anthropic_content_blocks():
    result = {
        "content": [
            {
                "type": "text",
                "text": "Anthropic response is ready.",
            }
        ]
    }

    assert _extract_reply(result) == "Anthropic response is ready."


def test_extract_reply_returns_empty_string_for_unknown_empty_payload():
    assert _extract_reply({"choices": [{"message": {"content": "   "}}]}) == ""
    assert _extract_reply({}) == ""
