import asyncio
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from backend.services.cabinet_bindings import (
    CabinetBindingError,
    CabinetBindingStore,
    MARRY_SEQUENCE,
    marry_sequence_for_player_mode,
)
from backend.services.cabinet_coordination import (
    CabinetCoordinationError,
    CabinetCoordinationService,
)
from backend.services.led_blinky_translator import LOGICAL_TO_CONTROL
from backend.services.mame_config_generator import _convert_captured_to_mame_joycode
from backend.services.natural_fit import NaturalFitError, NaturalFitService
from backend.routers import cabinet_coordination as coordination_router
from backend.routers import controller, led


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _cabinet(tmp_path: Path, player_mode: str = "2p") -> Path:
    root = tmp_path / "drive"
    cabinet_id = "11111111-1111-4111-8111-111111111111"
    _write(root / ".aa/device_id.txt", cabinet_id + "\n")
    _write(
        root / ".aa/cabinet_manifest.json",
        json.dumps({"device_id": cabinet_id}, indent=2),
    )
    marry_sequence = marry_sequence_for_player_mode(player_mode)
    players = (1, 2, 3, 4) if player_mode == "4p" else (1, 2)
    mappings = {}
    captures = {}
    for index, logical in enumerate(marry_sequence, start=1):
        player = int(logical[1]) - 1
        if ".button" in logical:
            keycode = f"WINMM_{player}_BTN_{int(logical.rsplit('button', 1)[1]) - 1}"
        elif logical.endswith(".start"):
            keycode = f"WINMM_{player}_BTN_8"
        elif logical.endswith(".coin"):
            keycode = f"WINMM_{player}_BTN_9"
        else:
            direction = logical.rsplit(".", 1)[1]
            keycode = f"WINMM_{player}_HAT_{direction.upper()}"
        mappings[logical] = {
            "pin": index,
            "type": "button",
            "label": logical,
            "keycode": keycode,
            "input_mode": "xinput",
        }
        captures[logical] = {
            "keycode": keycode,
            "input_mode": "xinput",
            "device_id": 1,
            "raw_input": {"backend": "winmm", "button": index, "device_id": 1},
            "device_identity": {"device_id": 1},
            "source_matches_cabinet": True,
        }
    controls = {
        "version": "1.0",
        "encoder_mode": "xinput",
        "player_mode": player_mode,
        "board": {"name": "Test Cabinet", "vid": "1", "pid": "2"},
        "mappings": mappings,
    }
    _write(root / "config/mappings/controls.json", json.dumps(controls, indent=2))

    channel_entries = {
        f"p{player}.button{button}.{component}": {
            "device_id": f"ledwiz_{player - 1}",
            "channel": ((button - 1) * 3) + component_index,
        }
        for player in players
        for button in range(1, 9 if player <= 2 else 5)
        for component_index, component in enumerate(("red", "green", "blue"), start=1)
    }
    for player in players:
        for control_index, control in enumerate(("start", "coin"), start=0):
            for component_index, component in enumerate(("red", "green", "blue"), start=1):
                channel_entries[f"p{player}.{control}.{component}"] = {
                    "device_id": f"ledwiz_{player - 1}",
                    "channel": 25 + (control_index * 3) + component_index - 1,
                }
    channels = {"channels": channel_entries}
    channels_path = root / "configs/ledblinky/led_channels.json"
    _write(channels_path, json.dumps(channels, indent=2))

    profile_ports = []
    input_map_ports = []
    port_number = 1
    for logical in marry_sequence:
        vendor_control = LOGICAL_TO_CONTROL.get(logical)
        if not vendor_control:
            continue
        code = _convert_captured_to_mame_joycode(
            captures[logical]["keycode"],
            logical,
            strict=True,
        )
        profile_ports.append(
            f'<port type="{vendor_control}"><newseq type="standard">{code}</newseq></port>'
        )
        input_map_ports.append(
            f'<port number="{port_number}" label="{vendor_control}" type="R" '
            f'inputCodes="|{code}" colorAdjust="0"/>'
        )
        port_number += 1
    _write(
        root / "Emulators/MAME/mame.ini",
        "ctrlrpath                 ctrlr\nctrlr                     arcadeassistant_chuck\n",
    )
    profile_path = root / "Emulators/MAME/ctrlr/arcadeassistant_chuck.cfg"
    _write(
        profile_path,
        '<?xml version="1.0"?><mameconfig version="10"><system name="default"><input>'
        + "".join(profile_ports)
        + "</input></system></mameconfig>",
    )
    _write(
        root / "LEDBlinky/LEDBlinkyInputMap.xml",
        '<?xml version="1.0"?><LEDBlinkyInputMap><ledController type="1" id="1">'
        + "".join(input_map_ports)
        + "</ledController></LEDBlinkyInputMap>",
    )
    _write(
        root / "LEDBlinky/Settings.ini",
        f"[MAMEConfig]\nMameControllerFile={profile_path}\n",
    )

    binding_store = CabinetBindingStore(root)
    assert binding_store.cabinet_id() == cabinet_id
    _write(
        root / "state/controller/input_proof.json",
        json.dumps(
            {
                "schema_version": "controller_input_proof.v1",
                "status": "accepted",
                "accepted_at": "2026-07-25T00:00:00+00:00",
                "board_fingerprint": f"test-cabinet-{player_mode}",
            },
            indent=2,
        ),
    )
    calibration_fingerprint = {
        "device_id": cabinet_id,
        "boards": [{"unit": 1, "vid_pid": "FAFA:00F0", "serial_number": ""}],
        "mapping_sha256": hashlib.sha256(channels_path.read_bytes()).hexdigest(),
        "input_map_sha256": hashlib.sha256(
            (root / "LEDBlinky/LEDBlinkyInputMap.xml").read_bytes()
        ).hexdigest(),
    }
    _write(
        root / ".aa/state/ledblinky/calibration_proof.json",
        json.dumps(
            {
                "version": 1,
                "confirmed_at": "2026-07-25T00:00:00+00:00",
                "operator_observed_visible_output": True,
                "fingerprint": calibration_fingerprint,
            },
            indent=2,
        ),
    )
    binding_doc = binding_store.build_document(
        captures,
        cabinet_id=cabinet_id,
        calibration_proof={
            "ready": True,
            "proof_path": ".aa/state/ledblinky/calibration_proof.json",
            "confirmed_at": "2026-07-25T00:00:00+00:00",
            "fingerprint": calibration_fingerprint,
        },
        player_mode=player_mode,
    )
    _write(
        root / "config/mappings/cabinet_bindings.json",
        json.dumps(binding_doc, indent=2),
    )

    _write(
        root / "LEDBlinky/LEDBlinkyMinimizedMame.xml",
        """<mame>
<machine name="galaga" sourcefile="namco/galaga.cpp"><input players="2"><control type="joy" player="1" buttons="1" ways="2"/><control type="joy" player="2" buttons="1" ways="2"/></input></machine>
<machine name="sf2" sourcefile="capcom/cps1.cpp"><input players="2"><control type="joy" player="1" buttons="6" ways="8"/><control type="joy" player="2" buttons="6" ways="8"/></input></machine>
<machine name="missile" sourcefile="atari/missile.cpp"><input players="2"><control type="trackball" player="1" buttons="3"/><control type="trackball" player="2" buttons="3"/></input></machine>
</mame>""",
    )
    _write(
        root / "LEDBlinky/Controls.ini",
        "[galaga]\nP1_BUTTON1=Fire\nP2_BUTTON1=Fire\n"
        "[missile]\nP1_BUTTON1=Fire - Alpha Base\nP1_BUTTON2=Fire - Delta Base\n"
        "P1_BUTTON3=Fire - Omega Base\n",
    )
    _write(
        root / "LEDBlinky/Colors.ini",
        "[galaga]\nP1_BUTTON1=Red\nP2_BUTTON1=Red\n"
        "[missile]\nP1_BUTTON1=Red\nP1_BUTTON2=Red\nP1_BUTTON3=Red\n"
        "P2_BUTTON1=Red\nP2_BUTTON2=Red\nP2_BUTTON3=Red\n",
    )
    _write(
        root / "LEDBlinky/LEDBlinkyControls.xml",
        '<?xml version="1.0"?>\n<dat>\n  <emulator emuname="MAME" emuDesc="MAME Defaults">\n  </emulator>\n</dat>\n',
    )
    _write(
        root / "LaunchBox/Data/Emulators.xml",
        """<LaunchBox>
<Emulator><ID>mame-id</ID><Title>MAME</Title><ApplicationPath>..\\Emulators\\MAME\\mame.exe</ApplicationPath></Emulator>
<EmulatorPlatform><Emulator>mame-id</Emulator><Platform>Arcade</Platform><Default>true</Default></EmulatorPlatform>
</LaunchBox>""",
    )
    _write(
        root / "LaunchBox/Data/Platforms/Arcade.xml",
        """<LaunchBox>
<Game><ID>1</ID><Title>Galaga</Title><Platform>Arcade</Platform><Genre>Shooter</Genre><ApplicationPath>..\\Games\\Arcade\\galaga.zip</ApplicationPath><Emulator>mame-id</Emulator></Game>
<Game><ID>2</ID><Title>Street Fighter II</Title><Platform>Arcade</Platform><Genre>Fighting</Genre><ApplicationPath>..\\Games\\Arcade\\sf2.zip</ApplicationPath><Emulator>mame-id</Emulator></Game>
<Game><ID>3</ID><Title>Missile Command</Title><Platform>Arcade</Platform><Genre>Trackball</Genre><ApplicationPath>..\\Games\\Arcade\\missile.zip</ApplicationPath><Emulator>mame-id</Emulator></Game>
</LaunchBox>""",
    )
    _write(
        root / "Emulators/MAME/cfg/galaga.cfg",
        '<?xml version="1.0"?>\n<mameconfig version="10">\n    <system name="galaga">\n        <bgfx><window index="0"><screen index="0" chain="crt-geom" /></window></bgfx>\n    </system>\n</mameconfig>\n',
    )
    _write(
        root / "Emulators/MAME/cfg/missile.cfg",
        '<?xml version="1.0"?>\n<mameconfig version="10">\n'
        '    <system name="missile">\n'
        '        <bgfx><window index="0"><screen index="0" chain="crt-geom" /></window></bgfx>\n'
        "    </system>\n</mameconfig>\n",
    )
    return root


def _add_neo_geo_games(root: Path, *roms: str) -> None:
    metadata_path = root / "LEDBlinky/LEDBlinkyMinimizedMame.xml"
    metadata = metadata_path.read_text(encoding="utf-8")
    machines = [
        '<machine name="neogeo" sourcefile="neogeo/neogeo.cpp"><input players="2">'
        '<control type="joy" player="1" buttons="4" ways="8"/>'
        '<control type="joy" player="2" buttons="4" ways="8"/>'
        "</input></machine>",
        *[
            f'<machine name="{rom}" romof="neogeo" sourcefile="neogeo/neogeo.cpp"/>'
            for rom in roms
        ],
    ]
    _write(metadata_path, metadata.replace("</mame>", "\n".join(machines) + "\n</mame>"))

    platform_path = root / "LaunchBox/Data/Platforms/Arcade.xml"
    platform = platform_path.read_text(encoding="utf-8")
    games = [
        (
            f"<Game><ID>neo-{index}</ID><Title>{rom.upper()}</Title><Platform>Arcade</Platform>"
            f"<Genre>Fighting</Genre><ApplicationPath>..\\Games\\Arcade\\{rom}.zip</ApplicationPath>"
            "<Emulator>mame-id</Emulator></Game>"
        )
        for index, rom in enumerate(roms, start=1)
    ]
    _write(platform_path, platform.replace("</LaunchBox>", "\n".join(games) + "\n</LaunchBox>"))

    for rom in roms:
        _write(
            root / f"Emulators/MAME/cfg/{rom}.cfg",
            '<?xml version="1.0"?>\n<mameconfig version="10">\n'
            f'    <system name="{rom}">\n    </system>\n</mameconfig>\n',
        )


