import json

from backend.services.chuck_cabinet_snapshot import (
    MAPPING_SCHEMA,
    build_chuck_cabinet_snapshot,
    required_controls,
)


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
