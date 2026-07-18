from types import SimpleNamespace

from backend.services.launchbox_emulator_inventory import (
    COBRA_DELETED_ID,
    FLASH_DELETED_ID,
    FLASH_PLAYER_ID,
    HYPSEUS_ID,
    PLAY_2X6_ID,
    ROCKETLAUNCHER_ID,
    classify_emulator_definitions,
    collect_visible_emulator_usage,
    repair_emulator_references,
)


def _write_platform(path, games):
    rows = []
    for emulator_id, hidden, broken in games:
        rows.append(
            "<Game>"
            f"<Emulator>{emulator_id}</Emulator>"
            f"<Hide>{str(hidden).lower()}</Hide>"
            f"<Broken>{str(broken).lower()}</Broken>"
            "</Game>"
        )
    path.write_text("<LaunchBox>" + "".join(rows) + "</LaunchBox>", encoding="utf-8")


def test_inventory_uses_only_visible_non_broken_games(tmp_path):
    platforms = tmp_path / "Platforms"
    platforms.mkdir()
    _write_platform(
        platforms / "Arcade.xml",
        [("active", False, False), ("hidden", True, False), ("broken", False, True)],
    )

    result = collect_visible_emulator_usage(platforms)

    assert set(result["usage"]) == {"active"}
    assert result["usage"]["active"]["game_count"] == 1
    assert result["usage"]["active"]["platforms"] == ["Arcade"]


def test_classification_separates_active_failures_from_dormant_donor_paths(tmp_path):
    active_exe = tmp_path / "active.exe"
    active_exe.write_text("", encoding="utf-8")
    definitions = [
        SimpleNamespace(id="active", title="Active", path=active_exe),
        SimpleNamespace(id="dormant", title="Dormant", path=tmp_path / "missing.exe"),
    ]
    usage = {
        "usage": {
            "active": {"game_count": 3, "platforms": ["Arcade"]},
            "undefined": {"game_count": 1, "platforms": ["Gun Games"]},
        },
        "errors": [],
    }

    result = classify_emulator_definitions(definitions, usage, lambda item: item.path)

    assert result["status"] == "error"
    assert result["active_valid_count"] == 1
    assert result["active_unknown_ids"] == ["undefined"]
    assert result["dormant_missing_count"] == 1
    assert result["active_missing_count"] == 0


def test_repair_changes_only_verified_emulator_references():
    xml = (
        "<LaunchBox>\r\n"
        f"<Game><ApplicationPath>game.swf</ApplicationPath><Emulator>{FLASH_DELETED_ID}</Emulator></Game>\r\n"
        f"<Game><ApplicationPath>cobrata.zip</ApplicationPath><Emulator>{COBRA_DELETED_ID}</Emulator></Game>\r\n"
        f"<Game><ApplicationPath>..\\Daphne\\framefile\\sdq.txt</ApplicationPath><Emulator>{ROCKETLAUNCHER_ID}</Emulator></Game>\r\n"
        f"<Game><ApplicationPath>..\\Other\\game.zip</ApplicationPath><Emulator>{ROCKETLAUNCHER_ID}</Emulator></Game>\r\n"
        "</LaunchBox>\r\n"
    )

    repaired, counts = repair_emulator_references(xml)

    assert f"<Emulator>{FLASH_PLAYER_ID}</Emulator>" in repaired
    assert f"<Emulator>{PLAY_2X6_ID}</Emulator>" in repaired
    assert f"<Emulator>{HYPSEUS_ID}</Emulator>" in repaired
    assert repaired.count(f"<Emulator>{ROCKETLAUNCHER_ID}</Emulator>") == 1
    assert counts == {"flash_player": 1, "cobra_play_2x6": 1, "daphne_hypseus": 1}
    assert repaired.count("\r\n") == xml.count("\r\n")


def test_hypseus_repair_is_limited_to_verified_framefiles():
    xml = (
        "<LaunchBox>"
        f"<Game><ApplicationPath>..\\Daphne\\framefile\\other.txt</ApplicationPath><Emulator>{ROCKETLAUNCHER_ID}</Emulator></Game>"
        f"<Game><ApplicationPath>..\\Daphne\\FRAMEFILE\\TQ.TXT</ApplicationPath><Emulator>{ROCKETLAUNCHER_ID}</Emulator></Game>"
        "</LaunchBox>"
    )

    repaired, counts = repair_emulator_references(xml)

    assert repaired.count(HYPSEUS_ID) == 1
    assert repaired.count(ROCKETLAUNCHER_ID) == 1
    assert counts["daphne_hypseus"] == 1
