import pytest

from backend.services import dewey_intent_classifier as classifier


@pytest.mark.parametrize(
    ("utterance", "expected_target", "chip_renderable"),
    [
        ("Chuck, my joystick buttons are mapped wrong.", "controller_chuck", True),
        ("Can Control-a-Chuck help fix player two wiring?", "controller_chuck", True),
        ("The control panel encoder needs pin mapping help.", "controller_chuck", True),
        ("Wizard needs to remap my Xbox controller.", "console_wizard", True),
        ("Set up an 8BitDo gamepad profile for me.", "console_wizard", True),
        ("My PlayStation controller is broken in the menu.", "console_wizard", True),
        ("Gunner needs to calibrate the light gun.", "gunner", True),
        ("Retro Shooter calibration is way off.", "gunner", True),
        ("The LEDs need a new attract scene.", "led_blinky", True),
        ("LED Blinky should fix the cabinet lights.", "led_blinky", True),
        ("LoRa should launch Robotron.", "launchbox", True),
        ("Import this ROM into LaunchBox.", "launchbox", True),
        ("Vicky needs a new voice macro.", "voice", True),
        ("My microphone voice commands are not working.", "voice", True),
        ("Doc, run diagnostics on the cabinet logs.", "doc", True),
        ("System health needs a crash report check.", "doc", True),
        ("Ask Sam for the high score leaderboard.", "sam", True),
        ("Can Scorekeeper Sam build a tournament bracket?", "sam", True),
    ],
)
def test_route_handoff_targets(utterance, expected_target, chip_renderable):
    verdict = classifier.classify(utterance)

    assert verdict["intent"] == "route_handoff"
    assert verdict["slots"]["targetGem"] == expected_target
    assert verdict["slots"]["chipRenderable"] is chip_renderable


@pytest.mark.parametrize(
    ("utterance", "expected_intent"),
    [
        ("Any gaming news today?", "news_query"),
        ("What are the latest arcade headlines?", "news_query"),
        ("Look at the screen.", "screen_look"),
        ("What do you see?", "screen_look"),
        ("Help me with this boss.", "coach_request"),
        ("What should I do?", "coach_request"),
        ("Give me a tip.", "coach_request"),
        ("Give me Robotron trivia.", "trivia_request"),
        ("Quiz me on Galaga questions.", "trivia_request"),
        ("What about PlayChoice?", "hardware_entity"),
        ("Did Nintendo have an arcade cabinet with Duck Hunt in it?", "hardware_entity"),
        ("Tell me about Robotron.", "lore_question"),
        ("Who made Mortal Kombat?", "lore_question"),
        ("Compare the arcade version of Galaga with the home version.", "lore_question"),
        ("Hey Dewey, how are you doing?", "open_chat"),
        ("Thanks, that helps.", "open_chat"),
        ("The cabinet looks great tonight.", "open_chat"),
        # DEWEY-FRONTDOOR-02 siblings: casual mentions of media nouns without a
        # title or a show-verb must stay conversational.
        ("That marquee was beautiful back in the day.", "open_chat"),
        ("The marquee lights make the room glow.", "open_chat"),
        ("My cabinet is my pride and joy.", "open_chat"),
    ],
)
def test_non_route_front_door_intents(utterance, expected_intent):
    assert classifier.classify(utterance)["intent"] == expected_intent


@pytest.mark.parametrize(
    ("utterance", "expected_title", "expected_media_type"),
    [
        ("Can you show me pictures of a Robotron cabinet?", "robotron 2084", "Arcade - Cabinet"),
        ("Can you show me a picture of what Robotron 84 would look like?", "robotron 2084", "Arcade - Cabinet"),
        ("Can I see a picture of a PlayChoice cabinet?", "PlayChoice-10", "Arcade - Cabinet"),
        ("He showed me the arcade cabinet for Mortal Kombat.", "mortal kombat", "Arcade - Cabinet"),
        ("Show me Pacman gameplay screenshots.", "Pac-Man", "Screenshot - Gameplay"),
        ("Can I see the marquee for Street Fighter 2?", "Street Fighter II", "Arcade - Marquee"),
        ("Show me the Galaga logo.", "galaga", "Clear Logo"),
        ("Show me a flyer for Donkey Kong.", "donkey kong", "Advertisement Flyer - Front"),
        ("Play a video of Robotron moving.", "robotron 2084", "video"),
    ],
)
def test_media_requests_are_classified(utterance, expected_title, expected_media_type):
    verdict = classifier.classify(utterance)

    assert verdict["intent"] == "media_request"
    assert verdict["slots"]["game_title"].lower() == expected_title.lower()
    assert verdict["slots"]["media_type"] == expected_media_type


def test_contextual_media_request_uses_active_subject():
    verdict = classifier.classify(
        "I would like to see the cabinet.",
        active_subject={"title": "Mortal Kombat", "platform": "Arcade", "visual_intent": ""},
    )

    assert verdict["intent"] == "media_request"
    assert verdict["slots"]["game_title"] == "Mortal Kombat"
    assert verdict["slots"]["media_type"] == "Arcade - Cabinet"


def test_contextual_gameplay_request_strips_active_media_suffix():
    verdict = classifier.classify(
        "Can you show me screenshots of gameplay?",
        active_subject={"title": "Donkey Kong Cabinet", "platform": "Arcade", "visual_intent": "gameplay"},
    )

    assert verdict["intent"] == "media_request"
    assert verdict["slots"]["game_title"] == "Donkey Kong"
    assert verdict["slots"]["media_type"] == "Screenshot - Gameplay"


def test_visual_overview_requests_get_cabinet_and_gameplay_slots():
    verdict = classifier.classify("Can you show me a picture of what Robotron 84 would look like?")

    assert verdict["intent"] == "media_request"
    assert verdict["slots"]["media_types"] == ["Arcade - Cabinet", "Screenshot - Gameplay"]


def test_dewey_13_media_and_lore_keep_priority_over_screen_look():
    assert classifier.classify("Show me Pac-Man gameplay screenshots.")["intent"] == "media_request"
    assert classifier.classify("Tell me about Pac-Man.")["intent"] == "lore_question"


def test_coach_1_priority_keeps_existing_front_door_routes():
    assert classifier.classify("What do you see?")["intent"] == "screen_look"
    assert classifier.classify("Show me Pac-Man gameplay screenshots.")["intent"] == "media_request"
    assert classifier.classify("Help me fix my controller.")["intent"] == "route_handoff"
    assert classifier.classify("Tell me about Pac-Man.")["intent"] == "lore_question"


def test_invalid_route_tag_has_no_classifier_route():
    assert classifier.route_for_tag("not_a_real_specialist") is None


def test_known_route_tag_validates_to_registry_target():
    route = classifier.route_for_tag("led_blinky")

    assert route is not None
    assert route["targetGem"] == "led_blinky"
    assert route["chipRenderable"] is True