def test_mame_input_rejects_unknown_capture_without_inventing_a_joycode():
    plan = {
        "rom": "diagnostic-only",
        "moves": {"P1_BUTTON1": "p1.button8"},
    }
    mappings = {
        "p1.button8": {
            "keycode": "MYSTERY_INPUT",
            "source_matches_cabinet": True,
        }
    }

    with pytest.raises(NaturalFitError) as error:
        NaturalFitService._mame_input(plan, mappings, "xinput")

    assert "diagnostic-only" in str(error.value)
    assert "MYSTERY_INPUT" in str(error.value)
    assert "p1.button8" in str(error.value)
    assert "JOYCODE_1_BUTTON8" not in str(error.value)


def test_preview_blocks_unknown_capture_without_staging_a_mame_write(tmp_path):
    root = _cabinet(tmp_path)
    controls_path = root / "config/mappings/controls.json"
    controls = json.loads(controls_path.read_text(encoding="utf-8"))
    controls["mappings"]["p1.button5"]["keycode"] = "MYSTERY_INPUT"
    _write(controls_path, json.dumps(controls, indent=2))
    cfg_path = root / "Emulators/MAME/cfg/galaga.cfg"
    cfg_before = cfg_path.read_bytes()

    service = NaturalFitService(root)
    preview = service.create_preview(roms=["galaga"])

    assert preview["ready"] is False
    assert any(
        "Unsupported captured input 'MYSTERY_INPUT' for p1.button5" in blocker
        for blocker in preview["blockers"]
    )
    assert "Emulators/MAME/cfg/galaga.cfg" not in preview["targets"]
    with pytest.raises(NaturalFitError, match="apply is blocked"):
        service.apply(preview["preview_id"], updated_by="test")
    assert cfg_path.read_bytes() == cfg_before


def test_sparse_plan_moves_input_and_commercial_light_together_then_reverts(tmp_path):
    root = _cabinet(tmp_path)
    service = NaturalFitService(root)

    preview = service.create_preview(roms=["galaga", "sf2"])
    assert preview["ready"] is True
    assert preview["blocker_codes"] == []
    assert preview["summary"]["planned"] == 1
    assert preview["plans"][0]["moves"]["P1_BUTTON1"] == "p1.button5"
    assert any(entry["rom"] == "sf2" and entry["reason"] == "canonical_fighting_layout" for entry in preview["locked"])

    applied = service.apply(preview["preview_id"], updated_by="test")
    assert applied["status"] == "applied"

    cfg = (root / "Emulators/MAME/cfg/galaga.cfg").read_text(encoding="utf-8")
    assert '<screen index="0" chain="crt-geom" />' in cfg
    assert '<port type="P1_BUTTON1">' in cfg
    assert "JOYCODE_1_BUTTON5" in cfg

    controls = (root / "LEDBlinky/LEDBlinkyControls.xml").read_text(encoding="utf-8")
    assert 'groupName="galaga"' in controls
    assert 'name="P1_BUTTON5" voice="Fire" color="Red"' in controls

    reverted = service.revert(scope="all", rom=None, updated_by="test")
    assert reverted["status"] == "reverted"
    cfg_after = (root / "Emulators/MAME/cfg/galaga.cfg").read_text(encoding="utf-8")
    assert "<input>" not in cfg_after
    assert '<screen index="0" chain="crt-geom" />' in cfg_after
    assert 'groupName="galaga"' not in (root / "LEDBlinky/LEDBlinkyControls.xml").read_text(encoding="utf-8")


def test_operator_owned_rom_input_blocks_apply(tmp_path):
    root = _cabinet(tmp_path)
    cfg = root / "Emulators/MAME/cfg/galaga.cfg"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace("    </system>", "        <input><port type=\"P1_BUTTON1\" /></input>\n    </system>"), encoding="utf-8")

    preview = NaturalFitService(root).create_preview(roms=["galaga"])
    assert preview["ready"] is False
    assert any("operator-owned" in blocker for blocker in preview["blockers"])


def test_neo_geo_preset_selects_catalog_and_maps_four_buttons_for_every_player(tmp_path):
    root = _cabinet(tmp_path)
    _add_neo_geo_games(root, "kof98")
    service = NaturalFitService(root)

    preview = service.create_preview(preset_id="neo_geo_mvs_4568")

    assert preview["ready"] is True
    assert preview["preset_id"] == "neo_geo_mvs_4568"
    assert preview["matching_game_count"] == 1
    assert preview["summary"]["matching_count"] == 1
    assert [plan["rom"] for plan in preview["plans"]] == ["kof98"]
    assert preview["plans"][0]["moves"] == {
        "P1_BUTTON1": "p1.button4",
        "P1_BUTTON2": "p1.button5",
        "P1_BUTTON3": "p1.button6",
        "P1_BUTTON4": "p1.button8",
        "P2_BUTTON1": "p2.button4",
        "P2_BUTTON2": "p2.button5",
        "P2_BUTTON3": "p2.button6",
        "P2_BUTTON4": "p2.button8",
    }
    assert {
        preview["plans"][0]["actions"][f"P1_BUTTON{button}"]["color"]
        for button in range(1, 5)
    } == {"Red", "Yellow", "Green", "Blue"}

    applied = service.apply(preview["preview_id"], updated_by="test")

    assert applied["status"] == "applied"
    cfg = (root / "Emulators/MAME/cfg/kof98.cfg").read_text(encoding="utf-8")
    for player in (1, 2):
        for logical_button, physical_button in ((1, 4), (2, 5), (3, 6), (4, 8)):
            assert f'<port type="P{player}_BUTTON{logical_button}">' in cfg
            assert f"JOYCODE_{player}_BUTTON{physical_button}" in cfg
    controls = (root / "LEDBlinky/LEDBlinkyControls.xml").read_text(encoding="utf-8")
    for player in (1, 2):
        for logical_button, physical_button, color in (
            (1, 4, "Red"),
            (2, 5, "Yellow"),
            (3, 6, "Green"),
            (4, 8, "Blue"),
        ):
            assert (
                f'name="P{player}_BUTTON{physical_button}" '
                f'voice="Button {logical_button}" color="{color}"'
            ) in controls


def test_missile_preset_maps_both_players_to_568_and_restores_classic_exactly(
    tmp_path,
):
    root = _cabinet(tmp_path)
    service = NaturalFitService(root)
    cfg_path = root / "Emulators/MAME/cfg/missile.cfg"
    controls_path = root / "LEDBlinky/LEDBlinkyControls.xml"
    cfg_before = cfg_path.read_text(encoding="utf-8")
    controls_before = controls_path.read_text(encoding="utf-8")

    preview = service.create_preview(preset_id="missile_command_568")

    assert preview["ready"] is True
    assert preview["preset_id"] == "missile_command_568"
    assert preview["matching_game_count"] == 1
    assert preview["plans"][0]["trackball_unchanged"] is True
    assert preview["plans"][0]["moves"] == {
        "P1_BUTTON1": "p1.button5",
        "P1_BUTTON2": "p1.button6",
        "P1_BUTTON3": "p1.button8",
        "P2_BUTTON1": "p2.button5",
        "P2_BUTTON2": "p2.button6",
        "P2_BUTTON3": "p2.button8",
    }
    assert preview["plans"][0]["actions"]["P1_BUTTON1"] == {
        "voice": "Fire - Alpha Base",
        "color": "Red",
    }
    assert {
        preview["plans"][0]["actions"][f"P2_BUTTON{button}"]["color"]
        for button in range(1, 4)
    } == {"Red"}

    applied = service.apply(preview["preview_id"], updated_by="test")

    assert applied["status"] == "applied"
    cfg = cfg_path.read_text(encoding="utf-8")
    assert '<screen index="0" chain="crt-geom" />' in cfg
    assert "TRACKBALL" not in cfg
    for player in (1, 2):
        for logical_button, physical_button in ((1, 5), (2, 6), (3, 8)):
            assert f'<port type="P{player}_BUTTON{logical_button}">' in cfg
            assert f"JOYCODE_{player}_BUTTON{physical_button}" in cfg
    vendor = controls_path.read_text(encoding="utf-8")
    assert 'groupName="missile"' in vendor
    assert 'name="P1_BUTTON5" voice="Fire - Alpha Base" color="Red"' in vendor
    assert 'name="P1_BUTTON6" voice="Fire - Delta Base" color="Red"' in vendor
    assert 'name="P1_BUTTON8" voice="Fire - Omega Base" color="Red"' in vendor

    reverted = service.revert(
        scope="game",
        rom="missile",
        updated_by="test",
    )

    assert reverted["status"] == "reverted"
    assert cfg_path.read_text(encoding="utf-8") == cfg_before
    assert controls_path.read_text(encoding="utf-8") == controls_before


def test_missile_preset_rejects_caller_selected_roms(tmp_path):
    root = _cabinet(tmp_path)
    service = NaturalFitService(root)

    with pytest.raises(NaturalFitError, match="select ROMs server-side"):
        service.create_preview(
            preset_id="missile_command_568",
            roms=["missile"],
        )
    with pytest.raises(ValidationError, match="select ROMs server-side"):
        controller.NaturalFitPreviewRequest(
            preset_id="missile_command_568",
            roms=["missile"],
        )


def test_version_one_binding_is_readable_but_not_shared_legend_ready(tmp_path):
    root = _cabinet(tmp_path)
    binding_path = root / "config/mappings/cabinet_bindings.json"
    binding = json.loads(binding_path.read_text(encoding="utf-8"))
    binding["version"] = 1
    binding["sources"].pop("shared_legend", None)
    binding["sources"].pop("calibration_proof", None)
    _write(binding_path, json.dumps(binding, indent=2))

    status = CabinetBindingStore(root).status()

    assert status["exists"] is True
    assert status["version"] == 1
    assert status["ready"] is False
    assert status["shared_legend"]["ready"] is False
    assert "shared_legend_refresh_required" in status["blocker_codes"]


def test_four_player_binding_status_requires_all_48_session_controls(tmp_path):
    root = _cabinet(tmp_path, player_mode="4p")
    binding_path = root / "config/mappings/cabinet_bindings.json"
    store = CabinetBindingStore(root)

    ready = store.status()

    assert ready["ready"] is True
    assert ready["player_mode"] == "4p"
    assert ready["player_count"] == 4
    assert ready["expected_control_count"] == 48
    assert ready["binding_count"] == 48

    binding = json.loads(binding_path.read_text(encoding="utf-8"))
    binding["bindings"].pop("p4.right")
    binding["missing_controls"] = []
    _write(binding_path, json.dumps(binding, indent=2))

    incomplete = store.status()

    assert incomplete["ready"] is False
    assert incomplete["missing_controls"] == ["p4.right"]
    assert "cabinet_binding_incomplete" in incomplete["blocker_codes"]


def test_four_player_binding_status_rejects_saved_topology_tamper(tmp_path):
    root = _cabinet(tmp_path, player_mode="4p")
    binding_path = root / "config/mappings/cabinet_bindings.json"
    binding = json.loads(binding_path.read_text(encoding="utf-8"))
    binding["player_count"] = 2
    _write(binding_path, json.dumps(binding, indent=2))

    status = CabinetBindingStore(root).status()

    assert status["ready"] is False
    assert "cabinet_binding_topology_invalid" in status["blocker_codes"]
    assert any("player mode and player count disagree" in item for item in status["blockers"])


