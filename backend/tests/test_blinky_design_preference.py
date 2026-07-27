from copy import deepcopy

import pytest

from backend.services import blinky_chat_service
from backend.services.blinky_constitution import (
    BLINKY_CAPABILITY_REGISTRY,
    BlinkyCapabilityFault,
    enforce_capability_action,
)

_UTILITY_CONTROL_IDS = ("mouse.left", "mouse.right", "aux.1", "aux.2")


class _FakeAIClient:
    cabinet_id = "cabinet-test"

    def __init__(self, result):
        self.result = result
        self.calls = []

    def call_ai(self, **kwargs):
        self.calls.append(kwargs)
        return self.result


def _control_ids(player_count=2, layout_id="cabinet_controls_v1"):
    player_controls = [
        f"p{player}.{suffix}"
        for player in range(1, player_count + 1)
        for suffix in (
            [
                *(f"button{button}" for button in range(1, 9)),
                "start",
                "coin",
            ]
            if player <= 2
            else [
                *(f"button{button}" for button in range(1, 5)),
                "start",
                "coin",
            ]
        )
    ]
    return (
        [*player_controls, *_UTILITY_CONTROL_IDS]
        if layout_id in {"cabinet_controls_v2", "cabinet_controls_v3"}
        else player_controls
    )


def _draft(
    player_count=2,
    layout_id="cabinet_controls_v1",
    effect_assignments=None,
):
    controls = []
    for index, control_id in enumerate(_control_ids(player_count, layout_id)):
        is_utility = control_id in _UTILITY_CONTROL_IDS
        player = None if is_utility else int(control_id[1])
        button_suffix = control_id.rsplit(".", 1)[1]
        physical_button = (
            int(button_suffix.removeprefix("button"))
            if not is_utility and button_suffix.startswith("button")
            else None
        )
        controls.append(
            {
                "control_id": control_id,
                "player": player,
                "kind": "utility" if is_utility else "button",
                "physical_button": physical_button,
                "legend_label": f"Frontend label for {control_id}",
                "color": "#00E5FF" if index == 0 else "#9333EA",
            }
        )
    draft = {
        "draft_id": "draft-test-001",
        "layout_id": layout_id,
        "player_count": player_count,
        "players": list(range(1, player_count + 1)),
        "controls": controls,
    }
    if layout_id == "cabinet_controls_v3":
        draft["effect_assignments"] = list(effect_assignments or [])
    return draft


def _extra_context(draft=None):
    return {
        "tier2": {
            "panelState": {
                "designDraft": _draft() if draft is None else draft,
            }
        }
    }


def _visualizer_state(*, mode="design", draft=None):
    active_preference = None
    if mode in {"proposed-design", "saved-design"}:
        active_preference = {
            "status": "proposed" if mode == "proposed-design" else "saved",
            "preference_id": "design_game_game_metal_slug",
            "scope": {
                "kind": "game",
                "id": "game-metal-slug",
                "label": "Metal Slug: Super Vehicle-001",
            },
        }
    return {
        "schema_version": 1,
        "mode": mode,
        "selected_color": "#00E5FF" if mode == "design" else None,
        "painted_control_ids": ["p1.button1"] if mode == "design" else [],
        "visible_draft": _draft() if draft is None else draft,
        "active_preference": active_preference,
    }


def _controls_mapping(player_count=2):
    mappings = {}
    for index, control_id in enumerate(_control_ids(player_count), start=1):
        mappings[control_id] = {
            "pin": index,
            "type": "button",
            "label": (
                "P1 Button 1 Custom"
                if control_id == "p1.button1"
                else control_id.replace(".", " ").title()
            ),
        }
    return {"mappings": mappings}


def _led_channels_mapping():
    channels = {}
    channel = 1
    for control_id in _UTILITY_CONTROL_IDS:
        for component in ("red", "green", "blue"):
            channels[f"{control_id}.{component}"] = {
                "device_id": "ledwiz-test",
                "channel": channel,
            }
            channel += 1
    return {"channels": channels}


def _catalog():
    return [
        {
            "id": "game-metal-slug",
            "title": "Metal Slug: Super Vehicle-001",
            "platform": "Arcade MAME",
        },
        {
            "id": "game-metal-slug-2",
            "title": "Metal Slug 2: Super Vehicle-001/II",
            "platform": "Arcade MAME",
        },
        {
            "id": "game-pac-man",
            "title": "Pac-Man",
            "platform": "Arcade MAME",
        },
    ]


