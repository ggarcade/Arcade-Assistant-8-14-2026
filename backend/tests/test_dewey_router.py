import json
import logging
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.routers import dewey, dewey_chat
from backend.services.dewey.service import ProfileData
from backend.services.dewey_vision_service import DeweyVisionResult
from backend.services import dewey_intent_classifier as classifier
from backend.services.tendency_service import TendencyService


class _FakeDeweyService:
    def __init__(self, profile=None):
        self.profile = profile
        self.created = []

    def get_profile(self, user_id):
        if self.profile is None:
            return None
        return self.profile

    def create_profile(self, payload):
        self.created.append(payload)
        return ProfileData(
            user_id=payload.user_id,
            display_name=payload.display_name or payload.user_id.title(),
            preferences=payload.preferences,
        )

    def update_profile(self, user_id, payload):
        return ProfileData(user_id=user_id, display_name=payload.display_name or user_id.title())


def _dewey_client(service=None, drive_root=None) -> TestClient:
    app = FastAPI()
    if drive_root is not None:
        app.state.drive_root = drive_root
    app.include_router(dewey.router)
    if service is not None:
        app.dependency_overrides[dewey.get_dewey_service] = lambda: service
    return TestClient(app)


def _dewey_chat_client(drive_root=None) -> TestClient:
    app = FastAPI()
    if drive_root is not None:
        app.state.drive_root = drive_root
    app.include_router(dewey_chat.router)
    return TestClient(app)


def _done_payload(response):
    done_events = [chunk for chunk in response.text.split("\n\n") if '"done": true' in chunk]
    assert done_events
    return json.loads(done_events[-1].removeprefix("data: ").strip())


def _stream_delta_text(response):
    deltas = []
    for chunk in response.text.split("\n\n"):
        if not chunk.startswith("data: "):
            continue
        payload = json.loads(chunk.removeprefix("data: ").strip())
        deltas.append(str(payload.get("delta") or ""))
    return "".join(deltas)


def _verified_media_grounding_for_test(
    media_request,
    *,
    verified_path: str,
    media_type: str,
    title: str,
    platform: str,
):
    normalized_request = dict(media_request or {})
    normalized_request.update(
        {
            "game_title": title,
            "platform": platform,
            "platformHint": platform,
            "media_type": media_type,
            "mediaType": media_type,
        }
    )
    gallery_item = dewey_chat._media_item_from_dewey_path(
        verified_path,
        title,
        platform,
        media_type,
    )
    verification = {
        "selected_media_type": media_type,
        "verified_path": verified_path,
        "confidence": 0.93,
        "reasoning": "Synthetic verifier fixture matched the requested media.",
    }
    return {
        "media_request": normalized_request,
        "gallery_images": [gallery_item["url"]],
        "gallery_media": [gallery_item],
        "media_evidence": dewey_chat._verified_reference_media_evidence(
            media_request=normalized_request,
            verified_path=verified_path,
            verified_media_type=media_type,
            platform=platform,
        ),
        "media_verification": verification,
        "llm_media_request": {
            "status": "verified",
            "source": "text_media_request",
            "title": title,
            "platform": platform,
            "canonical_platform": platform,
            "media_type": media_type,
            "verification": verification,
        },
    }


def _write_runtime_state(drive_root, payload):
    path = drive_root / ".aa" / "state" / "runtime_state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _star_wars_media_evidence():
    return {
        "found": True,
        "status": "ok",
        "source": "launchbox-xml",
        "game": {
            "title": "Star Wars",
            "platform": "Arcade MAME",
            "year": "1983",
            "developer": "Midway",
            "publisher": "Atari",
        },
        "requested_media_type": "Arcade - Cabinet",
        "requested_media_found": True,
        "local_alternate_used": False,
        "primary_media": {
            "kind": "image",
            "type": "Cabinet",
            "folder": "Arcade - Cabinet",
            "source": "local",
            "platform": "Arcade",
        },
    }


def _star_wars_missing_primary_media_evidence():
    evidence = _star_wars_media_evidence()
    evidence["requested_media_type"] = "Arcade - Control Panel"
    evidence["requested_media_found"] = False
    evidence["primary_media"] = None
    return evidence


def _star_wars_alternate_media_evidence():
    evidence = _star_wars_media_evidence()
    evidence["requested_media_type"] = "Arcade - Control Panel"
    evidence["requested_media_found"] = False
    evidence["local_alternate_used"] = True
    evidence["primary_media"] = {
        "kind": "image",
        "type": "Screenshot",
        "folder": "Arcade - Screenshot",
        "source": "local",
        "platform": "Arcade",
    }
    return evidence


def _primal_rage_missing_media_fallback_evidence():
    return {
        "found": False,
        "status": "not_found",
        "media_status": "not_found",
        "attempted_title": "Primal Rage",
        "fallback_action": "wright_search",
        "game": {
            "title": "Primal Rage",
            "platform": "Arcade",
        },
    }


def test_profile_route_returns_profile_from_service():
    service = _FakeDeweyService(ProfileData(user_id="sam", display_name="Sam"))

    response = _dewey_client(service).get("/api/local/dewey/profiles/sam")

    assert response.status_code == 200
    assert response.json()["display_name"] == "Sam"


def test_profile_route_returns_404_when_service_has_no_profile():
    response = _dewey_client(_FakeDeweyService(None)).get("/api/local/dewey/profiles/missing")

    assert response.status_code == 404


def test_profile_create_route_rate_limits_repeated_user():
    dewey.CREATE_LIMITER._hits.clear()
    client = _dewey_client(_FakeDeweyService())

    for _ in range(5):
        response = client.post(
            "/api/local/dewey/profiles",
            json={"user_id": "sam", "display_name": "Sam"},
        )
        assert response.status_code == 201

    limited = client.post(
        "/api/local/dewey/profiles",
        json={"user_id": "sam", "display_name": "Sam"},
    )

    assert limited.status_code == 429


def test_trivia_questions_filter_by_category_and_difficulty(monkeypatch):
    monkeypatch.setattr(
        dewey,
        "load_trivia_database",
        lambda: [
            {"id": "1", "category": ["arcade"], "difficulty": "easy"},
            {"id": "2", "category": ["console"], "difficulty": "hard"},
        ],
    )

    response = _dewey_client().get(
        "/api/local/dewey/trivia/questions?category=arcade&difficulty=easy&limit=5"
    )

    assert response.status_code == 200
    assert response.json()["questions"] == [{"id": "1", "category": ["arcade"], "difficulty": "easy"}]


def test_trivia_stats_write_guards_run_before_tendency_service(monkeypatch):
    def fail_if_resolved():
        raise AssertionError("tendency service should not resolve before write guards")

    monkeypatch.setattr(dewey, "get_tendency_service", fail_if_resolved)
    client = _dewey_client()
    payload = {
        "profile_id": "dad",
        "session_data": {"questions_answered": 10, "correct_answers": 7, "score": 1400},
    }

    missing_scope = client.post("/api/local/dewey/trivia/save-stats", json=payload)
    voice = client.post(
        "/api/local/dewey/trivia/save-stats",
        headers={"x-scope": "state", "x-turn-mode": "voice"},
        json=payload,
    )

    assert missing_scope.status_code == 400
    assert "x-scope" in missing_scope.json()["detail"]
    assert voice.status_code == 403
    assert "Voice mode cannot perform" in voice.json()["detail"]


def test_trivia_stats_use_one_canonical_transaction_and_preserve_contract(monkeypatch, tmp_path):
    profiles_root = tmp_path / "Arcade Assistant" / "profiles"
    profile_dir = profiles_root / "dad"
    profile_dir.mkdir(parents=True)
    tendency_path = profile_dir / "tendencies.json"
    tendency_path.write_text(
        json.dumps({
            "profile_id": "dad",
            "core": {"display_name": "Dad", "initials": "DAD"},
            "preferences": {"favorite_genres": ["Fighting"]},
            "stats": {"total_sessions": 12},
            "recent": {"last_10_games": [{"game_id": "galaga"}]},
            "panels": {
                "controller_chuck": {"preferred_layout": "six-button"},
                "dewey": {"favorite_topic": "arcade history"},
            },
            "dewey": {
                "tournament_history": [{"name": "Family Night"}],
                "trivia_stats": {
                    "preferred_category": "console",
                    "preferred_difficulty": "easy",
                    "lifetime": {
                        "total_questions": 5,
                        "total_correct": 3,
                        "best_score": 500,
                        "best_streak": 2,
                    },
                    "recent_sessions": [],
                },
            },
            "legacy": {"kept_note": "preserve me"},
            "meta": {"version": 1, "storage_revision": 7, "created_at": "2026-07-01T00:00:00Z"},
        }),
        encoding="utf-8",
    )
    service = TendencyService(profiles_root)
    monkeypatch.setattr(dewey, "get_tendency_service", lambda: service)
    monkeypatch.setattr(
        dewey,
        "load_tendencies",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("legacy Dewey reader used")),
    )
    monkeypatch.setattr(
        dewey,
        "save_tendencies",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("legacy Dewey writer used")),
    )
    client = _dewey_client()
    headers = {"x-scope": "state", "x-turn-mode": "chat", "x-device-id": "cabinet-1"}

    saved = client.post(
        "/api/local/dewey/trivia/save-stats",
        headers=headers,
        json={
            "profile_id": "dad",
            "session_data": {
                "category": "arcade",
                "difficulty": "hard",
                "questions_answered": 10,
                "correct_answers": 8,
                "score": 1800,
                "best_streak": 4,
            },
        },
    )

    assert saved.status_code == 200
    assert saved.json()["success"] is True
    assert saved.json()["profile_id"] == "dad"
    assert saved.json()["device_id"] == "cabinet-1"
    assert saved.json()["updated_stats"]["lifetime"] == {
        "total_questions": 15,
        "total_correct": 11,
        "best_score": 1800,
        "best_streak": 4,
    }

    canonical = json.loads(tendency_path.read_text(encoding="utf-8"))
    assert canonical["meta"]["version"] == 2
    assert canonical["meta"]["storage_revision"] == 8
    assert canonical["meta"]["created_at"] == "2026-07-01T00:00:00Z"
    assert "dewey" not in canonical
    assert canonical["core"]["display_name"] == "Dad"
    assert canonical["preferences"]["favorite_genres"] == ["Fighting"]
    assert canonical["stats"]["total_sessions"] == 12
    assert canonical["recent"]["last_10_games"] == [{"game_id": "galaga"}]
    assert canonical["panels"]["dewey"]["tournament_history"] == [{"name": "Family Night"}]
    assert canonical["panels"]["dewey"]["favorite_topic"] == "arcade history"
    assert canonical["panels"]["dewey"]["trivia_stats"] == saved.json()["updated_stats"]
    assert canonical["panels"]["controller_chuck"]["preferred_layout"] == "six-button"
    assert canonical["legacy"]["kept_note"] == "preserve me"

    loaded = client.get("/api/local/dewey/trivia/stats/dad")
    assert loaded.status_code == 200
    assert loaded.json() == {"profile_id": "dad", "stats": saved.json()["updated_stats"]}


def test_trivia_stats_get_does_not_create_missing_profile(monkeypatch, tmp_path):
    profiles_root = tmp_path / "Arcade Assistant" / "profiles"
    service = TendencyService(profiles_root)
    monkeypatch.setattr(dewey, "get_tendency_service", lambda: service)

    response = _dewey_client().get("/api/local/dewey/trivia/stats/dad")

    assert response.status_code == 200
    assert response.json() == {"profile_id": "dad", "stats": dewey._default_trivia_stats()}
    assert not (profiles_root / "dad" / "tendencies.json").exists()


