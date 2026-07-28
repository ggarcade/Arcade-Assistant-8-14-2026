import asyncio
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from backend.services.cabinet_bindings import CabinetBindingStore, MARRY_SEQUENCE
from backend.services.led_blinky_translator import LOGICAL_TO_CONTROL
from backend.services.mame_config_generator import _convert_captured_to_mame_joycode
from backend.services.natural_fit import NaturalFitError, NaturalFitService
from backend.routers import controller, led


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _cabinet(tmp_path: Path) -> Path:
    root = tmp_path / "drive"
    mappings = {}
    captures = {}
    for index, logical in enumerate(MARRY_SEQUENCE, start=1):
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
        "board": {"name": "Test Cabinet", "vid": "1", "pid": "2"},
        "mappings": mappings,
    }
    _write(root / "config/mappings/controls.json", json.dumps(controls, indent=2))

    channel_entries = {
        f"p{player}.button{button}.{component}": {
            "device_id": f"ledwiz_{player - 1}",
            "channel": ((button - 1) * 3) + component_index,
        }
        for player in (1, 2)
        for button in range(1, 9)
        for component_index, component in enumerate(("red", "green", "blue"), start=1)
    }
    for player in (1, 2):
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
    for logical in MARRY_SEQUENCE:
        vendor_control = LOGICAL_TO_CONTROL.get(logical)
        if not vendor_control:
            continue
        code = _convert_captured_to_mame_joycode(
            captures[logical]["keycode"],
            logical,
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
    cabinet_id = binding_store.cabinet_id()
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


def test_natural_fit_and_cabinet_marry_routes_are_registered():
    controller_routes = {(route.path, frozenset(getattr(route, "methods", None) or [])) for route in controller.router.routes}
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
        ("/marry/status", "GET"),
        ("/marry/start", "POST"),
        ("/marry/confirm", "POST"),
        ("/marry/skip", "POST"),
        ("/marry/preview", "POST"),
        ("/marry/finish", "POST"),
        ("/marry/cancel", "POST"),
    ):
        assert any(route_path == path and method in methods for route_path, methods in led_routes)


def test_natural_fit_route_accepts_only_explicitly_confirmed_voice_apply(
    monkeypatch,
    tmp_path,
):
    monkeypatch.delenv("AA_DEVICE_ID", raising=False)
    calls = []

    class FakeNaturalFitService:
        def __init__(self, drive_root):
            self.drive_root = drive_root

        def apply(self, preview_id, *, updated_by, cabinet_id):
            calls.append((preview_id, updated_by, cabinet_id))
            return {"status": "applied", "plans_applied": 1}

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
    rejected_reload = asyncio.run(
        controller.natural_fit_apply(confirmed_request, payload)
    )

    assert rejected_reload["status"] == "applied"
    assert "configuration was applied and read back" in rejected_reload["warning"]
    assert "vendor unavailable" in rejected_reload["warning"]
    assert len(calls) == 2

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
    throwing_reload = asyncio.run(
        controller.natural_fit_apply(confirmed_request, payload)
    )

    assert throwing_reload["status"] == "applied"
    assert "restart transport down" in throwing_reload["warning"]
    assert len(calls) == 3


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