def _chat(
    monkeypatch,
    *,
    message,
    extra_context=None,
    controls_mapping=None,
    led_channels_mapping=None,
    catalog=None,
    provider_result=None,
):
    client = _FakeAIClient(provider_result or {"text": "No action."})
    monkeypatch.setattr(blinky_chat_service, "SecureAIClient", lambda: client)
    monkeypatch.setattr(
        blinky_chat_service,
        "route_for_text",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        blinky_chat_service,
        "detect_direct_template",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        blinky_chat_service,
        "_build_system_prompt",
        lambda **kwargs: "blinky prompt",
    )
    response = blinky_chat_service.chat_with_blinky(
        message=message,
        history=[],
        cabinet_id="cabinet-test",
        extra_context=_extra_context() if extra_context is None else extra_context,
        layout_controls_mapping=(
            _controls_mapping() if controls_mapping is None else controls_mapping
        ),
        design_led_channels_mapping=(
            _led_channels_mapping()
            if led_channels_mapping is None
            else led_channels_mapping
        ),
        launchbox_catalog=_catalog() if catalog is None else catalog,
    )
    return response, client


def test_design_preference_capability_is_registered_as_preview_then_confirm():
    capability = BLINKY_CAPABILITY_REGISTRY["led.design.preference.apply"]

    assert capability["access"] == "writable"
    assert capability["routeOwner"] == "blinky_panel"
    assert capability["safetyStatus"] == "preview_then_chat_confirm"
    assert set(capability["actions"]) == {"preview", "apply"}
    with pytest.raises(BlinkyCapabilityFault):
        enforce_capability_action(
            capability_id="led.design.preference.apply",
            action="delete",
            mode="chat",
            session_audience="customer",
            confirmed=True,
        )


def test_commercial_design_capability_is_distinct_and_confirmed():
    capability = BLINKY_CAPABILITY_REGISTRY["led.design.commercial.publish"]

    assert capability["access"] == "writable"
    assert capability["routeOwner"] == "led_router"
    assert capability["safetyStatus"] == "durable_preview_then_explicit_confirm"
    assert capability["actions"]["apply"]["requiresConfirmation"] is True
    with pytest.raises(BlinkyCapabilityFault):
        enforce_capability_action(
            capability_id="led.design.commercial.publish",
            action="apply",
            mode="voice",
            session_audience="customer",
            confirmed=False,
        )


def test_exact_game_request_copies_frozen_draft_without_calling_provider(monkeypatch):
    source_draft = _draft()

    response, client = _chat(
        monkeypatch,
        message="Use this layout for Metal Slug.",
        extra_context=_extra_context(source_draft),
    )

    assert client.calls == []
    assert "action_error" not in response
    action = response["action_request"]
    assert action["capability_id"] == "led.design.commercial.publish"
    assert action["phase"] == "preview"
    assert action["title"] == (
        "Preview commercial LEDBlinky design for Metal Slug: Super Vehicle-001"
    )
    proposal = action["payload"]["design_proposal"]
    assert action["payload"]["operation"] == "publish_design_commercial"
    assert proposal["schema_version"] == 2
    assert len(proposal["draft_digest"]) == 64
    assert proposal["preference_id"] == "design_game_game_metal_slug"
    assert proposal["scope"] == {
        "kind": "game",
        "id": "game-metal-slug",
        "label": "Metal Slug: Super Vehicle-001",
    }
    assert proposal["draft"]["draft_id"] == source_draft["draft_id"]
    assert proposal["draft"]["controls"][0]["color"] == source_draft["controls"][0]["color"]
    assert proposal["draft"]["controls"][0]["legend_label"] == "P1 Button 1 Custom"
    assert source_draft["controls"][0]["legend_label"] == "Frontend label for p1.button1"


def test_exact_neo_geo_platform_request_uses_established_virtual_scope(monkeypatch):
    for message in (
        "Apply this to all Neo Geo games.",
        "Use this layout for all Neo Geo games.",
    ):
        response, client = _chat(
            monkeypatch,
            message=message,
        )

        assert client.calls == []
        proposal = response["action_request"]["payload"]["design_proposal"]
        assert proposal["preference_id"] == "design_family_neo_geo"
        assert proposal["scope"] == {
            "kind": "family",
            "id": "neo_geo",
            "label": "Neo Geo games",
        }


