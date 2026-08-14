from __future__ import annotations

import hashlib
import itertools
import json
import xml.etree.ElementTree as ET
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

import pytest

from backend.services.led_commercial_preferences import (
    EFFECT_FILES,
    TRACKBALL_CONTROL,
    UTILITY_CONTROLS,
    CommercialPreferenceCoordinator,
    CommercialPreferenceError,
    CommercialPreferenceRegistry,
    EffectAssignmentValidator,
    GroundedLwaxCompiler,
    InstalledEffectCatalog,
    ManagedRunCommandsRenderer,
    canonical_design_control_ids,
    canonical_effect_target,
)
from backend.services.led_vendor_control_groups import LEDVendorControlGroupBridge


FIXED_NOW = datetime(2026, 7, 26, 12, 0, tzinfo=timezone.utc)
RUNTIME_TOKEN = "runtime-secret-0123456789abcdefg"


def _template(effect_id: str) -> str:
    full = ",".join(["48"] * 32)
    half = ",".join(["24"] * 32)
    first = ",".join(["1" if index < 16 else "0" for index in range(32)])
    second = ",".join(["0" if index < 16 else "1" for index in range(32)])
    return f"""<?xml version="1.0"?>
<!-- {effect_id} -->
<LEDAnimation>
  <Frame Number="1" Duration="20">
    <Intensity Device="LEDWiz" Id="0" Value="{full}"/>
    <State Device="LEDWiz" Id="0" Value="{first}" GlobalPulse="2"/>
  </Frame>
  <Frame Number="2" Duration="20">
    <Intensity Device="LEDWiz" Id="0" Value="{half}"/>
    <State Device="LEDWiz" Id="0" Value="{second}" GlobalPulse="2"/>
  </Frame>
</LEDAnimation>
"""


def _moving_template(effect_id: str, frame_count: int) -> str:
    full = ",".join(["48"] * 32)
    frames = []
    for frame_number in range(frame_count):
        states = ",".join(
            "1" if index == frame_number % 32 else "0"
            for index in range(32)
        )
        frames.append(
            f"""  <Frame Number="{frame_number + 1}" Duration="20">
    <Intensity Device="LEDWiz" Id="0" Value="{full}"/>
    <State Device="LEDWiz" Id="0" Value="{states}" GlobalPulse="2"/>
  </Frame>"""
        )
    return (
        f'<?xml version="1.0"?>\n<!-- {effect_id} -->\n<LEDAnimation>\n'
        + "\n".join(frames)
        + "\n</LEDAnimation>\n"
    )


def _control(control_id: str) -> dict:
    if control_id in (*UTILITY_CONTROLS, TRACKBALL_CONTROL):
        return {
            "control_id": control_id,
            "player": None,
            "kind": "utility",
            "physical_button": None,
            "legend_label": control_id,
            "color": "#336699",
        }
    prefix, suffix = control_id.split(".", 1)
    player = int(prefix[1:])
    physical = int(suffix[6:]) if suffix.startswith("button") else None
    return {
        "control_id": control_id,
        "player": player,
        "kind": "button",
        "physical_button": physical,
        "legend_label": f"untrusted {control_id}",
        "color": "#336699",
    }


def _draft(player_count: int = 2) -> dict:
    top = canonical_effect_target("top_row", player_count)
    utilities = canonical_effect_target("left_utilities", player_count)
    return {
        "draft_id": f"draft_{player_count}p",
        "layout_id": "cabinet_controls_v3",
        "player_count": player_count,
        "players": list(range(1, player_count + 1)),
        "controls": [
            _control(control_id)
            for control_id in canonical_design_control_ids(player_count)
        ],
        "effect_assignments": [
            {
                "assignment_id": "top_sweep",
                "effect_id": "forward_sweep",
                "target_id": "top_row",
                "control_ids": [top[0], top[1], top[-1]],
            },
            {
                "assignment_id": "utility_fade",
                "effect_id": "slow_fade",
                "target_id": "left_utilities",
                "control_ids": [utilities[0], utilities[2]],
            },
        ],
    }


def _draft_with_trackball(*, color: str = "#336699") -> dict:
    draft = _draft()
    trackball = _control(TRACKBALL_CONTROL)
    trackball["color"] = color
    draft["controls"].append(trackball)
    return draft


def _settings(*, start_command: str = "") -> str:
    return f"""[VersionInfo]
Major=8
LightPlayerStartCoin=1

[RunCommands]
UseRunExternalApps=0
RunFEStartCommand=
RunFEListChangeCommand=
RunFESSCommand=
RunFEQuitCommand=
RunGameStartCommand={start_command}
RunGamePauseCommand=
RunGameQuitCommand=
RunFEStartDisplay=6

[ControlsEditor]
TestSingleLED=
"""


def _controls_xml(*, operator_rom: str | None = None) -> str:
    operator = (
        f"""    <controlGroup groupName="{operator_rom}" voice="Operator" numPlayers="1" alternating="0">
      <player number="1">
        <control name="P1_BUTTON1" voice="Button" color="48,0,0"/>
      </player>
    </controlGroup>
"""
        if operator_rom
        else ""
    )
    return f"""<?xml version="1.0"?>
<controls>
  <emulator emuname="MAME">
{operator}  </emulator>
  <emulator emuname="OTHER">
  </emulator>
</controls>
"""


def _write_environment(
    root: Path,
    *,
    player_count: int = 2,
    missing_channel: str | None = None,
    operator_rom: str | None = None,
    operator_start_command: str = "",
) -> dict:
    vendor_root = root / "LEDBlinky"
    lwa_root = vendor_root / "lwa"
    lwa_root.mkdir(parents=True)
    for effect_id, filename in EFFECT_FILES.items():
        (lwa_root / filename).write_text(
            _template(effect_id),
            encoding="utf-8",
        )

    control_ids = canonical_design_control_ids(player_count)
    mappings = {}
    for control_id in control_ids:
        if control_id in UTILITY_CONTROLS:
            continue
        mappings[control_id] = {
            "type": "button",
            "label": f"Cabinet {control_id}",
        }
    controls_path = root / "config/mappings/controls.json"
    controls_path.parent.mkdir(parents=True)
    controls_path.write_text(
        json.dumps({"mappings": mappings}, indent=2),
        encoding="utf-8",
    )

    channels = {}
    endpoint = 0
    for control_id in control_ids:
        for component in ("red", "green", "blue"):
            device_id, channel = divmod(endpoint, 32)
            channels[f"{control_id}.{component}"] = {
                "device_id": f"ledwiz_{device_id}",
                "channel": channel + 1,
            }
            endpoint += 1
    if player_count == 2:
        for component, channel in zip(("red", "green", "blue"), (13, 14, 15)):
            channels[f"trackball.{component}"] = {
                "device_id": "ledwiz_2",
                "channel": channel,
            }
    if missing_channel:
        channels.pop(missing_channel, None)
    channels_path = root / "configs/ledblinky/led_channels.json"
    channels_path.parent.mkdir(parents=True)
    channels_path.write_text(
        json.dumps({"channels": channels}, indent=2),
        encoding="utf-8",
    )
    (vendor_root / "LEDBlinkyControls.xml").write_text(
        _controls_xml(operator_rom=operator_rom),
        encoding="utf-8",
    )
    (vendor_root / "Settings.ini").write_text(
        _settings(start_command=operator_start_command),
        encoding="utf-8",
    )
    return {
        "root": root,
        "vendor_root": vendor_root,
        "controls_path": controls_path,
        "channels_path": channels_path,
    }


def _documents(env: dict) -> tuple[dict, dict]:
    return (
        json.loads(env["controls_path"].read_text(encoding="utf-8")),
        json.loads(env["channels_path"].read_text(encoding="utf-8")),
    )


