import json

from backend.services.chuck_cabinet_snapshot import (
    MAPPING_SCHEMA,
    build_chuck_cabinet_snapshot,
    emulator_shadow_scan_targets,
    required_controls,
)
from backend.services.pacto_identity import detect_pacto_model, same_encoder_family


def _native_face(name="USB Input Device"):
    """The Pacto board's raw HID face: generic Windows name, no Pacto token."""
    return {
        "detected": True,
        "name": name,
        "vid": "0xd209",
        "pid": "0x15a1",
        "vid_pid": "d209:15a1",
    }


def _board(model="2000T", players=2):
    return {
        "detected": True,
        "name": f"PactoTech {model}",
        "vid": "0x045e",
        "pid": "0x028e",
        "vid_pid": "045e:028e",
        "registry_id": f"pactotech_{model.lower()}",
        "board_type": f"Pacto_{model}",
        "players": players,
        "xinput_interfaces": [f"IG_{index:02d}" for index in range(players)],
        "parent_hub": "pacto-parent",
        "authority_status": "cabinet_authoritative",
        "board_class": "cabinet_encoder",
        "confidence": 0.98,
        "selected_authority": {"model": model},
    }


def _write_mapping(tmp_path, board, mode="2p", empty=(), source_indices=(0, 1), foreign=()):
    mappings = {
        key: {
            "keycode": "" if key in empty else f"XINPUT_{source_indices[0] if key.startswith('p1.') else source_indices[1]}_BTN_{index}",
            "source_matches_cabinet": key not in foreign,
        }
        for index, key in enumerate(required_controls(mode), start=1)
    }
    path = tmp_path / "config" / "mappings" / "controls.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({
        "schema_version": MAPPING_SCHEMA,
        "player_mode": mode,
        "board": board,
        "mappings": mappings,
    }), encoding="utf-8")


def test_2000t_forces_two_player_visible_layout(tmp_path):
    board = _board()
    _write_mapping(tmp_path, board)
    snapshot = build_chuck_cabinet_snapshot(
        tmp_path,
        live_boards=[board],
        accepted_proof={"expected_source": {"vid": "045e", "pid": "028e"}, "accepted_at": "now"},
    )

    assert snapshot["topology"]["player_mode"] == "2p"
    assert snapshot["topology"]["required_count"] == 28
    assert "p1.button8" in snapshot["topology"]["required_controls"]
    assert "p3.button1" not in snapshot["topology"]["required_controls"]
    assert snapshot["ready"] is True


def test_4000t_uses_existing_four_player_visual_contract(tmp_path):
    board = _board("4000T", 4)
    _write_mapping(tmp_path, board, mode="4p")
    snapshot = build_chuck_cabinet_snapshot(
        tmp_path,
        live_boards=[board],
        accepted_proof={"expected_source": {"vid_pid": "045e:028e"}},
    )

    assert snapshot["topology"]["required_count"] == 48
    assert "p3.button4" in snapshot["topology"]["required_controls"]
    assert "p3.button5" not in snapshot["topology"]["required_controls"]


def test_stale_brook_mapping_and_proof_block_live_pacto(tmp_path):
    pacto = _board()
    brook = {"name": "Brook UFB", "vid": "0x0c12", "pid": "0x0ef8"}
    _write_mapping(tmp_path, brook)
    snapshot = build_chuck_cabinet_snapshot(
        tmp_path,
        live_boards=[pacto],
        accepted_proof={"expected_source": {"vid": "0c12", "pid": "0ef8"}},
    )

    codes = {item["code"] for item in snapshot["blockers"]}
    assert snapshot["mapping"]["status"] == "stale"
    assert "saved_board_mismatch" in codes
    assert "input_proof_mismatch" in codes
    assert snapshot["ready"] is False