def test_v3_effect_draft_is_grounded_and_published_without_provider(monkeypatch):
    top_row = [
        f"p{player}.button{button}"
        for player in (1, 2)
        for button in (1, 2, 3, 7)
    ]
    draft = _draft(
        layout_id="cabinet_controls_v3",
        effect_assignments=[
            {
                "assignment_id": "effect-top-row",
                "effect_id": "knight_rider",
                "target_id": "top_row",
                "control_ids": top_row,
            }
        ],
    )

    response, client = _chat(
        monkeypatch,
        message="Use this design for Metal Slug.",
        extra_context=_extra_context(draft),
    )

    assert client.calls == []
    proposal = response["action_request"]["payload"]["design_proposal"]
    assert proposal["draft"]["effect_assignments"][0] == draft["effect_assignments"][0]
    assert len(proposal["draft_digest"]) == 64


def test_global_design_scope_does_not_require_launchbox_catalog(monkeypatch):
    response, client = _chat(
        monkeypatch,
        message="Use this design as the cabinet default.",
        catalog=[],
    )

    assert client.calls == []
    proposal = response["action_request"]["payload"]["design_proposal"]
    assert proposal["scope"] == {
        "kind": "global",
        "id": "cabinet_default",
        "label": "Cabinet default",
    }


def test_v3_effect_assignment_target_mismatch_fails_closed(monkeypatch):
    draft = _draft(
        layout_id="cabinet_controls_v3",
        effect_assignments=[
            {
                "assignment_id": "bad-top-row",
                "effect_id": "knight_rider",
                "target_id": "top_row",
                "control_ids": ["p1.button4"],
            }
        ],
    )

    response, client = _chat(
        monkeypatch,
        message="Use this design for Metal Slug.",
        extra_context=_extra_context(draft),
    )

    assert client.calls == []
    assert response["action_error"]["code"] == "design_draft_invalid"
    assert "canonical order/subset" in response["action_error"]["message"]


def test_four_player_frozen_draft_remains_complete(monkeypatch):
    draft = _draft(4)

    response, client = _chat(
        monkeypatch,
        message="Use this design for Pac-Man.",
        extra_context=_extra_context(draft),
        controls_mapping=_controls_mapping(4),
    )

    assert client.calls == []
    proposal_draft = response["action_request"]["payload"]["design_proposal"]["draft"]
    assert proposal_draft["player_count"] == 4
    assert proposal_draft["players"] == [1, 2, 3, 4]
    assert len(proposal_draft["controls"]) == 32


@pytest.mark.parametrize(("player_count", "expected_count"), [(2, 24), (4, 36)])
def test_v2_frozen_draft_includes_grounded_top_panel_utilities(
    monkeypatch,
    player_count,
    expected_count,
):
    draft = _draft(player_count, "cabinet_controls_v2")

    response, client = _chat(
        monkeypatch,
        message="Use this design for Pac-Man.",
        extra_context=_extra_context(draft),
        controls_mapping=_controls_mapping(player_count),
    )

    assert client.calls == []
    assert "action_error" not in response
    proposal_draft = response["action_request"]["payload"]["design_proposal"]["draft"]
    assert proposal_draft["layout_id"] == "cabinet_controls_v2"
    assert len(proposal_draft["controls"]) == expected_count
    utilities = {
        control["control_id"]: control
        for control in proposal_draft["controls"]
        if control["kind"] == "utility"
    }
    assert list(utilities) == list(_UTILITY_CONTROL_IDS)
    assert {
        control_id: utility["legend_label"]
        for control_id, utility in utilities.items()
    } == {
        "mouse.left": "Mouse Left",
        "mouse.right": "Mouse Right",
        "aux.1": "Auxiliary 1",
        "aux.2": "Auxiliary 2",
    }
    assert all(
        utility["player"] is None and utility["physical_button"] is None
        for utility in utilities.values()
    )
    assert all(
        "device_id" not in utility and "channel" not in utility
        for utility in utilities.values()
    )


def test_legacy_v1_draft_does_not_require_top_panel_led_bindings(monkeypatch):
    response, client = _chat(
        monkeypatch,
        message="Use this layout for Metal Slug.",
        led_channels_mapping={"status_error": "utility bindings unavailable"},
    )

    assert client.calls == []
    assert "action_error" not in response
    draft = response["action_request"]["payload"]["design_proposal"]["draft"]
    assert draft["layout_id"] == "cabinet_controls_v1"
    assert len(draft["controls"]) == 20


