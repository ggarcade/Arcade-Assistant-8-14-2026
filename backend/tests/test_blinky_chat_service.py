from backend.services import blinky_chat_service
from backend.services.blinky_chat_service import _extract_reply


def test_build_system_prompt_loads_base_prompt(monkeypatch, tmp_path):
    base_prompt = tmp_path / "blinky.prompt"
    base_prompt.write_text("Chat base\n---DIAGNOSIS---\nDiagnosis base", encoding="utf-8")

    monkeypatch.setattr(blinky_chat_service, "_PROMPT_CACHE", {})
    monkeypatch.setattr(blinky_chat_service, "_prompt_candidates", lambda: [base_prompt])
    monkeypatch.setattr(blinky_chat_service, "_knowledge_candidates", lambda: [])

    prompt = blinky_chat_service._build_system_prompt(
        extra_context=None,
        is_diagnosis_mode=True,
    )

    assert "Diagnosis base" in prompt
    assert "Chat base" not in prompt


def test_build_system_prompt_appends_blinky_knowledge_pack(monkeypatch, tmp_path):
    base_prompt = tmp_path / "blinky.prompt"
    knowledge_pack = tmp_path / "blinky_knowledge.md"
    base_prompt.write_text("Chat base\n---DIAGNOSIS---\nDiagnosis base", encoding="utf-8")
    knowledge_pack.write_text("Knowledge pack truth", encoding="utf-8")

    monkeypatch.setattr(blinky_chat_service, "_PROMPT_CACHE", {})
    monkeypatch.setattr(blinky_chat_service, "_prompt_candidates", lambda: [base_prompt])
    monkeypatch.setattr(blinky_chat_service, "_knowledge_candidates", lambda: [knowledge_pack])

    prompt = blinky_chat_service._build_system_prompt(
        extra_context={"hardwareStatus": "detected"},
        is_diagnosis_mode=True,
    )

    assert "Diagnosis base" in prompt
    assert "--- BLINKY DIAGNOSTIC KNOWLEDGE PACK ---" in prompt
    assert "Knowledge pack truth" in prompt
    assert '"hardwareStatus": "detected"' in prompt


def test_missing_blinky_knowledge_pack_does_not_crash(monkeypatch, tmp_path):
    base_prompt = tmp_path / "blinky.prompt"
    missing_knowledge = tmp_path / "missing_blinky_knowledge.md"
    base_prompt.write_text("Chat base\n---DIAGNOSIS---\nDiagnosis base", encoding="utf-8")

    monkeypatch.setattr(blinky_chat_service, "_PROMPT_CACHE", {})
    monkeypatch.setattr(blinky_chat_service, "_prompt_candidates", lambda: [base_prompt])
    monkeypatch.setattr(
        blinky_chat_service,
        "_knowledge_candidates",
        lambda: [missing_knowledge],
    )

    prompt = blinky_chat_service._build_system_prompt(
        extra_context=None,
        is_diagnosis_mode=True,
    )

    assert "Diagnosis base" in prompt
    assert "BLINKY DIAGNOSTIC KNOWLEDGE PACK" not in prompt


def test_extract_reply_merges_candidate_text_parts():
    result = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"text": "Hardware is detected.\n\n```action\n{"},
                        {"text": '\n  "description": "Refresh LED hardware status",'},
                        {"text": '\n  "endpoint": "/api/local/led/refresh",\n  "payload": {}\n}\n```'},
                    ]
                }
            }
        ]
    }

    reply = _extract_reply(result)

    assert "Hardware is detected." in reply
    assert '"endpoint": "/api/local/led/refresh"' in reply
    assert reply.rstrip().endswith("```")
