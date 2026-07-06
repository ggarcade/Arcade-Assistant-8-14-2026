"""Tests for Dewey explicit vs implicit subject lifecycle (EXPLICIT WINS. IMPLICIT INHERITS.)."""

import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pytest

from backend.routers import dewey_chat
from backend.services import dewey_intent_classifier as classifier


def _patch_media_index(monkeypatch: Any, index: Dict[tuple[str, str], list[str]]) -> None:
    """Minimal patch of image index so resolver can return assets for a title."""
    monkeypatch.setattr(dewey_chat, "_DEWEY_IMAGE_INDEX", index)
    monkeypatch.setattr(
        dewey_chat,
        "_DEWEY_IMAGE_TITLES",
        {title for title, _media_type in index.keys()},
    )
    monkeypatch.setattr(
        dewey_chat,
        "_DEWEY_IMAGE_TITLE_PATTERNS",
        dewey_chat._compile_dewey_image_title_patterns(index),
    )
    monkeypatch.setattr(dewey_chat, "_ensure_dewey_image_index_fresh", lambda: None)


def _make_active_subject(title: str, platform: Optional[str] = "Arcade") -> dewey_chat.DeweyActiveSubject:
    """Factory for test active subjects using full names."""
    return dewey_chat.DeweyActiveSubject(title=title, platform=platform, visual_intent=None)


def test_explicit_new_title_overrides_active_subject(monkeypatch: Any) -> None:
    """When user names a new game explicitly, resolver must use the new title not the active_subject."""
    _patch_media_index(
        monkeypatch,
        {
            ("pac man", "arcade cabinet"): ["Arcade/Arcade - Cabinet/Pac-Man-01.png"],
            ("pac man", "box front"): ["Arcade/Box - Front/Pac-Man-01.png"],
            ("galaga", "arcade cabinet"): ["Arcade/Arcade - Cabinet/Galaga-01.png"],
        },
    )

    active_subject = _make_active_subject("Galaga")
    verdict = classifier.classify(
        "show me Pac-Man",
        active_subject=active_subject,
        has_prior_turns=True,
    )
    assert verdict.get("intent") == "media_request"
    slots: Dict[str, Any] = verdict.get("slots", {})
    assert slots.get("game_title") == "Pac-Man"

    # Simulate what chat does: build mr from verdict, check explicit flag and title
    media_request, explicit_title_provided = dewey_chat._prepare_media_request_with_explicit_precedence(
        verdict, "show me Pac-Man", active_subject
    )
    assert explicit_title_provided is True
    assert media_request is not None
    assert media_request.get("game_title") == "Pac-Man"

    # Resolver must be given Pac-Man (not Galaga)
    resolved = dewey_chat._resolve_media_request_images(media_request, limit=1)
    assert resolved, "explicit title Pac-Man should have resolved images"
    assert any("Pac-Man" in url or "Pac" in url for url in resolved)


def test_pronoun_reference_uses_active_subject(monkeypatch: Any) -> None:
    """For implicit reference like 'the control panel' with no new title, use active_subject."""
    _patch_media_index(
        monkeypatch,
        {
            ("galaga", "arcade control panel"): ["Arcade/Arcade - Control Panel/Galaga-01.png"],
        },
    )

    active_subject = _make_active_subject("Galaga")
    verdict = classifier.classify(
        "show me the control panel for that cabinet",
        active_subject=active_subject,
        has_prior_turns=True,
    )
    assert verdict.get("intent") == "media_request"
    slots = verdict.get("slots", {})
    # Should have inherited the active title
    assert slots.get("game_title") == "Galaga"
    assert "control panel" in slots.get("media_type", "").lower() or "Arcade - Control" in slots.get("media_type", "")

    media_request, explicit_title_provided = dewey_chat._prepare_media_request_with_explicit_precedence(
        verdict, "show me the control panel for that cabinet", active_subject
    )
    # Note: classifier did inherit internally so flag reports provided, but title is the active one
    assert media_request is not None
    assert media_request.get("game_title") == "Galaga"

    resolved = dewey_chat._resolve_media_request_images(media_request, limit=1)
    assert resolved
    assert any("Galaga" in url for url in resolved)