def _proposal(
    player_count: int = 2,
    *,
    rom: str = "mslug",
    scope: dict | None = None,
) -> dict:
    draft = _draft(player_count)
    return {
        "schema_version": 2,
        "preference_id": f"{rom}_design",
        "scope": scope or {
            "kind": "game",
            "id": rom,
            "label": "Metal Slug",
        },
        "draft_digest": hashlib.sha256(
            json.dumps(
                draft,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest(),
        "draft": draft,
    }


def _tokens():
    counter = itertools.count(1)
    return lambda: f"token_{next(counter)}"


def _coordinator(env: dict, **kwargs) -> CommercialPreferenceCoordinator:
    resolver = kwargs.pop(
        "publication_target_resolver",
        lambda scope: [
            {
                "lane": "MAME",
                "rom": "mslug",
                "title": "Metal Slug",
            }
        ],
    )
    run_commands = kwargs.pop(
        "managed_run_commands",
        {
            "UseRunExternalApps": "1",
            "RunGameStartCommand": "ArcadeAssistantBlinkyRuntime.exe start",
            "RunGameQuitCommand": "ArcadeAssistantBlinkyRuntime.exe quit",
        },
    )
    return CommercialPreferenceCoordinator(
        env["root"],
        vendor_root=env["vendor_root"],
        runtime_auth_token=RUNTIME_TOKEN,
        now=lambda: FIXED_NOW,
        token_factory=_tokens(),
        publication_target_resolver=resolver,
        managed_run_commands=run_commands,
        **kwargs,
    )


def _write_authoritative_baseline(env: dict) -> Path:
    draft = _draft()
    draft["draft_id"] = "cabinet-default-neutral-20260727"
    draft["effect_assignments"] = []
    registry = CommercialPreferenceRegistry.empty()
    registry["revision"] = 8
    registry["preferences"]["global:global"] = {
        "preference_id": "design_global_cabinet_default",
        "scope": {
            "kind": "global",
            "id": "global",
            "label": "Cabinet Default",
        },
        "draft": draft,
        "effect_assignments": [],
        "compiled_animation": None,
        "publication_targets": [
            {
                "lane": "MAME",
                "rom": "DEFAULT",
                "title": "Cabinet Default",
                "emulator": "MAME",
            }
        ],
        "confirmed_at": "2026-07-27T00:00:00+00:00",
    }
    registry_path = env["root"] / "configs/ledblinky/commercial_preferences.json"
    registry_path.write_text(json.dumps(registry), encoding="utf-8")
    return registry_path


def _tree_snapshot(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)).replace("\\", "/"): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _global_proposal() -> dict:
    draft = _draft()
    draft["draft_id"] = "cabinet-default-without-mame-fallback"
    draft["effect_assignments"] = []
    proposal = _proposal(
        rom="global",
        scope={"kind": "global", "id": "global", "label": "Cabinet Default"},
    )
    proposal["preference_id"] = "design_global_cabinet_default"
    proposal["draft"] = draft
    proposal["draft_digest"] = hashlib.sha256(
        json.dumps(draft, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return proposal


def _default_group(*, voice: str, button_color: str, start_color: str) -> str:
    return f'''<controlGroup groupName="DEFAULT" voice="{voice}" numPlayers="1" alternating="0">
  <player number="1">
    <control name="P1_BUTTON1" voice="Button" color="{button_color}"/>
    <control name="START1" voice="Start" color="{start_color}"/>
    <control name="COIN1" voice="Coin" color="{start_color}"/>
  </player>
</controlGroup>'''


def _with_mame_group(document: str, group: str) -> str:
    indented = "\n".join(f"    {line}" for line in group.splitlines())
    return document.replace("  </emulator>", f"{indented}\n  </emulator>", 1)


def _seed_managed_mame_default(env: dict, *, base_group: str | None = None) -> dict:
    controls_path = env["vendor_root"] / "LEDBlinkyControls.xml"
    aa_default = _default_group(
        voice="Arcade Assistant Default",
        button_color="28,10,44",
        start_color="46,30,2",
    )
    controls_path.write_text(
        _with_mame_group(_controls_xml(operator_rom="openice"), aa_default),
        encoding="utf-8",
    )
    bridge = LEDVendorControlGroupBridge(env["root"])
    bridge.controls_path = controls_path
    controls_text = controls_path.read_bytes().decode("utf-8")
    exact_default = bridge.find_group(controls_text, "MAME", "DEFAULT")
    exact_openice = bridge.find_group(controls_text, "MAME", "openice")
    assert exact_default is not None
    assert exact_openice is not None

    exact_base = None
    if base_group is not None:
        exact_base = bridge.find_group(
            _with_mame_group(
                _controls_xml(operator_rom="openice"),
                base_group,
            ).replace("\n", "\r\n"),
            "MAME",
            "DEFAULT",
        )
        assert exact_base is not None

    registry = CommercialPreferenceRegistry.empty()
    registry["revision"] = 8
    registry["preferences"] = {
        "global:global": {
            "preference_id": "design_global_cabinet_default",
            "scope": {"kind": "global", "id": "global", "label": "Cabinet Default"},
            "publication_targets": [
                {"lane": "MAME", "rom": "DEFAULT", "title": "Cabinet Default"},
                {"lane": "OTHER", "rom": "DEFAULT", "title": "Cabinet Default"},
            ],
            "compiled_animation": None,
            "confirmed_at": "2026-07-27T00:00:00+00:00",
        },
        "game:openice": {
            "preference_id": "openice_authentic",
            "scope": {"kind": "game", "id": "openice", "label": "Open Ice"},
            "publication_targets": [
                {"lane": "MAME", "rom": "openice", "title": "Open Ice"}
            ],
            "compiled_animation": None,
            "confirmed_at": "2026-07-28T00:00:00+00:00",
        },
    }
    registry["vendor_publications"]["published_groups"] = {
        "MAME::default": {
            "lane": "MAME",
            "rom": "DEFAULT",
            "group_xml": exact_default,
            "base_group": exact_base,
            "owner_type": "global",
            "owner_profile_id": "design_global_cabinet_default",
            "owner_key": "global:global",
            "updated_at": "2026-07-27T00:00:00+00:00",
        },
        "MAME::openice": {
            "lane": "MAME",
            "rom": "openice",
            "group_xml": exact_openice,
            "base_group": None,
            "owner_type": "game",
            "owner_profile_id": "openice_authentic",
            "owner_key": "game:openice",
            "updated_at": "2026-07-28T00:00:00+00:00",
        },
    }
    registry_path = env["root"] / "configs/ledblinky/commercial_preferences.json"
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    registry_path.write_text(json.dumps(registry, indent=2), encoding="utf-8")

    colors_path = env["vendor_root"] / "Colors.ini"
    colors_path.write_text(
        "[openice]\nP1_BUTTON1=White\nP1_START=Red\nP1_COIN=Red\n",
        encoding="utf-8",
    )
    vendor_controls_path = env["vendor_root"] / "Controls.ini"
    vendor_controls_path.write_text(
        "[88games]\nP1_BUTTON1=Run\n[openice]\nP1_BUTTON1=Turbo\n",
        encoding="utf-8",
    )
    return {
        "registry_path": registry_path,
        "colors_path": colors_path,
        "vendor_controls_path": vendor_controls_path,
        "exact_openice": exact_openice,
        "exact_base": exact_base,
    }


def _preview_payload(
    coordinator: CommercialPreferenceCoordinator,
    preview: dict,
    kind: str,
) -> bytes:
    return next(
        write["payload"]
        for write in coordinator._previews[preview["preview_id"]]["writes"]
        if write["kind"] == kind
    )


def test_installed_catalog_is_allowlisted_validated_and_source_digested(tmp_path):
    env = _write_environment(tmp_path)
    catalog = InstalledEffectCatalog(env["vendor_root"])

    snapshot = catalog.snapshot()

    assert set(snapshot) == set(EFFECT_FILES)
    assert snapshot["forward_sweep"]["filename"] == "3forsweep.lwax"
    expected = hashlib.sha256(
        (env["vendor_root"] / "lwa/3forsweep.lwax").read_bytes()
    ).hexdigest()
    assert snapshot["forward_sweep"]["sha256"] == expected
    public_catalog = _coordinator(env).catalog()
    assert set(public_catalog["effects"][0]) == {
        "effect_id",
        "label",
        "preview_kind",
        "allowed_targets",
    }
    assert all(
        "filename" not in effect and "sha256" not in effect
        for effect in public_catalog["effects"]
    )

    (env["vendor_root"] / "lwa/zippy.lwax").write_text("<broken>", encoding="utf-8")
    with pytest.raises(CommercialPreferenceError, match="Malformed LWAX"):
        catalog.source("zippy")
    with pytest.raises(CommercialPreferenceError, match="unsupported effect id"):
        InstalledEffectCatalog(
            env["vendor_root"],
            allowlist={"unreviewed": "custom.lwax"},
        )


def test_assignment_validation_recomputes_canonical_subset_and_grounds_labels(tmp_path):
    env = _write_environment(tmp_path)
    controls, channels = _documents(env)
    validator = EffectAssignmentValidator(
        InstalledEffectCatalog(env["vendor_root"])
    )

    result = validator.validate(
        _draft(),
        controls_mapping=controls,
        channel_mapping=channels,
    )

    assert result["draft"]["layout_id"] == "cabinet_controls_v3"
    assert result["draft"]["controls"][0]["legend_label"].startswith("Cabinet ")
    assert result["draft"]["controls"][-1]["legend_label"] == "Auxiliary 2"
    assert result["draft"]["effect_assignments"][0]["control_ids"] == [
        "p1.button1",
        "p1.button2",
        "p2.button7",
    ]

    wrong_order = _draft()
    wrong_order["effect_assignments"][0]["control_ids"].reverse()
    with pytest.raises(CommercialPreferenceError, match="canonical target order"):
        validator.validate(
            wrong_order,
            controls_mapping=controls,
            channel_mapping=channels,
        )

    overlap = _draft()
    overlap["effect_assignments"][1]["target_id"] = "whole_design"
    overlap["effect_assignments"][1]["control_ids"] = ["p1.button1"]
    with pytest.raises(CommercialPreferenceError, match="overlap"):
        validator.validate(
            overlap,
            controls_mapping=controls,
            channel_mapping=channels,
        )


def test_trackball_is_optional_and_legacy_24_control_drafts_remain_valid(tmp_path):
    env = _write_environment(tmp_path)
    controls, channels = _documents(env)
    validator = EffectAssignmentValidator(
        InstalledEffectCatalog(env["vendor_root"])
    )

    legacy = validator.validate(
        _draft(),
        controls_mapping=controls,
        channel_mapping=channels,
    )
    assert len(legacy["draft"]["controls"]) == 24
    assert TRACKBALL_CONTROL not in legacy["grounded_channels"]

    current = validator.validate(
        _draft_with_trackball(),
        controls_mapping=controls,
        channel_mapping=channels,
    )
    assert len(current["draft"]["controls"]) == 25
    assert set(current["grounded_channels"][TRACKBALL_CONTROL]) == {
        "red",
        "green",
        "blue",
    }

    partial_channels = deepcopy(channels)
    partial_channels["channels"].pop("trackball.blue")
    partial = validator.validate(
        _draft(),
        controls_mapping=controls,
        channel_mapping=partial_channels,
    )
    assert TRACKBALL_CONTROL not in partial["grounded_channels"]
    with pytest.raises(
        CommercialPreferenceError,
        match="complete visible cabinet layout",
    ):
        validator.validate(
            _draft_with_trackball(),
            controls_mapping=controls,
            channel_mapping=partial_channels,
        )

    absent_channels = deepcopy(channels)
    for component in ("red", "green", "blue"):
        absent_channels["channels"].pop(f"trackball.{component}")
    absent = validator.validate(
        _draft(),
        controls_mapping=controls,
        channel_mapping=absent_channels,
    )
    assert TRACKBALL_CONTROL not in absent["grounded_channels"]


def test_list_preferences_reports_trackball_availability_without_rewriting_revision_8(
    tmp_path,
):
    env = _write_environment(tmp_path)
    registry = CommercialPreferenceRegistry.empty()
    registry["revision"] = 8
    registry["preferences"]["global:global"] = {
        "preference_id": "neutral",
        "scope": {
            "kind": "global",
            "id": "global",
            "label": "Cabinet Default",
        },
        "draft": _draft(),
        "effect_assignments": [],
        "compiled_animation": None,
        "publication_targets": [],
        "confirmed_at": "2026-07-27T00:00:00+00:00",
    }
    registry_path = tmp_path / "configs/ledblinky/commercial_preferences.json"
    registry_path.write_text(json.dumps(registry), encoding="utf-8")
    coordinator = _coordinator(env)

    listed = coordinator.list_preferences()

    assert listed["revision"] == 8
    assert listed["available_utility_controls"] == [
        *UTILITY_CONTROLS,
        TRACKBALL_CONTROL,
    ]
    assert len(listed["preferences"][0]["draft"]["controls"]) == 24
    assert json.loads(registry_path.read_text(encoding="utf-8"))["revision"] == 8

    complete_channels = json.loads(
        env["channels_path"].read_text(encoding="utf-8")
    )
    channels = deepcopy(complete_channels)
    channels["channels"].pop("trackball.blue")
    env["channels_path"].write_text(json.dumps(channels), encoding="utf-8")
    assert coordinator.list_preferences()["available_utility_controls"] == list(
        UTILITY_CONTROLS
    )

    malformed_channels = deepcopy(complete_channels)
    malformed_channels["channels"]["trackball.blue"] = "not-an-endpoint"
    env["channels_path"].write_text(
        json.dumps(malformed_channels),
        encoding="utf-8",
    )
    assert coordinator.list_preferences()["available_utility_controls"] == list(
        UTILITY_CONTROLS
    )

    aliased_channels = deepcopy(complete_channels)
    aliased_channels["channels"]["trackball.blue"] = deepcopy(
        aliased_channels["channels"]["p1.button1.red"]
    )
    env["channels_path"].write_text(
        json.dumps(aliased_channels),
        encoding="utf-8",
    )
    assert coordinator.list_preferences()["available_utility_controls"] == list(
        UTILITY_CONTROLS
    )


def test_physical_try_preparation_is_read_only_and_binds_authoritative_baseline(
    tmp_path,
):
    env = _write_environment(tmp_path)
    registry_path = _write_authoritative_baseline(env)
    coordinator = _coordinator(env)
    channel_before = env["channels_path"].read_bytes()
    channel_mtime_before = env["channels_path"].stat().st_mtime_ns
    registry_before = registry_path.read_bytes()
    controls_path = env["vendor_root"] / "LEDBlinkyControls.xml"
    controls_before = controls_path.read_bytes()
    settings_path = env["vendor_root"] / "Settings.ini"
    settings_before = settings_path.read_bytes()
    controls_mapping_before = env["controls_path"].read_bytes()

    prepared = coordinator.prepare_physical_try(
        _draft(),
        duration_seconds=15,
    )

    assert prepared["duration_ms"] == 15_000
    assert prepared["baseline_revision"] == 8
    assert prepared["baseline_registry_sha256"] == hashlib.sha256(
        registry_before
    ).hexdigest()
    assert prepared["baseline_controls_sha256"] == hashlib.sha256(
        controls_before
    ).hexdigest()
    assert prepared["baseline_settings_sha256"] == hashlib.sha256(
        settings_before
    ).hexdigest()
    assert prepared["controls_mapping_sha256"] == hashlib.sha256(
        controls_mapping_before
    ).hexdigest()
    assert prepared["channel_mapping_sha256"] == hashlib.sha256(
        channel_before
    ).hexdigest()
    assert set(prepared["source_digests"]) == {
        "forward_sweep",
        "slow_fade",
    }
    assert registry_path.read_bytes() == registry_before
    assert settings_path.read_bytes() == settings_before
    assert env["controls_path"].read_bytes() == controls_mapping_before
    assert env["channels_path"].read_bytes() == channel_before
    assert env["channels_path"].stat().st_mtime_ns == channel_mtime_before
    assert not (
        env["vendor_root"] / "lwa/ArcadeAssistantPreview"
    ).exists()


def test_physical_try_requires_start_and_coin_lighting_enabled(tmp_path):
    env = _write_environment(tmp_path)
    _write_authoritative_baseline(env)
    settings_path = env["vendor_root"] / "Settings.ini"
    settings_path.write_text(
        settings_path.read_text(encoding="utf-8").replace(
            "LightPlayerStartCoin=1",
            "LightPlayerStartCoin=0",
        ),
        encoding="utf-8",
    )
    coordinator = _coordinator(env)

    with pytest.raises(
        CommercialPreferenceError,
        match="LightPlayerStartCoin=1",
    ):
        coordinator.prepare_physical_try(_draft(), duration_seconds=15)


@pytest.mark.parametrize(
    "source_name",
    ["settings", "controls_mapping", "channel_mapping", "effect"],
)
def test_physical_try_reserve_rejects_changed_compilation_source(
    tmp_path,
    source_name,
):
    env = _write_environment(tmp_path)
    _write_authoritative_baseline(env)
    coordinator = _coordinator(env)
    prepared = coordinator.prepare_physical_try(
        _draft(),
        duration_seconds=15,
    )
    if source_name == "settings":
        (env["vendor_root"] / "Settings.ini").write_text(
            _settings() + "\n; changed\n",
            encoding="utf-8",
        )
    elif source_name == "controls_mapping":
        env["controls_path"].write_bytes(
            env["controls_path"].read_bytes() + b"\n"
        )
    elif source_name == "channel_mapping":
        env["channels_path"].write_bytes(
            env["channels_path"].read_bytes() + b"\n"
        )
    else:
        effect_path = env["vendor_root"] / "lwa/3forsweep.lwax"
        effect_path.write_text(
            _template("forward_sweep_changed"),
            encoding="utf-8",
        )
    acquisitions = []

    with pytest.raises(
        CommercialPreferenceError,
        match="changed after compilation|Reviewed effect source changed",
    ):
        coordinator.reserve_physical_try(
            prepared,
            acquire_guard=lambda **fields: acquisitions.append(fields),
            guard_fields={},
        )

    assert acquisitions == []


def test_physical_try_preplay_verification_binds_installed_asset(tmp_path):
    env = _write_environment(tmp_path)
    _write_authoritative_baseline(env)
    coordinator = _coordinator(env)
    prepared = coordinator.prepare_physical_try(
        _draft(),
        duration_seconds=15,
    )
    try_id = "a" * 32
    asset = coordinator.write_physical_try_asset(
        prepared,
        try_id=try_id,
    )

    coordinator.verify_physical_try_sources(
        prepared,
        asset_relative_path=asset["relative_path"],
    )
    asset_path = env["vendor_root"] / asset["relative_path"]
    asset_path.write_bytes(asset_path.read_bytes() + b"tampered")

    with pytest.raises(
        CommercialPreferenceError,
        match="asset digest changed",
    ):
        coordinator.verify_physical_try_sources(
            prepared,
            asset_relative_path=asset["relative_path"],
        )


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        ("revision", "revision-8"),
        ("preference_id", "neutral DEFAULT"),
        ("draft_id", "neutral DEFAULT"),
        ("record_effects", "neutral DEFAULT"),
        ("draft_effects", "neutral DEFAULT"),
        ("compiled", "commercial preference global:global animation"),
        ("target", "neutral DEFAULT"),
    ],
)
def test_physical_try_rejects_non_authoritative_baseline(
    tmp_path,
    mutation,
    message,
):
    env = _write_environment(tmp_path)
    registry_path = _write_authoritative_baseline(env)
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    baseline = registry["preferences"]["global:global"]
    if mutation == "revision":
        registry["revision"] = 9
    elif mutation == "preference_id":
        baseline["preference_id"] = "other"
    elif mutation == "draft_id":
        baseline["draft"]["draft_id"] = "other"
    elif mutation == "record_effects":
        baseline["effect_assignments"] = [{"effect_id": "slow_fade"}]
    elif mutation == "draft_effects":
        baseline["draft"]["effect_assignments"] = [
            {"effect_id": "slow_fade"}
        ]
    elif mutation == "compiled":
        baseline["compiled_animation"] = {}
    else:
        baseline["publication_targets"] = []
    registry_path.write_text(json.dumps(registry), encoding="utf-8")

    with pytest.raises(CommercialPreferenceError, match=message):
        _coordinator(env).prepare_physical_try(
            _draft(),
            duration_seconds=15,
        )


def test_four_player_draft_fails_closed_when_any_p3_or_p4_rgb_binding_is_missing(
    tmp_path,
):
    env = _write_environment(
        tmp_path,
        player_count=4,
        missing_channel="p4.button4.blue",
    )
    controls, channels = _documents(env)
    validator = EffectAssignmentValidator(
        InstalledEffectCatalog(env["vendor_root"])
    )

    with pytest.raises(
        CommercialPreferenceError,
        match=r"p4\.button4\.blue",
    ):
        validator.validate(
            _draft(4),
            controls_mapping=controls,
            channel_mapping=channels,
        )


@pytest.mark.parametrize("source_name", ["controls", "channels", "template"])
def test_preview_fails_closed_for_missing_or_corrupt_grounding_sources(
    tmp_path,
    source_name,
):
    env = _write_environment(tmp_path)
    if source_name == "controls":
        env["controls_path"].write_text("{broken", encoding="utf-8")
    elif source_name == "channels":
        env["channels_path"].write_text("{broken", encoding="utf-8")
    else:
        (env["vendor_root"] / "lwa/3forsweep.lwax").unlink()
    before = _tree_snapshot(tmp_path)

    with pytest.raises(CommercialPreferenceError):
        _coordinator(env).preview(
            _proposal(),
            request_id="request_1",
            cabinet_id="cabinet_1",
        )
    assert _tree_snapshot(tmp_path) == before


def test_grounded_compiler_is_deterministic_and_emits_only_resolved_ledwiz_ids(
    tmp_path,
):
    env = _write_environment(tmp_path)
    controls, channels = _documents(env)
    catalog = InstalledEffectCatalog(env["vendor_root"])
    validated = EffectAssignmentValidator(catalog).validate(
        _draft(),
        controls_mapping=controls,
        channel_mapping=channels,
    )
    compiler = GroundedLwaxCompiler(catalog)

    first = compiler.compile(
        validated["draft"],
        validated["grounded_channels"],
    )
    second = compiler.compile(
        validated["draft"],
        validated["grounded_channels"],
    )

    assert first["payload"] == second["payload"]
    assert first["sha256"] == hashlib.sha256(first["payload"]).hexdigest()
    assert first["filename"] == f"aa_{first['sha256'][:24]}.lwax"
    root = ET.fromstring(first["payload"])
    ids = {
        node.attrib["Id"]
        for node in root.findall("./Frame/State")
        if node.attrib["Device"] == "LEDWiz"
    }
    # Physical LED-Wiz units are one-based, and the wizard map's "ledwiz_N"
    # is a zero-based enumeration of them. The paint path and the InputMap
    # translator both ground ledwiz_N to board N + 1; compiled animation
    # frames must address the same boards, or frames land one board low and
    # board 1's pattern is sent to a unit that does not exist.
    assert ids == {"1", "2", "3"}
    for frame in root.findall("Frame"):
        states = {
            int(node.attrib["Id"]): [
                int(value) for value in node.attrib["Value"].split(",")
            ]
            for node in frame.findall("State")
        }
        # P1 button 4 is outside both assignments and remains at its painted
        # solid state in every frame.
        button4 = validated["grounded_channels"]["p1.button4"]["red"]
        assert states[button4["device_id"]][button4["channel"] - 1] == 1
        assert TRACKBALL_CONTROL not in validated["grounded_channels"]
    assert first["source_digests"] == {
        "forward_sweep": catalog.source("forward_sweep").sha256,
        "slow_fade": catalog.source("slow_fade").sha256,
    }


def test_physical_try_compiler_bounds_effects_to_exactly_fifteen_seconds(
    tmp_path,
):
    env = _write_environment(tmp_path)
    controls, channels = _documents(env)
    catalog = InstalledEffectCatalog(env["vendor_root"])
    validated = EffectAssignmentValidator(catalog).validate(
        _draft(),
        controls_mapping=controls,
        channel_mapping=channels,
    )

    compiled = GroundedLwaxCompiler(catalog).compile(
        validated["draft"],
        validated["grounded_channels"],
        physical_try_duration_ms=15_000,
    )

    root = ET.fromstring(compiled["payload"])
    assert compiled["duration_ms"] == 15_000
    assert sum(
        int(frame.attrib["Duration"]) for frame in root.findall("Frame")
    ) == 15_000
    assert compiled["frame_count"] == len(root.findall("Frame"))


def test_physical_try_static_compiles_one_complete_fifteen_second_frame(
    tmp_path,
):
    env = _write_environment(tmp_path)
    controls, channels = _documents(env)
    catalog = InstalledEffectCatalog(env["vendor_root"])
    draft = _draft()
    draft["effect_assignments"] = []
    validated = EffectAssignmentValidator(catalog).validate(
        draft,
        controls_mapping=controls,
        channel_mapping=channels,
    )

    compiled = GroundedLwaxCompiler(catalog).compile(
        validated["draft"],
        validated["grounded_channels"],
        physical_try_duration_ms=15_000,
    )

    root = ET.fromstring(compiled["payload"])
    frames = root.findall("Frame")
    assert compiled["duration_ms"] == 15_000
    assert compiled["frame_count"] == 1
    assert len(frames) == 1
    assert frames[0].attrib["Duration"] == "15000"


def test_grounded_compiler_uses_the_trackball_draft_color(tmp_path):
    env = _write_environment(tmp_path)
    controls, channels = _documents(env)
    catalog = InstalledEffectCatalog(env["vendor_root"])
    validated = EffectAssignmentValidator(catalog).validate(
        _draft_with_trackball(color="#FF8000"),
        controls_mapping=controls,
        channel_mapping=channels,
    )

    compiled = GroundedLwaxCompiler(catalog).compile(
        validated["draft"],
        validated["grounded_channels"],
    )
    root = ET.fromstring(compiled["payload"])
    expected = {"red": 48, "green": 24, "blue": 0}
    for frame in root.findall("Frame"):
        intensities = {
            int(node.attrib["Id"]): [
                int(value) for value in node.attrib["Value"].split(",")
            ]
            for node in frame.findall("Intensity")
        }
        states = {
            int(node.attrib["Id"]): [
                int(value) for value in node.attrib["Value"].split(",")
            ]
            for node in frame.findall("State")
        }
        for component, endpoint in validated["grounded_channels"][
            TRACKBALL_CONTROL
        ].items():
            index = endpoint["channel"] - 1
            assert intensities[endpoint["device_id"]][index] == expected[component]
            assert states[endpoint["device_id"]][index] == 1


def test_vendor_bridge_renders_trackball_with_input_map_codes(tmp_path):
    env = _write_environment(tmp_path)
    (env["vendor_root"] / "LEDBlinkyInputMap.xml").write_text(
        '<LEDBlinkyInputMap><ledController type="1" id="3">'
        '<port number="13" type="R" label="TRACKBALL" '
        'inputCodes="|MOUSECODE_1_ANALOG_X"/></ledController></LEDBlinkyInputMap>',
        encoding="utf-8",
    )

    rendered = LEDVendorControlGroupBridge(env["root"]).render_group(
        rom="mslug",
        title="Metal Slug",
        lane="OTHER",
        buttons={TRACKBALL_CONTROL: {"color": "#336699"}},
    )

    assert 'name="TRACKBALL"' in rendered["group"]
    assert 'color="10,19,29"' in rendered["group"]
    assert 'inputCodes="|MOUSECODE_1_ANALOG_X"' in rendered["group"]


def test_grounded_compiler_bounds_incommensurate_reviewed_effect_periods(tmp_path):
    env = _write_environment(tmp_path)
    forward_path = env["vendor_root"] / "lwa/3forsweep.lwax"
    slow_path = env["vendor_root"] / "lwa/slowfadeupdown.lwax"
    forward_path.write_text(
        _moving_template("forward_sweep", 70),
        encoding="utf-8",
    )
    slow_path.write_text(
        _moving_template("slow_fade", 99),
        encoding="utf-8",
    )
    controls, channels = _documents(env)
    catalog = InstalledEffectCatalog(env["vendor_root"])
    validated = EffectAssignmentValidator(catalog).validate(
        _draft(),
        controls_mapping=controls,
        channel_mapping=channels,
    )
    compiler = GroundedLwaxCompiler(catalog)
    timelines = {
        effect_id: compiler._timeline(catalog.source(effect_id))
        for effect_id in ("forward_sweep", "slow_fade")
    }
    periods = {
        effect_id: sum(frame.duration_ms for frame in timeline)
        for effect_id, timeline in timelines.items()
    }

    first = compiler.compile(
        validated["draft"],
        validated["grounded_channels"],
    )
    second = compiler.compile(
        validated["draft"],
        validated["grounded_channels"],
    )

    assert first["payload"] == second["payload"]
    assert first["duration_ms"] == compiler.COMPOSITION_TARGET_MS
    master_period, cycle_counts, boundaries = compiler._composition_schedule(
        timelines,
        periods,
    )
    assert master_period == compiler.COMPOSITION_TARGET_MS
    assert cycle_counts == {"forward_sweep": 7, "slow_fade": 5}
    assert len(boundaries) - 1 == 500
    assert first["frame_count"] == 500
    root = ET.fromstring(first["payload"])
    assert sum(int(frame.attrib["Duration"]) for frame in root.findall("Frame")) == (
        compiler.COMPOSITION_TARGET_MS
    )
    assert {
        int(frame.attrib["Duration"]) for frame in root.findall("Frame")
    } == {compiler.COMPOSITION_FRAME_MS}
    for effect_id, timeline in timelines.items():
        native_span = periods[effect_id] * cycle_counts[effect_id]
        assert compiler._frame_at(timeline, native_span) == timeline[0]


def test_runcommands_renderer_owns_only_empty_or_previously_managed_values():
    ownership = CommercialPreferenceRegistry.empty()["managed_run_commands"]
    rendered, ownership = ManagedRunCommandsRenderer.render(
        _settings(),
        ownership,
        {
            "UseRunExternalApps": "1",
            "RunGameStartCommand": "aa-runtime start",
        },
    )
    assert "UseRunExternalApps=1" in rendered
    assert "RunGameStartCommand=aa-runtime start" in rendered

    updated, ownership = ManagedRunCommandsRenderer.render(
        rendered,
        ownership,
        {"RunGameStartCommand": "aa-runtime start --v2"},
    )
    assert "RunGameStartCommand=aa-runtime start --v2" in updated
    restored, restored_ownership = ManagedRunCommandsRenderer.render(
        updated,
        ownership,
        {},
    )
    assert "UseRunExternalApps=0" in restored
    assert "RunGameStartCommand=\n" in restored
    assert restored_ownership == {
        "base_values": {},
        "applied_values": {},
    }
    blank_base = _settings().replace(
        "UseRunExternalApps=0",
        "UseRunExternalApps=",
    )
    blank_rendered, blank_ownership = ManagedRunCommandsRenderer.render(
        blank_base,
        CommercialPreferenceRegistry.empty()["managed_run_commands"],
        {"UseRunExternalApps": "1"},
    )
    blank_restored, _ownership = ManagedRunCommandsRenderer.render(
        blank_rendered,
        blank_ownership,
        {},
    )
    assert "UseRunExternalApps=\n" in blank_restored

    with pytest.raises(CommercialPreferenceError, match="operator-owned"):
        ManagedRunCommandsRenderer.render(
            _settings(start_command="operator.exe"),
            CommercialPreferenceRegistry.empty()["managed_run_commands"],
            {"RunGameStartCommand": "aa-runtime start"},
        )
    with pytest.raises(CommercialPreferenceError, match="changed externally"):
        ManagedRunCommandsRenderer.render(
            rendered.replace("aa-runtime start", "operator-edit"),
            ownership,
            {"RunGameStartCommand": "aa-runtime start"},
        )
    duplicate_case = _settings().replace(
        "UseRunExternalApps=0",
        "UseRunExternalApps=0\nuserunexternalapps=0",
    )
    with pytest.raises(CommercialPreferenceError, match="repeats"):
        ManagedRunCommandsRenderer.render(
            duplicate_case,
            CommercialPreferenceRegistry.empty()["managed_run_commands"],
            {"UseRunExternalApps": "1"},
        )


def test_registry_resolves_game_then_family_then_global():
    registry = CommercialPreferenceRegistry.empty()
    for scope, preference_id in (
        ({"kind": "global", "id": "global"}, "global_pref"),
        ({"kind": "family", "id": "neo_geo"}, "family_pref"),
        ({"kind": "game", "id": "mslug"}, "game_pref"),
    ):
        registry = CommercialPreferenceRegistry.put(
            registry,
            {"scope": scope, "preference_id": preference_id},
        )

    assert CommercialPreferenceRegistry.resolve(
        registry,
        game="mslug",
        family="neo_geo",
    )["preference_id"] == "game_pref"
    assert CommercialPreferenceRegistry.resolve(
        registry,
        game="mslug2",
        family="neo_geo",
    )["preference_id"] == "family_pref"
    assert CommercialPreferenceRegistry.resolve(
        registry,
        game="pacman",
        family="arcade",
    )["preference_id"] == "global_pref"

    runtime_registry = CommercialPreferenceRegistry.empty()
    runtime_records = (
        (
            {"kind": "global", "id": "global"},
            "global_runtime",
            [{"lane": "MAME", "rom": "DEFAULT", "title": "Default"}],
        ),
        (
            {"kind": "family", "id": "neo_geo"},
            "family_runtime",
            [{"lane": "MAME", "rom": "mslug2", "title": "Metal Slug 2"}],
        ),
        (
            {"kind": "game", "id": "launchbox-guid-not-rom"},
            "game_runtime",
            [{"lane": "MAME", "rom": "mslug", "title": "Metal Slug"}],
        ),
    )
    for scope, preference_id, targets in runtime_records:
        runtime_registry = CommercialPreferenceRegistry.put(
            runtime_registry,
            {
                "scope": scope,
                "preference_id": preference_id,
                "publication_targets": targets,
            },
        )
    assert CommercialPreferenceRegistry.resolve_runtime(
        runtime_registry,
        game="mslug",
        system="MAME",
    )["preference_id"] == "game_runtime"
    assert CommercialPreferenceRegistry.resolve_runtime(
        runtime_registry,
        game="mslug2",
        system="MAME",
    )["preference_id"] == "family_runtime"
    assert CommercialPreferenceRegistry.resolve_runtime(
        runtime_registry,
        game="pacman",
        system="MAME",
    )["preference_id"] == "global_runtime"


def test_preview_is_zero_write_and_returns_backend_confirmation_token(tmp_path):
    env = _write_environment(tmp_path)
    coordinator = _coordinator(env)
    before = _tree_snapshot(tmp_path)

    preview = coordinator.preview(
        _proposal(),
        request_id="request_1",
        cabinet_id="cabinet_1",
    )

    assert _tree_snapshot(tmp_path) == before
    assert preview["status"] == "ready"
    assert preview["preview_id"] == "token_1"
    assert preview["preview_token"] == "token_2"
    assert preview["confirmation_token"] == "token_3"
    assert len(preview["preview_digest"]) == 64
    assert preview["activation"] == {
        "scope": {
            "kind": "game",
            "id": "mslug",
            "label": "Metal Slug",
        },
        "publication_targets": [
            {
                "lane": "MAME",
                "rom": "mslug",
                "title": "Metal Slug",
                "emulator": "MAME",
            }
        ],
        "compiled_animation": preview["preference"]["compiled_animation"],
    }
    assert {
        change["kind"] for change in preview["changes"]
    } == {
        "compiled_lwax",
        "controls_xml",
        "preference_registry",
        "settings_run_commands",
    }


def test_effect_preview_requires_trusted_runtime_commands_and_rejects_reserved_default(
    tmp_path,
):
    env = _write_environment(tmp_path)
    with pytest.raises(
        CommercialPreferenceError,
        match="runtime callback commands are required",
    ):
        _coordinator(env, managed_run_commands={}).preview(
            _proposal(),
            request_id="request_no_callbacks",
            cabinet_id="cabinet_1",
        )

    coordinator = _coordinator(
        env,
        publication_target_resolver=lambda scope: [
            {"lane": "MAME", "rom": "DEFAULT", "title": "Not Global"}
        ],
    )
    with pytest.raises(
        CommercialPreferenceError,
        match="reserved for explicit global",
    ):
        coordinator.preview(
            _proposal(),
            request_id="request_reserved_default",
            cabinet_id="cabinet_1",
        )


def test_preview_preserves_operator_owned_xml_groups_and_runcommands(tmp_path):
    xml_env = _write_environment(tmp_path / "xml", operator_rom="mslug")
    with pytest.raises(CommercialPreferenceError, match="operator-owned"):
        _coordinator(xml_env).preview(
            _proposal(),
            request_id="request_1",
            cabinet_id="cabinet_1",
        )

    settings_env = _write_environment(
        tmp_path / "settings",
        operator_start_command="operator.exe",
    )
    with pytest.raises(CommercialPreferenceError, match="operator-owned"):
        _coordinator(settings_env).preview(
            _proposal(),
            request_id="request_1",
            cabinet_id="cabinet_1",
        )


def test_global_preview_preserves_untracked_mame_default_and_adopts_other_base(
    tmp_path,
):
    env = _write_environment(tmp_path)
    existing_mame_default = _default_group(
        voice="Operator MAME Default",
        button_color="12,12,12",
        start_color="12,12,12",
    )
    existing_other_default = """    <controlGroup groupName="DEFAULT" voice="Operator Default" numPlayers="1" alternating="0">
      <player number="1">
        <control name="P1_BUTTON1" voice="Button" color="12,12,12"/>
      </player>
    </controlGroup>"""
    controls_path = env["vendor_root"] / "LEDBlinkyControls.xml"
    controls_path.write_text(
        f"""<?xml version="1.0"?>
<controls>
  <emulator emuname="MAME">
{existing_mame_default}
  </emulator>
  <emulator emuname="OTHER">
{existing_other_default}
  </emulator>
</controls>
""",
        encoding="utf-8",
    )
    coordinator = _coordinator(env)
    proposal = _proposal(
        rom="global",
        scope={"kind": "global", "id": "global", "label": "Cabinet Default"},
    )

    preview = coordinator.preview(
        proposal,
        request_id="global_request",
        cabinet_id="cabinet_1",
    )
    registry = json.loads(_preview_payload(coordinator, preview, "preference_registry"))
    published = registry["vendor_publications"]["published_groups"]
    assert published["OTHER::default"]["base_group"].replace(
        "\r\n", "\n"
    ) == existing_other_default.lstrip()
    assert "MAME::default" not in published
    rendered = _preview_payload(coordinator, preview, "controls_xml").decode("utf-8")
    assert rendered.count('groupName="DEFAULT"') == 2
    assert 'voice="Operator MAME Default"' in rendered
    assert controls_path.read_text(encoding="utf-8").count('groupName="DEFAULT"') == 2


def test_global_preview_retires_owned_mame_default_and_preserves_openice(tmp_path):
    env = _write_environment(tmp_path)
    seeded = _seed_managed_mame_default(env)
    before = _tree_snapshot(tmp_path)

    def reject_transaction(**_kwargs):
        raise AssertionError("Preview must not invoke the transaction writer")

    coordinator = _coordinator(env, transaction_writer=reject_transaction)
    preview = coordinator.preview(
        _global_proposal(),
        request_id="retire_mame_default",
        cabinet_id="cabinet_1",
    )

    assert _tree_snapshot(tmp_path) == before
    assert preview["preference"]["publication_targets"] == [
        {
            "lane": "OTHER",
            "rom": "DEFAULT",
            "title": "Cabinet Default",
            "emulator": "OTHER",
        }
    ]
    assert preview["activation"]["publication_targets"] == preview["preference"][
        "publication_targets"
    ]
    assert {change["kind"] for change in preview["changes"]} == {
        "controls_xml",
        "preference_registry",
    }

    staged_controls = _preview_payload(coordinator, preview, "controls_xml").decode(
        "utf-8"
    )
    bridge = LEDVendorControlGroupBridge(env["root"])
    assert bridge.find_group(staged_controls, "MAME", "DEFAULT") is None
    assert (
        bridge.find_group(staged_controls, "MAME", "openice")
        == seeded["exact_openice"]
    )

    staged_registry = json.loads(
        _preview_payload(coordinator, preview, "preference_registry")
    )
    before_registry = json.loads(seeded["registry_path"].read_text(encoding="utf-8"))
    published = staged_registry["vendor_publications"]["published_groups"]
    assert "MAME::default" not in published
    assert published["MAME::openice"] == before_registry["vendor_publications"][
        "published_groups"
    ]["MAME::openice"]
    assert "OTHER::default" in published
    assert CommercialPreferenceRegistry.resolve_runtime(
        staged_registry,
        game="88games",
        system="MAME",
    ) is None
    assert CommercialPreferenceRegistry.resolve_runtime(
        staged_registry,
        game="openice",
        system="MAME",
    )["preference_id"] == "openice_authentic"
    assert CommercialPreferenceRegistry.resolve_runtime(
        staged_registry,
        game="Adventure",
        system="OTHER",
    )["preference_id"] == "design_global_cabinet_default"
    assert seeded["colors_path"].read_bytes() == before["LEDBlinky/Colors.ini"]
    assert seeded["vendor_controls_path"].read_bytes() == before[
        "LEDBlinky/Controls.ini"
    ]


def test_global_preview_restores_exact_mame_default_base(tmp_path):
    env = _write_environment(tmp_path)
    operator_base = _default_group(
        voice="Operator MAME Default",
        button_color="12,12,12",
        start_color="9,9,9",
    )
    seeded = _seed_managed_mame_default(env, base_group=operator_base)
    before = _tree_snapshot(tmp_path)
    coordinator = _coordinator(env)

    preview = coordinator.preview(
        _global_proposal(),
        request_id="restore_mame_base",
        cabinet_id="cabinet_1",
    )

    assert _tree_snapshot(tmp_path) == before
    staged_controls = _preview_payload(coordinator, preview, "controls_xml").decode(
        "utf-8"
    )
    bridge = LEDVendorControlGroupBridge(env["root"])
    assert (
        bridge.find_group(staged_controls, "MAME", "DEFAULT")
        == seeded["exact_base"]
    )
    staged_registry = json.loads(
        _preview_payload(coordinator, preview, "preference_registry")
    )
    assert (
        "MAME::default"
        not in staged_registry["vendor_publications"]["published_groups"]
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("owner_type", "game"),
        ("owner_key", "game:88games"),
        ("owner_profile_id", "another_profile"),
        ("lane", "OTHER"),
        ("rom", "88games"),
        ("lower_publication", {}),
        ("base_group", ""),
        ("base_group", '<controlGroup groupName="openice"/>'),
        ("group_xml", '<controlGroup groupName="openice"/>'),
    ],
)
def test_global_preview_refuses_mame_default_ownership_mismatch_without_writes(
    tmp_path,
    field,
    value,
):
    env = _write_environment(tmp_path)
    seeded = _seed_managed_mame_default(env)
    registry = json.loads(seeded["registry_path"].read_text(encoding="utf-8"))
    registry["vendor_publications"]["published_groups"]["MAME::default"][field] = value
    seeded["registry_path"].write_text(json.dumps(registry, indent=2), encoding="utf-8")
    before = _tree_snapshot(tmp_path)
    coordinator = _coordinator(env)

    with pytest.raises(CommercialPreferenceError):
        coordinator.preview(
            _global_proposal(),
            request_id=f"ownership_mismatch_{field}",
            cabinet_id="cabinet_1",
        )

    assert _tree_snapshot(tmp_path) == before
    assert coordinator._previews == {}