@pytest.mark.parametrize(
    "mutate",
    [
        lambda draft: next(
            control
            for control in draft["controls"]
            if control["control_id"] == "mouse.left"
        ).update({"kind": "button"}),
        lambda draft: next(
            control
            for control in draft["controls"]
            if control["control_id"] == "mouse.left"
        ).update({"player": 1}),
        lambda draft: next(
            control
            for control in draft["controls"]
            if control["control_id"] == "mouse.left"
        ).update({"physical_button": 1}),
        lambda draft: draft["controls"].pop(),
        lambda draft: next(
            control
            for control in draft["controls"]
            if control["control_id"] == "aux.2"
        ).update({"control_id": "aux.3"}),
    ],
)
def test_malformed_v2_utility_controls_fail_closed(monkeypatch, mutate):
    draft = _draft(2, "cabinet_controls_v2")
    mutate(draft)

    response, client = _chat(
        monkeypatch,
        message="Use this layout for Metal Slug.",
        extra_context=_extra_context(draft),
    )

    assert client.calls == []
    assert "action_request" not in response
    assert response["action_error"]["code"] == "design_draft_invalid"


def _duplicate_utility_endpoint(mapping):
    mapping["channels"]["mouse.left.green"] = deepcopy(
        mapping["channels"]["mouse.left.red"]
    )
    return mapping


def _alias_utility_triplet(mapping):
    for component in ("red", "green", "blue"):
        mapping["channels"][f"mouse.right.{component}"] = deepcopy(
            mapping["channels"][f"mouse.left.{component}"]
        )
    return mapping


def _malformed_utility_endpoint(mapping):
    mapping["channels"]["aux.2.blue"]["channel"] = "12"
    return mapping


def _missing_utility_endpoint(mapping):
    mapping["channels"].pop("mouse.right.green")
    return mapping


@pytest.mark.parametrize(
    ("led_channels_mapping", "expected_code"),
    [
        (
            {"status_error": "led_channels.json missing"},
            "design_utility_channels_unavailable",
        ),
        ({"channels": {}}, "design_utility_channels_unresolved"),
        (
            _missing_utility_endpoint(_led_channels_mapping()),
            "design_utility_channels_unresolved",
        ),
        (
            _malformed_utility_endpoint(_led_channels_mapping()),
            "design_utility_channels_unresolved",
        ),
        (
            _duplicate_utility_endpoint(_led_channels_mapping()),
            "design_utility_channels_unresolved",
        ),
        (
            _alias_utility_triplet(_led_channels_mapping()),
            "design_utility_channels_unresolved",
        ),
    ],
)
def test_v2_design_proposal_requires_complete_distinct_utility_rgb_triplets(
    monkeypatch,
    led_channels_mapping,
    expected_code,
):
    response, client = _chat(
        monkeypatch,
        message="Use this layout for Metal Slug.",
        extra_context=_extra_context(_draft(2, "cabinet_controls_v2")),
        led_channels_mapping=led_channels_mapping,
    )

    assert client.calls == []
    assert "action_request" not in response
    assert response["action_error"]["code"] == expected_code


@pytest.mark.parametrize(
    "mutate",
    [
        lambda draft: draft.update({"unexpected": True}),
        lambda draft: draft["controls"].append(deepcopy(draft["controls"][0])),
        lambda draft: draft["controls"][0].update({"color": "red"}),
        lambda draft: draft["controls"][0].update({"physical_button": 8}),
        lambda draft: draft["controls"][0].update({"unexpected": True}),
        lambda draft: draft["controls"].pop(),
        lambda draft: draft.update({"players": [1, 3]}),
    ],
)
def test_malformed_frozen_design_drafts_fail_closed(monkeypatch, mutate):
    draft = _draft()
    mutate(draft)

    response, client = _chat(
        monkeypatch,
        message="Use this layout for Metal Slug.",
        extra_context=_extra_context(draft),
    )

    assert client.calls == []
    assert "action_request" not in response
    assert response["action_error"]["code"] == "design_draft_invalid"


def test_missing_frozen_design_draft_fails_closed(monkeypatch):
    response, client = _chat(
        monkeypatch,
        message="Use this layout for Metal Slug.",
        extra_context={"tier2": {"panelState": {}}},
    )

    assert client.calls == []
    assert "action_request" not in response
    assert response["action_error"]["code"] == "design_draft_missing"