def test_legacy_version_two_two_player_binding_requires_v3_reattestation(
    tmp_path,
):
    root = _cabinet(tmp_path)
    binding_path = root / "config/mappings/cabinet_bindings.json"
    binding = json.loads(binding_path.read_text(encoding="utf-8"))
    binding["version"] = 2
    binding.pop("schema_version", None)
    binding.pop("player_mode")
    binding.pop("player_count")
    binding.pop("control_count")
    _write(binding_path, json.dumps(binding, indent=2))

    status = CabinetBindingStore(root).status()

    assert status["ready"] is False
    assert status["player_mode"] == "2p"
    assert status["player_count"] == 2
    assert status["expected_control_count"] == 28
    assert status["repair_scope"] == "full"
    assert "binding_upgrade_required" in status["blocker_codes"]


def test_binding_v3_is_evidence_only_and_never_previews_a_chuck_write(tmp_path):
    root = _cabinet(tmp_path)
    controls_path = root / "config/mappings/controls.json"
    before = controls_path.read_bytes()
    store = CabinetBindingStore(root)

    with pytest.raises(CabinetBindingError, match="never rewrite controls.json"):
        store.reconciliation_preview()
    with pytest.raises(CabinetBindingError, match="Re-run Controller Chuck calibration"):
        store.apply_reconciliation("0" * 64, updated_by="test")

    assert controls_path.read_bytes() == before


def test_binding_v3_reports_targeted_control_drift_without_mutating_authorities(
    tmp_path,
):
    root = _cabinet(tmp_path)
    controls_path = root / "config/mappings/controls.json"
    controls = json.loads(controls_path.read_text(encoding="utf-8"))
    controls["mappings"]["p1.button1"]["keycode"] = "WINMM_0_BTN_7"
    _write(controls_path, json.dumps(controls, indent=2))

    status = CabinetBindingStore(root).status()

    assert status["ready"] is False
    assert status["repair_scope"] == "targeted"
    assert status["changed_controls"] == ["p1.button1"]
    assert status["input_attestation_mismatches"] == ["p1.button1"]
    assert "input_attestation_drift" in status["blocker_codes"]
    repair = CabinetBindingStore(root).targeted_repair_plan(
        player_mode="2p"
    )
    assert repair["control_sequence"] == ("p1.button1",)
    assert len(repair["prefilled_captures"]) == 27
    assert "p1.button1" not in repair["prefilled_captures"]


def test_targeted_marry_repair_refuses_full_proof_invalidation(tmp_path):
    root = _cabinet(tmp_path)
    binding_path = root / "config/mappings/cabinet_bindings.json"
    binding = json.loads(binding_path.read_text(encoding="utf-8"))
    binding["version"] = 2
    _write(binding_path, json.dumps(binding, indent=2))

    with pytest.raises(CabinetBindingError, match="isolated control drift"):
        CabinetBindingStore(root).targeted_repair_plan(player_mode="2p")


def test_binding_requires_a_provisioned_cabinet_uuid(tmp_path):
    root = tmp_path / "unprovisioned"
    root.mkdir()

    with pytest.raises(CabinetBindingError, match="provisioned UUID"):
        CabinetBindingStore(root).cabinet_id()


def test_marry_scope_rejects_an_aliased_rgb_endpoint(tmp_path):
    root = _cabinet(tmp_path, player_mode="4p")
    channels_path = root / "configs/ledblinky/led_channels.json"
    channels = json.loads(channels_path.read_text(encoding="utf-8"))
    aliased_endpoint = dict(
        channels["channels"]["p3.button4.red"]
    )
    aliased_endpoint["device_id"] = 3
    channels["channels"]["trackball.red"] = aliased_endpoint
    _write(channels_path, json.dumps(channels, indent=2))

    with pytest.raises(CabinetBindingError, match="same RGB endpoints"):
        CabinetBindingStore(root).validate_marry_scope("4p")


def test_missile_preview_blocks_calibration_and_shared_legend_drift(tmp_path):
    root = _cabinet(tmp_path)
    proof_path = root / ".aa/state/ledblinky/calibration_proof.json"
    proof_path.unlink()

    calibration_blocked = NaturalFitService(root).create_preview(
        preset_id="missile_command_568"
    )

    assert calibration_blocked["ready"] is False
    assert "led_calibration_proof_required" in calibration_blocked["blocker_codes"]

    root = _cabinet(tmp_path / "shared")
    settings_path = root / "LEDBlinky/Settings.ini"
    _write(settings_path, "[MAMEConfig]\nMameControllerFile=\n")

    shared_blocked = NaturalFitService(root).create_preview(
        preset_id="missile_command_568"
    )

    assert shared_blocked["ready"] is False
    assert "shared_legend_not_ready" in shared_blocked["blocker_codes"]


def test_neo_geo_preset_rejects_caller_selected_roms_and_overrides(tmp_path):
    root = _cabinet(tmp_path)
    _add_neo_geo_games(root, "kof98")
    service = NaturalFitService(root)

    with pytest.raises(NaturalFitError, match="select ROMs server-side"):
        service.create_preview(preset_id="neo_geo_mvs_4568", roms=["kof98"])
    with pytest.raises(NaturalFitError, match="select ROMs server-side"):
        service.create_preview(
            preset_id="neo_geo_mvs_4568",
            overrides={"kof98": {"P1_BUTTON1": "p1.button1"}},
        )
    with pytest.raises(ValidationError, match="select ROMs server-side"):
        controller.NaturalFitPreviewRequest(preset_id="neo_geo_mvs_4568", roms=["kof98"])


def test_neo_geo_preset_missing_cabinet_bindings_returns_blocked_preview_and_status(tmp_path):
    root = _cabinet(tmp_path)
    _add_neo_geo_games(root, "kof98")
    (root / "config/mappings/cabinet_bindings.json").unlink()
    service = NaturalFitService(root)

    status = service.status()
    preset_status = status["presets"]["neo_geo_mvs_4568"]
    preview = service.create_preview(preset_id="neo_geo_mvs_4568")

    assert preset_status["available"] is True
    assert preset_status["matching_count"] == 1
    assert preset_status["matching_game_count"] == 1
    assert preset_status["cabinet_binding_ready"] is False
    assert any("binding record is missing" in blocker for blocker in preset_status["blockers"])
    assert preset_status["blocker_codes"] == ["cabinet_binding_missing"]
    assert status["blocker_codes"] == ["cabinet_binding_missing"]
    assert preview["ready"] is False
    assert preview["matching_game_count"] == 1
    assert preview["summary"] == {"planned": 1, "matching_count": 1, "locked": 0, "files": 0}
    assert preview["targets"] == []
    assert any("binding record is missing" in blocker for blocker in preview["blockers"])
    assert preview["blocker_codes"] == ["cabinet_binding_missing"]


def test_neo_geo_preset_catalog_or_source_drift_invalidates_apply(tmp_path):
    root = _cabinet(tmp_path)
    _add_neo_geo_games(root, "kof98")
    service = NaturalFitService(root)
    preview = service.create_preview(preset_id="neo_geo_mvs_4568")
    platform_path = root / "LaunchBox/Data/Platforms/Arcade.xml"
    before = platform_path.read_text(encoding="utf-8")
    _write(platform_path, before.replace("<Title>KOF98</Title>", "<Title>KOF 98</Title>"))

    with pytest.raises(NaturalFitError, match="catalog, input, LED, or source data changed"):
        service.apply(preview["preview_id"], updated_by="test")

    assert "<input>" not in (root / "Emulators/MAME/cfg/kof98.cfg").read_text(encoding="utf-8")


def test_neo_geo_preset_operator_conflict_blocks_whole_batch(tmp_path):
    root = _cabinet(tmp_path)
    _add_neo_geo_games(root, "kof98", "mslug")
    conflict_path = root / "Emulators/MAME/cfg/mslug.cfg"
    _write(
        conflict_path,
        conflict_path.read_text(encoding="utf-8").replace(
            "    </system>",
            '        <input><port type="P1_BUTTON1" /></input>\n    </system>',
        ),
    )
    service = NaturalFitService(root)
    preview = service.create_preview(preset_id="neo_geo_mvs_4568")

    assert preview["ready"] is False
    assert preview["summary"]["matching_count"] == 2
    assert any("operator-owned" in blocker for blocker in preview["blockers"])
    assert "operator_owned_conflict" in preview["blocker_codes"]
    with pytest.raises(NaturalFitError, match="apply is blocked"):
        service.apply(preview["preview_id"], updated_by="test")
    assert "<input>" not in (root / "Emulators/MAME/cfg/kof98.cfg").read_text(encoding="utf-8")


def test_marry_sequences_preserve_28_control_2p_and_exact_48_control_4p_contracts():
    two_player = marry_sequence_for_player_mode("2p")
    four_player = marry_sequence_for_player_mode("4p")
    outer_player_controls = tuple(
        f"p{player}.{control}"
        for player in (3, 4)
        for control in (
            "coin",
            "start",
            "up",
            "down",
            "left",
            "right",
            "button1",
            "button2",
            "button3",
            "button4",
        )
    )

    assert two_player == MARRY_SEQUENCE
    assert len(two_player) == 28
    assert all(not control.startswith(("p3.", "p4.")) for control in two_player)

    assert four_player == two_player + outer_player_controls
    assert len(four_player) == 48
    assert "p3.button4" in four_player
    assert "p4.button4" in four_player
    assert "p3.button5" not in four_player
    assert "p4.button5" not in four_player


def test_marry_topology_rejects_unpollable_xinput_slot_numbers():
    with pytest.raises(HTTPException) as exc_info:
        led._canonical_xinput_interfaces(
            ["IG_01", "IG_02", "IG_03", "IG_04"],
            source_name="accepted proof",
            player_capacity=4,
        )

    assert exc_info.value.status_code == 409
    assert "pollable xinput slots" in str(exc_info.value.detail).lower()


def test_marry_topology_resolves_a_proven_live_four_player_encoder(
    monkeypatch,
    tmp_path,
):
    accepted_proof = {
        "status": "accepted",
        "backend": "xinput",
        "expected_source": {
            "players": 4,
            "registry_id": "pactotech_4000t",
            "xinput_interfaces": ["IG_00", "IG_01", "IG_02", "IG_03"],
            "selected_authority": {
                "players_supported": 4,
                "registry_id": "pactotech_4000t",
            },
        },
    }
    snapshot = {
        "schema_version": "controller_chuck.cabinet_snapshot.v1",
        "board": {
            "authority_status": "cabinet_authoritative",
            "registry_id": "pactotech_4000t",
            "xinput_interfaces": ["IG_00", "IG_01", "IG_02", "IG_03"],
        },
        "input_proof": {"status": "ready"},
        "topology": {"player_capacity": 4},
    }
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(drive_root=tmp_path)),
    )
    monkeypatch.setattr(
        led,
        "load_accepted_input_proof",
        lambda _drive_root: accepted_proof,
    )
    monkeypatch.setattr(
        led,
        "detect_arcade_boards",
        lambda: [snapshot["board"]],
    )
    monkeypatch.setattr(
        led,
        "build_chuck_cabinet_snapshot",
        lambda _drive_root, *, live_boards, accepted_proof: snapshot,
    )

    topology = led._resolve_marry_topology(request)

    assert topology["accepted_proof"] is accepted_proof
    assert topology["player_mode"] == "4p"
    assert topology["player_count"] == 4
    assert topology["board_registry_id"] == "pactotech_4000t"