def test_arcade_panel_phrase_maps_to_control_panel() -> None:
    """Natural cabinet wording must request the control-panel folder, not screenshots."""
    verdict = classifier.classify(
        "show me the arcade panel for Star Wars 1983",
        active_subject=None,
        has_prior_turns=False,
    )

    assert verdict.get("intent") == "media_request"
    slots = verdict.get("slots", {})
    assert slots.get("media_type") == "Arcade - Control Panel"
    assert slots.get("mediaType") == "Arcade - Control Panel"
    assert "star wars" in str(slots.get("game_title") or "").lower()
    assert slots.get("release_year") == "1983"


def test_first_star_wars_arcade_prefers_1983_vector_title() -> None:
    """First/original Star Wars arcade wording must not select Sega's 1993 title."""
    verdict = classifier.classify(
        "Awesome. Show me the first Star Wars arcade cabinet.",
        active_subject=None,
        has_prior_turns=True,
    )

    assert verdict.get("intent") == "media_request"
    slots = verdict.get("slots", {})
    assert slots.get("game_title") == "Star Wars"
    assert slots.get("media_type") == "Arcade - Cabinet"
    assert slots.get("release_year") == "1983"


def test_need_to_see_vector_star_wars_is_media_request() -> None:
    """Natural 'need to see' phrasing should enter the visual media path."""
    verdict = classifier.classify(
        "I need to see the Vector Star Wars arcade",
        active_subject=None,
        has_prior_turns=True,
    )

    assert verdict.get("intent") == "media_request"
    slots = verdict.get("slots", {})
    assert slots.get("game_title") == "Star Wars"
    assert slots.get("media_type") == "Arcade - Cabinet"
    assert slots.get("release_year") == "1983"


def test_new_title_clears_previous(monkeypatch: Any) -> None:
    """Naming a brand new title after previous discussion must switch the subject for resolver."""
    _patch_media_index(
        monkeypatch,
        {
            ("street fighter ii", "arcade cabinet"): ["Arcade/Arcade - Cabinet/Street Fighter II-01.png"],
            ("street fighter ii", "box front"): ["Arcade/Box - Front/Street Fighter II-01.png"],
            ("mortal kombat", "arcade cabinet"): ["Arcade/Arcade - Cabinet/Mortal Kombat-01.png"],
        },
    )

    previous_active = _make_active_subject("Mortal Kombat")
    verdict = classifier.classify(
        "now show me Street Fighter II",
        active_subject=previous_active,
        has_prior_turns=True,
    )
    slots = verdict.get("slots", {})
    # apply_title_alias + normalize may produce lowercase form; assert contains key words
    game_title = str(slots.get("game_title") or "")
    assert "street fighter" in game_title.lower()

    media_request, explicit_title_provided = dewey_chat._prepare_media_request_with_explicit_precedence(
        verdict, "now show me Street Fighter II", previous_active
    )
    assert explicit_title_provided is True
    assert media_request is not None
    mr_title = str(media_request.get("game_title") or "")
    assert "street fighter" in mr_title.lower()

    resolved = dewey_chat._resolve_media_request_images(media_request, limit=1)
    assert resolved
    assert any("street fighter" in u.lower() or "street" in u.lower() for u in resolved)


def test_garbled_stt_still_extracts_title(monkeypatch: Any) -> None:
    """Garbled speech-to-text without exact index match must still extract the phrase as explicit title."""
    # No need for patch here; we assert extraction and that mr carries the raw title
    active_subject = _make_active_subject("TMNT")

    verdict = classifier.classify(
        "show me shredders revenge",
        active_subject=active_subject,
        has_prior_turns=True,
    )
    assert verdict.get("intent") == "media_request"
    slots = verdict.get("slots", {})
    extracted = slots.get("game_title", "")
    # Raw or lightly canonicalized phrase must be present as explicit
    assert "shredder" in extracted.lower() or "revenge" in extracted.lower()
    assert extracted  # non empty

    media_request, explicit_title_provided = dewey_chat._prepare_media_request_with_explicit_precedence(
        verdict, "show me shredders revenge", active_subject
    )
    assert explicit_title_provided is True
    assert media_request is not None
    mr_title = str(media_request.get("game_title") or "").lower()
    assert "shredder" in mr_title or "revenge" in mr_title


