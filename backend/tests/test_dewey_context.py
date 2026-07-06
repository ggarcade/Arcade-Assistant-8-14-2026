import json

from backend.services.dewey.context_assembler import ContextAssembler, dewey_artwork_facts


def test_context_assembler_uses_active_actor_and_tendencies(tmp_path):
    profile_dir = tmp_path / ".aa" / "state" / "profile"
    profile_dir.mkdir(parents=True)
    (profile_dir / "active_actor.json").write_text(
        json.dumps({
            "profile_id": "sam",
            "display_name": "Sam",
            "seat": "P2",
            "source": "scorekeeper",
            "consent": True,
            "expires_at": None,
        }),
        encoding="utf-8",
    )

    tendency_dir = tmp_path / "Arcade Assistant" / "profiles" / "sam"
    tendency_dir.mkdir(parents=True)
    (tendency_dir / "tendencies.json").write_text(
        json.dumps({
            "preferences": {
                "favorite_genres": ["Fighting", "Shooter"],
                "favorite_platforms": ["Arcade"],
                "favorite_games": ["Street Fighter II", "Robotron"],
                "kid_mode": True,
            },
            "stats": {
                "total_sessions": 7,
                "total_play_time_minutes": 120,
                "games_played_count": 5,
            },
            "recent": {
                "last_10_games": [{"title": "Pac-Man"}, {"title": "Galaga"}],
            },
            "ai_summary": "Likes quick competitive arcade games.",
        }),
        encoding="utf-8",
    )

    context = ContextAssembler(tmp_path).assemble()

    assert "Player: Sam (profile_id: sam, seat P2)" in context
    assert "Profile summary: Likes quick competitive arcade games." in context
    assert "genres: Fighting, Shooter" in context
    assert "platforms: Arcade" in context
    assert "games: Street Fighter II, Robotron" in context
    assert "sessions: 7" in context
    assert "Recent games: Pac-Man, Galaga" in context
    assert "kid_mode=true" in context
    assert "family_safe=true" in context
    assert "consent=true" in context


def test_context_assembler_missing_state_is_read_only(tmp_path):
    context = ContextAssembler(tmp_path).assemble(user_id="Guest")

    assert context == ""
    assert not (tmp_path / "Arcade Assistant").exists()
    assert not (tmp_path / ".aa").exists()


def test_context_assembler_ignores_corrupt_tendency_json(tmp_path):
    profile_dir = tmp_path / ".aa" / "state" / "profile"
    profile_dir.mkdir(parents=True)
    (profile_dir / "active_actor.json").write_text(
        json.dumps({
            "profile_id": "alex",
            "display_name": "Alex",
            "seat": "P1",
            "consent": False,
            "expires_at": None,
        }),
        encoding="utf-8",
    )
    tendency_dir = tmp_path / "Arcade Assistant" / "profiles" / "alex"
    tendency_dir.mkdir(parents=True)
    (tendency_dir / "tendencies.json").write_text("{not-json", encoding="utf-8")

    context = ContextAssembler(tmp_path).assemble()

    assert "Player: Alex (profile_id: alex, seat P1)" in context
    assert "Guardrails:" in context


def test_context_assembler_output_is_player_context_only(tmp_path):
    # DEWEY-CONTEXT-02: the artwork-archive block is static catalog knowledge
    # appended by the chat prompt layer, never by the player-context reader.
    profile_dir = tmp_path / ".aa" / "state" / "profile"
    profile_dir.mkdir(parents=True)
    (profile_dir / "active_actor.json").write_text(
        json.dumps({
            "profile_id": "sam",
            "display_name": "Sam",
            "seat": "P2",
            "consent": True,
            "expires_at": None,
        }),
        encoding="utf-8",
    )
    tendency_dir = tmp_path / "Arcade Assistant" / "profiles" / "sam"
    tendency_dir.mkdir(parents=True)
    (tendency_dir / "tendencies.json").write_text(
        json.dumps({"ai_summary": "Arcade regular."}),
        encoding="utf-8",
    )

    context = ContextAssembler(tmp_path).assemble()

    assert "Player: Sam" in context
    assert "DEWEY CUSTOM ARTWORK ARCHIVE" not in context


def test_dewey_artwork_facts_block_survives_relocation():
    # DEWEY-CONTEXT-02: the block moved to the chat prompt layer; this pins the
    # source function so the archive knowledge cannot silently vanish from
    # prompts. Reads the repo's real dewey_platform_registry.json.
    facts = dewey_artwork_facts()

    assert "DEWEY CUSTOM ARTWORK ARCHIVE" in facts
    assert "show_game_media" in facts