def test_marry_topology_rejects_proof_live_player_count_disagreement(
    monkeypatch,
    tmp_path,
):
    accepted_proof = {
        "status": "accepted",
        "backend": "xinput",
        "expected_source": {
            "players": 2,
            "registry_id": "pactotech_4000t",
            "xinput_interfaces": ["IG_00", "IG_01"],
        },
    }
    snapshot = {
        "schema_version": "controller_chuck.cabinet_snapshot.v1",
        "board": {
            "authority_status": "cabinet_authoritative",
            "registry_id": "pactotech_4000t",
            "xinput_interfaces": ["IG_00", "IG_01", "IG_02", "IG_03"],
        },
        "input_proof": {"status": "ready"},
        "topology": {"player_capacity": 4},
    }
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(drive_root=tmp_path)),
    )
    monkeypatch.setattr(
        led,
        "load_accepted_input_proof",
        lambda _drive_root: accepted_proof,
    )
    monkeypatch.setattr(
        led,
        "detect_arcade_boards",
        lambda: [snapshot["board"]],
    )
    monkeypatch.setattr(
        led,
        "build_chuck_cabinet_snapshot",
        lambda _drive_root, *, live_boards, accepted_proof: snapshot,
    )

    with pytest.raises(HTTPException) as exc_info:
        led._resolve_marry_topology(request)

    assert exc_info.value.status_code == 409
    assert "proof describes 2 players" in str(exc_info.value.detail).lower()


def test_marry_topology_rejects_unpollable_live_xinput_slots(
    monkeypatch,
    tmp_path,
):
    accepted_proof = {
        "status": "accepted",
        "backend": "xinput",
        "expected_source": {
            "players": 4,
            "registry_id": "pactotech_4000t",
            "xinput_interfaces": ["IG_00", "IG_01", "IG_02", "IG_03"],
        },
    }
    snapshot = {
        "schema_version": "controller_chuck.cabinet_snapshot.v1",
        "board": {
            "authority_status": "cabinet_authoritative",
            "registry_id": "pactotech_4000t",
            "xinput_interfaces": ["IG_00", "IG_01", "IG_02", "IG_04"],
        },
        "input_proof": {"status": "ready"},
        "topology": {"player_capacity": 4},
    }
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(drive_root=tmp_path)),
    )
    monkeypatch.setattr(
        led,
        "load_accepted_input_proof",
        lambda _drive_root: accepted_proof,
    )
    monkeypatch.setattr(
        led,
        "detect_arcade_boards",
        lambda: [snapshot["board"]],
    )
    monkeypatch.setattr(
        led,
        "build_chuck_cabinet_snapshot",
        lambda _drive_root, *, live_boards, accepted_proof: snapshot,
    )

    with pytest.raises(HTTPException) as exc_info:
        led._resolve_marry_topology(request)

    assert exc_info.value.status_code == 409
    assert "pollable xinput slots" in str(exc_info.value.detail).lower()


def test_marry_topology_rejects_multiple_authoritative_encoders(
    monkeypatch,
    tmp_path,
):
    accepted_proof = {
        "status": "accepted",
        "backend": "xinput",
        "expected_source": {
            "players": 4,
            "xinput_interfaces": ["IG_00", "IG_01", "IG_02", "IG_03"],
        },
    }
    live_boards = [
        {
            "authority_status": "cabinet_authoritative",
            "parent_hub": "hub-a",
        },
        {
            "authority_status": "cabinet_authoritative",
            "parent_hub": "hub-b",
        },
    ]
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(drive_root=tmp_path)),
    )
    monkeypatch.setattr(
        led,
        "load_accepted_input_proof",
        lambda _drive_root: accepted_proof,
    )
    monkeypatch.setattr(led, "detect_arcade_boards", lambda: live_boards)

    with pytest.raises(HTTPException) as exc_info:
        led._resolve_marry_topology(request)

    assert exc_info.value.status_code == 409
    assert "found 2" in str(exc_info.value.detail).lower()


def test_active_marry_sequence_rejects_a_damaged_four_player_session(
    monkeypatch,
):
    monkeypatch.setattr(
        led,
        "_marry_state",
        {
            "session_id": "damaged-four-player-session",
            "player_mode": "4p",
            "player_count": 4,
            "control_sequence": MARRY_SEQUENCE,
        },
    )

    with pytest.raises(HTTPException) as exc_info:
        led._active_marry_sequence()

    assert exc_info.value.status_code == 409
    assert "topology changed" in str(exc_info.value.detail).lower()


def test_natural_fit_and_cabinet_marry_routes_are_registered():
    controller_routes = {(route.path, frozenset(getattr(route, "methods", None) or [])) for route in controller.router.routes}
    coordination_routes = {
        (route.path, frozenset(getattr(route, "methods", None) or []))
        for route in coordination_router.router.routes
    }
    led_routes = {(route.path, frozenset(getattr(route, "methods", None) or [])) for route in led.router.routes}

    for path, method in (
        ("/cabinet-bindings/preview", "POST"),
        ("/cabinet-bindings/apply", "POST"),
        ("/natural-fit/status", "GET"),
        ("/natural-fit/preview", "POST"),
        ("/natural-fit/apply", "POST"),
        ("/natural-fit/revert", "POST"),
    ):
        assert any(route_path == path and method in methods for route_path, methods in controller_routes)

    for path, method in (
        ("/status", "GET"),
        ("/layout/preview", "POST"),
        ("/layout/apply", "POST"),
        ("/layout/revert", "POST"),
    ):
        assert any(
            route_path == path and method in methods
            for route_path, methods in coordination_routes
        )

    for path, method in (
        ("/marry/status", "GET"),
        ("/marry/start", "POST"),
        ("/marry/confirm", "POST"),
        ("/marry/skip", "POST"),
        ("/marry/preview", "POST"),
        ("/marry/finish", "POST"),
        ("/marry/cancel", "POST"),
    ):
        assert any(route_path == path and method in methods for route_path, methods in led_routes)


@pytest.mark.asyncio
async def test_marry_rgb_cue_batches_all_components_under_one_owner(
    monkeypatch,
    tmp_path,
):
    from backend.services.led_mutation_lock import led_mutation_lock_path

    outputs = {
        "red": {"device_id": "ledwiz_0", "channel": 1},
        "green": {"device_id": "ledwiz_0", "channel": 2},
        "blue": {"device_id": "ledwiz_0", "channel": 3},
    }

    class FakeBindingStore:
        def resolve_led_outputs(self, logical_control):
            assert logical_control == "p1.button1"
            return outputs

    writes = []
    owners = []
    lock_path = led_mutation_lock_path(tmp_path)

    class FakeManager:
        async def set_mapped_solid_color(self, color, channels):
            lock_document = json.loads(lock_path.read_text(encoding="utf-8"))
            owners.append(lock_document["owner"])
            writes.append((color, channels))
            return {"success": True, "message": "OK"}

    waits = []

    async def record_wait(seconds):
        waits.append(seconds)

    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(drive_root=tmp_path),
        ),
    )
    monkeypatch.setattr(led, "_cabinet_binding_store", lambda _request: FakeBindingStore())
    monkeypatch.setattr(
        led.BlinkyProcessManager,
        "get_instance",
        lambda: FakeManager(),
    )
    monkeypatch.setattr(led.asyncio, "sleep", record_wait)

    flashed = await led._flash_marry_control(request, "p1.button1")

    expected_channels = {
        "p1.button1.red": outputs["red"],
        "p1.button1.green": outputs["green"],
        "p1.button1.blue": outputs["blue"],
    }
    assert writes == [
        ("#FFFFFF", expected_channels),
        ("#000000", expected_channels),
        ("#FFFFFF", expected_channels),
    ]
    assert waits == [
        led.MARRY_CUE_ON_SECONDS,
        led.MARRY_CUE_OFF_SECONDS,
    ]
    assert len(set(owners)) == 1
    assert not lock_path.exists()
    assert [entry["component"] for entry in flashed] == [
        "red",
        "green",
        "blue",
    ]
    assert all(entry["success"] for entry in flashed)


@pytest.mark.asyncio
async def test_marry_rgb_cue_waits_for_short_lived_mutation_contention(
    monkeypatch,
    tmp_path,
):
    from backend.services.led_mutation_lock import (
        acquire_led_mutation_lease,
        led_mutation_lock_path,
    )

    outputs = {
        "red": {"device_id": "ledwiz_0", "channel": 1},
        "green": {"device_id": "ledwiz_0", "channel": 2},
        "blue": {"device_id": "ledwiz_0", "channel": 3},
    }

    class FakeBindingStore:
        def resolve_led_outputs(self, logical_control):
            assert logical_control == "p1.button1"
            return outputs

    writes = []
    lock_path = led_mutation_lock_path(tmp_path)

    class FakeManager:
        async def set_mapped_solid_color(self, color, channels):
            assert lock_path.exists()
            writes.append((color, channels))
            return {"success": True, "message": "OK"}

    blocker = acquire_led_mutation_lease(
        tmp_path,
        purpose="short ordinary LED update",
    )
    waits = []

    async def release_during_first_retry(seconds):
        waits.append(seconds)
        if seconds <= 0.05 and blocker._held:
            blocker.release()

    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(drive_root=tmp_path),
        ),
    )
    monkeypatch.setattr(led, "_cabinet_binding_store", lambda _request: FakeBindingStore())
    monkeypatch.setattr(
        led.BlinkyProcessManager,
        "get_instance",
        lambda: FakeManager(),
    )
    monkeypatch.setattr(led.asyncio, "sleep", release_during_first_retry)

    try:
        flashed = await led._flash_marry_control(request, "p1.button1")
    finally:
        blocker.release()

    assert [color for color, _channels in writes] == [
        "#FFFFFF",
        "#000000",
        "#FFFFFF",
    ]
    assert waits == [
        0.05,
        led.MARRY_CUE_ON_SECONDS,
        led.MARRY_CUE_OFF_SECONDS,
    ]
    assert all(entry["success"] for entry in flashed)
    assert not lock_path.exists()


@pytest.mark.asyncio
async def test_marry_cue_restores_previous_light_after_vendor_exception(
    monkeypatch,
    tmp_path,
):
    from backend.services.led_mutation_lock import led_mutation_scope

    current_outputs = {
        "red": {"device_id": "ledwiz_0", "channel": 1},
        "green": {"device_id": "ledwiz_0", "channel": 2},
        "blue": {"device_id": "ledwiz_0", "channel": 3},
    }
    next_outputs = {
        "red": {"device_id": "ledwiz_0", "channel": 4},
        "green": {"device_id": "ledwiz_0", "channel": 5},
        "blue": {"device_id": "ledwiz_0", "channel": 6},
    }

    class FakeBindingStore:
        def resolve_led_outputs(self, logical_control):
            if logical_control == MARRY_SEQUENCE[0]:
                return current_outputs
            if logical_control == MARRY_SEQUENCE[1]:
                return next_outputs
            raise AssertionError(f"Unexpected control: {logical_control}")

    writes = []

    class FakeManager:
        async def set_mapped_solid_color(self, color, channels):
            with led_mutation_scope(
                tmp_path,
                purpose="nested vendor write",
            ):
                writes.append((color, set(channels)))
                if len(writes) == 2:
                    raise RuntimeError("vendor write interrupted")
                return {"success": True}

    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(drive_root=tmp_path),
        ),
    )
    monkeypatch.setattr(
        led,
        "_cabinet_binding_store",
        lambda _request: FakeBindingStore(),
    )
    monkeypatch.setattr(
        led.BlinkyProcessManager,
        "get_instance",
        lambda: FakeManager(),
    )

    with pytest.raises(RuntimeError, match="vendor write interrupted"):
        await led._transition_marry_cue(
            request,
            current_control=MARRY_SEQUENCE[0],
            next_control=MARRY_SEQUENCE[1],
        )

    assert writes == [
        (
            "#000000",
            {f"{MARRY_SEQUENCE[0]}.{component}" for component in current_outputs},
        ),
        (
            "#FFFFFF",
            {f"{MARRY_SEQUENCE[1]}.{component}" for component in next_outputs},
        ),
        (
            "#000000",
            {f"{MARRY_SEQUENCE[1]}.{component}" for component in next_outputs},
        ),
        (
            "#FFFFFF",
            {f"{MARRY_SEQUENCE[0]}.{component}" for component in current_outputs},
        ),
    ]


