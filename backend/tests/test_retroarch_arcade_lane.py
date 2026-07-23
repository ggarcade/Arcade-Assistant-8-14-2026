import json
from pathlib import Path

import pytest

from backend.services.retroarch_arcade_lane import (
    HOTKEY_BTN_KEYS,
    RetroArchArcadeLane,
    RetroArchArcadeLaneError,
    applied_override_lines,
    chuck_retroarch_platforms,
)
from backend.services.adapters import retroarch_adapter


CONTROLS = ["up", "down", "left", "right", "start", "coin"] + [f"button{i}" for i in range(1, 9)]


def _entry(keycode, joystick_index=0, source_ok=True):
    return {
        "pin": 1,
        "keycode": keycode,
        "raw_input": {"joystick_index": joystick_index},
        "source_matches_cabinet": source_ok,
    }


def _clean_mappings():
    mappings = {}
    for pad_index, player in enumerate(("1", "2")):
        for control in CONTROLS:
            mappings[f"p{player}.{control}"] = _entry(
                f"ENC_{player}_{control.upper()}", joystick_index=pad_index
            )
    return mappings


def _write_controls(drive_root: Path, mappings) -> None:
    target = drive_root / "config" / "mappings"
    target.mkdir(parents=True, exist_ok=True)
    (target / "controls.json").write_text(
        json.dumps({"mappings": mappings}, indent=2), encoding="utf-8"
    )


def test_chuck_platform_list_comes_from_adapter_owner_map():
    platforms = chuck_retroarch_platforms()
    assert "Sega Naomi" in platforms
    assert "Sammy Atomiswave" in platforms
    assert "SNK Neo Geo MVS" in platforms
    assert "Nintendo Entertainment System" not in platforms


def test_clean_capture_yields_ready_pad_pinning_plan(tmp_path):
    _write_controls(tmp_path, _clean_mappings())
    lane = RetroArchArcadeLane(tmp_path)

    analysis = lane.analyze()
    assert analysis["blockers"] == []
    assert analysis["p1_pad_index"] == 0
    assert analysis["p2_pad_index"] == 1

    preview = lane.preview()
    assert preview["ready"] is True
    lines = preview["plan"]["lines"]
    assert lines[:3] == [
        'input_player1_joypad_index = "0"',
        'input_player2_joypad_index = "1"',
        'auto_remaps_enable = "true"',
    ]
    # The complete hotkey vocabulary is nulled — curated subsets lose
    # (2026-07-23: shader_next and a speed toggle slipped a curated list).
    assert lines[3:] == [f'input_{key}_btn = "nul"' for key in HOTKEY_BTN_KEYS]
    for required in ("shader_next", "toggle_fast_forward", "menu_toggle", "exit_emulator"):
        assert f'input_{required}_btn = "nul"' in lines


def test_duplicate_physical_input_blocks(tmp_path):
    mappings = _clean_mappings()
    mappings["p2.coin"]["keycode"] = mappings["p1.coin"]["keycode"]
    _write_controls(tmp_path, mappings)

    analysis = RetroArchArcadeLane(tmp_path).analyze()
    assert any("Duplicate physical input" in blocker for blocker in analysis["blockers"])
    assert any("Cabinet Marry Pass" in blocker for blocker in analysis["blockers"])


def test_empty_keycode_blocks(tmp_path):
    mappings = _clean_mappings()
    mappings["p1.up"]["keycode"] = ""
    _write_controls(tmp_path, mappings)

    analysis = RetroArchArcadeLane(tmp_path).analyze()
    assert any("p1.up has no captured input code" in blocker for blocker in analysis["blockers"])


def test_both_players_on_one_pad_blocks(tmp_path):
    mappings = {}
    for player in ("1", "2"):
        for control in CONTROLS:
            mappings[f"p{player}.{control}"] = _entry(
                f"ENC_{player}_{control.upper()}", joystick_index=0
            )
    _write_controls(tmp_path, mappings)

    analysis = RetroArchArcadeLane(tmp_path).analyze()
    assert any("share encoder pad index 0" in blocker for blocker in analysis["blockers"])


def test_missing_required_control_blocks(tmp_path):
    mappings = _clean_mappings()
    del mappings["p2.start"]
    _write_controls(tmp_path, mappings)

    analysis = RetroArchArcadeLane(tmp_path).analyze()
    assert any("p2.start has never been captured" in blocker for blocker in analysis["blockers"])


def test_non_authoritative_capture_blocks(tmp_path):
    mappings = _clean_mappings()
    mappings["p1.button1"]["source_matches_cabinet"] = False
    _write_controls(tmp_path, mappings)

    analysis = RetroArchArcadeLane(tmp_path).analyze()
    assert any("non-authoritative device" in blocker for blocker in analysis["blockers"])


def test_apply_and_revert_roundtrip_with_stale_preview_refusal(tmp_path):
    _write_controls(tmp_path, _clean_mappings())
    lane = RetroArchArcadeLane(tmp_path)

    with pytest.raises(RetroArchArcadeLaneError, match="stale"):
        lane.apply("not-a-real-preview", updated_by="test")

    preview = lane.preview()
    result = lane.apply(preview["preview_id"], updated_by="test")
    assert result["status"] == "applied"
    assert result["readback_verified"] is True

    applied = applied_override_lines(tmp_path)
    assert applied[:3] == [
        'input_player1_joypad_index = "0"',
        'input_player2_joypad_index = "1"',
        'auto_remaps_enable = "true"',
    ]
    assert applied[3:] == [f'input_{key}_btn = "nul"' for key in HOTKEY_BTN_KEYS]
    status = lane.status()
    assert status["enabled"] is True

    reverted = lane.revert(updated_by="test")
    assert reverted["status"] == "reverted"
    assert applied_override_lines(tmp_path) == []
    assert lane.status()["enabled"] is False


def test_blocked_data_refuses_apply(tmp_path):
    mappings = _clean_mappings()
    mappings["p1.up"]["keycode"] = ""
    _write_controls(tmp_path, mappings)
    lane = RetroArchArcadeLane(tmp_path)

    preview = lane.preview()
    assert preview["ready"] is False
    with pytest.raises(RetroArchArcadeLaneError, match="blocked"):
        lane.apply(preview["preview_id"], updated_by="test")


def test_adapter_injects_lane_lines_only_for_chuck_platforms(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_RUNTIME_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setattr(
        "backend.services.retroarch_arcade_lane.applied_override_lines",
        lambda drive_root=None: ['input_player1_joypad_index = "0"'],
    )

    naomi_cfg = retroarch_adapter._ensure_platform_launch_override("Sega Naomi")
    assert naomi_cfg is not None
    naomi_text = Path(naomi_cfg).read_text(encoding="utf-8")
    assert 'input_player1_joypad_index = "0"' in naomi_text

    nes_cfg = retroarch_adapter._ensure_platform_launch_override(
        "Nintendo Entertainment System"
    )
    assert nes_cfg is not None
    nes_text = Path(nes_cfg).read_text(encoding="utf-8")
    assert "input_player1_joypad_index" not in nes_text
