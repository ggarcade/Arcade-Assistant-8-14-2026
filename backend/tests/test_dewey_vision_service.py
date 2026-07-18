import json
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import dewey_vision
from backend.services import dewey_vision_service as service


def test_parse_gemini_description_reads_first_text_part():
    response = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"text": "  I can see Pac-Man moving through a maze.  "},
                    ]
                }
            }
        ]
    }

    assert service._parse_gemini_description(response) == "I can see Pac-Man moving through a maze."


def test_parse_gemini_description_reads_scoped_proxy_content():
    response = {
        "content": [
            {"type": "text", "text": "  Scoped vision is online.  "},
        ]
    }

    assert service._parse_gemini_description(response) == "Scoped vision is online."


def test_proxy_payload_preserves_multimodal_and_json_settings():
    payload = service._proxy_payload_from_gemini_request(
        {
            "contents": [
                {
                    "parts": [
                        {"text": "Identify this image."},
                        {
                            "inline_data": {
                                "mime_type": "image/jpeg",
                                "data": "ZmFrZS1pbWFnZQ==",
                            }
                        },
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.0,
                "maxOutputTokens": 8192,
                "responseMimeType": "application/json",
            },
        }
    )

    assert payload["model"] == service.GEMINI_MODEL
    assert payload["temperature"] == 0.0
    assert payload["max_tokens"] == 8192
    assert payload["response_mime_type"] == "application/json"
    assert payload["messages"][0]["content"][1] == {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": "image/jpeg",
            "data": "ZmFrZS1pbWFnZQ==",
        },
    }


def test_parse_reference_identification_reads_required_json_fields():
    result = service._parse_reference_identification(
        json.dumps(
            {
                "detected_game_title": "Pac-Man",
                "platform": "Arcade",
                "likely_media_type": "Arcade - Marquee",
                "condition_style_notes": "Slightly cropped photo with bright yellow lettering.",
                "confidence": "82%",
                "visual_description": "A Pac-Man arcade marquee is visible.",
            }
        )
    )

    assert result == {
        "detected_game_title": "Pac-Man",
        "platform": "Arcade",
        "likely_media_type": "Arcade - Marquee",
        "condition_style_notes": "Slightly cropped photo with bright yellow lettering.",
        "confidence": 0.82,
        "visual_description": "A Pac-Man arcade marquee is visible.",
    }


def test_parse_reference_identification_rejects_invalid_json():
    try:
        service._parse_reference_identification("not json")
    except ValueError as exc:
        assert "not valid JSON" in str(exc)
    else:
        raise AssertionError("invalid reference JSON should fail loudly")


def test_parse_artwork_verification_rejects_outside_candidate_path():
    candidates = [
        {
            "candidate_path": "Nintendo Entertainment System/Box - Front/Super Mario Bros.-01.png",
            "media_type": "Box - Front",
        }
    ]

    try:
        service._parse_artwork_verification(
            json.dumps(
                {
                    "selected_media_type": "Box - Front",
                    "verified_path": "Nintendo Entertainment System/Box - Front/Wrong-01.png",
                    "confidence": 0.92,
                    "reasoning": "The image appears to match.",
                }
            ),
            candidates,
        )
    except ValueError as exc:
        assert "outside the candidate set" in str(exc)
    else:
        raise AssertionError("verification must reject paths Gemini did not receive")


def test_parse_artwork_verification_accepts_complete_payload():
    # WHY(DEWEY-VERIFY-TOKENS-01): a complete, well-formed verification JSON must parse
    # cleanly. On gemini-2.5-pro the 512-token cap truncated this JSON, so
    # _parse_artwork_verification raised "not valid JSON" and Dewey fell back to the
    # "no verified visual match" clarification even on exact catalog hits.
    candidates = [
        {
            "candidate_path": "Nintendo Entertainment System/Box - Front/Super Mario Bros.-01.png",
            "media_type": "Box - Front",
        }
    ]

    result = service._parse_artwork_verification(
        json.dumps(
            {
                "selected_media_type": "Box - Front",
                "verified_path": "Nintendo Entertainment System/Box - Front/Super Mario Bros.-01.png",
                "confidence": 0.95,
                "reasoning": "The box front art matches the normalized NES Super Mario Bros. request.",
            }
        ),
        candidates,
    )

    assert result["verified_path"] == "Nintendo Entertainment System/Box - Front/Super Mario Bros.-01.png"
    assert result["selected_media_type"] == "Box - Front"
    assert result["confidence"] == 0.95
    assert result["reasoning"]


def test_coaching_prompt_distinguishes_visible_and_game_knowledge():
    prompt = service._build_coaching_prompt("Pac-Man", "Arcade")

    assert "live gameplay coach" in prompt
    assert "I can see" in prompt
    assert "In this game" in prompt
    assert "specific, actionable gameplay advice" in prompt
    assert "Pac-Man" in prompt
    assert "Arcade" in prompt


async def test_missing_api_key_deflects_without_capture(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr(service, "HTTPX_AVAILABLE", True)
    monkeypatch.setattr(
        service,
        "capture_game_screen",
        lambda: (_ for _ in ()).throw(AssertionError("capture should not run without an API key")),
    )

    result = await service.describe_screen_result("Pac-Man", "Arcade")

    assert result.source == "deflection"
    assert result.captured_at is None
    assert result.provenance == "vision_unavailable"
    assert "couldn't grab the frame" in result.description


async def test_reference_image_missing_api_key_deflects_without_gemini(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr(service, "HTTPX_AVAILABLE", True)
    monkeypatch.setattr(
        service,
        "_call_gemini_reference_vision",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("Gemini should not run without an API key")),
    )

    result = await service.identify_reference_image_result("ZmFrZS1pbWFnZQ==")

    assert result.source == "deflection"
    assert result.captured_at is None
    assert result.provenance == "vision_unavailable"
    assert "reference image" in result.description


async def test_reference_image_invalid_base64_deflects_without_gemini(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(service, "HTTPX_AVAILABLE", True)
    monkeypatch.setattr(
        service,
        "_call_gemini_reference_vision",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("Gemini should not run for invalid base64")),
    )

    result = await service.identify_reference_image_result("not valid base64!!!")

    assert result.source == "deflection"
    assert result.captured_at is None
    assert result.as_response() == {
        "description": service.DEWEY_REFERENCE_IMAGE_DEFLECTION,
        "source": "deflection",
        "captured_at": None,
        "provenance": "vision_unavailable",
    }


async def test_reference_image_success_returns_identification_and_image(monkeypatch):
    captured = {}
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(service, "HTTPX_AVAILABLE", True)

    async def fake_call(image_base64, mime_type, api_key, **kwargs):
        captured["image_base64"] = image_base64
        captured["mime_type"] = mime_type
        captured["api_key"] = api_key
        captured.update(kwargs)
        return {
            "detected_game_title": "Pac-Man",
            "platform": "Arcade",
            "likely_media_type": "Arcade - Marquee",
            "condition_style_notes": "Clean marquee crop.",
            "confidence": 0.91,
            "visual_description": "A Pac-Man arcade marquee is visible.",
        }

    monkeypatch.setattr(service, "_call_gemini_reference_vision", fake_call)
    monkeypatch.setattr(
        service,
        "capture_game_screen",
        lambda: (_ for _ in ()).throw(AssertionError("reference image path must not capture the live screen")),
    )

    result = await service.identify_reference_image_result(
        "data:image/jpeg;base64,ZmFrZS1pbWFnZQ==",
        game_title="Pac-Man",
        platform="Arcade",
    )
    response = result.as_response()

    assert captured == {
        "image_base64": "ZmFrZS1pbWFnZQ==",
        "mime_type": "image/jpeg",
        "api_key": "test-key",
        "game_title": "Pac-Man",
        "platform": "Arcade",
    }
    assert result.source == "gemini_reference_vision"
    assert result.provenance == "from a user-provided reference image"
    assert response["description"] == "A Pac-Man arcade marquee is visible."
    assert response["reference_image"] == {
        "image_base64": "ZmFrZS1pbWFnZQ==",
        "identification": {
            "detected_game_title": "Pac-Man",
            "platform": "Arcade",
            "likely_media_type": "Arcade - Marquee",
            "condition_style_notes": "Clean marquee crop.",
            "confidence": 0.91,
            "visual_description": "A Pac-Man arcade marquee is visible.",
        },
    }


async def test_call_gemini_reference_vision_requests_json_output(monkeypatch):
    posted = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "detected_game_title": "Pac-Man",
                                            "platform": "Arcade",
                                            "likely_media_type": "Arcade - Marquee",
                                            "condition_style_notes": "Clean marquee crop.",
                                            "confidence": 0.91,
                                            "visual_description": "A Pac-Man arcade marquee is visible.",
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            }

    class FakeAsyncClient:
        def __init__(self, timeout):
            posted["timeout"] = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return None

        async def post(self, url, json, headers):
            posted["url"] = url
            posted["json"] = json
            posted["headers"] = headers
            return FakeResponse()

    monkeypatch.setattr(service.httpx, "AsyncClient", FakeAsyncClient)

    result = await service._call_gemini_reference_vision(
        "ZmFrZS1pbWFnZQ==",
        "image/png",
        "test-key",
        game_title="Pac-Man",
        platform="Arcade",
    )

    generation_config = posted["json"]["generationConfig"]
    assert generation_config["responseMimeType"] == "application/json"
    assert generation_config["maxOutputTokens"] == service.DEWEY_REFERENCE_VISION_MAX_TOKENS
    assert posted["json"]["contents"][0]["parts"][1]["inline_data"] == {
        "mime_type": "image/png",
        "data": "ZmFrZS1pbWFnZQ==",
    }
    assert result["detected_game_title"] == "Pac-Man"


async def test_reference_image_gemini_parse_failure_deflects(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(service, "HTTPX_AVAILABLE", True)

    async def fake_call(*args, **kwargs):
        raise ValueError("Gemini reference identification returned no text")

    monkeypatch.setattr(service, "_call_gemini_reference_vision", fake_call)

    result = await service.identify_reference_image_result("ZmFrZS1pbWFnZQ==")

    assert result.source == "deflection"
    assert result.captured_at is None


async def test_text_artwork_verification_success_returns_verified_path(monkeypatch, tmp_path):
    candidate = (
        tmp_path
        / service.DEWEY_ARTWORK_LIBRARY_ROOT
        / "Nintendo Entertainment System"
        / "Box - Front"
        / "Super Mario Bros.-01.png"
    )
    candidate.parent.mkdir(parents=True)
    candidate.write_bytes(b"fake-png")
    relative_path = "Nintendo Entertainment System/Box - Front/Super Mario Bros.-01.png"
    captured = {}

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(service, "HTTPX_AVAILABLE", True)
    monkeypatch.setattr(service, "get_drive_root_or_none", lambda: str(tmp_path))

    async def fake_call(**kwargs):
        captured.update(kwargs)
        return {
            "selected_media_type": "Box - Front",
            "verified_path": relative_path,
            "confidence": 0.91,
            "reasoning": "The box art matches the normalized NES request.",
        }

    monkeypatch.setattr(service, "_call_gemini_text_artwork_verification", fake_call)

    result = await service.verify_artwork_request_candidates(
        user_request="show me Super Mario Bros",
        game_title="Super Mario Bros.",
        platform="Nintendo Entertainment System",
        media_type="Box - Front",
        candidate_paths=[relative_path],
    )

    assert result["verified_path"] == relative_path
    assert result["confidence"] == 0.91
    assert captured["game_title"] == "Super Mario Bros."
    assert captured["platform"] == "Nintendo Entertainment System"
    assert captured["candidates"][0]["candidate_path"] == relative_path


async def test_text_artwork_verification_missing_api_key_no_match(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr(service, "HTTPX_AVAILABLE", True)
    monkeypatch.setattr(
        service,
        "_call_gemini_text_artwork_verification",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("Gemini should not run without an API key")),
    )

    result = await service.verify_artwork_request_candidates(
        user_request="show me Super Mario Bros",
        game_title="Super Mario Bros.",
        platform="Nintendo Entertainment System",
        media_type="Box - Front",
        candidate_paths=["Nintendo Entertainment System/Box - Front/Super Mario Bros.-01.png"],
    )

    assert result["verified_path"] is None
    assert result["confidence"] == 0.0
    assert "scoped Gemini proxy authentication" in result["reasoning"]


async def test_text_artwork_verification_no_candidates_no_match(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(service, "HTTPX_AVAILABLE", True)
    monkeypatch.setattr(service, "get_drive_root_or_none", lambda: str(tmp_path))
    monkeypatch.setattr(
        service,
        "_call_gemini_text_artwork_verification",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("Gemini should not run without candidates")),
    )

    result = await service.verify_artwork_request_candidates(
        user_request="show me Super Mario Bros",
        game_title="Super Mario Bros.",
        platform="Nintendo Entertainment System",
        media_type="Box - Front",
        candidate_paths=["missing.png"],
    )

    assert result["verified_path"] is None
    assert result["confidence"] == 0.0
    assert "No local candidate images" in result["reasoning"]


async def test_capture_failure_deflects(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(service, "HTTPX_AVAILABLE", True)
    monkeypatch.setattr(service, "capture_game_screen", lambda: None)

    result = await service.describe_screen_result("Pac-Man", "Arcade")

    assert result.source == "deflection"
    assert result.captured_at is None


async def test_success_deletes_ephemeral_screenshot(monkeypatch, tmp_path):
    screenshot = tmp_path / "frame.png"
    screenshot.write_bytes(b"fake-png")
    captured_options = {}
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(service, "HTTPX_AVAILABLE", True)
    monkeypatch.setattr(service, "capture_game_screen", lambda: screenshot)

    async def fake_call(image_path, game_title, platform, api_key, **kwargs):
        assert image_path == screenshot
        assert game_title == "Pac-Man"
        assert platform == "Arcade"
        assert api_key == "test-key"
        captured_options.update(kwargs)
        return "I can see a bright maze and a score at the top."

    monkeypatch.setattr(service, "_call_gemini_vision", fake_call)

    result = await service.describe_screen_result("Pac-Man", "Arcade")

    assert result.source == "gemini_vision"
    assert result.provenance == "from a live look just now"
    assert result.captured_at
    assert not screenshot.exists()
    assert captured_options == {
        "prompt_builder": service._build_historian_prompt,
        "max_tokens": service.DEWEY_VISION_MAX_TOKENS,
        "temperature": service.DEWEY_VISION_TEMPERATURE,
    }


async def test_coach_describe_screen_uses_coaching_options_and_deletes_capture(monkeypatch, tmp_path):
    screenshot = tmp_path / "coach-frame.png"
    screenshot.write_bytes(b"fake-png")
    captured_options = {}
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(service, "HTTPX_AVAILABLE", True)
    monkeypatch.setattr(service, "capture_game_screen", lambda: screenshot)

    async def fake_call(image_path, game_title, platform, api_key, **kwargs):
        assert image_path == screenshot
        assert game_title == "Pac-Man"
        assert platform == "Arcade"
        assert api_key == "test-key"
        captured_options.update(kwargs)
        return "I can see the maze is crowded, so take the lower lane and save the tunnel."

    monkeypatch.setattr(service, "_call_gemini_vision", fake_call)

    result = await service.coach_describe_screen_result("Pac-Man", "Arcade")

    assert result.source == "gemini_vision"
    assert result.provenance == "from a coaching look at your screen just now"
    assert "lower lane" in result.description
    assert result.captured_at
    assert not screenshot.exists()
    assert captured_options == {
        "prompt_builder": service._build_coaching_prompt,
        "max_tokens": service.DEWEY_COACHING_MAX_TOKENS,
        "temperature": service.DEWEY_COACHING_TEMPERATURE,
    }


def _vision_client(drive_root=None):
    app = FastAPI()
    if drive_root is not None:
        app.state.drive_root = drive_root
    app.include_router(dewey_vision.router)
    return TestClient(app)


def test_look_endpoint_uses_explicit_payload(monkeypatch):
    captured = {}

    async def fake_describe(game_title, platform):
        captured["game_title"] = game_title
        captured["platform"] = platform
        return service.DeweyVisionResult(
            description="I can see Pac-Man in a maze.",
            source="gemini_vision",
            captured_at="2026-06-13T14:30:00Z",
            provenance="from a live look just now",
        )

    monkeypatch.setattr(dewey_vision, "describe_screen_result", fake_describe)

    response = _vision_client().post(
        "/api/local/dewey/look",
        headers={"x-scope": "state"},
        json={"game_title": "Pac-Man", "platform": "Arcade"},
    )

    assert response.status_code == 200
    assert captured == {"game_title": "Pac-Man", "platform": "Arcade"}
    assert response.json()["source"] == "gemini_vision"


def test_look_endpoint_uses_runtime_context_when_payload_is_empty(monkeypatch, tmp_path):
    captured = {}
    state_path = tmp_path / ".aa" / "state" / "runtime_state.json"
    state_path.parent.mkdir(parents=True)
    state_path.write_text(
        json.dumps(
            {
                "mode": "in_game",
                "game_title": "Galaga",
                "system_id": "Arcade",
                "last_updated": datetime.now(timezone.utc).isoformat(),
            }
        ),
        encoding="utf-8",
    )

    async def fake_describe(game_title, platform):
        captured["game_title"] = game_title
        captured["platform"] = platform
        return service.DeweyVisionResult(
            description="I can see a shooter stage.",
            source="gemini_vision",
            captured_at="2026-06-13T14:30:00Z",
            provenance="from a live look just now",
        )

    monkeypatch.setattr(dewey_vision, "describe_screen_result", fake_describe)

    response = _vision_client(tmp_path).post(
        "/api/local/dewey/look",
        headers={"x-scope": "state"},
        json={},
    )

    assert response.status_code == 200
    assert captured == {"game_title": "Galaga", "platform": "Arcade"}


def test_look_endpoint_returns_deflection_shape(monkeypatch):
    async def fake_describe(game_title, platform):
        return service.DeweyVisionResult(
            description=service.DEWEY_VISION_DEFLECTION,
            source="deflection",
            captured_at=None,
            provenance="vision_unavailable",
        )

    monkeypatch.setattr(dewey_vision, "describe_screen_result", fake_describe)

    response = _vision_client().post(
        "/api/local/dewey/look",
        headers={"x-scope": "state"},
        json={"game_title": "Pac-Man"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "description": service.DEWEY_VISION_DEFLECTION,
        "source": "deflection",
        "captured_at": None,
        "provenance": "vision_unavailable",
    }


def test_look_endpoint_uses_reference_image_when_provided(monkeypatch):
    captured = {}

    async def fake_identify(reference_image_base64, game_title, platform):
        captured["reference_image_base64"] = reference_image_base64
        captured["game_title"] = game_title
        captured["platform"] = platform
        return service.DeweyReferenceImageResult(
            description="A Pac-Man arcade marquee is visible.",
            source="gemini_reference_vision",
            captured_at="2026-06-20T14:30:00Z",
            provenance="from a user-provided reference image",
            image_base64=reference_image_base64,
            identification={
                "detected_game_title": "Pac-Man",
                "platform": "Arcade",
                "likely_media_type": "Arcade - Marquee",
                "condition_style_notes": "Clean marquee crop.",
                "confidence": 0.91,
                "visual_description": "A Pac-Man arcade marquee is visible.",
            },
        )

    async def fail_describe(*args, **kwargs):
        raise AssertionError("reference image request should not use live capture")

    monkeypatch.setattr(dewey_vision, "identify_reference_image_result", fake_identify)
    monkeypatch.setattr(dewey_vision, "describe_screen_result", fail_describe)

    response = _vision_client().post(
        "/api/local/dewey/look",
        headers={"x-scope": "state"},
        json={
            "game_title": "Pac-Man",
            "platform": "Arcade",
            "reference_image_base64": "  ZmFrZS1pbWFnZQ==  ",
        },
    )

    assert response.status_code == 200
    assert captured == {
        "reference_image_base64": "ZmFrZS1pbWFnZQ==",
        "game_title": "Pac-Man",
        "platform": "Arcade",
    }
    assert response.json()["reference_image"]["identification"]["detected_game_title"] == "Pac-Man"


def test_look_endpoint_blank_reference_image_uses_live_capture_path(monkeypatch):
    captured = {}

    async def fake_describe(game_title, platform):
        captured["game_title"] = game_title
        captured["platform"] = platform
        return service.DeweyVisionResult(
            description="I can see Pac-Man in a maze.",
            source="gemini_vision",
            captured_at="2026-06-13T14:30:00Z",
            provenance="from a live look just now",
        )

    async def fail_identify(*args, **kwargs):
        raise AssertionError("blank reference image should not use reference-photo path")

    monkeypatch.setattr(dewey_vision, "describe_screen_result", fake_describe)
    monkeypatch.setattr(dewey_vision, "identify_reference_image_result", fail_identify)

    response = _vision_client().post(
        "/api/local/dewey/look",
        headers={"x-scope": "state"},
        json={
            "game_title": "Pac-Man",
            "platform": "Arcade",
            "reference_image_base64": "   ",
        },
    )

    assert response.status_code == 200
    assert captured == {"game_title": "Pac-Man", "platform": "Arcade"}
    assert response.json()["source"] == "gemini_vision"