@pytest.mark.asyncio
async def test_marry_confirm_does_not_commit_when_next_cue_fails(
    monkeypatch,
    tmp_path,
):
    captured_event = {
        "keycode": "XINPUT_0_BTN_0",
        "input_mode": "xinput",
        "device_id": 1,
        "raw_input": {"backend": "xinput", "button": 0},
        "device_identity": {"name": "Test Controller"},
        "source_matches_cabinet": True,
        "source_warning": None,
        "captured_at": "2026-07-28T23:30:00",
    }
    state = {
        "session_id": "marry-test",
        "cabinet_id": "cabinet-test",
        "player_mode": "2p",
        "player_count": 2,
        "control_sequence": MARRY_SEQUENCE,
        "current_index": 0,
        "captures": {},
        "skipped": [],
        "transition_lock": asyncio.Lock(),
        "lit_control": MARRY_SEQUENCE[0],
        "last_error": None,
        "auto_advance_paused": False,
    }
    request = SimpleNamespace(
        headers={"x-scope": "config"},
        app=SimpleNamespace(
            state=SimpleNamespace(drive_root=tmp_path),
        ),
    )

    async def fail_next_cue(_request, *, current_control, next_control):
        assert current_control == MARRY_SEQUENCE[0]
        assert next_control == MARRY_SEQUENCE[1]
        raise HTTPException(status_code=502, detail="next cue failed")

    monkeypatch.setattr(led, "_marry_state", state)
    monkeypatch.setattr(led, "_marry_latest_event", dict(captured_event))
    monkeypatch.setattr(led, "_transition_marry_cue", fail_next_cue)

    with pytest.raises(HTTPException, match="next cue failed") as exc_info:
        await led.marry_confirm(request)

    assert exc_info.value.status_code == 502
    assert state["current_index"] == 0
    assert state["captures"] == {}
    assert led._marry_latest_event == captured_event
    assert state["auto_advance_paused"] is True


@pytest.mark.asyncio
async def test_marry_input_event_auto_confirms_and_cues_next_immediately(
    monkeypatch,
    tmp_path,
):
    cue_transitions = []
    accepted_proof = {
        "status": "accepted",
        "expected_source": {
            "players": 2,
            "xinput_interfaces": ["IG_00", "IG_01"],
        },
    }
    topology = {
        "accepted_proof": accepted_proof,
        "player_mode": "2p",
        "player_count": 2,
        "topology_source": "chuck_cabinet_snapshot.v1",
        "board_registry_id": "pactotech_2000t",
    }

    class FakeManager:
        async def stop_effects(self, controller_ids):
            assert controller_ids == [1]
            return {"success": True, "message": "Effects stopped."}

    class FakeBindingStore:
        def validate_marry_scope(self, player_mode):
            assert player_mode == "2p"
            return MARRY_SEQUENCE

    class FakeInputService:
        def __init__(self):
            self.handler = None
            self.learn_mode = False

        def set_learn_mode(self, enabled):
            self.learn_mode = enabled

        def register_handler(self, handler):
            self.handler = handler

        def unregister_handler(self, handler):
            assert handler is self.handler
            self.handler = None

        def start_listening(self):
            return None

    input_service = FakeInputService()

    async def show_first_cue(_request, logical_control):
        cue_transitions.append((None, logical_control))
        return [{"component": "red", "success": True}]

    async def transition_cue(_request, *, current_control, next_control):
        cue_transitions.append((current_control, next_control))
        return (
            [{"component": "red", "success": True}]
            if next_control
            else []
        )

    def claim_input_listener(_request, *, accepted_proof):
        assert accepted_proof is topology["accepted_proof"]
        input_service.set_learn_mode(True)
        return input_service

    def stop_input_listener(_request):
        if led._marry_event_handler is not None:
            input_service.unregister_handler(led._marry_event_handler)
        input_service.set_learn_mode(False)
        led._marry_event_handler = None

    request = SimpleNamespace(
        headers={"x-scope": "config", "x-device-id": "cabinet-test"},
        app=SimpleNamespace(
            state=SimpleNamespace(drive_root=tmp_path),
        ),
    )
    monkeypatch.setattr(led, "_marry_state", {})
    monkeypatch.setattr(led, "_marry_latest_event", None)
    monkeypatch.setattr(led, "_marry_event_handler", None)
    monkeypatch.setattr(led, "_marry_event_loop", None)
    monkeypatch.setattr(led, "_marry_event_queue", None)
    monkeypatch.setattr(led, "_marry_worker_task", None)
    monkeypatch.setattr(led, "_marry_lifecycle_lock", asyncio.Lock())
    monkeypatch.setattr(
        led,
        "_resolve_marry_topology",
        lambda _request: topology,
    )
    monkeypatch.setattr(
        led,
        "_cabinet_binding_store",
        lambda _request: FakeBindingStore(),
    )
    monkeypatch.setattr(led, "_mapped_controller_ids", lambda _request: [1])
    monkeypatch.setattr(
        led.BlinkyProcessManager,
        "get_instance",
        lambda: FakeManager(),
    )
    monkeypatch.setattr(
        led,
        "_get_led_input_detection_service",
        lambda _request: input_service,
    )
    monkeypatch.setattr(led, "_claim_marry_input_listener", claim_input_listener)
    monkeypatch.setattr(led, "_stop_marry_listener", stop_input_listener)
    monkeypatch.setattr(led, "_flash_marry_control", show_first_cue)
    monkeypatch.setattr(led, "_transition_marry_cue", transition_cue)

    started = await led.marry_start(
        request,
        led.LEDMarryStartPayload(cabinet_id="cabinet-test"),
    )
    try:
        assert started["current_control"] == MARRY_SEQUENCE[0]
        assert started["cue_visible"] is True
        assert input_service.handler is not None
        assert input_service.learn_mode is True

        input_service.handler(
            SimpleNamespace(
                keycode="XINPUT_0_BTN_0",
                input_mode="xinput",
                device_id=1,
                raw_input={"backend": "xinput", "button": 0},
                device_identity={"name": "Test Controller"},
                source_matches_cabinet=True,
                source_warning=None,
            )
        )
        for _attempt in range(10):
            await asyncio.sleep(0)
            if led._marry_state.get("current_index") == 1:
                break

        assert led._marry_state["current_index"] == 1
        assert led._marry_state["captures"][MARRY_SEQUENCE[0]]["keycode"] == "XINPUT_0_BTN_0"
        assert led._marry_latest_event is None
        assert cue_transitions == [
            (None, MARRY_SEQUENCE[0]),
            (MARRY_SEQUENCE[0], MARRY_SEQUENCE[1]),
        ]
    finally:
        cancelled = await led.marry_cancel(request)

    assert cancelled["status"] == "cancelled"
    assert input_service.learn_mode is False


@pytest.mark.asyncio
async def test_marry_start_latches_detected_four_player_sequence(
    monkeypatch,
    tmp_path,
):
    sequence = marry_sequence_for_player_mode("4p")
    accepted_proof = {
        "status": "accepted",
        "expected_source": {
            "players": 4,
            "xinput_interfaces": ["IG_00", "IG_01", "IG_02", "IG_03"],
        },
    }
    topology = {
        "accepted_proof": accepted_proof,
        "player_mode": "4p",
        "player_count": 4,
        "topology_source": "chuck_cabinet_snapshot.v1",
        "board_registry_id": "pactotech_4000t",
    }
    lifecycle = []

    class FakeBindingStore:
        def validate_marry_scope(self, player_mode):
            lifecycle.append(("validate", player_mode))
            return sequence

    class FakeManager:
        async def stop_effects(self, controller_ids):
            lifecycle.append(("stop_effects", controller_ids))
            return {"success": True, "message": "Effects stopped."}

    class FakeInputService:
        def __init__(self):
            self.handler = None

        def register_handler(self, handler):
            self.handler = handler

        def unregister_handler(self, handler):
            assert handler is self.handler
            self.handler = None

    input_service = FakeInputService()

    def claim_input_listener(_request, *, accepted_proof):
        assert accepted_proof is topology["accepted_proof"]
        lifecycle.append(("claim", accepted_proof["expected_source"]["players"]))
        return input_service

    def stop_input_listener(_request):
        if led._marry_event_handler is not None:
            input_service.unregister_handler(led._marry_event_handler)
        led._marry_event_handler = None

    async def show_first_cue(_request, logical_control):
        lifecycle.append(("flash", logical_control))
        return [{"component": "red", "success": True}]

    async def clear_final_cue(_request, *, current_control, next_control):
        assert current_control == sequence[0]
        assert next_control is None
        return []

    request = SimpleNamespace(
        headers={"x-scope": "config", "x-device-id": "cabinet-four-player"},
        app=SimpleNamespace(
            state=SimpleNamespace(drive_root=tmp_path),
        ),
    )
    monkeypatch.setattr(led, "_marry_state", {})
    monkeypatch.setattr(led, "_marry_latest_event", None)
    monkeypatch.setattr(led, "_marry_event_handler", None)
    monkeypatch.setattr(led, "_marry_event_loop", None)
    monkeypatch.setattr(led, "_marry_event_queue", None)
    monkeypatch.setattr(led, "_marry_worker_task", None)
    monkeypatch.setattr(led, "_marry_input_service", None)
    monkeypatch.setattr(led, "_marry_input_claimed", False)
    monkeypatch.setattr(led, "_marry_lifecycle_lock", asyncio.Lock())
    monkeypatch.setattr(led, "_resolve_marry_topology", lambda _request: topology)
    monkeypatch.setattr(
        led,
        "_cabinet_binding_store",
        lambda _request: FakeBindingStore(),
    )
    monkeypatch.setattr(led, "_mapped_controller_ids", lambda _request: [1, 2])
    monkeypatch.setattr(
        led.BlinkyProcessManager,
        "get_instance",
        lambda: FakeManager(),
    )
    monkeypatch.setattr(led, "_claim_marry_input_listener", claim_input_listener)
    monkeypatch.setattr(led, "_stop_marry_listener", stop_input_listener)
    monkeypatch.setattr(led, "_flash_marry_control", show_first_cue)
    monkeypatch.setattr(led, "_transition_marry_cue", clear_final_cue)

    started = await led.marry_start(
        request,
        led.LEDMarryStartPayload(cabinet_id="cabinet-four-player"),
    )
    try:
        assert started["player_mode"] == "4p"
        assert started["player_count"] == 4
        assert started["repair_mode"] == "full"
        assert started["total_controls"] == 48
        assert started["current_control"] == sequence[0]
        assert tuple(led._marry_state["control_sequence"]) == sequence
        assert led._marry_state["board_registry_id"] == "pactotech_4000t"
        assert lifecycle == [
            ("validate", "4p"),
            ("claim", 4),
            ("stop_effects", [1, 2]),
            ("flash", sequence[0]),
        ]
    finally:
        await led.marry_cancel(request)