def test_empty_codes_are_not_counted_as_configured(tmp_path):
    board = _board()
    _write_mapping(tmp_path, board, empty={"p1.up", "p2.button8"})
    snapshot = build_chuck_cabinet_snapshot(
        tmp_path,
        live_boards=[board],
        accepted_proof={"expected_source": {"vid_pid": "045e:028e"}},
    )

    assert snapshot["mapping"]["empty_controls"] == ["p1.up", "p2.button8"]
    assert snapshot["mapping"]["status"] == "incomplete"
    assert snapshot["ready"] is False


def test_verified_pacto_inputs_do_not_assume_low_xinput_slots(tmp_path):
    board = _board()
    _write_mapping(tmp_path, board, source_indices=(2, 3))
    snapshot = build_chuck_cabinet_snapshot(
        tmp_path,
        live_boards=[board],
        accepted_proof={"expected_source": {"vid_pid": "045e:028e"}},
    )

    assert snapshot["mapping"]["foreign_source_controls"] == []
    assert snapshot["mapping"]["unverified_source_controls"] == []
    assert snapshot["ready"] is True


def test_explicit_non_cabinet_input_blocks_readiness(tmp_path):
    board = _board()
    _write_mapping(tmp_path, board, foreign={"p1.button1"})
    snapshot = build_chuck_cabinet_snapshot(
        tmp_path,
        live_boards=[board],
        accepted_proof={"expected_source": {"vid_pid": "045e:028e"}},
    )

    assert snapshot["mapping"]["foreign_source_controls"] == ["p1.button1"]
    assert "foreign_input_source" in {item["code"] for item in snapshot["blockers"]}
    assert snapshot["ready"] is False


def test_native_face_flip_still_matches_saved_pacto_mapping(tmp_path):
    """Mapping taught on the XInput face must survive the board re-enumerating
    on its native d209:15a1 HID face — same physical encoder, different face."""
    _write_mapping(tmp_path, _board())
    snapshot = build_chuck_cabinet_snapshot(
        tmp_path,
        live_boards=[_native_face()],
        accepted_proof={"expected_source": {"vid_pid": "d209:15a1"}},
    )

    codes = {item["code"] for item in snapshot["blockers"]}
    assert snapshot["mapping"]["board_matches"] is True
    assert "saved_board_mismatch" not in codes
    assert snapshot["ready"] is True


def test_spoofed_face_flip_matches_when_saved_carries_pacto_identity(tmp_path):
    """Reverse flip: mapping taught on the promoted native face must survive
    the board coming back as the topology XInput board."""
    saved_native = {**_native_face(name="Pacto Tech Encoder"), "board_type": "Pacto_Native"}
    _write_mapping(tmp_path, saved_native)
    snapshot = build_chuck_cabinet_snapshot(
        tmp_path,
        live_boards=[_board()],
        accepted_proof={"expected_source": {"vid_pid": "045e:028e"}},
    )

    codes = {item["code"] for item in snapshot["blockers"]}
    assert snapshot["mapping"]["board_matches"] is True
    assert "saved_board_mismatch" not in codes


def test_proof_survives_face_flip_when_both_records_carry_pacto_evidence(tmp_path):
    """A proof accepted on the native face stays valid on the XInput face —
    the physical wiring the proof verified did not change."""
    _write_mapping(tmp_path, _board())
    snapshot = build_chuck_cabinet_snapshot(
        tmp_path,
        live_boards=[_board()],
        accepted_proof={
            "board_fingerprint": "old-face-fingerprint",
            "expected_source": {"name": "Pacto Tech Encoder", "vid": "0xd209", "pid": "0x15a1"},
        },
    )

    assert snapshot["input_proof"]["matches_live_board"] is True
    assert "input_proof_mismatch" not in {item["code"] for item in snapshot["blockers"]}


def test_authoritative_pick_prefers_topology_board_over_raw_face(tmp_path):
    """When both faces are present, the hub-parented logical board wins the
    verdict regardless of OS enumeration order."""
    topology = _board()
    for volatile in ("authority_status", "board_class", "confidence"):
        topology.pop(volatile)
    _write_mapping(tmp_path, _board())
    snapshot = build_chuck_cabinet_snapshot(
        tmp_path,
        live_boards=[_native_face(), topology],
        accepted_proof={"expected_source": {"vid_pid": "045e:028e"}},
    )

    assert snapshot["board"]["name"] == "PactoTech 2000T"