def test_trivia_stats_rejects_stored_profile_collision_before_migration(monkeypatch, tmp_path):
    profiles_root = tmp_path / "Arcade Assistant" / "profiles"
    tendency_path = profiles_root / "ab" / "tendencies.json"
    tendency_path.parent.mkdir(parents=True)
    original = {
        "profile_id": "a!b",
        "panels": {"dewey": {"trivia_stats": {"lifetime": {}}}},
        "meta": {"version": 1, "storage_revision": 3},
    }
    tendency_path.write_text(json.dumps(original), encoding="utf-8")
    service = TendencyService(profiles_root)
    monkeypatch.setattr(dewey, "get_tendency_service", lambda: service)

    response = _dewey_client().get("/api/local/dewey/trivia/stats/ab")

    assert response.status_code == 409
    assert "belongs to 'a!b'" in response.json()["detail"]
    assert json.loads(tendency_path.read_text(encoding="utf-8")) == original


def test_trivia_stats_reject_profile_escape_without_writing(monkeypatch, tmp_path):
    profiles_root = tmp_path / "Arcade Assistant" / "profiles"
    service = TendencyService(profiles_root)
    monkeypatch.setattr(dewey, "get_tendency_service", lambda: service)
    client = _dewey_client()

    response = client.post(
        "/api/local/dewey/trivia/save-stats",
        headers={"x-scope": "state", "x-turn-mode": "chat"},
        json={"profile_id": "../outside", "session_data": {}},
    )

    assert response.status_code == 400
    assert not (tmp_path / "Arcade Assistant" / "outside" / "tendencies.json").exists()


def test_handoff_rejects_traversal_target_without_file_escape(tmp_path):
    client = _dewey_client(drive_root=tmp_path)

    response = client.post(
        "/api/local/dewey/handoff",
        headers={"x-scope": "state"},
        json={
            "target": "../outside",
            "summary": "Send this outside.",
            "timestamp": "2026-06-12T09:00:00Z",
        },
    )

    assert response.status_code == 400
    assert not (tmp_path / "outside" / "handoff.json").exists()


def test_handoff_valid_target_writes_compatible_payload(tmp_path):
    client = _dewey_client(drive_root=tmp_path)

    response = client.post(
        "/api/local/dewey/handoff",
        headers={"x-scope": "state"},
        json={
            "target": "launchbox",
            "summary": "Find Robotron.",
            "timestamp": "2026-06-12T09:00:00Z",
            "topic": "Robotron",
            "active_subject": {"title": "Robotron: 2084"},
            "handoff": {"target": "launchbox"},
        },
    )

    assert response.status_code == 200
    handoff_file = tmp_path / "handoff" / "launchbox" / "handoff.json"
    assert handoff_file.exists()
    payload = json.loads(handoff_file.read_text(encoding="utf-8"))
    assert payload == {
        "target": "launchbox",
        "summary": "Find Robotron.",
        "timestamp": "2026-06-12T09:00:00Z",
        "topic": "Robotron",
        "active_subject": {"title": "Robotron: 2084"},
        "handoff": {"target": "launchbox"},
    }


def test_controller_chuck_handoff_round_trip_preserves_summary_and_context(tmp_path):
    client = _dewey_client(drive_root=tmp_path)
    summary = "Map player one for Robotron without changing console controls."
    context = {
        "target": "controller_chuck",
        "lanes": ["mame", "mame_gamepad"],
        "cabinet": {"players": 2},
    }

    written = client.post(
        "/api/local/dewey/handoff",
        headers={"x-scope": "state"},
        json={
            "target": "controller_chuck",
            "summary": summary,
            "timestamp": "2026-07-19T12:00:00Z",
            "topic": "Robotron controls",
            "active_subject": {"title": "Robotron: 2084", "platform": "Arcade"},
            "handoff": context,
        },
    )
    fetched = client.get("/api/local/dewey/handoff/controller_chuck")

    assert written.status_code == 200
    assert fetched.status_code == 200
    payload = fetched.json()["handoff"]
    assert payload["summary"] == summary
    assert payload["handoff"] == context


def test_handoff_requires_state_scope(tmp_path):
    client = _dewey_client(drive_root=tmp_path)

    response = client.post(
        "/api/local/dewey/handoff",
        json={
            "target": "launchbox",
            "summary": "Find Robotron.",
            "timestamp": "2026-06-12T09:00:00Z",
        },
    )

    assert response.status_code == 400
    assert "x-scope" in response.json()["detail"]


def test_chat_route_appends_player_context(monkeypatch):
    captured = {}

    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(
        dewey_chat,
        "_build_player_context_for_prompt",
        lambda request, user_name: "Player: Sam (profile_id: sam)",
    )

    def fake_call(messages, tools):
        captured["messages"] = messages
        return "Hello from Dewey."

    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", fake_call)

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "hello", "user_name": "Sam"},
    )

    assert response.status_code == 200
    system_prompt = captured["messages"][0]["content"]
    assert "--- PLAYER CONTEXT ---" in system_prompt
    assert "Player: Sam (profile_id: sam)" in system_prompt
    assert _done_payload(response)["done"] is True


def test_chat_route_streams_with_subject_lifecycle_info_logging(monkeypatch):
    previous_level = dewey_chat.logger.level
    dewey_chat.logger.setLevel(logging.INFO)

    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    async def no_context(*args, **kwargs):
        return ""

    monkeypatch.setattr(dewey_chat, "_build_knowledge_context_for_prompt", no_context)
    monkeypatch.setattr(dewey_chat, "_build_extra_context_for_verdict", no_context)
    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", lambda messages, tools: "Hello from Dewey.")

    try:
        response = _dewey_chat_client().post(
            "/api/local/dewey/chat",
            headers={"x-scope": "state"},
            json={"message": "hello", "user_name": "Sam"},
        )
    finally:
        dewey_chat.logger.setLevel(previous_level)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert 'data: {"delta": "Hello from Dewey."}' in response.text
    assert _done_payload(response)["done"] is True


def test_chat_route_appends_fresh_runtime_truth_context(monkeypatch, tmp_path):
    captured = {}
    now = datetime.now(timezone.utc)
    _write_runtime_state(
        tmp_path,
        {
            "mode": "in_game",
            "game_title": "F-Zero GX",
            "system_id": "Nintendo GameCube",
            "last_updated": now.isoformat(),
        },
    )

    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    def fake_call(messages, tools):
        captured["system_prompt"] = messages[0]["content"]
        return "You are currently playing F-Zero GX."

    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", fake_call)

    response = _dewey_chat_client(tmp_path).post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "What game am I playing?", "user_name": "Greg"},
    )

    assert response.status_code == 200
    assert "CABINET RUNTIME TRUTH" in captured["system_prompt"]
    assert "Cabinet runtime truth: the player is currently in-game: F-Zero GX (Nintendo GameCube)." in captured["system_prompt"]
    assert (
        'If the player asks what game they are playing, what is running, or refers to "this game", '
        "answer from this runtime truth."
    ) in captured["system_prompt"]


def test_chat_route_omits_stale_runtime_truth_context(monkeypatch, tmp_path):
    captured = {}
    _write_runtime_state(
        tmp_path,
        {
            "mode": "in_game",
            "game_title": "F-Zero GX",
            "system_id": "Nintendo GameCube",
            "last_updated": (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat(),
        },
    )

    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    def fake_call(messages, tools):
        captured["system_prompt"] = messages[0]["content"]
        return "I do not have fresh runtime truth."

    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", fake_call)

    response = _dewey_chat_client(tmp_path).post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "What game am I playing?", "user_name": "Greg"},
    )

    assert response.status_code == 200
    assert "CABINET RUNTIME TRUTH" not in captured["system_prompt"]
    assert "answer from this runtime truth" not in captured["system_prompt"]


def test_chat_route_appends_dewey_library_knowledge_context(monkeypatch):
    captured = {}
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    class FakeRetriever:
        def retrieve_context(self, **kwargs):
            captured["retriever_kwargs"] = kwargs
            return "\n\n=== DEWEY LIBRARY KNOWLEDGE ===\nGAME 1: Galaga\n=== END DEWEY LIBRARY KNOWLEDGE ===\n"

    monkeypatch.setattr(dewey_chat, "_get_knowledge_retriever", lambda request: FakeRetriever())

    def fake_call(messages, tools):
        captured["system_prompt"] = messages[0]["content"]
        return "Galaga is grounded from the local catalog."

    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", fake_call)

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Tell me about Galaga.", "user_name": "Greg"},
    )

    assert response.status_code == 200
    assert "DEWEY LIBRARY KNOWLEDGE" in captured["system_prompt"]
    assert captured["retriever_kwargs"]["user_message"] == "Tell me about Galaga."


def test_chat_route_appends_collection_awareness_for_open_collection_question(monkeypatch):
    captured = {}
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    class FakeRetriever:
        def retrieve_context(self, **kwargs):
            return "\n\n=== DEWEY COLLECTION AWARENESS ===\nLocal catalog total games: 24702\n=== END DEWEY COLLECTION AWARENESS ===\n"

    monkeypatch.setattr(dewey_chat, "_get_knowledge_retriever", lambda request: FakeRetriever())

    def fake_call(messages, tools):
        captured["system_prompt"] = messages[0]["content"]
        return "The local catalog has 24,702 games."

    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", fake_call)

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "How many games do you have?", "user_name": "Greg"},
    )

    assert response.status_code == 200
    assert "DEWEY COLLECTION AWARENESS" in captured["system_prompt"]


def test_chat_route_missing_drive_root_does_not_use_runtime_truth_fallback(monkeypatch):
    captured = {}
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    def fail_if_called(drive_root):
        raise AssertionError("RUNTIME-1 Dewey context must not use fallback runtime roots")

    def fake_call(messages, tools):
        captured["system_prompt"] = messages[0]["content"]
        return "Hello from Dewey."

    monkeypatch.setattr(dewey_chat, "get_fresh_runtime_game", fail_if_called)
    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", fake_call)

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "What game am I playing?", "user_name": "Greg"},
    )

    assert response.status_code == 200
    assert "CABINET RUNTIME TRUTH" not in captured["system_prompt"]
    assert "answer from this runtime truth" not in captured["system_prompt"]


def test_chat_route_uses_deterministic_classifier_target(monkeypatch):
    captured = {}
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    def fake_call(messages, tools):
        captured["system_prompt"] = messages[0]["content"]
        return "Chuck can take the controls from here."

    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", fake_call)

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Chuck, my joystick buttons are mapped wrong.", "user_name": "Greg"},
    )

    assert response.status_code == 200
    assert _done_payload(response)["target_gem"] == "controller_chuck"
    assert "DEWEY ROUTING DECISION" in captured["system_prompt"]
    assert "target_gem=controller_chuck" in captured["system_prompt"]


def test_chat_validates_llm_route_tag_only_for_open_chat(monkeypatch):
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")
    monkeypatch.setattr(
        dewey_chat,
        "_call_gemini_with_tools",
        lambda messages, tools: "LED Blinky should handle that. [ROUTE: led_blinky]",
    )

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Hello Dewey.", "user_name": "Greg"},
    )

    assert response.status_code == 200
    assert "[ROUTE:" not in response.text
    assert _done_payload(response)["target_gem"] == "led_blinky"


def test_chat_drops_invalid_llm_route_tag(monkeypatch):
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")
    monkeypatch.setattr(
        dewey_chat,
        "_call_gemini_with_tools",
        lambda messages, tools: "That one stays with Dewey. [ROUTE: unknown_specialist]",
    )

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Hello Dewey.", "user_name": "Greg"},
    )

    payload = _done_payload(response)
    assert response.status_code == 200
    assert "[ROUTE:" not in response.text
    assert "target_gem" not in payload