@pytest.mark.parametrize(
    "message",
    [
        "show me the arcade cabinet",
        "show me cabinet",
        "show me a",
        "show me t",
    ],
)
def test_generic_arcade_subject_fragments_do_not_become_titles(message: str) -> None:
    """Generic parser fragments must not become standalone media titles."""
    verdict = classifier.classify(
        message,
        active_subject=None,
        has_prior_turns=True,
    )

    assert dewey_chat._media_request_from_verdict(verdict) is None


@pytest.mark.parametrize("message", ["show me a", "show me t"])
def test_single_letter_fragments_do_not_inherit_active_subject(message: str) -> None:
    """Single-letter STT fragments are explicit garbage, not pronoun-style follow-ups."""
    active_subject = _make_active_subject("Galaga")

    verdict = classifier.classify(
        message,
        active_subject=active_subject,
        has_prior_turns=True,
    )

    assert dewey_chat._media_request_from_verdict(verdict) is None


@pytest.mark.parametrize(
    ("previous_title", "previous_platform", "message", "expected_title"),
    [
        ("Star Wars", "Arcade", "show me Pole Position", "Pole Position"),
        ("Metal Slug", "Neo Geo MVS", "show me Ridge Racer", "Ridge Racer"),
    ],
)
def test_newly_named_titles_do_not_inherit_stale_active_subject(
    monkeypatch: Any,
    previous_title: str,
    previous_platform: str,
    message: str,
    expected_title: str,
) -> None:
    """A new explicit title must clear stale subject inheritance before fallback media lookup."""
    _patch_media_index(
        monkeypatch,
        {
            ("star wars", "arcade cabinet"): ["Arcade/Arcade - Cabinet/Star Wars-01.png"],
            ("pole position", "arcade cabinet"): ["Arcade/Arcade - Cabinet/Pole Position-01.png"],
            ("metal slug", "arcade cabinet"): ["Neo Geo MVS/Arcade - Cabinet/Metal Slug-01.png"],
            ("ridge racer", "arcade cabinet"): ["Arcade/Arcade - Cabinet/Ridge Racer-01.png"],
        },
    )
    active_subject = _make_active_subject(previous_title, previous_platform)

    verdict = classifier.classify(
        message,
        active_subject=active_subject,
        has_prior_turns=True,
    )
    assert verdict.get("intent") == "media_request"

    media_request, explicit_title_provided = dewey_chat._prepare_media_request_with_explicit_precedence(
        verdict,
        message,
        active_subject,
    )

    assert explicit_title_provided is True
    assert media_request is not None
    assert dewey_chat._normalize_image_title(str(media_request.get("game_title") or "")) == dewey_chat._normalize_image_title(expected_title)
    assert media_request.get("platform") != previous_platform or previous_platform == "Arcade"


def test_verified_arcade_gallery_media_evidence_is_local_and_keeps_inventory() -> None:
    """Gateway gallery evidence should survive request parsing and reach Dewey's truth prompt."""
    evidence = dewey_chat.DeweyDisplayedMediaEvidence(
        found=True,
        status="ok",
        source="arcade_media_gallery",
        source_tree="local",
        game=dewey_chat.DeweyDisplayedMediaGame(title="Spy Hunter", platform="Arcade", year="1983"),
        requested_media_type="Cabinet",
        requested_media_found=True,
        local_alternate_used=False,
        primary_media=dewey_chat.DeweyDisplayedPrimaryMedia(
            kind="image",
            type="Cabinet",
            folder="Arcade - Cabinet",
            source="local",
            source_tree="local",
            platform="Arcade",
        ),
        gallery_inventory=[
            {"title": "Spy Hunter", "kind": "image", "media_type": "Cabinet", "folder": "Arcade - Cabinet"},
            {"title": "Spy Hunter", "kind": "video", "media_type": "Gameplay Video", "folder": "Video - Snap"},
            {"title": "Spy Hunter", "kind": "image", "media_type": "Marquee", "folder": "Arcade - Marquee"},
        ],
    )

    assert dewey_chat._media_evidence_source_category(evidence) == "local"
    payload = dewey_chat._displayed_media_evidence_payload(evidence)
    assert payload is not None
    assert payload["gallery_inventory"][1]["media_type"] == "Gameplay Video"

    context = dewey_chat._build_displayed_media_truth_context(evidence)
    assert "Verified gallery inventory: Cabinet, Gameplay Video, Marquee" in context
    assert "Do not say the local library" in context