@pytest.mark.parametrize(
    ("controls_mapping", "expected_code"),
    [
        ({"status_error": "controls.json missing"}, "design_legend_unavailable"),
        ({"mappings": {}}, "design_legend_unresolved"),
    ],
)
def test_missing_or_unresolved_cabinet_legend_fails_closed(
    monkeypatch,
    controls_mapping,
    expected_code,
):
    response, client = _chat(
        monkeypatch,
        message="Use this layout for Metal Slug.",
        controls_mapping=controls_mapping,
    )

    assert client.calls == []
    assert "action_request" not in response
    assert response["action_error"]["code"] == expected_code


def test_ambiguous_game_target_fails_closed(monkeypatch):
    catalog = [
        *_catalog(),
        {
            "id": "another-metal-slug",
            "title": "Metal Slug: Alternate Edition",
            "platform": "Another Platform",
        },
    ]

    response, client = _chat(
        monkeypatch,
        message="Use this layout for Metal Slug.",
        catalog=catalog,
    )

    assert client.calls == []
    assert "action_request" not in response
    assert response["action_error"]["code"] == "design_target_ambiguous"


def test_provider_tool_can_name_scope_but_cannot_reconstruct_draft(monkeypatch):
    provider_result = {
        "provider": "anthropic",
        "model": "test-model",
        "content": [
            {
                "type": "tool_use",
                "name": "propose_blinky_preview",
                "input": {
                    "capability_id": "led.design.preference.apply",
                    "phase": "preview",
                    "title": "Associate prepared design",
                    "payload": {
                        "draft_id": "draft-test-001",
                        "target_query": "Metal Slug",
                    },
                },
            }
        ],
    }

    response, client = _chat(
        monkeypatch,
        message="Associate the prepared cabinet look with Metal Slug.",
        provider_result=provider_result,
    )

    assert len(client.calls) == 1
    assert "action_error" not in response
    proposal = response["action_request"]["payload"]["design_proposal"]
    assert proposal["scope"]["id"] == "game-metal-slug"
    assert len(proposal["draft"]["controls"]) == 20
    assert proposal["draft"]["controls"][0]["color"] == "#00E5FF"


@pytest.mark.parametrize(
    ("payload_update", "expected_code"),
    [
        ({"draft_id": "different-draft"}, "design_draft_id_mismatch"),
        ({"target_query": "Pac-Man"}, "design_target_mismatch"),
        ({"controls": []}, "invalid_preview_payload"),
    ],
)
def test_provider_design_proposals_fail_closed_on_untrusted_fields(
    monkeypatch,
    payload_update,
    expected_code,
):
    payload = {
        "draft_id": "draft-test-001",
        "target_query": "Metal Slug",
    }
    payload.update(payload_update)
    provider_result = {
        "content": [
            {
                "type": "tool_use",
                "name": "propose_blinky_preview",
                "input": {
                    "capability_id": "led.design.preference.apply",
                    "phase": "preview",
                    "title": "Associate prepared design",
                    "payload": payload,
                },
            }
        ]
    }

    response, _client = _chat(
        monkeypatch,
        message="Associate the prepared cabinet look with Metal Slug.",
        provider_result=provider_result,
    )

    assert "action_request" not in response
    assert response["action_error"]["code"] == expected_code


def test_catalog_unavailable_fails_closed(monkeypatch):
    response, client = _chat(
        monkeypatch,
        message="Use this layout for Metal Slug.",
        catalog=[],
    )

    assert client.calls == []
    assert "action_request" not in response
    assert response["action_error"]["code"] == "design_catalog_unavailable"


