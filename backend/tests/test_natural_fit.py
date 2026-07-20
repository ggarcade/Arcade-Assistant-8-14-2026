import json
from pathlib import Path

from backend.services.cabinet_bindings import CabinetBindingStore, MARRY_SEQUENCE
from backend.services.natural_fit import NaturalFitService
from backend.routers import controller, led


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _cabinet(tmp_path: Path) -> Path:
    root = tmp_path / "drive"
    mappings = {}
    bindings = {}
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
        bindings[logical] = {
            "input": {
                "keycode": keycode,
                "input_mode": "xinput",
                "device_id": 1,
                "raw_input": {"backend": "winmm", "button": index, "device_id": 1},
                "device_identity": {"device_id": 1},
                "source_matches_cabinet": True,
            },
            "led": {"channels": {}},
        }
    controls = {
        "version": "1.0",
        "encoder_mode": "xinput",
        "board": {"name": "Test Cabinet", "vid": "1", "pid": "2"},
        "mappings": mappings,
    }
    _write(root / "config/mappings/controls.json", json.dumps(controls, indent=2))

    channels = {
        "channels": {
            f"p{player}.button{button}.{component}": {
                "device_id": f"ledwiz_{player - 1}",
                "channel": ((button - 1) * 3) + component_index,
            }
            for player in (1, 2)
            for button in range(1, 9)
            for component_index, component in enumerate(("red", "green", "blue"), start=1)
        }
    }
    channels_path = root / "configs/ledblinky/led_channels.json"
    _write(channels_path, json.dumps(channels, indent=2))
    import hashlib

    binding_doc = {
        "version": 1,
        "cabinet_id": CabinetBindingStore(root).cabinet_id(),
        "geometry": {},
        "sources": {"led_channels_sha256": hashlib.sha256(channels_path.read_bytes()).hexdigest()},
        "bindings": bindings,
        "missing_controls": [],
    }
    _write(root / "config/mappings/cabinet_bindings.json", json.dumps(binding_doc, indent=2))

    _write(
        root / "LEDBlinky/LEDBlinkyMinimizedMame.xml",
        """<mame>
<machine name="galaga" sourcefile="namco/galaga.cpp"><input players="2"><control type="joy" player="1" buttons="1" ways="2"/><control type="joy" player="2" buttons="1" ways="2"/></input></machine>
<machine name="sf2" sourcefile="capcom/cps1.cpp"><input players="2"><control type="joy" player="1" buttons="6" ways="8"/><control type="joy" player="2" buttons="6" ways="8"/></input></machine>
</mame>""",
    )
    _write(root / "LEDBlinky/Controls.ini", "[galaga]\nP1_BUTTON1=Fire\nP2_BUTTON1=Fire\n")
    _write(root / "LEDBlinky/Colors.ini", "[galaga]\nP1_BUTTON1=Red\nP2_BUTTON1=Red\n")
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
</LaunchBox>""",
    )
    _write(
        root / "Emulators/MAME/cfg/galaga.cfg",
        '<?xml version="1.0"?>\n<mameconfig version="10">\n    <system name="galaga">\n        <bgfx><window index="0"><screen index="0" chain="crt-geom" /></window></bgfx>\n    </system>\n</mameconfig>\n',
    )
    return root


def test_sparse_plan_moves_input_and_commercial_light_together_then_reverts(tmp_path):
    root = _cabinet(tmp_path)
    service = NaturalFitService(root)

    preview = service.create_preview(roms=["galaga", "sf2"])
    assert preview["ready"] is True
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