@pytest.mark.asyncio
async def test_four_player_start_fails_before_led_mutation_without_outer_rgb(
    monkeypatch,
    tmp_path,
):
    root = _cabinet(tmp_path, player_mode="4p")
    channels_path = root / "configs/ledblinky/led_channels.json"
    channels = json.loads(channels_path.read_text(encoding="utf-8"))
    channels["channels"] = {
        logical: binding
        for logical, binding in channels["channels"].items()
        if not logical.startswith(("p3.", "p4."))
    }
    _write(channels_path, json.dumps(channels, indent=2))

    accepted_proof = {
        "status": "accepted",
        "expected_source": {
            "players": 4,
            "xinput_interfaces": ["IG_00", "IG_01", "IG_02", "IG_03"],
        },
    }
    topology = {
        "accepted_proof": accepted_proof,
        "player_mode": "4p",
        "player_count": 4,
        "topology_source": "chuck_cabinet_snapshot.v1",
        "board_registry_id": "pactotech_4000t",
    }
    forbidden_calls = []

    class FakeManager:
        async def stop_effects(self, _controller_ids):
            forbidden_calls.append("stop_effects")
            raise AssertionError("RGB preflight must run before LED mutation")

    def claim_input_listener(*_args, **_kwargs):
        forbidden_calls.append("claim_listener")
        raise AssertionError("RGB preflight must run before listener ownership")

    async def flash_control(*_args, **_kwargs):
        forbidden_calls.append("flash_control")
        raise AssertionError("RGB preflight must run before the first cue")

    request = SimpleNamespace(
        headers={"x-scope": "config", "x-device-id": "cabinet-four-player"},
        app=SimpleNamespace(
            state=SimpleNamespace(drive_root=root),
        ),
    )
    monkeypatch.setattr(led, "_marry_state", {})
    monkeypatch.setattr(led, "_marry_latest_event", None)
    monkeypatch.setattr(led, "_marry_lifecycle_lock", asyncio.Lock())
    monkeypatch.setattr(led, "_resolve_marry_topology", lambda _request: topology)
    monkeypatch.setattr(
        led.BlinkyProcessManager,
        "get_instance",
        lambda: FakeManager(),
    )
    monkeypatch.setattr(led, "_claim_marry_input_listener", claim_input_listener)
    monkeypatch.setattr(led, "_flash_marry_control", flash_control)

    with pytest.raises(HTTPException) as exc_info:
        await led.marry_start(
            request,
            led.LEDMarryStartPayload(cabinet_id="cabinet-four-player"),
        )

    assert exc_info.value.status_code == 422
    assert "missing complete RGB for 4P controls" in str(exc_info.value.detail)
    assert "p3.coin" in str(exc_info.value.detail)
    assert "p4.button4" in str(exc_info.value.detail)
    assert forbidden_calls == []
    assert led._marry_state == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("source_matches_cabinet", [None, False])
async def test_marry_capture_requires_authoritative_source_match(
    monkeypatch,
    tmp_path,
    source_matches_cabinet,
):
    captured_event = {
        "keycode": "KEY_SPACE",
        "source_matches_cabinet": source_matches_cabinet,
        "source_warning": "Input came from another device.",
        "captured_at": "2026-07-28T23:45:00",
    }
    state = {
        "session_id": "marry-authority-test",
        "player_mode": "2p",
        "player_count": 2,
        "control_sequence": MARRY_SEQUENCE,
        "current_index": 0,
        "captures": {},
        "skipped": [],
        "lit_control": MARRY_SEQUENCE[0],
        "last_error": None,
        "auto_advance_paused": False,
        "capture_armed": True,
        "cue_generation": 0,
    }
    event_queue = asyncio.Queue(maxsize=1)
    transition_calls = []

    async def transition_cue(_request, *, current_control, next_control):
        transition_calls.append((current_control, next_control))
        return []

    request = SimpleNamespace(
        headers={"x-scope": "config"},
        app=SimpleNamespace(
            state=SimpleNamespace(drive_root=tmp_path),
        ),
    )
    monkeypatch.setattr(led, "_marry_state", state)
    monkeypatch.setattr(led, "_marry_latest_event", None)
    monkeypatch.setattr(led, "_marry_event_queue", event_queue)
    monkeypatch.setattr(led, "_transition_marry_cue", transition_cue)
    monkeypatch.setattr(led, "_marry_lifecycle_lock", asyncio.Lock())

    led._queue_marry_event("marry-authority-test", captured_event)

    assert event_queue.empty()
    assert state["capture_armed"] is True
    assert led._marry_latest_event is None

    led._marry_latest_event = dict(captured_event)
    with pytest.raises(HTTPException) as exc_info:
        await led._advance_marry_capture(
            request,
            captured_event,
            session_id="marry-authority-test",
        )

    assert exc_info.value.status_code == 409
    assert state["current_index"] == 0
    assert state["captures"] == {}
    assert transition_calls == []


@pytest.mark.asyncio
async def test_marry_accepts_only_one_event_per_cue_generation(
    monkeypatch,
    tmp_path,
):
    first_transition_started = asyncio.Event()
    release_first_transition = asyncio.Event()
    transitions = []
    state = {
        "session_id": "marry-generation-test",
        "player_mode": "2p",
        "player_count": 2,
        "control_sequence": MARRY_SEQUENCE,
        "current_index": 0,
        "captures": {},
        "skipped": [],
        "lit_control": MARRY_SEQUENCE[0],
        "last_error": None,
        "auto_advance_paused": False,
        "capture_armed": True,
        "cue_generation": 0,
    }
    event_queue = asyncio.Queue(maxsize=1)
    request = SimpleNamespace(
        headers={"x-scope": "config"},
        app=SimpleNamespace(
            state=SimpleNamespace(drive_root=tmp_path),
        ),
    )

    async def transition_cue(_request, *, current_control, next_control):
        transitions.append((current_control, next_control))
        if len(transitions) == 1:
            first_transition_started.set()
            await release_first_transition.wait()
        return (
            [{"component": "red", "success": True}]
            if next_control
            else []
        )

    def event(keycode, captured_at):
        return {
            "keycode": keycode,
            "source_matches_cabinet": True,
            "source_warning": None,
            "captured_at": captured_at,
        }

    monkeypatch.setattr(led, "_marry_state", state)
    monkeypatch.setattr(led, "_marry_latest_event", None)
    monkeypatch.setattr(led, "_marry_event_queue", event_queue)
    monkeypatch.setattr(led, "_transition_marry_cue", transition_cue)
    monkeypatch.setattr(led, "_marry_lifecycle_lock", asyncio.Lock())

    worker = asyncio.create_task(
        led._marry_event_worker(
            request,
            session_id="marry-generation-test",
            event_queue=event_queue,
        )
    )
    try:
        first_event = event("XINPUT_0_A", "2026-07-28T23:46:00")
        duplicate_backend_event = event(
            "BTN_0_JS0",
            "2026-07-28T23:46:00.010",
        )
        second_event = event("XINPUT_0_B", "2026-07-28T23:46:01")

        led._queue_marry_event("marry-generation-test", first_event)
        await first_transition_started.wait()
        led._queue_marry_event(
            "marry-generation-test",
            duplicate_backend_event,
        )

        assert event_queue.maxsize == 1
        assert state["capture_armed"] is False

        release_first_transition.set()
        for _attempt in range(20):
            await asyncio.sleep(0)
            if state["current_index"] == 1:
                break

        assert state["current_index"] == 1
        assert list(state["captures"]) == [MARRY_SEQUENCE[0]]
        assert state["captures"][MARRY_SEQUENCE[0]]["keycode"] == "XINPUT_0_A"

        led._queue_marry_event("marry-generation-test", second_event)
        for _attempt in range(20):
            await asyncio.sleep(0)
            if state["current_index"] == 2:
                break

        assert state["current_index"] == 2
        assert state["captures"][MARRY_SEQUENCE[1]]["keycode"] == "XINPUT_0_B"
        assert transitions == [
            (MARRY_SEQUENCE[0], MARRY_SEQUENCE[1]),
            (MARRY_SEQUENCE[1], MARRY_SEQUENCE[2]),
        ]
    finally:
        worker.cancel()
        with pytest.raises(asyncio.CancelledError):
            await worker


@pytest.mark.asyncio
async def test_marry_cancel_waits_for_inflight_capture_transition(
    monkeypatch,
    tmp_path,
):
    captured_event = {
        "keycode": "XINPUT_0_A",
        "source_matches_cabinet": True,
        "source_warning": None,
        "captured_at": "2026-07-28T23:47:00",
    }
    state = {
        "session_id": "marry-cancel-race-test",
        "player_mode": "2p",
        "player_count": 2,
        "control_sequence": MARRY_SEQUENCE,
        "current_index": 0,
        "captures": {},
        "skipped": [],
        "lit_control": MARRY_SEQUENCE[0],
        "last_error": None,
        "auto_advance_paused": False,
        "capture_armed": False,
        "cue_generation": 0,
    }
    first_transition_started = asyncio.Event()
    release_first_transition = asyncio.Event()
    transitions = []
    request = SimpleNamespace(
        headers={"x-scope": "config"},
        app=SimpleNamespace(
            state=SimpleNamespace(drive_root=tmp_path),
        ),
    )

    async def transition_cue(_request, *, current_control, next_control):
        transitions.append((current_control, next_control))
        if next_control == MARRY_SEQUENCE[1]:
            first_transition_started.set()
            await release_first_transition.wait()
            return [{"component": "red", "success": True}]
        return []

    monkeypatch.setattr(led, "_marry_state", state)
    monkeypatch.setattr(led, "_marry_latest_event", dict(captured_event))
    monkeypatch.setattr(led, "_marry_event_loop", None)
    monkeypatch.setattr(led, "_marry_event_queue", None)
    monkeypatch.setattr(led, "_marry_worker_task", None)
    monkeypatch.setattr(led, "_transition_marry_cue", transition_cue)
    monkeypatch.setattr(led, "_stop_marry_listener", lambda _request: None)
    monkeypatch.setattr(led, "_marry_lifecycle_lock", asyncio.Lock())

    capture_task = asyncio.create_task(
        led._advance_marry_capture(
            request,
            captured_event,
            session_id="marry-cancel-race-test",
        )
    )
    await first_transition_started.wait()
    cancel_task = asyncio.create_task(led.marry_cancel(request))
    await asyncio.sleep(0)

    assert cancel_task.done() is False

    release_first_transition.set()
    capture_result = await capture_task
    cancel_result = await cancel_task

    assert capture_result["confirmed_control"] == MARRY_SEQUENCE[0]
    assert cancel_result == {
        "status": "cancelled",
        "discarded_captures": 1,
    }
    assert transitions == [
        (MARRY_SEQUENCE[0], MARRY_SEQUENCE[1]),
        (MARRY_SEQUENCE[1], None),
    ]
    assert led._marry_state == {}
    assert led._marry_latest_event is None


@pytest.mark.asyncio
async def test_marry_cancel_reports_final_cue_clear_failure(
    monkeypatch,
    tmp_path,
):
    latest_event = {
        "keycode": "XINPUT_0_A",
        "source_matches_cabinet": True,
        "captured_at": "2026-07-28T23:48:00",
    }
    state = {
        "session_id": "marry-clear-failure-test",
        "player_mode": "2p",
        "player_count": 2,
        "control_sequence": MARRY_SEQUENCE,
        "current_index": 0,
        "captures": {},
        "skipped": [],
        "lit_control": MARRY_SEQUENCE[0],
        "last_error": None,
        "auto_advance_paused": False,
        "capture_armed": True,
        "cue_generation": 0,
    }
    request = SimpleNamespace(
        headers={"x-scope": "config"},
        app=SimpleNamespace(
            state=SimpleNamespace(drive_root=tmp_path),
        ),
    )

    async def fail_clear(_request, *, current_control, next_control):
        assert current_control == MARRY_SEQUENCE[0]
        assert next_control is None
        raise HTTPException(status_code=502, detail="final cue stayed lit")

    monkeypatch.setattr(led, "_marry_state", state)
    monkeypatch.setattr(led, "_marry_latest_event", dict(latest_event))
    monkeypatch.setattr(led, "_marry_event_loop", None)
    monkeypatch.setattr(led, "_marry_event_queue", None)
    monkeypatch.setattr(led, "_marry_worker_task", None)
    monkeypatch.setattr(led, "_transition_marry_cue", fail_clear)
    monkeypatch.setattr(led, "_stop_marry_listener", lambda _request: None)
    monkeypatch.setattr(led, "_marry_lifecycle_lock", asyncio.Lock())

    with pytest.raises(HTTPException) as exc_info:
        await led.marry_cancel(request)

    assert exc_info.value.status_code == 502
    assert led._marry_state is state
    assert state["lit_control"] == MARRY_SEQUENCE[0]
    assert "final cue stayed lit" in state["last_error"]
    assert led._marry_latest_event == latest_event