def test_global_preview_refuses_externally_changed_mame_default_without_writes(
    tmp_path,
):
    env = _write_environment(tmp_path)
    _seed_managed_mame_default(env)
    controls_path = env["vendor_root"] / "LEDBlinkyControls.xml"
    controls_path.write_text(
        controls_path.read_text(encoding="utf-8").replace("28,10,44", "1,2,3", 1),
        encoding="utf-8",
    )
    before = _tree_snapshot(tmp_path)
    coordinator = _coordinator(env)

    with pytest.raises(CommercialPreferenceError, match="changed externally"):
        coordinator.preview(
            _global_proposal(),
            request_id="externally_changed_default",
            cabinet_id="cabinet_1",
        )

    assert _tree_snapshot(tmp_path) == before
    assert coordinator._previews == {}


@pytest.mark.parametrize("unsafe_id", ["", "   ", "../unsafe"])
def test_global_preview_refuses_unsafe_prior_owner_identity_without_writes(
    tmp_path,
    unsafe_id,
):
    env = _write_environment(tmp_path)
    seeded = _seed_managed_mame_default(env)
    registry = json.loads(seeded["registry_path"].read_text(encoding="utf-8"))
    registry["preferences"]["global:global"]["preference_id"] = unsafe_id
    registry["vendor_publications"]["published_groups"]["MAME::default"][
        "owner_profile_id"
    ] = unsafe_id
    seeded["registry_path"].write_text(json.dumps(registry, indent=2), encoding="utf-8")
    before = _tree_snapshot(tmp_path)
    coordinator = _coordinator(env)

    with pytest.raises(CommercialPreferenceError, match="ownership does not match"):
        coordinator.preview(
            _global_proposal(),
            request_id="unsafe_prior_owner",
            cabinet_id="cabinet_1",
        )

    assert _tree_snapshot(tmp_path) == before
    assert coordinator._previews == {}