def test_visualizer_state_is_strict_grounded_and_receives_server_geometry():
    raw_state = _visualizer_state()
    raw_context = {
        "tier2": {
            "panelState": {
                "visualizerState": raw_state,
                "unrelated": "preserved",
            }
        }
    }

    sanitized = blinky_chat_service._sanitized_persona_context(
        raw_context,
        _controls_mapping(),
    )

    assert (
        raw_state["visible_draft"]["controls"][0]["legend_label"]
        == "Frontend label for p1.button1"
    )
    state = sanitized["tier2"]["panelState"]["visualizerState"]
    assert set(state) == {
        "schema_version",
        "mode",
        "selected_color",
        "painted_control_ids",
        "visible_draft",
        "active_preference",
        "saved_preferences",
        "canonical_geometry",
    }
    assert state["visible_draft"]["controls"][0]["legend_label"] == "P1 Button 1 Custom"
    assert state["canonical_geometry"] == {
        "layout_id": "cabinet_controls_v1",
        "players": [
            {
                "player": 1,
                "rows": [
                    [
                        "p1.button1",
                        "p1.button2",
                        "p1.button3",
                        "p1.button7",
                    ],
                    [
                        "p1.button4",
                        "p1.button5",
                        "p1.button6",
                        "p1.button8",
                    ],
                ],
                "utilities": ["p1.start", "p1.coin"],
            },
            {
                "player": 2,
                "rows": [
                    [
                        "p2.button1",
                        "p2.button2",
                        "p2.button3",
                        "p2.button7",
                    ],
                    [
                        "p2.button4",
                        "p2.button5",
                        "p2.button6",
                        "p2.button8",
                    ],
                ],
                "utilities": ["p2.start", "p2.coin"],
            },
        ],
    }
    assert sanitized["tier2"]["panelState"]["unrelated"] == "preserved"


@pytest.mark.parametrize(
    "mode",
    ["idle", "design", "preview-design", "proposed-design", "saved-design"],
)
def test_visualizer_state_accepts_each_v1_mode_with_exact_invariants(mode):
    normalized, error = blinky_chat_service._validated_visualizer_state(
        _visualizer_state(mode=mode),
        _controls_mapping(),
    )

    assert error is None
    assert normalized["mode"] == mode


def test_v2_preview_visualizer_state_exposes_top_panel_geometry():
    draft = _draft(4, "cabinet_controls_v2")
    normalized, error = blinky_chat_service._validated_visualizer_state(
        _visualizer_state(mode="preview-design", draft=draft),
        _controls_mapping(4),
        _led_channels_mapping(),
    )

    assert error is None
    assert normalized["mode"] == "preview-design"
    assert normalized["visible_draft"]["layout_id"] == "cabinet_controls_v2"
    assert len(normalized["visible_draft"]["controls"]) == 36
    assert normalized["canonical_geometry"]["layout_id"] == "cabinet_controls_v2"
    assert normalized["canonical_geometry"]["top_panel_utilities"] == list(
        _UTILITY_CONTROL_IDS
    )


def test_v2_visualizer_state_accepts_all_36_painted_controls():
    draft = _draft(4, "cabinet_controls_v2")
    state = _visualizer_state(mode="design", draft=draft)
    state["painted_control_ids"] = _control_ids(4, "cabinet_controls_v2")

    normalized, error = blinky_chat_service._validated_visualizer_state(
        state,
        _controls_mapping(4),
        _led_channels_mapping(),
    )

    assert error is None
    assert normalized["painted_control_ids"] == _control_ids(
        4,
        "cabinet_controls_v2",
    )


def test_v2_visualizer_state_fails_closed_on_incomplete_utility_bindings():
    normalized, error = blinky_chat_service._validated_visualizer_state(
        _visualizer_state(
            mode="preview-design",
            draft=_draft(2, "cabinet_controls_v2"),
        ),
        _controls_mapping(),
        {"channels": {}},
    )

    assert normalized is None
    assert "complete, distinct RGB bindings" in error