def test_chat_sam_route_is_emitted_as_renderable_chip(monkeypatch):
    captured = {}
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    def fake_call(messages, tools):
        captured["system_prompt"] = messages[0]["content"]
        return "Scorekeeper Sam is the right specialist for high scores."

    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", fake_call)

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Ask Sam for the high score leaderboard.", "user_name": "Greg"},
    )

    assert response.status_code == 200
    assert _done_payload(response)["target_gem"] == "sam"
    assert "target_gem=sam" in captured["system_prompt"]
    assert "cannot render that specialist chip yet" not in captured["system_prompt"]


def test_chat_media_request_resolves_gallery_before_model(monkeypatch):
    captured = {}
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    async def fake_text_grounding(media_request, user_message):
        captured["verified_media_request"] = media_request
        captured["verified_user_message"] = user_message
        verified_path = "Arcade MAME/Arcade - Cabinet/Robotron-01.png"
        media_type = "Arcade - Cabinet"
        return {
            "media_request": media_request,
            "gallery_images": ["http://127.0.0.1:8787/api/launchbox/image/Arcade%20MAME/Arcade%20-%20Cabinet/Robotron-01.png"],
            "gallery_media": [
                {
                    "kind": "image",
                    "type": media_type,
                    "mediaType": media_type,
                    "folder": media_type,
                    "title": "Robotron",
                    "gameTitle": "Robotron",
                    "platform": "Arcade MAME",
                    "path": verified_path,
                    "url": "http://127.0.0.1:8787/api/launchbox/image/Arcade%20MAME/Arcade%20-%20Cabinet/Robotron-01.png",
                    "source": "local",
                }
            ],
            "media_evidence": dewey_chat._verified_reference_media_evidence(
                media_request=media_request,
                verified_path=verified_path,
                verified_media_type=media_type,
                platform="Arcade MAME",
            ),
            "media_verification": {
                "selected_media_type": media_type,
                "verified_path": verified_path,
                "confidence": 0.92,
                "reasoning": "The cabinet image matches Robotron.",
            },
            "llm_media_request": {
                "status": "verified",
                "source": "text_media_request",
                "title": "Robotron",
                "media_type": media_type,
            },
        }

    monkeypatch.setattr(dewey_chat, "_build_text_media_verification_grounding", fake_text_grounding)

    def fake_call(messages, tools):
        captured["system_prompt"] = messages[0]["content"]
        return "Robotron's Williams upright has that hard-edged early-eighties cabinet presence."

    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", fake_call)

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Can you show me pictures of a Robotron cabinet?", "user_name": "Greg"},
    )

    payload = _done_payload(response)
    assert response.status_code == 200
    assert "GROUNDED MEDIA CONTEXT" in captured["system_prompt"]
    assert "status: ok" in captured["system_prompt"]
    assert "text media verification: verified" in captured["system_prompt"]
    assert "Robotron's Williams upright" in response.text
    assert "I found local" not in response.text
    assert payload["gallery_images"]
    assert payload["llm_media_request"]["source"] == "text_media_request"
    assert captured["verified_user_message"] == "Can you show me pictures of a Robotron cabinet?"


def test_chat_media_hit_with_empty_model_reply_narrates_not_caption(monkeypatch):
    # WHY(DEWEY-NARRATE-VOICE-01): on a media HIT where the model returns no prose, the
    # streamed reply must be a real narration (so the frozen frontend voices it via TTS),
    # never the terse "I found local ..." archive caption.
    captured = {}
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    async def fake_text_grounding(media_request, user_message):
        media_type = media_request.get("media_type") or "Box - Front"
        verified_path = "Nintendo Entertainment System/Box - Front/Super Mario Bros.-01.png"
        url = (
            "http://127.0.0.1:8787/api/launchbox/image/"
            "Nintendo%20Entertainment%20System/Box%20-%20Front/Super%20Mario%20Bros.-01.png"
        )
        return {
            "media_request": media_request,
            "gallery_images": [url],
            "gallery_media": [
                {
                    "kind": "image",
                    "type": media_type,
                    "mediaType": media_type,
                    "folder": media_type,
                    "title": "Super Mario Bros.",
                    "gameTitle": "Super Mario Bros.",
                    "platform": "Nintendo Entertainment System",
                    "path": verified_path,
                    "url": url,
                    "source": "local",
                }
            ],
            "media_verification": {
                "selected_media_type": media_type,
                "verified_path": verified_path,
                "confidence": 0.92,
                "reasoning": "The box art matches Super Mario Bros.",
            },
            "llm_media_request": {
                "status": "verified",
                "source": "text_media_request",
                "title": "Super Mario Bros.",
            },
        }

    monkeypatch.setattr(dewey_chat, "_build_text_media_verification_grounding", fake_text_grounding)
    # Model resolves media but returns NO prose on this turn.
    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", lambda messages, tools: "")
    # The narration generator (the fix) supplies the spoken reply.
    narration = "Super Mario Bros. is Nintendo's 1985 NES landmark that defined the side-scrolling platformer."

    def fake_narration(messages, *args, **kwargs):
        captured["narration_called"] = True
        return narration

    monkeypatch.setattr(dewey_chat, "_call_gemini_custom", fake_narration)

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "show me the box art for Super Mario Bros from the NES", "user_name": "Greg"},
    )

    assert response.status_code == 200
    assert captured.get("narration_called") is True
    assert narration in response.text
    assert "I found local" not in response.text
    assert _done_payload(response)["gallery_images"]


def test_message_requests_explicit_media_type_distinguishes_vague_vs_single():
    # WHY(DEWEY-MEDIA-GALLERY-01): vague asks get the full gallery; explicit single-type asks
    # are respected as that one type.
    assert dewey_chat._message_requests_explicit_media_type("show me the box art for Super Mario Bros") is True
    assert dewey_chat._message_requests_explicit_media_type("show me a video of Super Mario Bros") is True
    assert dewey_chat._message_requests_explicit_media_type("show me the marquee") is True
    assert dewey_chat._message_requests_explicit_media_type("show me Super Mario Bros") is False
    assert dewey_chat._message_requests_explicit_media_type("what does Super Mario Bros look like") is False


def test_compose_default_gallery_builds_full_set_and_caps_screenshots(monkeypatch):
    # WHY(DEWEY-MEDIA-GALLERY-01): a vague ask returns box art + clear logo + up to 2 gameplay
    # screenshots + a video snap; gameplay screenshots are capped at 2.
    paths_by_type = {
        "Box - Front": ["Nintendo Entertainment System/Box - Front/Super Mario Bros.-01.png"],
        "Clear Logo": ["Nintendo Entertainment System/Clear Logo/Super Mario Bros.-01.png"],
        "Screenshot - Gameplay": [
            "Nintendo Entertainment System/Screenshot - Gameplay/Super Mario Bros.-01.png",
            "Nintendo Entertainment System/Screenshot - Gameplay/Super Mario Bros.-02.png",
            "Nintendo Entertainment System/Screenshot - Gameplay/Super Mario Bros.-03.png",
        ],
    }

    def fake_paths(platform, title, media_type="default", **kwargs):
        hits = paths_by_type.get(media_type, [])
        return {"paths": hits, "status": "hit" if hits else "miss"}

    monkeypatch.setattr(dewey_chat, "get_dewey_artwork_paths", fake_paths)
    monkeypatch.setattr(
        dewey_chat,
        "_resolve_local_video_media",
        lambda title, limit=1, media_request=None: [
            {
                "kind": "video",
                "type": "Gameplay Video",
                "path": "Nintendo Entertainment System/Video - Snap/Super Mario Bros..mp4",
                "url": "http://127.0.0.1:8787/video/smb.mp4",
                "videoUrl": "http://127.0.0.1:8787/video/smb.mp4",
            }
        ],
    )

    composed = dewey_chat._compose_default_gallery(
        {"game_title": "Super Mario Bros", "platform": "Nintendo Entertainment System"},
        limit=6,
    )
    media = composed["gallery_media"]
    assert any(m.get("type") == "Box - Front" for m in media)
    assert any(m.get("type") == "Clear Logo" for m in media)
    assert sum(1 for m in media if m.get("type") == "Screenshot - Gameplay") == 2
    assert any(m.get("kind") == "video" for m in media)
    assert composed["llm_media_request"]["default_gallery"] is True
    assert composed["gallery_images"]  # non-video items expose urls


def test_compose_default_gallery_uses_fanart_when_no_box_art(monkeypatch):
    # WHY(DEWEY-MEDIA-GALLERY-01): box art primary; fan art is the fallback when there is no box art.
    paths_by_type = {"Fanart - Background": ["Sega Genesis/Fanart - Background/Some Game-01.jpg"]}

    def fake_paths(platform, title, media_type="default", **kwargs):
        hits = paths_by_type.get(media_type, [])
        return {"paths": hits, "status": "hit" if hits else "miss"}

    monkeypatch.setattr(dewey_chat, "get_dewey_artwork_paths", fake_paths)
    monkeypatch.setattr(dewey_chat, "_resolve_local_video_media", lambda *a, **k: [])

    composed = dewey_chat._compose_default_gallery(
        {"game_title": "Some Game", "platform": "Sega Genesis"},
        limit=6,
    )
    media = composed["gallery_media"]
    assert any(m.get("type") == "Fanart - Background" for m in media)
    assert not any(m.get("type") == "Box - Front" for m in media)


def test_gallery_media_labels_are_friendly_and_deduped():
    # WHY(DEWEY-NARRATED-MEDIA-01): the narration ties in what the player is seeing.
    media = [
        {"kind": "image", "type": "Box - Front"},
        {"kind": "image", "type": "Clear Logo"},
        {"kind": "image", "type": "Screenshot - Gameplay"},
        {"kind": "image", "type": "Screenshot - Gameplay"},
        {"kind": "video", "type": "Gameplay Video"},
    ]
    labels = dewey_chat._gallery_media_labels(media, [])
    assert "the box art" in labels
    assert "the logo" in labels
    assert "gameplay screenshots" in labels
    assert "a gameplay video" in labels
    assert labels.count("gameplay screenshots") == 1  # deduped


def test_media_narration_references_attached_visuals(monkeypatch):
    # WHY(DEWEY-NARRATED-MEDIA-01): narration + gallery are one coherent response — the
    # narration prompt weaves in the visuals so Dewey references what's on screen naturally.
    captured = {}

    def fake_custom(messages, **kwargs):
        captured["prompt"] = messages[-1]["content"]
        return "Super Mario Bros. is Nintendo's 1985 NES landmark that defined the platformer."

    monkeypatch.setattr(dewey_chat, "_call_gemini_custom", fake_custom)

    out = dewey_chat._generate_media_narration(
        [{"role": "system", "content": "S"}, {"role": "user", "content": "show me Super Mario Bros"}],
        "Super Mario Bros",
        "Nintendo Entertainment System",
        ["the box art", "a gameplay video"],
    )
    assert out
    assert "the box art" in captured["prompt"]
    assert "a gameplay video" in captured["prompt"]
    assert "tie in what they are looking at" in captured["prompt"]
    assert "do not mention files" in captured["prompt"]