@pytest.mark.asyncio
async def test_marry_start_requires_input_proof_before_led_mutation(
    monkeypatch,
    tmp_path,
):
    manager_calls = []

    class FakeManager:
        async def stop_effects(self, controller_ids):
            manager_calls.append(controller_ids)
            return {"success": True}

    request = SimpleNamespace(
        headers={"x-scope": "config", "x-device-id": "cabinet-test"},
        app=SimpleNamespace(
            state=SimpleNamespace(drive_root=tmp_path),
        ),
    )
    monkeypatch.setattr(led, "_marry_state", {})
    monkeypatch.setattr(led, "_marry_latest_event", None)
    monkeypatch.setattr(led, "_marry_event_handler", None)
    monkeypatch.setattr(led, "_marry_event_loop", None)
    monkeypatch.setattr(led, "_marry_event_queue", None)
    monkeypatch.setattr(led, "_marry_worker_task", None)
    monkeypatch.setattr(led, "_marry_input_service", None)
    monkeypatch.setattr(led, "_marry_input_claimed", False)
    monkeypatch.setattr(led, "_marry_lifecycle_lock", asyncio.Lock())
    monkeypatch.setattr(led, "load_accepted_input_proof", lambda _root: None)
    monkeypatch.setattr(
        led.BlinkyProcessManager,
        "get_instance",
        lambda: FakeManager(),
    )

    with pytest.raises(HTTPException) as exc_info:
        await led.marry_start(
            request,
            led.LEDMarryStartPayload(cabinet_id="cabinet-test"),
        )

    assert exc_info.value.status_code == 409
    assert manager_calls == []
    assert led._marry_state == {}


def test_marry_claim_uses_proven_xinput_backend_for_both_player_slots(
    monkeypatch,
    tmp_path,
):
    from backend.routers import chuck_hardware

    expected_source = {
        "authority_status": "cabinet_authoritative",
        "cabinet_authoritative": "automatic_when_topology_matches",
        "players": 2,
        "xinput_interfaces": ["IG_00", "IG_01"],
    }
    accepted_proof = {
        "status": "accepted",
        "backend": "xinput",
        "backend_id": 0,
        "expected_source": expected_source,
    }
    claimed = []
    released = []

    class FakeInputService:
        def __init__(self):
            self.proven_backend = None

        def set_proven_input_backend(self, proof):
            self.proven_backend = proof

    input_service = FakeInputService()

    def start_session(
        _request,
        *,
        board_type,
        learn_mode,
        expected_payload,
        owner,
    ):
        claimed.append(
            {
                "board_type": board_type,
                "learn_mode": learn_mode,
                "expected_payload": expected_payload,
                "owner": owner,
            }
        )
        return {"proven_input_backend": accepted_proof}

    def stop_session(*, owner):
        released.append(owner)
        return {"status": "stopped"}

    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(drive_root=tmp_path),
        ),
    )
    monkeypatch.setattr(
        led,
        "load_accepted_input_proof",
        lambda _root: accepted_proof,
    )
    monkeypatch.setattr(
        chuck_hardware,
        "_start_input_detection_session",
        start_session,
    )
    monkeypatch.setattr(
        chuck_hardware,
        "_stop_input_detection_session",
        stop_session,
    )
    monkeypatch.setattr(
        chuck_hardware,
        "get_input_detection_service",
        lambda _request: input_service,
    )
    monkeypatch.setattr(led, "_marry_input_claimed", False)
    monkeypatch.setattr(led, "_marry_input_service", None)
    monkeypatch.setattr(led, "_marry_event_handler", None)

    try:
        claimed_service = led._claim_marry_input_listener(request)

        assert claimed_service is input_service
        assert claimed == [
            {
                "board_type": None,
                "learn_mode": True,
                "expected_payload": expected_source,
                "owner": led.MARRY_INPUT_OWNER,
            }
        ]
        assert input_service.proven_backend["backend"] == "xinput"
        assert input_service.proven_backend["backend_id"] is None
    finally:
        led._stop_marry_listener(request)

    assert released == [led.MARRY_INPUT_OWNER]


def test_marry_claim_rejects_a_proof_replaced_after_topology_admission(
    monkeypatch,
    tmp_path,
):
    from backend.routers import chuck_hardware

    expected_source = {
        "players": 2,
        "xinput_interfaces": ["IG_00", "IG_01"],
    }
    admitted_proof = {
        "status": "accepted",
        "backend": "xinput",
        "backend_id": 0,
        "accepted_at": "2026-07-28T20:00:00Z",
        "expected_source": expected_source,
    }
    replacement_proof = {
        **admitted_proof,
        "backend_id": 1,
        "accepted_at": "2026-07-28T20:01:00Z",
    }
    released = []

    def start_session(
        _request,
        *,
        board_type,
        learn_mode,
        expected_payload,
        owner,
    ):
        return {"proven_input_backend": replacement_proof}

    def stop_session(*, owner):
        released.append(owner)
        return {"status": "stopped"}

    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(drive_root=tmp_path),
        ),
    )
    monkeypatch.setattr(
        chuck_hardware,
        "_start_input_detection_session",
        start_session,
    )
    monkeypatch.setattr(
        chuck_hardware,
        "_stop_input_detection_session",
        stop_session,
    )
    monkeypatch.setattr(led, "_marry_input_claimed", False)
    monkeypatch.setattr(led, "_marry_input_service", None)

    with pytest.raises(HTTPException) as exc_info:
        led._claim_marry_input_listener(
            request,
            accepted_proof=admitted_proof,
        )

    assert exc_info.value.status_code == 409
    assert "same physical input proof" in str(exc_info.value.detail).lower()
    assert released == [led.MARRY_INPUT_OWNER]
    assert led._marry_input_claimed is False
    assert led._marry_input_service is None


@pytest.mark.asyncio
async def test_marry_owns_leds_while_persona_speaks(monkeypatch, tmp_path):
    calls = []

    class FakeManager:
        async def play_animation(self, animation):
            calls.append(("play", animation))
            return {"success": True}

        async def stop_effects(self, controller_ids):
            calls.append(("clear", controller_ids))
            return {"success": True}

    request = SimpleNamespace(
        headers={"x-scope": "state"},
        app=SimpleNamespace(
            state=SimpleNamespace(drive_root=tmp_path),
        ),
    )
    monkeypatch.setattr(led, "_marry_state", {"session_id": "active-marry"})
    monkeypatch.setattr(
        led.BlinkyProcessManager,
        "get_instance",
        lambda: FakeManager(),
    )

    started = await led.run_led_pattern(
        request,
        led.LEDPatternRequest(pattern="breathe"),
    )
    cleared = await led.clear_led_pattern(request)

    assert started["status"] == "suppressed"
    assert cleared["status"] == "suppressed"
    assert started["hardware_effects"] is False
    assert cleared["hardware_effects"] is False
    assert calls == []


@pytest.mark.asyncio
async def test_speaking_pattern_finishes_before_marry_claims_lifecycle(
    monkeypatch,
    tmp_path,
):
    pattern_started = asyncio.Event()
    release_pattern = asyncio.Event()
    calls = []

    class FakeManager:
        async def play_animation(self, animation):
            calls.append(("play", animation))
            pattern_started.set()
            await release_pattern.wait()
            return {"success": True}

        async def stop_effects(self, controller_ids):
            calls.append(("clear", controller_ids))
            return {"success": True}

    request = SimpleNamespace(
        headers={"x-scope": "state"},
        app=SimpleNamespace(
            state=SimpleNamespace(drive_root=tmp_path),
        ),
    )
    monkeypatch.setattr(led, "_marry_state", {})
    monkeypatch.setattr(led, "_marry_lifecycle_lock", asyncio.Lock())
    monkeypatch.setattr(
        led.BlinkyProcessManager,
        "get_instance",
        lambda: FakeManager(),
    )

    async def claim_marry_lifecycle():
        async with led._marry_lifecycle_lock:
            led._marry_state = {"session_id": "marry-after-pattern"}

    pattern_task = asyncio.create_task(
        led.run_led_pattern(
            request,
            led.LEDPatternRequest(pattern="breathe"),
        )
    )
    await pattern_started.wait()

    marry_task = asyncio.create_task(claim_marry_lifecycle())
    await asyncio.sleep(0)
    assert marry_task.done() is False

    release_pattern.set()
    pattern_result = await pattern_task
    await marry_task
    clear_result = await led.clear_led_pattern(request)

    assert pattern_result["status"] == "playing"
    assert clear_result["status"] == "suppressed"
    assert calls == [("play", "slowfadeupdown.lwax")]


def test_natural_fit_route_accepts_only_explicitly_confirmed_voice_apply(
    monkeypatch,
    tmp_path,
):
    monkeypatch.delenv("AA_DEVICE_ID", raising=False)
    calls = []
    rollbacks = []
    finalized = []

    class FakeNaturalFitService:
        def __init__(self, drive_root):
            self.drive_root = drive_root

        def apply(self, preview_id, *, updated_by, cabinet_id):
            calls.append((preview_id, updated_by, cabinet_id))
            return {"status": "applied", "plans_applied": 1}

        def rollback_applied_preview(self, preview_id, *, updated_by):
            rollbacks.append((preview_id, updated_by))
            return {"status": "rolled_back"}

        def finalize_applied_preview(self, preview_id):
            finalized.append(preview_id)

    monkeypatch.setattr(controller, "NaturalFitService", FakeNaturalFitService)
    class SuccessfulReloadManager:
        async def external_mutation_allowed(self):
            return True, "OK"

        async def restart_configuration(self):
            return {"success": True, "old_pids": [1], "new_pids": [2]}

    monkeypatch.setattr(
        controller.BlinkyProcessManager,
        "get_instance",
        lambda: SuccessfulReloadManager(),
    )
    app = SimpleNamespace(
        state=SimpleNamespace(drive_root=tmp_path, writes_allowed=True)
    )
    payload = controller.NaturalFitApplyRequest(
        preview_id="a" * 64,
        confirmed=True,
    )

    blocked_request = SimpleNamespace(
        headers={
            "x-scope": "config",
            "x-turn-mode": "voice",
            "x-device-id": "cabinet-test",
        },
        app=app,
    )
    with pytest.raises(HTTPException) as blocked:
        asyncio.run(controller.natural_fit_apply(blocked_request, payload))
    assert blocked.value.status_code == 403
    assert calls == []

    confirmed_request = SimpleNamespace(
        headers={
            "x-scope": "config",
            "x-turn-mode": "voice",
            "x-aa-voice-confirmed": "true",
            "x-device-id": "cabinet-test",
        },
        app=app,
    )
    result = asyncio.run(controller.natural_fit_apply(confirmed_request, payload))

    assert result["status"] == "applied"
    assert calls == [("a" * 64, "cabinet-test", "cabinet-test")]
    assert finalized == ["a" * 64]

    class RejectedReloadManager:
        async def external_mutation_allowed(self):
            return True, "OK"

        async def restart_configuration(self):
            return {"success": False, "message": "vendor unavailable"}

    monkeypatch.setattr(
        controller.BlinkyProcessManager,
        "get_instance",
        lambda: RejectedReloadManager(),
    )
    with pytest.raises(HTTPException) as rejected_reload:
        asyncio.run(controller.natural_fit_apply(confirmed_request, payload))

    assert rejected_reload.value.status_code == 502
    assert rejected_reload.value.detail["rollback"]["status"] == "rolled_back"
    assert "vendor unavailable" in str(rejected_reload.value.detail["activation"])
    assert len(calls) == 2
    assert len(rollbacks) == 1

    class ThrowingReloadManager:
        async def external_mutation_allowed(self):
            return True, "OK"

        async def restart_configuration(self):
            raise RuntimeError("restart transport down")

    monkeypatch.setattr(
        controller.BlinkyProcessManager,
        "get_instance",
        lambda: ThrowingReloadManager(),
    )
    with pytest.raises(HTTPException) as throwing_reload:
        asyncio.run(controller.natural_fit_apply(confirmed_request, payload))

    assert throwing_reload.value.status_code == 502
    assert "restart transport down" in str(
        throwing_reload.value.detail["activation"]
    )
    assert len(calls) == 3
    assert len(rollbacks) == 2