def test_four_player_visualizer_geometry_matches_original_p3_and_p4_rows():
    normalized, error = blinky_chat_service._validated_visualizer_state(
        _visualizer_state(mode="idle", draft=_draft(4)),
        _controls_mapping(4),
    )

    assert error is None
    assert normalized["canonical_geometry"]["players"][2:] == [
        {
            "player": 3,
            "rows": [
                ["p3.button1", "p3.button2"],
                ["p3.button3", "p3.button4"],
            ],
            "utilities": ["p3.start", "p3.coin"],
        },
        {
            "player": 4,
            "rows": [
                ["p4.button1", "p4.button2"],
                ["p4.button3", "p4.button4"],
            ],
            "utilities": ["p4.start", "p4.coin"],
        },
    ]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda state: state.update({"unexpected": True}),
        lambda state: state.pop("selected_color"),
        lambda state: state.update(
            {"mode": "idle", "selected_color": "#00E5FF"}
        ),
        lambda state: state.update(
            {"mode": "idle", "painted_control_ids": ["p1.button1"]}
        ),
        lambda state: state.update(
            {"painted_control_ids": ["p1.button1", "p1.button1"]}
        ),
        lambda state: state.update(
            {"painted_control_ids": ["p1.button9"]}
        ),
        lambda state: state.update(
            {
                "mode": "proposed-design",
                "selected_color": None,
                "painted_control_ids": [],
            }
        ),
        lambda state: state.update(
            {
                "mode": "saved-design",
                "selected_color": None,
                "painted_control_ids": [],
                "active_preference": {
                    "status": "proposed",
                    "preference_id": "design_game_game_metal_slug",
                    "scope": {
                        "kind": "game",
                        "id": "game-metal-slug",
                        "label": "Metal Slug",
                    },
                },
            }
        ),
    ],
)
def test_visualizer_state_extra_fields_and_mode_invariants_fail_closed(mutate):
    state = _visualizer_state()
    mutate(state)

    normalized, error = blinky_chat_service._validated_visualizer_state(
        state,
        _controls_mapping(),
    )

    assert normalized is None
    assert error


def test_invalid_or_ungrounded_visualizer_state_is_not_injected_into_context():
    invalid = _visualizer_state()
    invalid["unexpected"] = "do not expose"
    context = {
        "tier2": {
            "panelState": {
                "visualizerState": invalid,
            }
        }
    }

    sanitized_invalid = blinky_chat_service._sanitized_persona_context(
        context,
        _controls_mapping(),
    )
    sanitized_ungrounded = blinky_chat_service._sanitized_persona_context(
        {
            "tier2": {
                "panelState": {
                    "visualizerState": _visualizer_state(),
                }
            }
        },
        {"mappings": {}},
    )

    assert "visualizerState" not in sanitized_invalid["tier2"]["panelState"]
    assert "visualizerState" not in sanitized_ungrounded["tier2"]["panelState"]


def test_persona_context_drops_invalid_design_draft_and_regrounds_valid_draft():
    invalid_context = _extra_context({"unexpected": "raw model context"})
    sanitized_invalid = blinky_chat_service._sanitized_persona_context(
        invalid_context,
        _controls_mapping(),
    )
    valid_context = _extra_context(_draft())
    sanitized_valid = blinky_chat_service._sanitized_persona_context(
        valid_context,
        _controls_mapping(),
    )

    assert "designDraft" not in sanitized_invalid["tier2"]["panelState"]
    grounded = sanitized_valid["tier2"]["panelState"]["designDraft"]
    assert grounded["controls"][0]["legend_label"] == "P1 Button 1 Custom"
    assert valid_context["tier2"]["panelState"]["designDraft"]["controls"][0][
        "legend_label"
    ] == "Frontend label for p1.button1"


def test_visualizer_state_never_substitutes_for_design_draft(monkeypatch):
    extra_context = {
        "tier2": {
            "panelState": {
                "visualizerState": _visualizer_state(),
            }
        }
    }

    response, client = _chat(
        monkeypatch,
        message="Use this layout for Metal Slug.",
        extra_context=extra_context,
    )

    assert client.calls == []
    assert "action_request" not in response
    assert response["action_error"]["code"] == "design_draft_missing"


def test_provider_receives_only_grounded_visualizer_state(monkeypatch):
    client = _FakeAIClient({"text": "The current design is visible."})
    monkeypatch.setattr(blinky_chat_service, "SecureAIClient", lambda: client)
    monkeypatch.setattr(
        blinky_chat_service,
        "route_for_text",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        blinky_chat_service,
        "detect_direct_template",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        blinky_chat_service,
        "_load_prompt_variants",
        lambda: {"chat": "blinky prompt", "diagnosis": "blinky prompt"},
    )

    response = blinky_chat_service.chat_with_blinky(
        message="Describe what is visible right now.",
        history=[],
        cabinet_id="cabinet-test",
        extra_context={
            "tier2": {
                "panelState": {
                    "visualizerState": _visualizer_state(),
                }
            }
        },
        layout_controls_mapping=_controls_mapping(),
        launchbox_catalog=_catalog(),
    )

    assert response["reply"] == "The current design is visible."
    assert len(client.calls) == 1
    system_prompt = client.calls[0]["system"]
    assert "Frontend label for p1.button1" not in system_prompt
    assert "P1 Button 1 Custom" in system_prompt
    assert '"canonical_geometry"' in system_prompt
    assert '"p1.button7"' in system_prompt


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("What is the Neo Geo MVS A-D layout?", "A, B, C, and D"),
        ("What buttons does Metal Slug use?", "A shoot"),
        ("Explain the Capcom six-button layout.", "heavy punch"),
        ("What does a bare eight-button layout mean?", "buttons 1 through 8"),
    ],
)
def test_bounded_layout_shorthand_is_deterministic_and_read_only(
    monkeypatch,
    message,
    expected,
):
    response, client = _chat(monkeypatch, message=message)

    assert client.calls == []
    assert response["model"] == "blinky_layout_knowledge_v1"
    assert expected in response["reply"]
    assert "action_request" not in response
    assert "action_error" not in response