def test_chat_media_request_no_verified_match_asks_clarification(monkeypatch):
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    async def fake_text_grounding(media_request, user_message):
        return {
            "media_request": media_request,
            "media_verification": {
                "selected_media_type": None,
                "verified_path": None,
                "confidence": 0.0,
                "reasoning": "Candidate did not match the requested media.",
            },
            "llm_media_request": {
                "status": "verification_miss",
                "source": "text_media_request",
                "title": media_request.get("game_title"),
            },
            "clarification_reply": dewey_chat._DEWEY_TEXT_VERIFICATION_CLARIFICATION,
        }

    monkeypatch.setattr(dewey_chat, "_build_text_media_verification_grounding", fake_text_grounding)
    monkeypatch.setattr(
        dewey_chat,
        "_call_gemini_with_tools",
        lambda messages, tools: (_ for _ in ()).throw(AssertionError("model should not run for unverified media")),
    )

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Can you show me pictures of a Robotron cabinet?", "user_name": "Greg"},
    )

    payload = _done_payload(response)
    assert response.status_code == 200
    assert "Double-checking my archive..." in response.text
    assert "gallery_images" not in payload
    assert "gallery_media" not in payload
    assert payload["llm_media_request"]["status"] == "verification_miss"


async def test_text_media_exact_catalog_hit_bypasses_gemini_verifier(monkeypatch):
    catalog_path = "Arcade/Arcade - Cabinet/World/Pac-Man-01.png"
    catalog_result = {
        "status": "hit",
        "canonical_platform": "Arcade",
        "requested_title_key": "pac man",
        "matched_title_key": "pacman",
        "requested_media_type_key": "arcade cabinet",
    }

    monkeypatch.setattr(
        dewey_chat,
        "_candidate_paths_for_reference_media_request",
        lambda media_request, limit=6: ([catalog_path], catalog_result),
    )

    async def fail_verifier(*args, **kwargs):
        raise AssertionError("exact catalog media should not be blocked by Gemini")

    monkeypatch.setattr(dewey_chat, "verify_artwork_request_candidates", fail_verifier)

    result = await dewey_chat._build_text_media_verification_grounding(
        {
            "game_title": "Pac-Man",
            "platform": "Arcade",
            "media_type": "Arcade - Cabinet",
        },
        "Show me a Pac-Man arcade cabinet",
    )

    assert result["llm_media_request"]["status"] == "catalog_hit"
    assert result["llm_media_request"]["catalog_exact_match"] is True
    assert result["gallery_media"][0]["folder"] == "Arcade - Cabinet"
    assert result["gallery_media"][0]["path"] == catalog_path
    assert "clarification_reply" not in result


async def test_text_media_legacy_exact_hit_bypasses_gemini_verifier(monkeypatch):
    async def fail_verifier(*args, **kwargs):
        raise AssertionError("exact legacy image-index hits should not be blocked by Gemini")

    monkeypatch.setattr(dewey_chat, "verify_artwork_request_candidates", fail_verifier)

    result = await dewey_chat._build_text_media_verification_grounding(
        {
            "game_title": "Super Mario Bros. 2",
            "media_type": "Box - Front",
        },
        "Show me Super Mario 2 box art",
    )

    assert result["llm_media_request"]["status"] == "catalog_hit"
    assert result["llm_media_request"]["catalog_exact_match"] is True
    assert result["gallery_media"][0]["folder"] == "Box - Front"
    assert "Super Mario Bros. 2" in result["gallery_media"][0]["path"]
    assert "clarification_reply" not in result


def test_chat_reference_photo_bypasses_text_media_verifier(monkeypatch):
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    async def fake_reference_grounding(reference_image_base64):
        media_request = {
            "game_title": "Pac-Man",
            "platform": "Arcade MAME",
            "media_type": "Arcade - Marquee",
        }
        verified_path = "Arcade MAME/Arcade - Marquee/Pac-Man-01.png"
        return {
            "media_request": media_request,
            "gallery_images": ["http://127.0.0.1:8787/api/launchbox/image/Arcade%20MAME/Arcade%20-%20Marquee/Pac-Man-01.png"],
            "gallery_media": [
                {
                    "kind": "image",
                    "type": "Arcade - Marquee",
                    "mediaType": "Arcade - Marquee",
                    "folder": "Arcade - Marquee",
                    "title": "Pac-Man",
                    "gameTitle": "Pac-Man",
                    "platform": "Arcade MAME",
                    "path": verified_path,
                    "url": "http://127.0.0.1:8787/api/launchbox/image/Arcade%20MAME/Arcade%20-%20Marquee/Pac-Man-01.png",
                    "source": "local",
                }
            ],
            "media_evidence": dewey_chat._verified_reference_media_evidence(
                media_request=media_request,
                verified_path=verified_path,
                verified_media_type="Arcade - Marquee",
                platform="Arcade MAME",
            ),
            "reference_verification": {
                "selected_media_type": "Arcade - Marquee",
                "verified_path": verified_path,
                "confidence": 0.9,
                "reasoning": "The marquee matches the photo.",
            },
            "llm_media_request": {
                "status": "verified",
                "source": "reference_photo",
                "title": "Pac-Man",
            },
        }

    monkeypatch.setattr(dewey_chat, "_build_reference_photo_grounding", fake_reference_grounding)
    monkeypatch.setattr(
        dewey_chat,
        "_build_text_media_verification_grounding",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("reference photo must skip text verifier")),
    )
    monkeypatch.setattr(
        dewey_chat,
        "_call_gemini_with_tools",
        lambda messages, tools: "That verified Pac-Man marquee is attached.",
    )

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={
            "message": "Find the matching artwork for this photo.",
            "user_name": "Greg",
            "reference_image_base64": "ZmFrZS1pbWFnZQ==",
        },
    )

    payload = _done_payload(response)
    assert response.status_code == 200
    assert payload["llm_media_request"]["source"] == "reference_photo"
    assert payload["gallery_images"]


def test_exact_dewey_artwork_lookup_returns_console_photo_without_fuzzy(monkeypatch):
    monkeypatch.setattr(dewey_chat, "_ensure_dewey_image_index_fresh", lambda: None)
    monkeypatch.setattr(
        dewey_chat,
        "_resolve_platform_hint_to_canonical",
        lambda platform: {
            "NES": "Nintendo Entertainment System",
            "Nintendo Entertainment System": "Nintendo Entertainment System",
            "Dreamcast": "Sega Dreamcast",
            "Sega Dreamcast": "Sega Dreamcast",
            "Game Boy": "Nintendo Game Boy",
            "Nintendo Game Boy": "Nintendo Game Boy",
        }.get(platform, platform),
    )
    monkeypatch.setattr(
        dewey_chat,
        "_DEWEY_NESTED_CATALOG",
        {
            "Nintendo Entertainment System": {
                "nintendo entertainment system console": {
                    "console photo": [
                        "Nintendo Entertainment System/Console Photo/Nintendo Entertainment System Console-01.jpg"
                    ]
                },
                "nintendo entertainment system controller": {
                    "controller": [
                        "Nintendo Entertainment System/Controller/Nintendo Entertainment System Controller-01.jpg"
                    ]
                },
                "nintendo entertainment system zapper": {
                    "accessories": [
                        "Nintendo Entertainment System/Accessories/Nintendo Entertainment System Zapper-01.jpg"
                    ]
                }
            },
            "Sega Dreamcast": {
                "sega dreamcast console": {
                    "console photo": [
                        "Sega Dreamcast/Console Photo/Sega Dreamcast Console-01.jpg"
                    ]
                }
            },
            "Nintendo Game Boy": {
                "nintendo game boy console": {
                    "console photo": [
                        "Nintendo Game Boy/Console Photo/Nintendo Game Boy Console-01.jpg"
                    ]
                }
            },
            "Arcade MAME": {
                "nes": {
                    "arcade marquee": ["Arcade MAME/Arcade - Marquee/NES-01.png"]
                }
            },
        },
    )

    hit = dewey_chat.get_dewey_artwork_paths(
        "NES",
        "Nintendo Entertainment System Console",
        "Console Photo",
        exact_only=True,
    )
    miss = dewey_chat.get_dewey_artwork_paths(
        "NES",
        "Nintendo Entertainment System",
        "Box - Front",
        exact_only=True,
    )
    dreamcast = dewey_chat.get_dewey_artwork_paths(
        "Dreamcast",
        "Dreamcast",
        "Console Photo",
        exact_only=True,
    )
    controller = dewey_chat.get_dewey_artwork_paths(
        "NES",
        "NES",
        "Controller",
        exact_only=True,
    )
    accessory = dewey_chat.get_dewey_artwork_paths(
        "",
        "Zapper",
        "Accessories",
        exact_only=True,
    )
    console_box = dewey_chat.get_dewey_artwork_paths(
        "NES",
        "Nintendo Entertainment System Console",
        "Box - Front",
        exact_only=True,
    )
    handheld_controller = dewey_chat.get_dewey_artwork_paths(
        "Game Boy",
        "Game Boy",
        "Controller",
        exact_only=True,
    )

    assert hit["status"] == "hit"
    assert hit["paths"] == [
        "Nintendo Entertainment System/Console Photo/Nintendo Entertainment System Console-01.jpg"
    ]
    assert miss["status"] == "miss"
    assert miss["paths"] == []
    assert dreamcast["status"] == "hit"
    assert dreamcast["requested_title_key"] == "sega dreamcast console"
    assert controller["status"] == "hit"
    assert controller["requested_title_key"] == "nintendo entertainment system controller"
    assert accessory["status"] == "hit"
    assert accessory["requested_title_key"] == "nintendo entertainment system zapper"
    assert console_box["status"] == "miss"
    assert console_box["paths"] == []
    assert handheld_controller["status"] == "miss"
    assert handheld_controller["requested_title_key"] == "nintendo game boy controller"


def test_chat_llm_first_emits_exact_console_photo_from_tool_payload(monkeypatch):
    monkeypatch.setenv("DEWEY_LLM_FIRST", "1")
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")
    monkeypatch.setattr(dewey_chat, "_ensure_dewey_image_index_fresh", lambda: None)
    monkeypatch.setattr(
        dewey_chat,
        "_resolve_platform_hint_to_canonical",
        lambda platform: "Nintendo Entertainment System" if platform in {"NES", "Nintendo Entertainment System"} else platform,
    )
    monkeypatch.setattr(
        dewey_chat,
        "_DEWEY_NESTED_CATALOG",
        {
            "Nintendo Entertainment System": {
                "nintendo entertainment system console": {
                    "console photo": [
                        "Nintendo Entertainment System/Console Photo/Nintendo Entertainment System Console-01.jpg"
                    ]
                }
            },
            "Arcade MAME": {
                "nes": {
                    "arcade marquee": ["Arcade MAME/Arcade - Marquee/NES-01.png"]
                }
            },
        },
    )

    async def no_context(*args, **kwargs):
        return ""

    monkeypatch.setattr(dewey_chat, "_build_knowledge_context_for_prompt", no_context)
    monkeypatch.setattr(dewey_chat, "_build_extra_context_for_verdict", no_context)

    async def fake_text_grounding(media_request, user_message):
        return _verified_media_grounding_for_test(
            media_request,
            verified_path="Nintendo Entertainment System/Console Photo/Nintendo Entertainment System Console-01.jpg",
            media_type="Console Photo",
            title="Nintendo Entertainment System Console",
            platform="Nintendo Entertainment System",
        )

    monkeypatch.setattr(dewey_chat, "_build_text_media_verification_grounding", fake_text_grounding)
    monkeypatch.setattr(
        dewey_chat,
        "_call_gemini_with_tools",
        lambda messages, tools: json.dumps(
            {
                "text": "That is the Nintendo Entertainment System console.",
                "functionCall": {
                    "name": "show_game_media",
                    "args": {
                        "game_title": "NES",
                        "platform": "NES",
                        "media_type": "Console Photo",
                    },
                },
            }
        ),
    )

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Show me an NES", "user_name": "Greg"},
    )

    payload = _done_payload(response)
    assert response.status_code == 200
    assert payload["llm_media_request"]["status"] == "verified"
    assert payload["llm_media_request"]["source"] == "text_media_request"
    assert payload["llm_media_request"]["title"] == "Nintendo Entertainment System Console"
    assert payload["llm_media_request"]["canonical_platform"] == "Nintendo Entertainment System"
    assert payload["gallery_media"][0]["folder"] == "Console Photo"
    assert payload["gallery_media"][0]["platform"] == "Nintendo Entertainment System"
    assert "Arcade - Marquee" not in json.dumps(payload)


