"""DEWEY-SEQUEL-01 contracts: arabic<->roman sequel spellings resolve to real catalog cells.

Three seams under test:
1. numeral_title_variants - the shared respelling generator (gap-filler contract).
2. Classifier patterns - message spellings reach the real index key without
   hijacking cross-numbered real pairs (mega man x vs mega man 10).
3. Chat lookup - candidate bridging and the strict-defaults slot bridge that
   keeps follow-up turns on the subtitled arcade catalog cell.
"""

from typing import Any, Dict

from backend.routers import dewey_chat
from backend.services import dewey_intent_classifier as classifier


def _patch_media_index(monkeypatch: Any, index: Dict[tuple[str, str], list[str]]) -> None:
    """Mirror of test_dewey_subject_lifecycle's minimal image-index patch."""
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


# --- 1. numeral_title_variants contract ------------------------------------


def test_numeral_variants_cover_both_directions():
    assert "street fighter 2" in classifier.numeral_title_variants("street fighter ii")
    assert "fatal fury ii" in classifier.numeral_title_variants("fatal fury 2")


def test_numeral_variants_swap_whole_tokens_only():
    # "2010" and "ii2" are single tokens, not sequel numbers.
    assert classifier.numeral_title_variants("street fighter 2010 the final fight") == []
    assert classifier.numeral_title_variants("street fighter ii2") == []


def test_numeral_variants_empty_for_no_numeral_titles():
    assert classifier.numeral_title_variants("galaga") == []
    assert classifier.numeral_title_variants("") == []


# --- 2. Classifier slot behavior (real artwork index) -----------------------


def test_street_fighter_2_slot_names_the_plain_title():
    verdict = classifier.classify("Can I see the marquee for Street Fighter 2?")

    assert verdict["intent"] == "media_request"
    assert verdict["slots"]["game_title"] == "Street Fighter II"
    assert verdict["slots"]["media_type"] == "Arcade - Marquee"


def test_roman_spelling_reaches_arabic_catalog_key():
    # The catalog labels the arcade game "fatal fury 2"; the roman spelling
    # only exists through the numeral-variant pass.
    verdict = classifier.classify("Show me the Fatal Fury II marquee.")

    assert verdict["intent"] == "media_request"
    assert verdict["slots"]["game_title"].lower() == "fatal fury 2"


def test_cross_numbered_real_pairs_keep_their_identities():
    # Mega Man X and Mega Man 10 are different games; the variant pass must
    # never respell one into the other.
    x_verdict = classifier.classify("Show me Mega Man X box art.")
    ten_verdict = classifier.classify("Show me Mega Man 10 box art.")

    assert x_verdict["slots"]["game_title"].lower() == "mega man x"
    assert ten_verdict["slots"]["game_title"].lower() == "mega man 10"


# --- 3. Chat lookup bridges --------------------------------------------------


def test_candidate_loop_bridges_numeral_spellings(monkeypatch: Any) -> None:
    # Live index shape: both spellings are real keys, but only the roman one
    # holds the requested media. The candidate loop must walk across.
    _patch_media_index(
        monkeypatch,
        {
            ("mortal kombat 2", "box front"): ["Sega Genesis/Box - Front/Mortal Kombat 2-01.png"],
            ("mortal kombat ii", "arcade marquee"): [
                "Arcade/Arcade - Marquee/Mortal Kombat II-01.jpg"
            ],
        },
    )
    # Isolate the candidate-loop contract from knowledge-store disambiguation.
    monkeypatch.setattr(
        dewey_chat,
        "_knowledge_disambiguated_title_for_media_request",
        lambda game_title, media_request=None: game_title,
    )

    urls = dewey_chat._resolve_local_images("Mortal Kombat 2", "Arcade - Marquee")

    assert urls, "numeral bridge should reach the roman-numeral catalog cell"
    assert "Mortal%20Kombat%20II-01.jpg" in urls[0] or "Mortal Kombat II-01.jpg" in urls[0]


def test_strict_defaults_bridge_follow_up_slot_to_arcade_cell():
    # Follow-up turns carry the subject in the slot, not the message.
    normalized = dewey_chat._apply_strict_artwork_title_defaults(
        {"game_title": "Street Fighter II", "media_type": "Arcade - Cabinet"},
        "show me the cabinet",
    )

    assert normalized["game_title"] == "Street Fighter II: The World Warrior"


def test_strict_defaults_message_form_still_maps_to_arcade_cell():
    # The bench ask: classifier slot is the plain title, message names SF2.
    normalized = dewey_chat._apply_strict_artwork_title_defaults(
        {"game_title": "Street Fighter II", "media_type": "Arcade - Marquee"},
        "show me the marquee for street fighter 2",
    )

    assert normalized["game_title"] == "Street Fighter II: The World Warrior"


def test_strict_defaults_slot_bridge_does_not_false_fire():
    # "Mario Party 2" contains "mario" and "2" but is not Super Mario Bros. 2;
    # "Street Fighter 2010" is its own NES game, not Street Fighter II.
    for slot_title in ("Mario Party 2", "Street Fighter 2010: The Final Fight"):
        normalized = dewey_chat._apply_strict_artwork_title_defaults(
            {"game_title": slot_title, "media_type": "Box - Front"},
            "show me the box art",
        )
        assert normalized["game_title"] == slot_title