def test_direct_neo_geo_reply_reports_only_grounded_painted_state(monkeypatch):
    state = _visualizer_state()
    state["painted_control_ids"] = [
        "p1.button1",
        "p1.button2",
        "p1.button3",
        "p1.button4",
        "p1.button5",
    ]
    response, client = _chat(
        monkeypatch,
        message="What are the current Neo Geo four action buttons?",
        extra_context={
            "tier2": {
                "panelState": {
                    "visualizerState": state,
                }
            }
        },
    )

    assert client.calls == []
    assert response["model"] == "blinky_layout_knowledge_v1"
    assert "A, B, C, and D" in response["reply"]
    assert "design mode with 2 players" in response["reply"]
    assert "P1 Button 1 Custom (p1.button1) #00E5FF" in response["reply"]
    assert "Frontend label" not in response["reply"]
    assert "1 more painted control" in response["reply"]
    assert "P1 Button5" not in response["reply"]
    assert "action_request" not in response


@pytest.mark.parametrize(
    ("mode", "status"),
    [
        ("proposed-design", "proposed"),
        ("saved-design", "saved"),
    ],
)
def test_grounded_active_scope_contextualizes_four_action_shorthand(
    monkeypatch,
    mode,
    status,
):
    response, client = _chat(
        monkeypatch,
        message="What are the four action buttons?",
        extra_context={
            "tier2": {
                "panelState": {
                    "visualizerState": _visualizer_state(mode=mode),
                }
            }
        },
    )

    assert client.calls == []
    assert "A shoot" in response["reply"]
    assert f"{mode} mode with 2 players" in response["reply"]
    assert (
        f"{status} game scope \u201cMetal Slug: Super Vehicle-001\u201d"
        in response["reply"]
    )
    assert "20 visible controls are grounded to the cabinet legend" in response["reply"]
    assert "A, B, C, and D" not in response["reply"]
    assert "action_request" not in response


def test_grounded_neo_geo_scope_contextualizes_four_action_shorthand(monkeypatch):
    state = _visualizer_state(mode="proposed-design")
    state["active_preference"] = {
        "status": "proposed",
        "preference_id": "design_platform_neo_geo",
        "scope": {
            "kind": "platform",
            "id": "neo_geo",
            "label": "Neo Geo games",
        },
    }
    response, client = _chat(
        monkeypatch,
        message="What are the four action buttons?",
        extra_context={
            "tier2": {
                "panelState": {
                    "visualizerState": state,
                }
            }
        },
    )

    assert client.calls == []
    assert "A, B, C, and D" in response["reply"]
    assert "proposed platform scope \u201cNeo Geo games\u201d" in response["reply"]
    assert "A shoot" not in response["reply"]
    assert "action_request" not in response


def test_unscoped_four_action_shorthand_does_not_invent_family_mapping(monkeypatch):
    response, client = _chat(
        monkeypatch,
        message="What are the four action buttons?",
        extra_context={
            "tier2": {
                "panelState": {
                    "visualizerState": _visualizer_state(),
                }
            }
        },
    )

    assert client.calls == []
    assert "family-dependent" in response["reply"]
    assert "P1 Button 1 Custom (p1.button1) #00E5FF" in response["reply"]
    assert "A, B, C, and D" not in response["reply"]
    assert "action_request" not in response


def test_bare_six_button_shorthand_is_common_but_not_universal(monkeypatch):
    response, client = _chat(
        monkeypatch,
        message="What is the six button layout?",
    )

    assert client.calls == []
    assert "LP/MP/HP above LK/MK/HK" in response["reply"]
    assert "common, not universal" in response["reply"]
    assert "action_request" not in response