def test_chat_llm_first_resolves_unambiguous_accessory_from_tool_payload(monkeypatch):
    monkeypatch.setenv("DEWEY_LLM_FIRST", "1")
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")
    monkeypatch.setattr(dewey_chat, "_ensure_dewey_image_index_fresh", lambda: None)
    monkeypatch.setattr(
        dewey_chat,
        "_resolve_platform_hint_to_canonical",
        lambda platform: "Nintendo Entertainment System" if platform in {"NES", "Nintendo Entertainment System"} else platform,
    )
    monkeypatch.setattr(
        dewey_chat,
        "_DEWEY_NESTED_CATALOG",
        {
            "Nintendo Entertainment System": {
                "nintendo entertainment system zapper": {
                    "accessories": [
                        "Nintendo Entertainment System/Accessories/Nintendo Entertainment System Zapper-01.jpg"
                    ]
                }
            },
            "Arcade MAME": {
                "zapper": {
                    "arcade marquee": ["Arcade MAME/Arcade - Marquee/Zapper-01.png"]
                }
            },
        },
    )

    async def no_context(*args, **kwargs):
        return ""

    monkeypatch.setattr(dewey_chat, "_build_knowledge_context_for_prompt", no_context)
    monkeypatch.setattr(dewey_chat, "_build_extra_context_for_verdict", no_context)

    async def fake_text_grounding(media_request, user_message):
        return _verified_media_grounding_for_test(
            media_request,
            verified_path="Nintendo Entertainment System/Accessories/Nintendo Entertainment System Zapper-01.jpg",
            media_type="Accessories",
            title="Nintendo Entertainment System Zapper",
            platform="Nintendo Entertainment System",
        )

    monkeypatch.setattr(dewey_chat, "_build_text_media_verification_grounding", fake_text_grounding)
    monkeypatch.setattr(
        dewey_chat,
        "_call_gemini_with_tools",
        lambda messages, tools: json.dumps(
            {
                "text": "That is the NES Zapper accessory.",
                "functionCall": {
                    "name": "show_game_media",
                    "args": {
                        "game_title": "Zapper",
                        "media_type": "Accessories",
                    },
                },
            }
        ),
    )

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Show me the Zapper", "user_name": "Greg"},
    )

    payload = _done_payload(response)
    assert response.status_code == 200
    assert payload["llm_media_request"]["status"] == "verified"
    assert payload["llm_media_request"]["source"] == "text_media_request"
    assert payload["llm_media_request"]["title"] == "Nintendo Entertainment System Zapper"
    assert payload["llm_media_request"]["canonical_platform"] == "Nintendo Entertainment System"
    assert payload["gallery_media"][0]["folder"] == "Accessories"
    assert payload["gallery_media"][0]["platform"] == "Nintendo Entertainment System"
    assert "Arcade - Marquee" not in json.dumps(payload)


def test_chat_route_appends_displayed_media_truth_before_model(monkeypatch):
    captured = {}
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    async def no_extra(*args, **kwargs):
        return ""

    class FakeRetriever:
        def retrieve_context(self, **kwargs):
            captured["retriever_kwargs"] = kwargs
            return "\n\n=== DEWEY LIBRARY KNOWLEDGE ===\nGAME 1: Star Wars\n=== END DEWEY LIBRARY KNOWLEDGE ===\n"

    def fake_call(messages, tools):
        captured["system_prompt"] = messages[0]["content"]
        return "Star Wars is in the local archive."

    monkeypatch.setattr(dewey_chat, "_build_extra_context_for_verdict", no_extra)
    monkeypatch.setattr(dewey_chat, "_get_knowledge_retriever", lambda request: FakeRetriever())
    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", fake_call)

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={
            "message": "Tell me about this displayed Star Wars archive card.",
            "user_name": "Greg",
            "media_evidence": _star_wars_media_evidence(),
        },
    )

    payload = _done_payload(response)
    assert response.status_code == 200
    assert "DISPLAYED MEDIA TRUTH" in captured["system_prompt"]
    assert "Resolved local/displayed title: Star Wars" in captured["system_prompt"]
    assert "Do not say the local library" in captured["system_prompt"]
    assert captured["retriever_kwargs"]["media_evidence"]["title"] == "Star Wars"
    assert captured["retriever_kwargs"]["media_evidence"]["local_media_found"] is True
    assert payload["media_evidence"]["game"]["title"] == "Star Wars"
    assert "not in" not in response.text.lower()


def test_chat_route_appends_missing_media_fallback_truth_before_model(monkeypatch):
    captured = {}
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    async def no_extra(*args, **kwargs):
        return ""

    class FakeRetriever:
        def retrieve_context(self, **kwargs):
            captured["retriever_kwargs"] = kwargs
            return ""

    def fake_call(messages, tools):
        captured["system_prompt"] = messages[0]["content"]
        return "I found the Primal Rage cabinet artwork and pulled it up."

    monkeypatch.setattr(dewey_chat, "_build_extra_context_for_verdict", no_extra)
    monkeypatch.setattr(dewey_chat, "_get_knowledge_retriever", lambda request: FakeRetriever())
    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", fake_call)

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={
            "message": "Compare Primal Rage on SNES with the arcade game.",
            "user_name": "Greg",
            "media_evidence": _primal_rage_missing_media_fallback_evidence(),
        },
    )

    payload = _done_payload(response)
    rendered_text = _stream_delta_text(response)
    assert response.status_code == 200
    assert "MEDIA FALLBACK TRUTH" in captured["system_prompt"]
    assert "Media status: not_found" in captured["system_prompt"]
    assert "Attempted media title: Primal Rage" in captured["system_prompt"]
    assert "Fallback action: wright_search" in captured["system_prompt"]
    assert "do not claim Dewey displayed" in captured["system_prompt"]
    assert captured["retriever_kwargs"]["media_evidence"]["title"] == "Primal Rage"
    assert captured["retriever_kwargs"]["media_evidence"]["local_media_found"] is False
    assert captured["retriever_kwargs"]["media_evidence"]["media_status"] == "not_found"
    assert payload["media_evidence"]["media_status"] == "not_found"
    assert payload["media_evidence"]["attempted_title"] == "Primal Rage"
    assert "do not have local pictures attached for Primal Rage" in rendered_text
    assert "Wright's grounded game-history search" in rendered_text
    assert "pulled it up" not in rendered_text


def test_chat_route_replaces_local_media_absence_contradiction(monkeypatch):
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    async def no_context(*args, **kwargs):
        return ""

    monkeypatch.setattr(dewey_chat, "_build_knowledge_context_for_prompt", no_context)
    monkeypatch.setattr(dewey_chat, "_build_extra_context_for_verdict", no_context)
    monkeypatch.setattr(
        dewey_chat,
        "_call_gemini_with_tools",
        lambda messages, tools: "That 1983 classic is not in the local collection right now.",
    )

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={
            "message": "Tell me about this displayed Star Wars archive card.",
            "user_name": "Greg",
            "media_evidence": _star_wars_media_evidence(),
        },
    )

    assert response.status_code == 200
    assert "Star Wars (1983) on Arcade MAME is in the local LaunchBox archive." in response.text
    assert "not in the local collection" not in response.text


def test_chat_route_blocks_display_claim_without_primary_media(monkeypatch):
    captured = {}
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    async def no_context(*args, **kwargs):
        return ""

    def fake_call(messages, tools):
        captured["system_prompt"] = messages[0]["content"]
        return "I pulled up the control panel artwork for you."

    monkeypatch.setattr(dewey_chat, "_build_knowledge_context_for_prompt", no_context)
    monkeypatch.setattr(dewey_chat, "_build_extra_context_for_verdict", no_context)
    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", fake_call)

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={
            "message": "Tell me about this displayed Star Wars archive card.",
            "user_name": "Greg",
            "media_evidence": _star_wars_missing_primary_media_evidence(),
        },
    )

    payload = _done_payload(response)
    rendered_text = _stream_delta_text(response)
    assert response.status_code == 200
    assert "DISPLAYED MEDIA TRUTH" not in captured["system_prompt"]
    assert "do not have a displayable media asset attached" in rendered_text
    assert "pulled up the control panel artwork" not in rendered_text
    assert "media_evidence" not in payload


def test_chat_route_replaces_requested_media_overclaim_when_only_alternate_exists(monkeypatch):
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    async def no_context(*args, **kwargs):
        return ""

    monkeypatch.setattr(dewey_chat, "_build_knowledge_context_for_prompt", no_context)
    monkeypatch.setattr(dewey_chat, "_build_extra_context_for_verdict", no_context)
    monkeypatch.setattr(
        dewey_chat,
        "_call_gemini_with_tools",
        lambda messages, tools: "I found the control-panel artwork and pulled it up.",
    )

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={
            "message": "Tell me about this displayed Star Wars archive card.",
            "user_name": "Greg",
            "media_evidence": _star_wars_alternate_media_evidence(),
        },
    )

    rendered_text = _stream_delta_text(response)
    assert response.status_code == 200
    assert "did not find the exact Arcade - Control Panel asset" in rendered_text
    assert "closest local Screenshot" in rendered_text
    assert "found the control-panel artwork" not in rendered_text


def test_chat_screen_look_appends_live_screen_context(monkeypatch, tmp_path):
    captured = {}
    _write_runtime_state(
        tmp_path,
        {
            "mode": "in_game",
            "game_title": "Pac-Man",
            "system_id": "Arcade",
            "last_updated": datetime.now(timezone.utc).isoformat(),
        },
    )
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    async def fake_describe(game_title, platform):
        captured["vision_game_title"] = game_title
        captured["vision_platform"] = platform
        return DeweyVisionResult(
            description="I can see Pac-Man moving through a maze with a score at the top.",
            source="gemini_vision",
            captured_at="2026-06-13T14:30:00Z",
            provenance="from a live look just now",
        )

    def fake_call(messages, tools):
        captured["system_prompt"] = messages[0]["content"]
        return "From what I can see, Pac-Man is moving through a maze."

    monkeypatch.setattr(dewey_chat, "describe_screen_result", fake_describe)
    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", fake_call)

    response = _dewey_chat_client(tmp_path).post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "What do you see?", "user_name": "Greg"},
    )

    assert response.status_code == 200
    assert captured["vision_game_title"] == "Pac-Man"
    assert captured["vision_platform"] == "Arcade"
    assert "LIVE SCREEN LOOK" in captured["system_prompt"]
    assert "I can see Pac-Man moving through a maze" in captured["system_prompt"]
    assert "from live cabinet state just now" in captured["system_prompt"]
    assert "From what I can see" in response.text


