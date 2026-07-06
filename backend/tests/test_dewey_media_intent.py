import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.routers import dewey_chat
from backend.services import dewey_intent_classifier as classifier
from backend.services.sam_title_resolution import apply_title_alias, load_title_aliases


def _patch_media_index(monkeypatch, index):
    monkeypatch.setattr(dewey_chat, "_DEWEY_IMAGE_INDEX", index)
    monkeypatch.setattr(dewey_chat, "_DEWEY_IMAGE_TITLES", {title for title, _media_type in index.keys()})
    monkeypatch.setattr(
        dewey_chat,
        "_DEWEY_IMAGE_TITLE_PATTERNS",
        dewey_chat._compile_dewey_image_title_patterns(index),
    )
    monkeypatch.setattr(dewey_chat, "_ensure_dewey_image_index_fresh", lambda: None)


def _write_knowledge_catalog(path, games):
    payload = {
        "schemaVersion": 1,
        "summary": {
            "totalGames": len(games),
            "gamesWithArtwork": len(games),
            "totalImages": 4,
            "totalVideos": 1,
            "totalPlatforms": 1,
        },
        "platforms": [{"name": "Arcade", "gameCount": len(games), "imageCount": 4}],
        "genres": [{"name": "Action", "gameCount": len(games)}],
        "games": games,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_star_wars_1983_cabinet_request_extracts_year_and_disambiguates(monkeypatch, tmp_path):
    _patch_media_index(
        monkeypatch,
        {
            ("star wars", "arcade cabinet"): [
                "Arcade/Arcade - Cabinet/Star Wars-01.png"
            ],
            ("star wars arcade", "arcade cabinet"): [
                "Arcade/Arcade - Cabinet/Star Wars Arcade-01.png"
            ],
        },
    )

    catalog_path = tmp_path / "dewey_knowledge_index.json"
    _write_knowledge_catalog(
        catalog_path,
        [
            {
                "title": "Star Wars",
                "platform": "Arcade",
                "developer": "Midway",
                "publisher": "Atari",
                "releaseYear": "1983",
                "flags": {"HasCabinet": True},
            },
            {
                "title": "Star Wars Arcade",
                "platform": "Arcade",
                "developer": "Sega",
                "publisher": "Sega",
                "releaseYear": "1993",
                "flags": {"HasCabinet": True},
            },
        ],
    )
    monkeypatch.setenv("DEWEY_KNOWLEDGE_STORE_PATH", str(catalog_path))
    dewey_chat._DEWEY_KNOWLEDGE_STORE_CACHE.clear()

    message = "Show me the Star Wars Arcade cabinet from 1983"
    verdict = classifier.classify(message)
    media_request = verdict["slots"]

    assert verdict["intent"] == "media_request"
    assert media_request["game_title"] == "star wars arcade"
    assert media_request["requested_year"] == "1983"
    assert media_request["release_year"] == "1983"
    assert media_request["media_type"] == "Arcade - Cabinet"

    urls = dewey_chat._resolve_media_request_images(media_request, limit=1)
    assert urls
    assert "Star%20Wars-01.png" in urls[0]
    assert "Star%20Wars%20Arcade" not in urls[0]


def test_star_wars_atari_hint_disambiguates_without_year(monkeypatch, tmp_path):
    _patch_media_index(
        monkeypatch,
        {
            ("star wars", "arcade cabinet"): [
                "Arcade/Arcade - Cabinet/Star Wars-01.png"
            ],
            ("star wars arcade", "arcade cabinet"): [
                "Arcade/Arcade - Cabinet/Star Wars Arcade-01.png"
            ],
        },
    )

    catalog_path = tmp_path / "dewey_knowledge_index.json"
    _write_knowledge_catalog(
        catalog_path,
        [
            {
                "title": "Star Wars",
                "platform": "Arcade",
                "developer": "Midway",
                "publisher": "Atari",
                "releaseYear": "1983",
                "flags": {"HasCabinet": True},
            },
            {
                "title": "Star Wars Arcade",
                "platform": "Arcade",
                "developer": "Sega",
                "publisher": "Sega",
                "releaseYear": "1993",
                "flags": {"HasCabinet": True},
            },
        ],
    )
    monkeypatch.setenv("DEWEY_KNOWLEDGE_STORE_PATH", str(catalog_path))
    dewey_chat._DEWEY_KNOWLEDGE_STORE_CACHE.clear()

    message = "Show me the Star Wars Arcade cabinet from Atari"
    verdict = classifier.classify(message)
    media_request = verdict["slots"]

    assert media_request["requested_developer"] == "Atari"
    assert media_request["developer"] == "Atari"
    urls = dewey_chat._resolve_media_request_images(media_request, limit=1)
    assert urls
    assert "Star%20Wars-01.png" in urls[0]
    assert "Star%20Wars%20Arcade" not in urls[0]


def test_robotron_plain_picture_request_is_media_intent():
    verdict = classifier.classify("Can you show me pictures of a Robotron cabinet?")
    media_request = verdict["slots"]

    assert verdict["intent"] == "media_request"
    assert media_request["game_title"] == "robotron 2084"
    assert media_request["media_type"] == "Arcade - Cabinet"


def test_robotron_84_look_request_includes_cabinet_and_gameplay_images():
    verdict = classifier.classify("Can you show me a picture of what Robotron 84 would look like?")
    media_request = verdict["slots"]

    assert verdict["intent"] == "media_request"
    assert media_request["game_title"] == "robotron 2084"
    assert media_request["media_type"] == "Arcade - Cabinet"
    assert media_request["media_types"] == ["Arcade - Cabinet", "Screenshot - Gameplay"]

    urls = dewey_chat._resolve_media_request_images(media_request, limit=6)

    assert urls
    assert any("Arcade%20-%20Cabinet" in url for url in urls)
    assert any("Screenshot%20-%20Gameplay" in url for url in urls)
    assert any("Robotron_%202084" in url for url in urls)


def test_playchoice_picture_request_is_hardware_media_intent():
    verdict = classifier.classify("Can I see a picture of a PlayChoice cabinet?")
    media_request = verdict["slots"]

    assert verdict["intent"] == "media_request"
    assert media_request["game_title"] == "PlayChoice-10"
    assert media_request["media_type"] == "Arcade - Cabinet"
    assert media_request["entity_kind"] == "hardware"


def test_plain_robotron_history_request_is_not_media_intent():
    assert classifier.classify("Tell me about Robotron")["intent"] != "media_request"


def test_contextual_cabinet_request_uses_active_subject():
    verdict = classifier.classify(
        "I would like to see the cabinet.",
        active_subject={"title": "Mortal Kombat", "platform": "Arcade", "visual_intent": ""},
    )
    media_request = verdict["slots"]

    assert verdict["intent"] == "media_request"
    assert media_request["game_title"] == "Mortal Kombat"
    assert media_request["media_type"] == "Arcade - Cabinet"


def test_contextual_gameplay_screenshots_strip_active_media_suffix():
    verdict = classifier.classify(
        "Can you show me screenshots of gameplay?",
        active_subject={"title": "Donkey Kong Cabinet", "platform": "Arcade", "visual_intent": "gameplay"},
    )
    media_request = verdict["slots"]

    assert verdict["intent"] == "media_request"
    assert media_request["game_title"] == "Donkey Kong"
    assert media_request["media_type"] == "Screenshot - Gameplay"


def test_stt_showed_me_artifact_is_media_intent():
    verdict = classifier.classify("He showed me the arcade cabinet for Mortal Kombat.")
    media_request = verdict["slots"]

    assert verdict["intent"] == "media_request"
    assert media_request["game_title"].lower() == "mortal kombat"
    assert media_request["media_type"] == "Arcade - Cabinet"


def test_history_can_restore_mortal_kombat_active_subject():
    active_subject = {"title": "Mortal Kombat", "platform": "Arcade", "visual_intent": ""}
    verdict = classifier.classify(
        "I would like to see the cabinet.",
        active_subject=active_subject,
    )
    media_request = verdict["slots"]

    assert active_subject["title"].lower() == "mortal kombat"
    assert verdict["intent"] == "media_request"
    assert media_request["game_title"].lower() == "mortal kombat"


def test_duck_hunt_arcade_question_gets_hardware_context():
    context = dewey_chat._build_hardware_entity_context(
        "Did Nintendo have an arcade cabinet with Duck Hunt in it?"
    )

    assert "Vs. Duck Hunt" in context
    assert "Nintendo VS. System arcade release" in context
    assert "PlayChoice-10" in context
    assert "Do not say Nintendo had no arcade Duck Hunt at all" in context


def test_duck_hunt_arcade_guidance_is_context_not_reply_rewrite():
    context = dewey_chat._build_hardware_entity_context(
        "Did Nintendo have an arcade cabinet with Duck Hunt in it?"
    )

    assert "Duck Hunt accuracy rule" in context
    assert "Vs. Duck Hunt" in context
    assert "Nintendo VS. System" in context
    assert "PlayChoice-10" in context
    removed_hook = "_correct_" + "duck_hunt_arcade_reply"
    assert not hasattr(dewey_chat, removed_hook)


def test_what_about_playchoice_gets_hardware_context():
    context = dewey_chat._build_hardware_entity_context("What about PlayChoice?")

    assert "PlayChoice-10" in context
    assert "arcade cabinet/system" in context


def test_robotron_alias_resolves_local_cabinet_images():
    urls = dewey_chat._resolve_local_images("Robotron", "Arcade - Cabinet", limit=3)

    assert urls
    assert all("/api/launchbox/image/" in url for url in urls)
    assert any("Robotron_" in url for url in urls)


def test_dewey_image_index_parser_accepts_new_manifest_shape():
    parsed = dewey_chat._parse_dewey_image_index({
        "manifest": {"version": 2},
        "entries": [
            {
                "title_key": "pacman 25th anniversary edition",
                "image_type_key": "screenshot gameplay",
                "relative_path": "LaunchBox/Images/Arcade MAME/Screenshot - Gameplay/Pac-Man_ 25th Anniversary Edition-01.png",
            }
        ],
    })

    assert parsed[("pacman 25th anniversary edition", "screenshot gameplay")] == [
        "Arcade MAME/Screenshot - Gameplay/Pac-Man_ 25th Anniversary Edition-01.png"
    ]


def test_dewey_image_index_parser_accepts_video_manifest_entries():
    parsed = dewey_chat._parse_dewey_image_index({
        "manifest": {"version": 3},
        "entries": [
            {
                "title_key": "robotron 2084",
                "image_type_key": "video",
                "relative_path": "LaunchBox/Videos/Arcade MAME/Robotron_ 2084-01.mp4",
            }
        ],
    })

    assert parsed[("robotron 2084", "video")] == [
        "Arcade MAME/Robotron_ 2084-01.mp4"
    ]


def test_dewey_video_url_matches_gateway_build_video_url_grammar():
    url = dewey_chat._make_local_video_url(
        "Arcade MAME/Pac-Man: 25th Anniversary Edition-01.mp4"
    )

    assert url == (
        "/api/launchbox/video/"
        "Arcade%20MAME/Pac-Man%3A%2025th%20Anniversary%20Edition-01.mp4"
    )


def test_dewey_image_index_parser_keeps_legacy_array_shape():
    parsed = dewey_chat._parse_dewey_image_index([
        {
            "game_title": "Robotron 2084",
            "image_type": "Arcade - Cabinet",
            "relative_path": "Dewey Images Artwork for Arcade Assistant General Questions/Arcade MAME/Arcade - Cabinet/Robotron 2084-01.png",
        }
    ])

    assert parsed[("robotron 2084", "arcade cabinet")] == [
        "Arcade MAME/Arcade - Cabinet/Robotron 2084-01.png"
    ]


def test_vs_duck_hunt_alias_resolves_arcade_cabinet_images():
    verdict = classifier.classify("Can I see a picture of a Vs. Duck Hunt cabinet?")
    media_request = verdict["slots"]
    urls = dewey_chat._resolve_media_request_images(media_request, limit=3)

    assert urls
    assert all("/api/launchbox/image/" in url for url in urls)
    assert any("Vs.%20Duck%20Hunt" in url for url in urls)


def test_video_media_request_resolves_video_snap_before_image_alternates(monkeypatch):
    _patch_media_index(
        monkeypatch,
        {
            ("robotron 2084", "video"): ["Arcade MAME/Robotron_ 2084-01.mp4"],
            ("robotron 2084", "screenshot gameplay"): [
                "Arcade MAME/Screenshot - Gameplay/Robotron_ 2084-01.png"
            ],
        },
    )

    media_request = {"game_title": "Robotron 2084", "media_type": "video"}
    resolved = dewey_chat._resolve_turn_gallery_media(media_request, limit=6)

    assert resolved["status"] == "ok"
    assert resolved["gallery_images"] == []
    assert resolved["gallery_media"][0]["kind"] == "video"
    assert resolved["gallery_media"][0]["videoUrl"] == (
        "/api/launchbox/video/Arcade%20MAME/Robotron_%202084-01.mp4"
    )
    assert resolved["gallery_media"][0]["poster"] == (
        "http://127.0.0.1:8787/api/launchbox/image/"
        "Arcade%20MAME/Screenshot%20-%20Gameplay/Robotron_%202084-01.png"
    )

    context = dewey_chat._build_grounded_media_context(
        media_request,
        resolved["gallery_images"],
        resolved["gallery_media"],
    )
    reply = dewey_chat._build_media_reply(
        media_request,
        resolved["gallery_images"],
        resolved["gallery_media"],
    )

    assert "status: ok" in context
    assert "resolved video count: 1" in context
    assert "gameplay video snap" in reply
    assert "not enabled" not in context.lower()
    assert "not enabled" not in reply.lower()


def test_video_media_request_falls_back_to_labeled_stills_on_video_miss(monkeypatch):
    _patch_media_index(
        monkeypatch,
        {
            ("robotron 2084", "screenshot gameplay"): [
                "Arcade MAME/Screenshot - Gameplay/Robotron_ 2084-01.png"
            ],
            ("robotron 2084", "arcade cabinet"): [
                "Arcade MAME/Arcade - Cabinet/Robotron_ 2084-01.png"
            ],
        },
    )

    media_request = {"game_title": "Robotron 2084", "media_type": "video"}
    resolved = dewey_chat._resolve_turn_gallery_media(media_request, limit=6)
    reply = dewey_chat._build_media_reply(
        media_request,
        resolved["gallery_images"],
        resolved["gallery_media"],
    )
    context = dewey_chat._build_grounded_media_context(
        media_request,
        resolved["gallery_images"],
        resolved["gallery_media"],
    )

    assert resolved["status"] == "miss"
    assert resolved["gallery_media"] == []
    assert any("Screenshot%20-%20Gameplay" in url for url in resolved["gallery_images"])
    assert any("Arcade%20-%20Cabinet" in url for url in resolved["gallery_images"])
    assert "local still-image alternate" in reply
    assert "still images, not video" in context


def test_video_media_request_reports_unavailable_without_old_video_fence(monkeypatch):
    _patch_media_index(monkeypatch, {})

    media_request = {"game_title": "Robotron 2084", "media_type": "video"}
    resolved = dewey_chat._resolve_turn_gallery_media(media_request, limit=6)
    context = dewey_chat._build_grounded_media_context(
        media_request,
        resolved["gallery_images"],
        resolved["gallery_media"],
    )

    assert resolved["status"] == "unavailable"
    assert "status: unavailable" in context
    assert "video resolution is not enabled" not in context.lower()


def test_grounded_media_context_uses_catalog_when_image_index_misses(monkeypatch, tmp_path):
    _patch_media_index(
        monkeypatch,
        {
            ("galaga", "arcade cabinet"): [
                "Arcade MAME/Arcade - Cabinet/Galaga-01.png"
            ],
        },
    )

    catalog_path = tmp_path / "dewey_knowledge_index.json"
    _write_knowledge_catalog(
        catalog_path,
        [
            {
                "title": "Tron",
                "platform": "Arcade",
                "flags": {
                    "HasCabinet": True,
                    "HasControlPanel": True,
                    "HasBoxArt": True,
                },
                "videoCount": 1,
            }
        ],
    )
    monkeypatch.setenv("DEWEY_KNOWLEDGE_STORE_PATH", str(catalog_path))
    dewey_chat._DEWEY_KNOWLEDGE_STORE_CACHE.clear()

    context = dewey_chat._build_grounded_media_context(
        {"game_title": "Tron", "media_type": "Arcade - Cabinet"},
        [],
        [],
    )

    assert "status: ok" in context
    assert "This game has: cabinet photos, control panel, box art, video snap" in context
    assert "do not say the archive lacks this game" in context


def test_greg_pacman_gameplay_phrasings_resolve_video_gallery_media(monkeypatch):
    _patch_media_index(
        monkeypatch,
        {
            ("pac man", "video"): ["Arcade MAME/Pac-Man-01.mp4"],
            ("pac man", "screenshot gameplay"): [
                "Arcade MAME/Screenshot - Gameplay/Pac-Man-01.png"
            ],
        },
    )

    for message in (
        "what does Pac-Man look like with gameplay?",
        "Can you show me gameplay of Pac-Man?",
    ):
        verdict = classifier.classify(message)
        media_request = dewey_chat._prefer_motion_media_for_chat(message, verdict["slots"])
        resolved = dewey_chat._resolve_turn_gallery_media(media_request, limit=6)

        assert verdict["intent"] == "media_request"
        assert media_request["media_type"] == "video"
        assert resolved["status"] == "ok"
        assert resolved["gallery_media"][0]["videoUrl"] == "/api/launchbox/video/Arcade%20MAME/Pac-Man-01.mp4"
        assert resolved["gallery_media"][0]["poster"].endswith("/Arcade%20MAME/Screenshot%20-%20Gameplay/Pac-Man-01.png")


def test_greg_gameplay_snapless_title_names_honest_video_miss(monkeypatch):
    _patch_media_index(
        monkeypatch,
        {
            ("pac man", "screenshot gameplay"): [
                "Arcade MAME/Screenshot - Gameplay/Pac-Man-01.png"
            ],
        },
    )

    message = "Can you show me gameplay of Pac-Man?"
    verdict = classifier.classify(message)
    media_request = dewey_chat._prefer_motion_media_for_chat(message, verdict["slots"])
    resolved = dewey_chat._resolve_turn_gallery_media(media_request, limit=6)
    reply = dewey_chat._build_media_reply(
        media_request,
        resolved["gallery_images"],
        resolved["gallery_media"],
    )

    assert resolved["status"] == "miss"
    assert "Pac-Man" in reply
    assert "could not find a local gameplay video snap" in reply
    assert resolved["gallery_images"]


def test_greg_gameplay_unavailable_is_honest_without_video_disabled_copy(monkeypatch):
    _patch_media_index(monkeypatch, {})

    message = "Can you show me gameplay of Pac-Man?"
    verdict = classifier.classify(message)
    media_request = dewey_chat._prefer_motion_media_for_chat(message, verdict["slots"])
    resolved = dewey_chat._resolve_turn_gallery_media(media_request, limit=6)
    context = dewey_chat._build_grounded_media_context(
        media_request,
        resolved["gallery_images"],
        resolved["gallery_media"],
    )

    assert resolved["status"] == "unavailable"
    assert "status: unavailable" in context
    assert "video resolution is not enabled" not in context.lower()


def test_packmate_alias_resolves_to_pacman_for_cabinet_media():
    aliases = load_title_aliases()
    verdict = classifier.classify("Well, I'm just wondering, what does a packmate cabinet look like?")
    media_request = verdict["slots"]

    assert aliases["packmate"] == "Pac-Man"
    assert apply_title_alias("packmate", aliases=aliases) == "Pac-Man"
    assert verdict["intent"] == "media_request"
    assert media_request["game_title"] == "Pac-Man"
    assert media_request["media_type"] == "Arcade - Cabinet"


def test_ms_packman_alias_resolves_to_ms_pacman_for_cabinet_media():
    aliases = load_title_aliases()
    verdict = classifier.classify("Show me a Ms. Packman arcade cabinet.")
    media_request = verdict["slots"]

    assert aliases["ms packman"] == "Ms. Pac-Man"
    assert apply_title_alias("Ms. Packman", aliases=aliases) == "Ms. Pac-Man"
    assert verdict["intent"] == "media_request"
    assert media_request["game_title"] == "Ms. Pac-Man"
    assert media_request["media_type"] == "Arcade - Cabinet"
    assert media_request["platform"] == "Arcade"


def test_greg_packmate_then_that_transcript_attaches_cabinet_and_video(monkeypatch):
    _patch_media_index(
        monkeypatch,
        {
            ("pac man", "arcade cabinet"): [
                "Arcade MAME/Arcade - Cabinet/Pac-Man-01.png"
            ],
            ("pac man", "screenshot gameplay"): [
                "Arcade MAME/Screenshot - Gameplay/Pac-Man-01.png"
            ],
            ("pac man", "video"): ["Arcade MAME/Pac-Man-01.mp4"],
        },
    )

    first_message = "Well, I'm just wondering, what does a packmate cabinet look like?"
    first_verdict = classifier.classify(first_message)
    first_request = first_verdict["slots"]
    first_resolved = dewey_chat._resolve_turn_gallery_media(first_request, limit=6)

    assert first_verdict["intent"] == "media_request"
    assert first_request["game_title"] == "Pac-Man"
    assert first_resolved["status"] == "ok"
    assert first_resolved["gallery_images"][0].endswith("/Arcade%20MAME/Arcade%20-%20Cabinet/Pac-Man-01.png")

    follow_up = "Can you show me gameplay of that?"
    active_subject = {"title": first_request["game_title"], "platform": "Arcade MAME", "visual_intent": "cabinet"}
    follow_up_verdict = classifier.classify(follow_up, active_subject=active_subject, has_prior_turns=True)
    follow_up_request = dewey_chat._prefer_motion_media_for_chat(follow_up, follow_up_verdict["slots"])
    follow_up_resolved = dewey_chat._resolve_turn_gallery_media(follow_up_request, limit=6)

    assert follow_up_verdict["intent"] == "media_request"
    assert follow_up_request["game_title"] == "Pac-Man"
    assert follow_up_request["media_type"] == "video"
    assert follow_up_resolved["status"] == "ok"
    assert follow_up_resolved["gallery_media"][0]["videoUrl"] == "/api/launchbox/video/Arcade%20MAME/Pac-Man-01.mp4"


def test_history_fallback_supplies_active_subject_for_pronoun_gameplay():
    history = [
        dewey_chat.DeweyChatTurn(
            role="user",
            content="what does Pac-Man look like with gameplay?",
        )
    ]

    active_subject = dewey_chat._derive_active_subject_from_history(history)
    verdict = classifier.classify(
        "Can you show me gameplay of that?",
        active_subject=active_subject,
        has_prior_turns=True,
    )
    media_request = dewey_chat._prefer_motion_media_for_chat(
        "Can you show me gameplay of that?",
        verdict["slots"],
    )

    assert active_subject is not None
    assert active_subject.title == "Pac-Man"
    assert verdict["intent"] == "media_request"
    assert media_request["game_title"] == "Pac-Man"
    assert media_request["media_type"] == "video"


def test_titleless_pronoun_gameplay_without_subject_stays_unresolved():
    history = [
        dewey_chat.DeweyChatTurn(role="user", content="Thanks, that helped."),
    ]

    active_subject = dewey_chat._derive_active_subject_from_history(history)
    verdict = classifier.classify(
        "Can you show me gameplay of that?",
        active_subject=active_subject,
        has_prior_turns=True,
    )

    assert active_subject is None
    assert dewey_chat._media_request_from_verdict(verdict) is None


def test_missing_image_reply_is_helpful_not_braintrust():
    reply = dewey_chat._build_media_reply(
        {
            "game_title": "robotron 2084",
            "media_type": "Arcade - Cabinet",
        },
        [],
    )

    assert "braintrust" not in reply.lower()
    assert "mind rephrasing" not in reply.lower()
    assert "Robotron" in reply
    assert "twin-joystick" in reply


def test_deterministic_media_request_overrides_wrong_tool_media_type():
    verdict = classifier.classify("Can you show me a picture of what Robotron 84 would look like?")
    media_request = verdict["slots"]

    images = dewey_chat._resolve_turn_gallery_images(
        media_request,
        "Robotron: 2084",
        "Arcade - Controls Information",
        limit=6,
    )

    assert images
    assert any("Arcade%20-%20Cabinet" in url for url in images)
    assert any("Screenshot%20-%20Gameplay" in url for url in images)
    assert all("Controls%20Information" not in url for url in images)


def test_playchoice_missing_image_reply_is_hardware_aware():
    reply = dewey_chat._build_media_reply(
        {
            "game_title": "PlayChoice-10",
            "media_type": "Arcade - Cabinet",
            "entity_kind": "hardware",
        },
        [],
    )

    assert "braintrust" not in reply.lower()
    assert "game-entry" not in reply.lower()
    assert "PlayChoice-10" in reply
    assert "Nintendo arcade cabinet/system" in reply
    assert "local cabinet images" in reply


async def test_sse_done_payload_includes_gallery_images():
    chunks = []
    async for chunk in dewey_chat._stream_sse(
        "Found it.",
        chunk_size=128,
        gallery_images=["/api/launchbox/image/Arcade/Arcade%20-%20Cabinet/Robotron_%202084-01.png"],
    ):
        chunks.append(chunk)

    done_events = [
        chunk for chunk in chunks
        if '"done": true' in chunk
    ]
    assert done_events

    payload = json.loads(done_events[-1].removeprefix("data: ").strip())
    assert payload["done"] is True
    assert payload["gallery_images"] == [
        "/api/launchbox/image/Arcade/Arcade%20-%20Cabinet/Robotron_%202084-01.png"
    ]


async def test_sse_done_payload_carries_gallery_media_without_polluting_gallery_images():
    video_media = [
        {
            "kind": "video",
            "type": "Video",
            "url": "/api/launchbox/video/Arcade%20MAME/Robotron_%202084-01.mp4",
            "videoUrl": "/api/launchbox/video/Arcade%20MAME/Robotron_%202084-01.mp4",
            "source": "local",
        }
    ]
    chunks = []
    async for chunk in dewey_chat._stream_sse(
        "Found it.",
        chunk_size=128,
        gallery_images=[],
        gallery_media=video_media,
    ):
        chunks.append(chunk)

    done_events = [
        chunk for chunk in chunks
        if '"done": true' in chunk
    ]
    assert done_events

    payload = json.loads(done_events[-1].removeprefix("data: ").strip())
    assert payload["done"] is True
    assert "gallery_images" not in payload
    assert payload["gallery_media"] == video_media