def _coordination_intent(mode="gameplay_and_lighting"):
    return {
        "schema_version": "cabinet_layout_intent.v1",
        "intent_id": "galaga-comfort",
        "mode": mode,
        "player_count": 2,
        "scope": {"platform": "Arcade", "roms": ["galaga"]},
        "assignments": [
            {
                "action": "P1_BUTTON1",
                "control": "p1.button5",
                "color": "Red",
                "voice": "Fire",
            },
            {
                "action": "P2_BUTTON1",
                "control": "p2.button5",
                "color": "Red",
                "voice": "Fire",
            },
        ],
    }


def test_coordination_intent_is_portable_and_four_player_bounded():
    valid = CabinetCoordinationService.validate_intent(
        {
            "schema_version": "cabinet_layout_intent.v1",
            "intent_id": "four-player-test",
            "mode": "gameplay_and_lighting",
            "player_count": 4,
            "scope": {"platform": "Arcade", "roms": ["gauntlet"]},
            "assignments": [
                {
                    "action": "P4_BUTTON4",
                    "control": "p4.button4",
                    "color": "Blue",
                }
            ],
        }
    )

    assert valid["assignments"][0]["control"] == "p4.button4"
    with pytest.raises(CabinetCoordinationError, match="stable logical IDs"):
        CabinetCoordinationService.validate_intent(
            {
                **valid,
                "assignments": [
                    {
                        "action": "P4_BUTTON4",
                        "control": "JOYCODE_4_BUTTON4",
                    }
                ],
            }
        )
    with pytest.raises(CabinetCoordinationError, match="P3/P4 support only"):
        CabinetCoordinationService.validate_intent(
            {
                **valid,
                "assignments": [
                    {
                        "action": "P4_BUTTON5",
                        "control": "p4.button5",
                    }
                ],
            }
        )


def test_coordination_status_declares_each_chuck_lane_without_overpromising(tmp_path):
    status = CabinetCoordinationService(_cabinet(tmp_path)).status()
    capabilities = status["chuck_lane_capabilities"]

    assert capabilities["mame"]["coordination_status"] == "supported"
    assert capabilities["mame_gamepad"]["coordination_status"] == "deferred"
    assert capabilities["supermodel"]["coordination_status"] == "deferred"
    assert capabilities["model2"]["coordination_status"] == "blocked"
    assert capabilities["arcade_profiles"]["coordination_status"] == "portable_source"


def test_coordination_preview_separates_owners_and_apply_is_idempotent(
    monkeypatch,
    tmp_path,
):
    root = _cabinet(tmp_path)
    controls_path = root / "config/mappings/controls.json"
    controls_before = controls_path.read_bytes()
    service = CabinetCoordinationService(root)
    monkeypatch.setattr(
        "backend.services.cabinet_coordination._process_names",
        lambda: set(),
    )

    preview = service.create_preview(intent=_coordination_intent())

    assert preview["ready"] is True
    assert preview["changes_by_owner"]["controller_chuck"]
    assert preview["changes_by_owner"]["led_blinky"]
    assert all(
        "KEYCODE" not in json.dumps(preview["intent"])
        and "JOYCODE" not in json.dumps(preview["intent"])
        for _ in [0]
    )

    applied = service.apply_files(
        preview["preview_id"],
        preview_digest=preview["preview_digest"],
        idempotency_key="coordination-test-1",
        updated_by="test",
    )
    finalized_result = service.finalize_activation(preview["preview_id"])
    repeated = service.apply_files(
        preview["preview_id"],
        preview_digest=preview["preview_digest"],
        idempotency_key="coordination-test-1",
        updated_by="test",
    )

    assert applied["status"] == "files_applied"
    assert finalized_result["status"] == "activated"
    assert repeated["status"] == "already_applied"
    assert repeated["receipt_id"] == finalized_result["receipt_id"]
    assert controls_path.read_bytes() == controls_before


def test_lighting_only_coordination_never_writes_a_chuck_owned_target(tmp_path):
    root = _cabinet(tmp_path)
    service = CabinetCoordinationService(root)

    preview = service.create_preview(
        intent=_coordination_intent(mode="lighting_only")
    )

    assert preview["ready"] is True
    assert preview["changes_by_owner"]["controller_chuck"] == []
    assert preview["changes_by_owner"]["led_blinky"]


def test_coordination_rejects_player_assignment_beyond_game_metadata(tmp_path):
    root = _cabinet(tmp_path, player_mode="4p")
    intent = {
        **_coordination_intent(),
        "intent_id": "invalid-four-player-galaga",
        "player_count": 4,
        "assignments": [
            {
                "action": "P3_BUTTON1",
                "control": "p3.button1",
                "color": "Blue",
            }
        ],
    }

    with pytest.raises(CabinetCoordinationError, match="supports 2 players"):
        CabinetCoordinationService(root).create_preview(intent=intent)


def test_coordination_recovers_interrupted_apply_with_exact_file_presence(
    monkeypatch,
    tmp_path,
):
    root = _cabinet(tmp_path)
    service = CabinetCoordinationService(root)
    monkeypatch.setattr(
        "backend.services.cabinet_coordination._process_names",
        lambda: set(),
    )
    tracked = [
        root / "Emulators/MAME/cfg/galaga.cfg",
        root / "LEDBlinky/LEDBlinkyControls.xml",
        root / "config/mappings/cabinet_layout_intents.json",
        root / ".aa/state/cabinet-coordination/state.json",
    ]
    before = {
        path: (path.exists(), path.read_bytes() if path.exists() else b"")
        for path in tracked
    }
    preview = service.create_preview(intent=_coordination_intent())
    service.apply_files(
        preview["preview_id"],
        preview_digest=preview["preview_digest"],
        idempotency_key="interrupted-apply",
        updated_by="test",
    )

    recovered = CabinetCoordinationService(root).recover_interrupted_transaction(
        updated_by="test"
    )

    assert recovered["status"] == "rolled_back_interrupted_transaction"
    assert not service.journal_path.exists()
    for path, (existed, payload) in before.items():
        assert path.exists() is existed
        if existed:
            assert path.read_bytes() == payload


def test_coordination_recovers_idempotency_after_terminal_receipt_crash(
    monkeypatch,
    tmp_path,
):
    root = _cabinet(tmp_path)
    service = CabinetCoordinationService(root)
    monkeypatch.setattr(
        "backend.services.cabinet_coordination._process_names",
        lambda: set(),
    )
    preview = service.create_preview(intent=_coordination_intent())
    applied = service.apply_files(
        preview["preview_id"],
        preview_digest=preview["preview_digest"],
        idempotency_key="terminal-receipt-crash",
        updated_by="test",
    )
    journal = json.loads(service.journal_path.read_text(encoding="utf-8"))
    journal["status"] = "activated"
    journal["activated_at"] = "2026-07-29T12:00:00+00:00"
    receipt_path = service.receipts_path / f"{applied['receipt_id']}.json"
    _write(receipt_path, json.dumps(journal))

    recovered = CabinetCoordinationService(root).recover_interrupted_transaction(
        updated_by="test"
    )
    repeated = service.apply_files(
        preview["preview_id"],
        preview_digest=preview["preview_digest"],
        idempotency_key="terminal-receipt-crash",
        updated_by="test",
    )

    assert recovered["status"] == "completed_receipt_recovered"
    assert repeated["status"] == "already_applied"
    assert repeated["receipt_id"] == applied["receipt_id"]
    assert not service.journal_path.exists()


def test_coordination_revert_can_be_rolled_back_before_receipt_finalization(
    monkeypatch,
    tmp_path,
):
    root = _cabinet(tmp_path)
    service = CabinetCoordinationService(root)
    monkeypatch.setattr(
        "backend.services.cabinet_coordination._process_names",
        lambda: set(),
    )
    preview = service.create_preview(intent=_coordination_intent())
    service.apply_files(
        preview["preview_id"],
        preview_digest=preview["preview_digest"],
        idempotency_key="revert-rollback",
        updated_by="test",
    )
    finalized = service.finalize_activation(preview["preview_id"])
    applied_vendor = (root / "LEDBlinky/LEDBlinkyControls.xml").read_bytes()

    reverted = service.revert_files(
        finalized["receipt_id"],
        updated_by="test",
    )
    rolled_back = service.rollback_revert(
        finalized["receipt_id"],
        updated_by="test",
    )
    receipt = json.loads(
        (
            service.receipts_path / f"{finalized['receipt_id']}.json"
        ).read_text(encoding="utf-8")
    )

    assert reverted["status"] == "files_reverted"
    assert rolled_back["status"] == "rolled_back"
    assert receipt["status"] == "activated"
    assert (root / "LEDBlinky/LEDBlinkyControls.xml").read_bytes() == applied_vendor


def test_neo_geo_reapply_detects_drift_in_unchanged_managed_mame_cfg(tmp_path):
    root = _cabinet(tmp_path)
    _add_neo_geo_games(root, "kof98")
    service = NaturalFitService(root)
    first = service.create_preview(preset_id="neo_geo_mvs_4568")
    service.apply(first["preview_id"], updated_by="test")
    reviewed = service.create_preview(preset_id="neo_geo_mvs_4568")
    cfg_path = root / "Emulators/MAME/cfg/kof98.cfg"
    _write(
        cfg_path,
        cfg_path.read_text(encoding="utf-8").replace(
            "JOYCODE_1_BUTTON4",
            "JOYCODE_1_BUTTON1",
        ),
    )

    with pytest.raises(NaturalFitError, match="catalog, input, LED, or source data changed"):
        service.apply(reviewed["preview_id"], updated_by="test")


def test_neo_geo_reapply_detects_drift_in_unchanged_managed_led_group(tmp_path):
    root = _cabinet(tmp_path)
    _add_neo_geo_games(root, "kof98")
    service = NaturalFitService(root)
    first = service.create_preview(preset_id="neo_geo_mvs_4568")
    service.apply(first["preview_id"], updated_by="test")
    reviewed = service.create_preview(preset_id="neo_geo_mvs_4568")
    controls_path = root / "LEDBlinky/LEDBlinkyControls.xml"
    _write(
        controls_path,
        controls_path.read_text(encoding="utf-8").replace(
            'name="P1_BUTTON4"',
            'name="P1_BUTTON1"',
        ),
    )

    with pytest.raises(NaturalFitError, match="catalog, input, LED, or source data changed"):
        service.apply(reviewed["preview_id"], updated_by="test")