def test_chat_coach_request_appends_live_coaching_context(monkeypatch, tmp_path):
    captured = {}
    _write_runtime_state(
        tmp_path,
        {
            "mode": "in_game",
            "game_title": "Street Fighter II: Champion Edition",
            "system_id": "Arcade",
            "last_updated": datetime.now(timezone.utc).isoformat(),
        },
    )
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")
    monkeypatch.setattr(dewey_chat, "coaching_vision_readiness", lambda: {"available": True, "reason": "ready"})

    async def fake_coach_describe(game_title, platform):
        captured["coach_game_title"] = game_title
        captured["coach_platform"] = platform
        return DeweyVisionResult(
            description=(
                "I can see a Street Fighter round at mid-screen. The opponent is near jump range, "
                "so anti-air space matters more than chasing a combo."
            ),
            source="gemini_vision",
            captured_at="2026-06-13T14:30:00Z",
            provenance="from a coaching look at your screen just now",
        )

    def fake_call(messages, tools):
        captured["system_prompt"] = messages[0]["content"]
        return "Hold mid-screen, watch for the jump, and anti-air before you walk forward."

    monkeypatch.setattr(dewey_chat, "coach_describe_screen_result", fake_coach_describe)
    monkeypatch.setattr(dewey_chat, "_call_gemini_coaching", fake_call)

    response = _dewey_chat_client(tmp_path).post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Help me with this", "user_name": "Greg"},
    )

    assert response.status_code == 200
    assert captured["coach_game_title"] == "Street Fighter II: Champion Edition"
    assert captured["coach_platform"] == "Arcade"
    assert "LIVE COACHING LOOK" in captured["system_prompt"]
    assert "DEWEY COACH PACK PROFILE" in captured["system_prompt"]
    assert "Coach ID: arcade_street_fighter_ii_champion_edition" in captured["system_prompt"]
    assert "Arcade Fighting Coach" in captured["system_prompt"]
    assert "LIVE SCREEN LOOK" not in captured["system_prompt"]
    assert "from a live look just now, not from memory or general knowledge" in captured["system_prompt"]
    assert "from a coaching look at your screen just now" in captured["system_prompt"]
    assert "Hold mid-screen" in response.text


def test_coach_status_reports_ready_for_curated_runtime_game(monkeypatch, tmp_path):
    _write_runtime_state(
        tmp_path,
        {
            "mode": "in_game",
            "game_title": "Street Fighter II: Champion Edition",
            "system_id": "Arcade",
            "last_updated": datetime.now(timezone.utc).isoformat(),
        },
    )
    monkeypatch.setattr(dewey_chat, "coaching_vision_readiness", lambda: {"available": True, "reason": "ready"})

    response = _dewey_chat_client(tmp_path).get(
        "/api/local/dewey/coach/status",
        headers={"x-scope": "state"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "enabled": True,
        "supportLevel": "coach_ready",
        "runtimeGame": {"title": "Street Fighter II: Champion Edition", "platform": "Arcade"},
        "coachId": "arcade_street_fighter_ii_champion_edition",
        "coachLane": "arcade_fighting",
        "coachLabel": "Arcade Fighting Coach",
        "reason": "coach_profile_ready",
    }


def test_coach_status_reports_genesis_ready_for_curated_runtime_game(monkeypatch, tmp_path):
    _write_runtime_state(
        tmp_path,
        {
            "mode": "in_game",
            "game_title": "Sonic & Knuckles",
            "system_id": "Sega Genesis",
            "last_updated": datetime.now(timezone.utc).isoformat(),
        },
    )
    monkeypatch.setattr(dewey_chat, "coaching_vision_readiness", lambda: {"available": True, "reason": "ready"})

    response = _dewey_chat_client(tmp_path).get(
        "/api/local/dewey/coach/status",
        headers={"x-scope": "state"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "enabled": True,
        "supportLevel": "coach_ready",
        "runtimeGame": {"title": "Sonic & Knuckles", "platform": "Sega Genesis"},
        "coachId": "genesis_sonic_3_and_knuckles",
        "coachLane": "genesis_classic",
        "coachLabel": "Genesis Coach",
        "reason": "coach_profile_ready",
    }


def test_coach_status_reports_general_only_for_unsupported_runtime_game(monkeypatch, tmp_path):
    _write_runtime_state(
        tmp_path,
        {
            "mode": "in_game",
            "game_title": "Magical Beat",
            "system_id": "Arcade",
            "last_updated": datetime.now(timezone.utc).isoformat(),
        },
    )
    monkeypatch.setattr(dewey_chat, "coaching_vision_readiness", lambda: {"available": True, "reason": "ready"})

    response = _dewey_chat_client(tmp_path).get(
        "/api/local/dewey/coach/status",
        headers={"x-scope": "state"},
    )

    assert response.status_code == 200
    assert response.json()["supportLevel"] == "general_only"
    assert response.json()["runtimeGame"] == {"title": "Magical Beat", "platform": "Arcade"}
    assert response.json()["coachId"] is None
    assert response.json()["coachLane"] is None
    assert response.json()["coachLabel"] is None
    assert response.json()["reason"] == "no_tuned_profile"


def test_coach_status_downgrades_non_fighting_arcade_classics(monkeypatch, tmp_path):
    _write_runtime_state(
        tmp_path,
        {
            "mode": "in_game",
            "game_title": "Pac-Man",
            "system_id": "Arcade",
            "last_updated": datetime.now(timezone.utc).isoformat(),
        },
    )
    monkeypatch.setattr(dewey_chat, "coaching_vision_readiness", lambda: {"available": True, "reason": "ready"})

    response = _dewey_chat_client(tmp_path).get(
        "/api/local/dewey/coach/status",
        headers={"x-scope": "state"},
    )

    assert response.status_code == 200
    assert response.json()["supportLevel"] == "general_only"
    assert response.json()["runtimeGame"] == {"title": "Pac-Man", "platform": "Arcade"}
    assert response.json()["coachId"] is None
    assert response.json()["coachLane"] is None
    assert response.json()["coachLabel"] is None
    assert response.json()["reason"] == "no_tuned_profile"


def test_coach_status_does_not_tune_missing_super_metroid(monkeypatch, tmp_path):
    _write_runtime_state(
        tmp_path,
        {
            "mode": "in_game",
            "game_title": "Super Metroid",
            "system_id": "Super Nintendo Entertainment System",
            "last_updated": datetime.now(timezone.utc).isoformat(),
        },
    )
    monkeypatch.setattr(dewey_chat, "coaching_vision_readiness", lambda: {"available": True, "reason": "ready"})

    response = _dewey_chat_client(tmp_path).get(
        "/api/local/dewey/coach/status",
        headers={"x-scope": "state"},
    )

    assert response.status_code == 200
    assert response.json()["supportLevel"] == "general_only"
    assert response.json()["runtimeGame"] == {
        "title": "Super Metroid",
        "platform": "Super Nintendo Entertainment System",
    }
    assert response.json()["coachId"] is None
    assert response.json()["coachLane"] is None
    assert response.json()["coachLabel"] is None
    assert response.json()["reason"] == "no_tuned_profile"


def test_coach_status_reports_unavailable_without_runtime_game(tmp_path):
    response = _dewey_chat_client(tmp_path).get(
        "/api/local/dewey/coach/status",
        headers={"x-scope": "state"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "enabled": True,
        "supportLevel": "unavailable",
        "runtimeGame": None,
        "coachId": None,
        "coachLane": None,
        "coachLabel": None,
        "reason": "no_active_game",
    }


def test_chat_coach_request_for_unsupported_game_uses_general_live_help(monkeypatch, tmp_path):
    captured = {}
    _write_runtime_state(
        tmp_path,
        {
            "mode": "in_game",
            "game_title": "Magical Beat",
            "system_id": "Arcade",
            "last_updated": datetime.now(timezone.utc).isoformat(),
        },
    )
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")
    monkeypatch.setattr(dewey_chat, "coaching_vision_readiness", lambda: {"available": True, "reason": "ready"})

    async def fake_coach_describe(game_title, platform):
        captured["coach_game_title"] = game_title
        captured["coach_platform"] = platform
        return DeweyVisionResult(
            description="I can see a rhythm-game playfield with falling prompts.",
            source="gemini_vision",
            captured_at="2026-06-13T14:30:00Z",
            provenance="from a coaching look at your screen just now",
        )

    def fake_standard_call(messages, tools):
        captured["system_prompt"] = messages[0]["content"]
        return "I can help generally from the screen: focus on the next visible prompts first."

    monkeypatch.setattr(dewey_chat, "coach_describe_screen_result", fake_coach_describe)
    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", fake_standard_call)
    monkeypatch.setattr(
        dewey_chat,
        "_call_gemini_coaching",
        lambda messages, tools: (_ for _ in ()).throw(AssertionError("general-only coaching must not use tuned grounding")),
    )

    response = _dewey_chat_client(tmp_path).post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "What move should I make next?", "user_name": "Greg"},
    )

    assert response.status_code == 200
    assert captured["coach_game_title"] == "Magical Beat"
    assert captured["coach_platform"] == "Arcade"
    assert "Support level: general_only" in captured["system_prompt"]
    assert "No tuned Coach Pack profile exists" in captured["system_prompt"]
    assert "DEWEY COACH PACK PROFILE" not in captured["system_prompt"]
    assert "LIVE COACHING LOOK" in captured["system_prompt"]
    assert "focus on the next visible prompts" in response.text


def test_chat_coach_request_unavailable_does_not_capture_screen(monkeypatch, tmp_path):
    captured = {}
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")
    monkeypatch.setattr(
        dewey_chat,
        "coach_describe_screen_result",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("unavailable coaching must not capture")),
    )

    def fake_standard_call(messages, tools):
        captured["system_prompt"] = messages[0]["content"]
        return "I cannot live coach yet because I do not see an active game."

    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", fake_standard_call)

    response = _dewey_chat_client(tmp_path).post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Guide me through this", "user_name": "Greg"},
    )

    assert response.status_code == 200
    assert "Support level: unavailable" in captured["system_prompt"]
    assert "Reason: no_active_game" in captured["system_prompt"]
    assert "LIVE COACHING LOOK" not in captured["system_prompt"]
    assert "do not imply that a live tuned coach profile was used" in captured["system_prompt"]
    assert "I cannot live coach yet" in response.text


def test_coach_request_classifier_covers_natural_help_phrases():
    phrases = [
        "what move should I make next",
        "I need help on this level",
        "guide me through this",
        "where should I go",
        "what am I supposed to do",
        "how do I get past this part",
    ]

    for phrase in phrases:
        assert classifier.classify(phrase)["intent"] == "coach_request"


def test_chat_open_chat_does_not_load_optional_context(monkeypatch):
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")
    monkeypatch.setattr(dewey_chat, "_build_hardware_entity_context", lambda message: (_ for _ in ()).throw(AssertionError("hardware context should not load")))
    monkeypatch.setattr(dewey_chat, "_build_variant_context", lambda message, history, active_subject=None: (_ for _ in ()).throw(AssertionError("variant context should not load")))

    async def fail_news_context(message):
        raise AssertionError("news context should not load")

    monkeypatch.setattr(dewey_chat, "_build_news_context", fail_news_context)
    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", lambda messages, tools: "Hello from Dewey.")

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Hello Dewey.", "user_name": "Greg"},
    )

    assert response.status_code == 200
    assert _done_payload(response)["done"] is True


def test_chat_titleless_media_ask_asks_back_without_gallery_or_model(monkeypatch):
    monkeypatch.setattr(
        dewey_chat,
        "_call_gemini_with_tools",
        lambda messages, tools: (_ for _ in ()).throw(AssertionError("model should not answer titleless media asks")),
    )

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Can you show me gameplay of that?", "user_name": "Greg"},
    )

    payload = _done_payload(response)
    assert response.status_code == 200
    assert "Which game should I pull from the archive?" in response.text
    assert "gallery_images" not in payload
    assert "gallery_media" not in payload
    assert "target_gem" not in payload