def test_other_only_global_registry_keeps_physical_try_fail_closed(tmp_path):
    env = _write_environment(tmp_path)
    _seed_managed_mame_default(env)
    coordinator = _coordinator(env)
    preview = coordinator.preview(
        _global_proposal(),
        request_id="other_only_baseline",
        cabinet_id="cabinet_1",
    )
    staged_registry = json.loads(
        _preview_payload(coordinator, preview, "preference_registry")
    )
    staged_registry["revision"] = 8
    global_record = staged_registry["preferences"]["global:global"]
    global_record["draft"]["draft_id"] = "cabinet-default-neutral-20260727"
    staged_registry["preferences"] = {"global:global": global_record}
    (tmp_path / "configs/ledblinky/commercial_preferences.json").write_text(
        json.dumps(staged_registry),
        encoding="utf-8",
    )
    before = _tree_snapshot(tmp_path)

    with pytest.raises(
        CommercialPreferenceError,
        match="baseline is not the authoritative neutral DEFAULT",
    ):
        coordinator.prepare_physical_try(_draft(), duration_seconds=15)

    assert _tree_snapshot(tmp_path) == before


def test_apply_is_transactional_idempotent_audited_and_runtime_authenticated(
    tmp_path,
):
    env = _write_environment(tmp_path)
    coordinator = _coordinator(env)
    preview = coordinator.preview(
        _proposal(),
        request_id="request_1",
        cabinet_id="cabinet_1",
    )

    result = coordinator.apply(
        preview["preview_id"],
        preview["preview_token"],
        preview["preview_digest"],
        preview["confirmation_token"],
        "apply_1",
        "cabinet_1",
    )

    assert result["status"] == "applied"
    assert result["readback_verified"] is True
    assert result["audit_log_written"] is True
    assert result["activation"] == preview["activation"]
    registry_path = tmp_path / "configs/ledblinky/commercial_preferences.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    assert registry["preferences"]["game:mslug"]["preference_id"] == "mslug_design"
    reviewed_registry = next(
        change
        for change in preview["changes"]
        if change["kind"] == "preference_registry"
    )
    assert reviewed_registry["after_sha256"] == hashlib.sha256(
        registry_path.read_bytes()
    ).hexdigest()
    animation = result["compiled_animation"]["filename"]
    assert (env["vendor_root"] / "lwa/ArcadeAssistant" / animation).is_file()
    assert "groupName=\"mslug\"" in (
        env["vendor_root"] / "LEDBlinkyControls.xml"
    ).read_text(encoding="utf-8")
    assert "RunGameStartCommand=ArcadeAssistantBlinkyRuntime.exe start" in (
        env["vendor_root"] / "Settings.ini"
    ).read_text(encoding="utf-8")
    journal = json.loads(
        (
            tmp_path / ".aa/state/led/commercial_preferences.journal.json"
        ).read_text(encoding="utf-8")
    )
    assert journal["events"][-1]["status"] == "committed"
    assert journal["events"][-1]["idempotency_key"] == "apply_1"
    assert journal["events"][-1]["preview_digest"] == preview["preview_digest"]
    assert journal["events"][-1]["activation"] == result["activation"]
    assert (
        tmp_path / ".aa/logs/audit/changes.jsonl"
    ).is_file()

    duplicate = coordinator.apply(
        preview["preview_id"],
        preview["preview_token"],
        preview["preview_digest"],
        preview["confirmation_token"],
        "apply_1",
        "cabinet_1",
    )
    assert duplicate["status"] == "already_applied"
    assert duplicate["application_id"] == result["application_id"]
    assert duplicate["activation"] == result["activation"]
    assert duplicate["compiled_animation"] == result["compiled_animation"]
    assert duplicate["activation_receipt"] is None
    with pytest.raises(CommercialPreferenceError, match="retry token"):
        coordinator.apply(
            preview["preview_id"],
            "wrong",
            preview["preview_digest"],
            preview["confirmation_token"],
            "apply_1",
            "cabinet_1",
        )
    restarted_apply = CommercialPreferenceCoordinator(
        env["root"],
        vendor_root=env["vendor_root"],
    ).apply(
        preview["preview_id"],
        preview["preview_token"],
        preview["preview_digest"],
        preview["confirmation_token"],
        "apply_1",
        "cabinet_1",
    )
    assert restarted_apply["status"] == "already_applied"
    assert restarted_apply["activation"] == result["activation"]
    assert restarted_apply["compiled_animation"] == result["compiled_animation"]
    assert restarted_apply["activation_receipt"] is None

    with pytest.raises(
        CommercialPreferenceError,
        match="final stage",
    ):
        coordinator.record_activation_stage(
            application_id=result["application_id"],
            activation=result["activation"],
            stage="static",
            canonical_process_ids=[1234],
            complete=True,
        )
    restart_receipt = coordinator.record_activation_stage(
        application_id=result["application_id"],
        activation=result["activation"],
        stage="restart",
        canonical_process_ids=[1234],
        complete=False,
        reset=True,
    )
    assert restart_receipt["completed_stages"] == ["restart"]
    static_receipt = coordinator.record_activation_stage(
        application_id=result["application_id"],
        activation=result["activation"],
        stage="static",
        canonical_process_ids=[1234],
        complete=False,
    )
    assert static_receipt["completed_stages"] == ["restart", "static"]
    completed_receipt = coordinator.record_activation_stage(
        application_id=result["application_id"],
        activation=result["activation"],
        stage="effect",
        canonical_process_ids=[1234],
        complete=True,
    )
    assert completed_receipt["complete"] is True
    assert completed_receipt["completed_stages"] == [
        "restart",
        "static",
        "effect",
    ]

    completed_retry = coordinator.apply(
        preview["preview_id"],
        preview["preview_token"],
        preview["preview_digest"],
        preview["confirmation_token"],
        "apply_1",
        "cabinet_1",
    )
    assert completed_retry["activation_receipt"] == completed_receipt
    reloaded_retry = CommercialPreferenceCoordinator(
        env["root"],
        vendor_root=env["vendor_root"],
    ).apply(
        preview["preview_id"],
        preview["preview_token"],
        preview["preview_digest"],
        preview["confirmation_token"],
        "apply_1",
        "cabinet_1",
    )
    assert reloaded_retry["activation_receipt"] == completed_receipt

    replacement_receipt = coordinator.record_activation_stage(
        application_id=result["application_id"],
        activation=result["activation"],
        stage="restart",
        canonical_process_ids=[4321],
        complete=False,
        reset=True,
    )
    assert replacement_receipt["canonical_process_ids"] == [4321]
    assert replacement_receipt["completed_stages"] == ["restart"]
    assert replacement_receipt["complete"] is False

    runtime = coordinator.runtime_game_start(
        "mslug",
        "MAME",
        RUNTIME_TOKEN,
    )
    assert runtime["status"] == "resolved"
    assert runtime["preference_id"] == "mslug_design"
    assert runtime["animation_filename"] == animation
    assert runtime["animation_relative_path"] == f"lwa/ArcadeAssistant/{animation}"
    assert (
        runtime["animation_sha256"]
        == result["compiled_animation"]["sha256"]
    )
    runtime_state_path = (
        tmp_path / ".aa/state/led/commercial_runtime.json"
    )
    assert not runtime_state_path.exists()
    resolved = coordinator.resolve_activation_animation(
        result["activation"]
    )
    assert resolved == {
        "filename": animation,
        "relative_path": f"lwa/ArcadeAssistant/{animation}",
        "sha256": result["compiled_animation"]["sha256"],
    }
    coordinator.mark_runtime_animation_owned(
        resolved["relative_path"],
        resolved["sha256"],
    )
    assert json.loads(runtime_state_path.read_text(encoding="utf-8"))[
        "active_animation"
    ] == resolved
    runtime_quit_coordinator = CommercialPreferenceCoordinator(
        env["root"],
        vendor_root=env["vendor_root"],
    )
    assert runtime_quit_coordinator.runtime_game_quit(RUNTIME_TOKEN)[
        "hardware_action"
    ] == "stop_managed_preference"
    assert runtime_quit_coordinator.runtime_game_quit(RUNTIME_TOKEN)[
        "hardware_action"
    ] is None
    with pytest.raises(CommercialPreferenceError, match="token does not match"):
        coordinator.runtime_game_start("mslug", "neo_geo", "wrong")
    listed = coordinator.list_preferences()
    assert listed["active_preference_id"] == "mslug_design"
    assert isinstance(listed["preferences"], list)
    assert listed["preferences"][0]["preference_id"] == "mslug_design"
    assert "compiled_animation" not in listed["preferences"][0]
    assert "runtime_auth_digest" not in listed["preferences"][0]

    (env["vendor_root"] / "lwa/ArcadeAssistant" / animation).write_text(
        "tampered",
        encoding="utf-8",
    )
    with pytest.raises(
        CommercialPreferenceError,
        match="failed readback verification",
    ):
        coordinator.runtime_game_start("mslug", "MAME", RUNTIME_TOKEN)