def test_mismatch_detail_names_both_boards(tmp_path):
    """Operator-facing mismatch text names the boards, not just hex pairs."""
    _write_mapping(tmp_path, {"name": "Brook UFB", "vid": "0x0c12", "pid": "0x0ef8"})
    snapshot = build_chuck_cabinet_snapshot(
        tmp_path,
        live_boards=[_board()],
        accepted_proof=None,
    )

    detail = next(
        item["detail"] for item in snapshot["blockers"] if item["code"] == "saved_board_mismatch"
    )
    assert "Brook UFB" in detail
    assert "0c12:0ef8" in detail
    assert "PactoTech 2000T" in detail


def test_brook_never_family_matches_pacto():
    """Fail-safe direction: only positive Pacto evidence on BOTH sides
    collapses faces. A Brook or a bare Xbox pad stays a different board."""
    pacto = _board()
    brook = {"name": "Brook UFB", "vid": "0x0c12", "pid": "0x0ef8"}
    bare_xbox_pad = {"name": "Xbox 360 Controller", "vid": "0x045e", "pid": "0x028e"}
    native = _native_face()

    assert same_encoder_family(pacto, native) is True
    assert same_encoder_family(brook, pacto) is False
    assert same_encoder_family(bare_xbox_pad, native) is False


def _default_cfg(tmp_path, body, name="emu"):
    path = tmp_path / name / "cfg" / "default.cfg"
    path.parent.mkdir(parents=True)
    path.write_text(body, encoding="utf-8")
    return path


def test_shadowing_default_cfg_blocks_readiness(tmp_path):
    """A cfg/default.cfg carrying <port> overrides outranks the deployed
    ctrlr profile, so Chuck must name it and refuse to report ready."""
    board = _board()
    _write_mapping(tmp_path, board)
    shadow = _default_cfg(
        tmp_path,
        '<mameconfig version="10"><system name="default"><input>'
        '<port type="P1_JOYSTICK_UP"><newseq type="standard">JOYCODE_1_HAT1UP</newseq></port>'
        '<port type="P1_BUTTON1"><newseq type="standard">JOYCODE_1_BUTTON1</newseq></port>'
        "</input></system></mameconfig>",
    )
    snapshot = build_chuck_cabinet_snapshot(
        tmp_path,
        live_boards=[board],
        accepted_proof={"expected_source": {"vid_pid": "045e:028e"}},
        emulator_cfg_files=[shadow],
    )

    blocker = next(item for item in snapshot["blockers"] if item["code"] == "emulator_config_shadowed")
    assert "default.cfg" in blocker["detail"]
    assert "2 input override" in blocker["detail"]
    assert snapshot["ready"] is False
    # The taught mapping itself is intact; only the emulator layer is at fault.
    assert snapshot["mapping"]["status"] == "ready"


def test_clean_and_missing_default_cfg_keep_ready(tmp_path):
    board = _board()
    _write_mapping(tmp_path, board)
    clean = _default_cfg(tmp_path, '<mameconfig version="10"><system name="default" /></mameconfig>')
    snapshot = build_chuck_cabinet_snapshot(
        tmp_path,
        live_boards=[board],
        accepted_proof={"expected_source": {"vid_pid": "045e:028e"}},
        emulator_cfg_files=[clean, tmp_path / "never-installed" / "cfg" / "default.cfg"],
    )

    assert all(item["code"] != "emulator_config_shadowed" for item in snapshot["blockers"])
    assert snapshot["ready"] is True