def test_chat_news_verdict_loads_news_context(monkeypatch):
    captured = {}
    monkeypatch.setattr(dewey_chat, "_render_system_prompt", lambda user_name, prefs: "BASE PROMPT")
    monkeypatch.setattr(dewey_chat, "_build_player_context_for_prompt", lambda request, user_name: "")

    async def fake_news_context(message):
        return "\n\n=== NEWS CONTEXT ===\nCabinet headline.\n=== END NEWS CONTEXT ===\n"

    def fake_call(messages, tools):
        captured["system_prompt"] = messages[0]["content"]
        return "The current cabinet headline is in the supplied news context."

    monkeypatch.setattr(dewey_chat, "_build_news_context", fake_news_context)
    monkeypatch.setattr(dewey_chat, "_call_gemini_with_tools", fake_call)

    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Any gaming news today?", "user_name": "Greg"},
    )

    assert response.status_code == 200
    assert "NEWS CONTEXT" in captured["system_prompt"]


def test_chat_html_to_plain_text_strips_tags_and_decodes_entities():
    text = dewey_chat._html_to_plain_text("<p>Hello&nbsp;<b>Sam</b></p><br>Ready &amp; set")

    assert text == "Hello Sam\nReady & set"


def test_news_query_detection():
    assert classifier.classify("Any gaming news today?")["intent"] == "news_query"
    assert classifier.classify("Tell me about Robotron")["intent"] != "news_query"


def test_classify_media_game_with_platform_defaults_to_box_front():
    # WHY(DEWEY-MEDIA-INTENT-01): "show me <game> from the NES" must resolve to the game's
    # box art, not Console Photo. Previously a bare "NES" mention + a "show" verb routed the
    # request to console hardware and returned the wrong images.
    verdict = classifier.classify("Show me Super Mario Bros. from the NES")
    assert verdict["intent"] == "media_request"
    slots = verdict["slots"]
    assert slots["media_type"] == "Box - Front"
    assert slots["media_type"] not in {"Console Photo", "Arcade - Cabinet"}
    assert "mario" in str(slots.get("game_title", "")).lower()
    assert slots.get("platform") == "Nintendo Entertainment System"


def test_classify_arcade_cabinet_preserves_pacman_family_and_platform():
    ms_verdict = classifier.classify("Show me Ms. Pac-Man Arcade Cabinet")
    ms_packman_verdict = classifier.classify("Show me a Ms. Packman Arcade Cabinet")
    pac_verdict = classifier.classify("Show me a Pac-Man arcade cabinet")

    assert ms_verdict["intent"] == "media_request"
    assert ms_verdict["slots"]["game_title"] == "Ms. Pac-Man"
    assert ms_verdict["slots"]["media_type"] == "Arcade - Cabinet"
    assert ms_verdict["slots"]["platform"] == "Arcade"
    assert ms_packman_verdict["intent"] == "media_request"
    assert ms_packman_verdict["slots"]["game_title"] == "Ms. Pac-Man"
    assert ms_packman_verdict["slots"]["media_type"] == "Arcade - Cabinet"
    assert ms_packman_verdict["slots"]["platform"] == "Arcade"
    ms_packman_request, ms_packman_explicit = dewey_chat._prepare_media_request_with_explicit_precedence(
        ms_packman_verdict,
        "Show me a Ms. Packman Arcade Cabinet",
        None,
    )
    ms_packman_safety = dewey_chat._annotate_media_request_safety(
        ms_packman_request,
        "Show me a Ms. Packman Arcade Cabinet",
        explicit_title_provided=ms_packman_explicit,
        active_subject=None,
    )
    assert ms_packman_safety["title_resolution_source"] == "trusted_exact"
    assert "quarantine_reason" not in ms_packman_safety
    assert pac_verdict["intent"] == "media_request"
    assert pac_verdict["slots"]["game_title"] == "Pac-Man"
    assert pac_verdict["slots"]["media_type"] == "Arcade - Cabinet"
    assert pac_verdict["slots"]["platform"] == "Arcade"


def test_dewey_media_normalizes_legacy_arcade_mame_to_artwork_arcade_folder():
    assert dewey_chat._resolve_platform_hint_to_canonical("Arcade MAME") == "Arcade"
    assert dewey_chat._resolve_platform_hint_to_canonical("MAME") == "Arcade"


def test_super_mario_bros_snes_media_maps_to_all_stars_box_art():
    verdict = classifier.classify("Show me Super Mario Bros SNES box art")
    media_request, _explicit = dewey_chat._prepare_media_request_with_explicit_precedence(
        verdict,
        "Show me Super Mario Bros SNES box art",
        None,
    )

    normalized = dewey_chat._apply_strict_artwork_title_defaults(
        media_request,
        "Show me Super Mario Bros SNES box art",
    )

    assert normalized["game_title"] == "Super Mario All-Stars"
    assert normalized["platform"] == "Super Nintendo Entertainment System"
    assert normalized["media_type"] == "Box - Front"


def test_catalog_lookup_title_plus_platform_without_show_becomes_media_request():
    verdict = classifier.classify("Super Mario Bros. SNES")

    assert verdict["intent"] == "media_request"
    assert verdict["slots"]["platform"] == "Super Nintendo Entertainment System"

    media_request, _explicit = dewey_chat._prepare_media_request_with_explicit_precedence(
        verdict,
        "Super Mario Bros. SNES",
        None,
    )
    normalized = dewey_chat._apply_strict_artwork_title_defaults(
        media_request,
        "Super Mario Bros. SNES",
    )

    assert normalized["game_title"] == "Super Mario All-Stars"
    assert normalized["platform"] == "Super Nintendo Entertainment System"
    assert classifier.classify("Tell me about Super Mario Bros. SNES")["intent"] == "lore_question"


def test_catalog_lookup_arcade_cabinet_without_show_preserves_exact_title():
    ms_verdict = classifier.classify("Ms. Pac-Man Arcade Cabinet")
    assert ms_verdict["intent"] == "media_request"
    assert ms_verdict["slots"]["game_title"] == "Ms. Pac-Man"
    assert ms_verdict["slots"]["media_type"] == "Arcade - Cabinet"

    smb_verdict = classifier.classify("Super Mario Bros Arcade Cabinet")
    media_request, _explicit = dewey_chat._prepare_media_request_with_explicit_precedence(
        smb_verdict,
        "Super Mario Bros Arcade Cabinet",
        None,
    )
    normalized = dewey_chat._apply_strict_artwork_title_defaults(
        media_request,
        "Super Mario Bros Arcade Cabinet",
    )
    candidate_paths, catalog_result = dewey_chat._candidate_paths_for_reference_media_request(normalized)

    assert normalized["game_title"] == "Vs. Super Mario Bros."
    assert catalog_result["matched_title_key"] == "vs super mario bros"
    assert candidate_paths == ["Arcade/Arcade - Cabinet/Vs. Super Mario Bros.-01.png"]


def test_numbered_title_shorthand_maps_to_exact_catalog_entries():
    mario_verdict = classifier.classify("Mario 2 NES box art")
    street_fighter_verdict = classifier.classify("Street Fighter II Arcade Cabinet")

    assert mario_verdict["intent"] == "media_request"
    assert mario_verdict["slots"]["game_title"] == "Super Mario Bros. 2"
    assert mario_verdict["slots"]["platform"] == "Nintendo Entertainment System"
    assert "requested_developer" not in mario_verdict["slots"]

    media_request, _explicit = dewey_chat._prepare_media_request_with_explicit_precedence(
        street_fighter_verdict,
        "Street Fighter II Arcade Cabinet",
        None,
    )
    normalized = dewey_chat._apply_strict_artwork_title_defaults(
        media_request,
        "Street Fighter II Arcade Cabinet",
    )
    candidate_paths, catalog_result = dewey_chat._candidate_paths_for_reference_media_request(normalized)

    assert normalized["game_title"] == "Street Fighter II: The World Warrior"
    assert catalog_result["matched_title_key"] == "street fighter ii the world warrior"
    assert candidate_paths[0].startswith("Arcade/Arcade - Cabinet/Street Fighter II_ The World Warrior")


def test_default_gallery_exact_lookup_accepts_compact_title_keys():
    # WHY(DEWEY-MEDIA-LOOKUP-07): the catalog indexes Super Mario All-Stars as
    # "allstars"; exact default-gallery lookup must still hit without enabling
    # fuzzy title substitution.
    result = dewey_chat.get_dewey_artwork_paths(
        "Super Nintendo Entertainment System",
        "Super Mario All-Stars",
        "Box - Front",
        exact_only=True,
    )
    assert result["status"] == "hit"
    assert result["matched_title_key"] == "super mario allstars"

    gallery = dewey_chat._compose_default_gallery(
        {
            "game_title": "Super Mario All-Stars",
            "media_type": "Box - Front",
            "mediaType": "Box - Front",
            "platform": "Super Nintendo Entertainment System",
            "platformHint": "Super Nintendo Entertainment System",
            "wants_default_gallery": True,
        },
        limit=6,
    )

    folders = {item["folder"] for item in gallery["gallery_media"]}
    assert gallery["status"] == "ok"
    assert gallery["llm_media_request"]["source"] == "default_gallery"
    assert "Box - Front" in folders
    assert "Clear Logo" in folders
    assert "Screenshot - Gameplay" in folders


def test_classify_media_bare_console_request_still_resolves_to_console_photo():
    # WHY(DEWEY-MEDIA-INTENT-01): genuine hardware requests must still resolve to Console
    # Photo; the fix only redirects requests that name a real game, not the platform itself.
    verdict = classifier.classify("show me the NES console")
    assert verdict["intent"] == "media_request"
    assert verdict["slots"]["media_type"] == "Console Photo"
    genesis_verdict = classifier.classify("Sega Genesis console")
    assert genesis_verdict["intent"] == "media_request"
    assert genesis_verdict["slots"]["game_title"] == "Sega Genesis"
    assert genesis_verdict["slots"]["platform"] == "Sega Genesis"
    assert genesis_verdict["slots"]["media_type"] == "Console Photo"


def test_ready_rumble_dreamcast_title_beats_platform_hardware():
    for message in ("Show me Ready 2 Rumble Dreamcast", "Ready to Rumble Dreamcast box art"):
        verdict = classifier.classify(message)
        media_request, _explicit = dewey_chat._prepare_media_request_with_explicit_precedence(
            verdict,
            message,
            None,
        )
        normalized = dewey_chat._apply_strict_artwork_title_defaults(media_request, message)
        normalized = dewey_chat._annotate_media_request_safety(
            normalized,
            message,
            explicit_title_provided=_explicit,
            active_subject=None,
        )
        candidate_paths, catalog_result = dewey_chat._candidate_paths_for_reference_media_request(normalized)

        assert verdict["intent"] == "media_request"
        assert normalized["game_title"] == "Ready 2 Rumble Boxing"
        assert normalized["platform"] == "Sega Dreamcast"
        assert normalized["media_type"] == "Box - Front"
        assert normalized["title_resolution_source"] == "curated_alias"
        assert normalized["verification_required"] is True
        assert catalog_result["matched_title_key"] == "ready 2 rumble boxing"
        assert candidate_paths
        assert all("Console Photo" not in path for path in candidate_paths)


def test_tinkletink_spoken_title_quarantines_without_gallery():
    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Show me pictures of Tinkletink, please", "user_name": "Greg"},
    )

    payload = _done_payload(response)
    assert response.status_code == 200
    assert "Double-checking my archive..." in response.text
    assert "unclear title" in response.text.lower()
    assert "gallery_images" not in payload
    assert "gallery_media" not in payload
    assert payload["llm_media_request"]["status"] == "title_quarantine"
    assert payload["llm_media_request"]["quarantine_reason"] == "unclear_spoken_title"


def test_vague_mario_family_request_asks_clarification_without_gallery():
    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Show me pictures of Mario, please", "user_name": "Greg"},
    )

    payload = _done_payload(response)
    assert response.status_code == 200
    assert "Mario is a whole family of games" in response.text
    assert "gallery_images" not in payload
    assert "gallery_media" not in payload
    assert payload["llm_media_request"]["status"] == "title_quarantine"
    assert payload["llm_media_request"]["quarantine_reason"] == "ambiguous_mario_family"