def test_static_preference_resolves_without_a_hardware_play_action(tmp_path):
    env = _write_environment(tmp_path)
    coordinator = _coordinator(env)
    effect_preview = coordinator.preview(
        _proposal(),
        request_id="request_effect",
        cabinet_id="cabinet_1",
    )
    coordinator.apply(
        effect_preview["preview_id"],
        effect_preview["preview_token"],
        effect_preview["preview_digest"],
        effect_preview["confirmation_token"],
        "apply_effect",
        "cabinet_1",
    )
    assert "UseRunExternalApps=1" in (
        env["vendor_root"] / "Settings.ini"
    ).read_text(encoding="utf-8")

    proposal = _proposal()
    proposal["draft"]["effect_assignments"] = []
    proposal["draft_digest"] = hashlib.sha256(
        json.dumps(
            proposal["draft"],
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    preview = coordinator.preview(
        proposal,
        request_id="request_static",
        cabinet_id="cabinet_1",
    )
    coordinator.apply(
        preview["preview_id"],
        preview["preview_token"],
        preview["preview_digest"],
        preview["confirmation_token"],
        "apply_static",
        "cabinet_1",
    )
    restored_settings = (env["vendor_root"] / "Settings.ini").read_text(
        encoding="utf-8"
    )
    assert "UseRunExternalApps=0" in restored_settings
    assert "RunGameStartCommand=\n" in restored_settings
    assert "RunGameQuitCommand=\n" in restored_settings

    runtime = coordinator.runtime_game_start(
        "mslug",
        "MAME",
        RUNTIME_TOKEN,
    )
    assert runtime["status"] == "resolved"
    assert runtime["animation_filename"] is None
    assert runtime["animation_relative_path"] is None
    assert runtime["animation_sha256"] is None
    assert runtime["hardware_action"] is None
    assert coordinator.runtime_game_quit(RUNTIME_TOKEN)[
        "hardware_action"
    ] is None


def test_generated_runtime_token_commits_only_digest_and_survives_restart(tmp_path):
    env = _write_environment(tmp_path)
    resolver = lambda scope: [
        {"lane": "MAME", "rom": "mslug", "title": "Metal Slug"}
    ]
    coordinator = CommercialPreferenceCoordinator(
        env["root"],
        vendor_root=env["vendor_root"],
        now=lambda: FIXED_NOW,
        token_factory=_tokens(),
        publication_target_resolver=resolver,
        managed_run_commands={
            "UseRunExternalApps": "1",
            "RunGameStartCommand": (
                "http://127.0.0.1/runtime/start?token={runtime_token}"
            ),
            "RunGameQuitCommand": (
                "http://127.0.0.1/runtime/quit?token={runtime_token}"
            ),
        },
    )
    preview = coordinator.preview(
        _proposal(),
        request_id="request_1",
        cabinet_id="cabinet_1",
    )
    # token_1 is the generated runtime credential; it is deliberately absent
    # from the renderer-facing preview payload.
    assert "token_1" not in json.dumps(preview)
    coordinator.apply(
        preview["preview_id"],
        preview["preview_token"],
        preview["preview_digest"],
        preview["confirmation_token"],
        "apply_1",
        "cabinet_1",
    )

    settings = (env["vendor_root"] / "Settings.ini").read_text(encoding="utf-8")
    assert "token=token_1" in settings
    registry_text = (
        tmp_path / "configs/ledblinky/commercial_preferences.json"
    ).read_text(encoding="utf-8")
    assert "token_1" not in registry_text
    assert hashlib.sha256(b"token_1").hexdigest() in registry_text

    restarted = CommercialPreferenceCoordinator(
        env["root"],
        vendor_root=env["vendor_root"],
    )
    resolved = restarted.runtime_game_start("mslug", "MAME", "token_1")
    assert resolved["status"] == "resolved"
    assert resolved["preference_id"] == "mslug_design"


def test_apply_rejects_stale_sources_and_bad_confirmation_without_vendor_writes(
    tmp_path,
):
    env = _write_environment(tmp_path)
    coordinator = _coordinator(env)
    preview = coordinator.preview(
        _proposal(),
        request_id="request_1",
        cabinet_id="cabinet_1",
    )
    vendor_before = _tree_snapshot(env["vendor_root"])

    with pytest.raises(CommercialPreferenceError, match="confirmation token"):
        coordinator.apply(
            preview["preview_id"],
            preview["preview_token"],
            preview["preview_digest"],
            "wrong",
            "apply_1",
            "cabinet_1",
        )
    assert _tree_snapshot(env["vendor_root"]) == vendor_before

    (env["vendor_root"] / "lwa/3forsweep.lwax").write_text(
        _template("changed"),
        encoding="utf-8",
    )
    changed_snapshot = _tree_snapshot(env["vendor_root"])
    with pytest.raises(CommercialPreferenceError, match="source changed"):
        coordinator.apply(
            preview["preview_id"],
            preview["preview_token"],
            preview["preview_digest"],
            preview["confirmation_token"],
            "apply_2",
            "cabinet_1",
        )
    assert _tree_snapshot(env["vendor_root"]) == changed_snapshot


def test_transaction_failure_rolls_back_every_managed_target(tmp_path, monkeypatch):
    env = _write_environment(tmp_path)
    coordinator = _coordinator(env)
    preview = coordinator.preview(
        _proposal(),
        request_id="request_1",
        cabinet_id="cabinet_1",
    )
    controls_before = (env["vendor_root"] / "LEDBlinkyControls.xml").read_bytes()
    settings_before = (env["vendor_root"] / "Settings.ini").read_bytes()

    def fail_audit(*args, **kwargs):
        raise OSError("audit unavailable")

    monkeypatch.setattr(
        "backend.services.led_transaction.audit_log.append_strict",
        fail_audit,
    )
    with pytest.raises(CommercialPreferenceError, match="rolled back"):
        coordinator.apply(
            preview["preview_id"],
            preview["preview_token"],
            preview["preview_digest"],
            preview["confirmation_token"],
            "apply_1",
            "cabinet_1",
        )

    assert (env["vendor_root"] / "LEDBlinkyControls.xml").read_bytes() == controls_before
    assert (env["vendor_root"] / "Settings.ini").read_bytes() == settings_before
    assert not (tmp_path / "configs/ledblinky/commercial_preferences.json").exists()
    assert not (
        tmp_path / ".aa/state/led/commercial_preferences.journal.json"
    ).exists()
    assert not list((env["vendor_root"] / "lwa").glob("ArcadeAssistant/*.lwax"))