def _game_cfg(tmp_path, name, body, emu="emu"):
    path = tmp_path / emu / "cfg" / f"{name}.cfg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def test_shadowing_game_cfg_blocks_readiness(tmp_path):
    """Per-game cfgs merge ABOVE default.cfg and the ctrlr profile, so stale
    per-title overrides kill controls for that game (mspacman lesion,
    2026-07-23: HAT joystick + KEYCODE_A coin from a pre-Chuck era)."""
    board = _board()
    _write_mapping(tmp_path, board)
    game = _game_cfg(
        tmp_path,
        "mspacman",
        '<mameconfig version="10"><system name="mspacman"><input>'
        '<port tag=":IN0" type="P1_JOYSTICK_UP" mask="1" defvalue="1">'
        '<newseq type="standard">JOYCODE_1_HAT1UP</newseq></port>'
        '<port tag=":IN0" type="COIN1" mask="32" defvalue="32">'
        '<newseq type="standard">KEYCODE_A</newseq></port>'
        "</input></system></mameconfig>",
    )
    snapshot = build_chuck_cabinet_snapshot(
        tmp_path,
        live_boards=[board],
        accepted_proof={"expected_source": {"vid_pid": "045e:028e"}},
        emulator_cfg_files=[game],
    )

    blocker = next(item for item in snapshot["blockers"] if item["code"] == "emulator_config_shadowed")
    assert "mspacman.cfg" in blocker["detail"]
    assert "2 input override" in blocker["detail"]
    assert snapshot["ready"] is False
    assert snapshot["mapping"]["status"] == "ready"


def test_dip_value_only_game_cfg_is_not_a_shadow(tmp_path):
    """Ports without <newseq> are per-game DIP/value settings the operator
    legitimately owns; they must not read as control shadows."""
    board = _board()
    _write_mapping(tmp_path, board)
    dips = _game_cfg(
        tmp_path,
        "polystar",
        '<mameconfig version="10"><system name="polystar"><input>'
        '<port tag=":P1" type="DIPSWITCH" mask="16" defvalue="16" value="0" />'
        "</input></system></mameconfig>",
    )
    snapshot = build_chuck_cabinet_snapshot(
        tmp_path,
        live_boards=[board],
        accepted_proof={"expected_source": {"vid_pid": "045e:028e"}},
        emulator_cfg_files=[dips],
    )

    assert all(item["code"] != "emulator_config_shadowed" for item in snapshot["blockers"])
    assert snapshot["ready"] is True


def test_shadow_scan_targets_cover_default_and_game_cfgs(tmp_path):
    _game_cfg(tmp_path, "default", "<mameconfig />", emu="emuA")
    _game_cfg(tmp_path, "mspacman", "<mameconfig />", emu="emuA")
    _game_cfg(tmp_path, "sf2", "<mameconfig />", emu="emuA")

    targets = emulator_shadow_scan_targets([tmp_path / "emuA", tmp_path / "emuB"])

    rel = [str(path.relative_to(tmp_path)).replace("\\", "/") for path in targets]
    assert rel == [
        "emuA/cfg/default.cfg",
        "emuA/cfg/mspacman.cfg",
        "emuA/cfg/sf2.cfg",
        "emuB/cfg/default.cfg",
    ]


def test_snapshot_without_cfg_files_skips_shadow_scan(tmp_path):
    """Callers that do not opt in (hermetic tests, non-cabinet tools) see no
    filesystem probing outside the drive root."""
    board = _board()
    _write_mapping(tmp_path, board)
    snapshot = build_chuck_cabinet_snapshot(
        tmp_path,
        live_boards=[board],
        accepted_proof={"expected_source": {"vid_pid": "045e:028e"}},
    )

    assert all(item["code"] != "emulator_config_shadowed" for item in snapshot["blockers"])


def test_detect_pacto_model_promotes_native_face():
    """The generic-named native face is promoted to a Pacto identity, but NOT
    into the XInput board_type set (its capture path is keyboard-mode)."""
    promoted = detect_pacto_model({"vid": "0xd209", "pid": "0x15a1", "product_string": "USB Input Device"})

    assert promoted is not None
    assert promoted["vendor"] == "Pacto Tech"
    assert promoted["board_type"] == "Pacto_Native"

    untouched = detect_pacto_model({"vid": "0xd209", "pid": "0x0511", "product_string": "Ultimarc J-PAC"})
    assert untouched is None
