from collections import Counter

from backend.services.dewey import coach_pack


def test_coach_pack_loads_all_v1_profiles_with_required_fields():
    profiles = coach_pack.load_coach_profiles()

    assert len(profiles) == 40
    assert {profile["platform_family"] for profile in profiles} == {"arcade", "nes", "snes", "genesis"}
    assert Counter(profile["coach_lane"] for profile in profiles) == Counter(
        {
            "arcade_fighting": 10,
            "nes_classic": 10,
            "snes_classic": 10,
            "genesis_classic": 10,
        }
    )
    for profile in profiles:
        assert profile["coach_id"]
        assert profile["coach_lane"]
        assert profile["coach_label"]
        assert profile["title"]
        assert profile["platform"]
        assert profile["core_objective"]
        assert profile["fundamentals"]
        assert profile["common_beginner_mistakes"]
        assert profile["screen_cues"]
        assert profile["safe_tips"]
        assert profile["do_not_claim"]
        assert profile["source_refs"]


def test_coach_pack_matches_title_platform_alias_and_rom_alias():
    assert (
        coach_pack.find_coach_profile("sf2ce", "MAME")["coach_id"]
        == "arcade_street_fighter_ii_champion_edition"
    )
    assert (
        coach_pack.find_coach_profile("Street Fighter 3 Third Strike", "Arcade MAME")["coach_id"]
        == "arcade_street_fighter_iii_3rd_strike"
    )
    assert coach_pack.find_coach_profile("Mega Man X", "SNES")["coach_id"] == "snes_mega_man_x"
    assert coach_pack.find_coach_profile("Chrono Trigger", "SNES")["coach_id"] == "snes_chrono_trigger"
    assert coach_pack.find_coach_profile("Punch Out", "Nintendo Entertainment System")[
        "coach_id"
    ] == "nes_mike_tysons_punch_out"
    assert (
        coach_pack.find_coach_profile("Sonic & Knuckles", "Sega Genesis")["coach_id"]
        == "genesis_sonic_3_and_knuckles"
    )
    assert (
        coach_pack.find_coach_profile("Contra: The Hard Corps", "Genesis")["coach_id"]
        == "genesis_contra_the_hard_corps"
    )


def test_coach_pack_does_not_cross_platform_for_shared_titles():
    assert coach_pack.find_coach_profile("Street Fighter II Turbo", "Arcade") is None
    assert coach_pack.find_coach_profile("Super Mario World", "Arcade") is None
    assert coach_pack.find_coach_profile("Pac-Man", "Nintendo Entertainment System") is None
    assert coach_pack.find_coach_profile("Pac-Man", "Arcade") is None
    assert coach_pack.find_coach_profile("Donkey Kong", "MAME") is None
    assert coach_pack.find_coach_profile("Super Metroid", "SNES") is None
