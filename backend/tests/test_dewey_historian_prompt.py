from backend.routers import dewey_chat


def _render_prompt() -> str:
    dewey_chat._prompt_cache.pop("dewey", None)
    dewey_chat._knowledge_cache.pop("dewey", None)
    return dewey_chat._render_system_prompt("Greg", "Likes arcade cabinet history")


def test_dewey_prompt_encourages_cabinet_aware_historian_answers():
    prompt = _render_prompt()

    assert "old-school arcade owner and historian" in prompt
    assert "standing beside the cabinet" in prompt
    assert "45-95 words" in prompt
    assert "Avoid empty praise" in prompt
    assert "Want to see the cabinet?" in prompt
    assert "Keep routing and technical-helper responses under 55 words" in prompt
    assert "Do not claim personal memories" in prompt
    assert "never pretend you personally ran a room in the 1980s" in prompt


def test_dewey_prompt_includes_target_history_anchors():
    prompt = _render_prompt()

    assert "Robotron: 2084: Williams, 1982" in prompt
    assert "Eugene Jarvis and Larry DeMar" in prompt
    assert "Vs. Duck Hunt existed as a Nintendo VS. System arcade release" in prompt
    assert "PlayChoice-10: Nintendo arcade cabinet/system" in prompt
    assert "Mortal Kombat: Midway, 1992" in prompt
    assert "Galaga: Namco, 1981" in prompt
    assert "Street Fighter II: Capcom, 1991" in prompt
    assert "Pong, Atari, 1972 is the first major commercial arcade video game hit" in prompt


def test_dewey_prompt_uses_backend_classified_routing_and_media():
    prompt = _render_prompt()

    assert "The backend classifies specialist handoffs before you answer" in prompt
    assert "Never append [ROUTE:] tags" in prompt
    assert "When a GROUNDED MEDIA CONTEXT section is supplied" in prompt
    assert "Do not call media tools, append [MEDIA:] tags" in prompt
    assert "gallery_images or gallery_media will be attached" in prompt
    assert "attached gameplay motion or video snap" in prompt
    assert "MEDIA FALLBACK TRUTH explicitly says `Media status: not_found`" in prompt
    assert "use at most one brief bridge that local pictures are not attached here" in prompt
    assert "video resolution is not enabled here" not in prompt


def test_dewey_prompt_defines_knowledge_priority():
    prompt = _render_prompt()

    assert "When DEWEY LIBRARY KNOWLEDGE context is supplied" in prompt
    assert "primary source of truth for that game in this cabinet" in prompt
    assert "When DEWEY COLLECTION AWARENESS context is supplied" in prompt
    assert "When DEWEY EXTERNAL KNOWLEDGE context is supplied" in prompt
    assert "local library knowledge first" in prompt
    assert "GROUNDED MEDIA CONTEXT is also supplied" in prompt
    assert "media context is the authority" in prompt


def test_dewey_prompt_acts_on_certainty_and_asks_on_ambiguity():
    prompt = _render_prompt()

    assert "Act on certainty, ask on ambiguity" in prompt
    assert "ARTWORK / MEDIA VERIFICATION RULES" in prompt
    assert "Retrieved candidates must be visually verified" in prompt
    assert 'say "Double-checking my archive..."' in prompt
    assert "The verified result is authoritative" in prompt
    assert "prioritize and use it when an image is attached or provided" in prompt
    assert "cabinet, marquee, control panel, coin-op, arcade, or MAME media" in prompt
    assert "definitive arcade wording and act immediately" in prompt
    assert "named console/platform, box art, cover art, cartridge, or home version" in prompt
    assert "definitive console wording and act immediately" in prompt
    assert '"Super Mario Bros." means the iconic NES side-scrolling platformer from 1985' in prompt
    assert '"Mario Bros." means the earlier arcade plumber game from 1983' in prompt
    assert "bare title remains ambiguous after strict title rules" in prompt
    assert "bare title is ambiguous across arcade and console contexts" not in prompt
    assert "NES/home game" not in prompt
    assert "Vs. Super Mario Bros. or PlayChoice-10" not in prompt
    assert "show me the Super Mario Bros arcade cabinet" in prompt
    assert "show me NES Super Mario Bros box art" in prompt
    assert "prefer the arcade version when one exists" not in prompt