def test_filler_speech_media_request_asks_for_exact_title_without_gallery():
    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Some of the pictures of, uh...", "user_name": "Greg"},
    )

    payload = _done_payload(response)
    assert response.status_code == 200
    assert "I heard filler instead of a game title" in response.text
    assert "gallery_images" not in payload
    assert "gallery_media" not in payload
    assert payload["llm_media_request"]["status"] == "title_quarantine"
    assert payload["llm_media_request"]["quarantine_reason"] == "speech_filler_title"


async def test_twinkle_tail_from_genesis_requires_verifier_before_attachment(monkeypatch):
    message = "Show me Twinkle Tail from Sega Genesis"
    verdict = classifier.classify(message)
    media_request, explicit = dewey_chat._prepare_media_request_with_explicit_precedence(
        verdict,
        message,
        None,
    )
    media_request = dewey_chat._annotate_media_request_safety(
        dewey_chat._apply_strict_artwork_title_defaults(media_request, message),
        message,
        explicit_title_provided=explicit,
        active_subject=None,
    )
    catalog_path = "Sega Genesis/Box - Front/Twinkle Tale-01.png"
    catalog_result = {
        "status": "hit",
        "canonical_platform": "Sega Genesis",
        "requested_title_key": "twinkle tale",
        "matched_title_key": "twinkle tale",
        "requested_media_type_key": "box front",
    }
    captured = {}

    monkeypatch.setattr(
        dewey_chat,
        "_candidate_paths_for_reference_media_request",
        lambda media_request, limit=6: ([catalog_path], catalog_result),
    )

    async def fake_verifier(**kwargs):
        captured.update(kwargs)
        return {
            "selected_media_type": "Box - Front",
            "verified_path": catalog_path,
            "confidence": 0.94,
            "reasoning": "Twinkle Tale box art matched the Genesis request.",
        }

    monkeypatch.setattr(dewey_chat, "verify_artwork_request_candidates", fake_verifier)

    result = await dewey_chat._build_text_media_verification_grounding(media_request, message)

    assert media_request["game_title"] == "Twinkle Tale"
    assert media_request["platform"] == "Sega Genesis"
    assert media_request["title_resolution_source"] == "speech_variant"
    assert media_request["verification_required"] is True
    assert captured["candidate_paths"] == [catalog_path]
    assert result["llm_media_request"]["status"] == "verified"
    assert result["llm_media_request"]["title_resolution_source"] == "speech_variant"
    assert result["gallery_media"][0]["path"] == catalog_path


async def test_twinkle_tail_verifier_miss_attaches_nothing(monkeypatch):
    message = "Show me Twinkle Tail from Sega Genesis"
    media_request = {
        "game_title": "Twinkle Tale",
        "platform": "Sega Genesis",
        "media_type": "Box - Front",
        "title_resolution_source": "speech_variant",
        "verification_required": True,
    }
    catalog_path = "Sega Genesis/Box - Front/Twinkle Tale-01.png"
    catalog_result = {
        "status": "hit",
        "canonical_platform": "Sega Genesis",
        "requested_title_key": "twinkle tale",
        "matched_title_key": "twinkle tale",
        "requested_media_type_key": "box front",
    }

    monkeypatch.setattr(
        dewey_chat,
        "_candidate_paths_for_reference_media_request",
        lambda media_request, limit=6: ([catalog_path], catalog_result),
    )

    async def fake_verifier(**kwargs):
        return {
            "selected_media_type": None,
            "verified_path": None,
            "confidence": 0.0,
            "reasoning": "No reliable Twinkle Tale match.",
        }

    monkeypatch.setattr(dewey_chat, "verify_artwork_request_candidates", fake_verifier)

    result = await dewey_chat._build_text_media_verification_grounding(media_request, message)

    assert result["llm_media_request"]["status"] == "verification_miss"
    assert result["llm_media_request"]["verification_required"] is True
    assert "Double-checking my archive..." in result["clarification_reply"]
    assert "gallery_images" not in result
    assert "gallery_media" not in result


def test_ready_rumble_trailing_from_asks_platform_without_gallery():
    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Show me ready to rumble from", "user_name": "Greg"},
    )

    payload = _done_payload(response)
    assert response.status_code == 200
    assert "which platform should I check for Ready 2 Rumble Boxing" in response.text
    assert "gallery_images" not in payload
    assert "gallery_media" not in payload
    assert payload["llm_media_request"]["status"] == "title_quarantine"
    assert payload["llm_media_request"]["quarantine_reason"] == "missing_platform_after_preposition"


def test_platform_game_list_does_not_become_artwork_lookup():
    verdict = classifier.classify("Show me Sega Genesis games")

    assert verdict["intent"] == "library_list"
    assert verdict["slots"]["platform"] == "Sega Genesis"
    assert dewey_chat._media_request_from_verdict(verdict) is None


def test_chat_platform_game_list_asks_list_or_artwork_without_gallery():
    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Show me Sega Genesis games", "user_name": "Greg"},
    )

    payload = _done_payload(response)
    assert response.status_code == 200
    assert "browse-style list of Sega Genesis games" in response.text
    assert "gallery_images" not in payload
    assert "gallery_media" not in payload


def test_sonic_one_inherits_recent_genesis_platform_without_sonic_eraser_drift():
    history = [
        dewey_chat.DeweyChatTurn(role="user", content="Show me Sega Genesis games"),
    ]

    active_subject = dewey_chat._derive_active_subject_from_history(history)
    verdict = classifier.classify("Sonic 1", active_subject=active_subject, has_prior_turns=True)
    media_request, _explicit = dewey_chat._prepare_media_request_with_explicit_precedence(
        verdict,
        "Sonic 1",
        active_subject,
    )
    candidate_paths, catalog_result = dewey_chat._candidate_paths_for_reference_media_request(media_request)

    assert active_subject is not None
    assert active_subject.platform == "Sega Genesis"
    assert verdict["intent"] == "media_request"
    assert media_request["game_title"] == "Sonic the Hedgehog"
    assert media_request["platform"] == "Sega Genesis"
    assert catalog_result["matched_title_key"] == "sonic the hedgehog"
    assert candidate_paths
    assert all("Sonic Eraser" not in path for path in candidate_paths)


def test_bare_sonic_one_asks_platform_without_gallery():
    response = _dewey_chat_client().post(
        "/api/local/dewey/chat",
        headers={"x-scope": "state"},
        json={"message": "Show me Sonic 1", "user_name": "Greg"},
    )

    payload = _done_payload(response)
    assert response.status_code == 200
    assert "do you mean Sonic the Hedgehog on Sega Genesis" in response.text
    assert "gallery_images" not in payload
    assert "gallery_media" not in payload
    assert payload["llm_media_request"]["quarantine_reason"] == "missing_platform_for_sonic_shorthand"


def test_sonic_hedgehog_genesis_resolves_without_sonic_eraser_drift():
    message = "Show me Sonic the Hedgehog from Sega Genesis"
    verdict = classifier.classify(message)
    media_request, explicit = dewey_chat._prepare_media_request_with_explicit_precedence(
        verdict,
        message,
        None,
    )
    media_request = dewey_chat._annotate_media_request_safety(
        dewey_chat._apply_strict_artwork_title_defaults(media_request, message),
        message,
        explicit_title_provided=explicit,
        active_subject=None,
    )
    candidate_paths, catalog_result = dewey_chat._candidate_paths_for_reference_media_request(media_request)

    assert media_request["game_title"] == "Sonic the Hedgehog"
    assert media_request["platform"] == "Sega Genesis"
    assert media_request["title_resolution_source"] == "trusted_exact"
    assert catalog_result["matched_title_key"] == "sonic the hedgehog"
    assert candidate_paths
    assert all("Sonic Eraser" not in path for path in candidate_paths)


async def test_noisy_sonic_variant_requires_verification_and_attaches_nothing(monkeypatch):
    catalog_path = "Sega Genesis/Box - Front/Sonic the Hedgehog (USA, Europe)-01.png"
    catalog_result = {
        "status": "hit",
        "canonical_platform": "Sega Genesis",
        "requested_title_key": "photographic sonic",
        "matched_title_key": "sonic the hedgehog",
        "requested_media_type_key": "box front",
    }
    captured = {}

    monkeypatch.setattr(
        dewey_chat,
        "_candidate_paths_for_reference_media_request",
        lambda media_request, limit=6: ([catalog_path], catalog_result),
    )

    async def fake_verifier(**kwargs):
        captured["candidate_paths"] = kwargs["candidate_paths"]
        return {
            "selected_media_type": None,
            "verified_path": None,
            "confidence": 0.0,
            "reasoning": "No reliable match for the noisy Sonic wording.",
        }

    monkeypatch.setattr(dewey_chat, "verify_artwork_request_candidates", fake_verifier)

    result = await dewey_chat._build_text_media_verification_grounding(
        {
            "game_title": "photographic sonic",
            "platform": "Sega Genesis",
            "media_type": "Box - Front",
        },
        "Photographic Sonic",
    )

    assert captured["candidate_paths"] == [catalog_path]
    assert result["llm_media_request"]["status"] == "verification_miss"
    assert "clarification_reply" in result
    assert "gallery_images" not in result
    assert "gallery_media" not in result


async def test_claire_wars_fuzzy_match_requires_verification_and_attaches_nothing(monkeypatch):
    catalog_path = "Arcade/Arcade - Cabinet/Star Wars-01.png"
    catalog_result = {
        "status": "hit",
        "canonical_platform": "Arcade",
        "requested_title_key": "claire wars",
        "matched_title_key": "star wars",
        "requested_media_type_key": "arcade cabinet",
    }
    captured = {}

    monkeypatch.setattr(
        dewey_chat,
        "_candidate_paths_for_reference_media_request",
        lambda media_request, limit=6: ([catalog_path], catalog_result),
    )

    async def fake_verifier(**kwargs):
        captured["candidate_paths"] = kwargs["candidate_paths"]
        return {
            "selected_media_type": None,
            "verified_path": None,
            "confidence": 0.0,
            "reasoning": "Claire Wars did not verify as Star Wars.",
        }

    monkeypatch.setattr(dewey_chat, "verify_artwork_request_candidates", fake_verifier)

    result = await dewey_chat._build_text_media_verification_grounding(
        {
            "game_title": "Claire Wars",
            "platform": "Arcade",
            "media_type": "Arcade - Cabinet",
        },
        "Show me Claire Wars",
    )

    assert captured["candidate_paths"] == [catalog_path]
    assert result["llm_media_request"]["status"] == "verification_miss"
    assert "gallery_images" not in result
    assert "gallery_media" not in result


def test_original_mario_bros_arcade_game_defaults_to_cabinet():
    message = "Show me the original Mario Bros. arcade game"
    verdict = classifier.classify(message)
    media_request, _explicit = dewey_chat._prepare_media_request_with_explicit_precedence(
        verdict,
        message,
        None,
    )
    normalized = dewey_chat._apply_strict_artwork_title_defaults(media_request, message)
    candidate_paths, catalog_result = dewey_chat._candidate_paths_for_reference_media_request(normalized)

    assert verdict["intent"] == "media_request"
    assert normalized["game_title"] == "mario bros"
    assert normalized["platform"] == "Arcade"
    assert normalized["media_type"] == "Arcade - Cabinet"
    assert catalog_result["matched_title_key"] == "mario bros"
    assert candidate_paths[0].startswith("Arcade/Arcade - Cabinet/Mario Bros.")
