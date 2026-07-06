# CanonicalGamepadMapping V1

## 1. Purpose

CanonicalGamepadMapping V1 is Console Wizard's neutral "map once" gamepad representation for future emulator adapters.

The mapping describes a selected handheld/gamepad profile in canonical, position-based control names such as `south`, `dpad_up`, and `left_stick_x`. Future adapter slices can translate this neutral shape into emulator-specific files after they have explicit authority to do so.

This document defines the data shape only. It does not introduce a normalizer, an API endpoint, adapter wiring, generate-configs wiring, or live-write behavior.

## 2. Ownership Boundary

CanonicalGamepadMapping belongs to Console Wizard's handheld/gamepad lane.

Chuck `controls.json` belongs to Controller Chuck's arcade/cabinet wiring lane.

The two lanes are intentionally separate:

- CanonicalGamepadMapping must not carry cabinet pins.
- CanonicalGamepadMapping must not read from or write to Chuck `config/mappings/controls.json`.
- Chuck mappings must not carry selected gamepad profile identity.
- Chuck mappings must not carry transport identity such as a browser Gamepad API name or USB VID/PID.
- A future emulator adapter may consume CanonicalGamepadMapping only after a later implementation slice explicitly grants that adapter authority.

The ownership boundary exists to prevent cabinet wiring truth and handheld/gamepad preference truth from being merged into one ambiguous source. Cabinet pin wiring and selected gamepad profile identity answer different questions and have different safety rules.

## 3. What This Is Not

CanonicalGamepadMapping V1 is not Chuck `controls.json`.

CanonicalGamepadMapping V1 is not the persistence replacement for `gamepad_preferences.json`.

CanonicalGamepadMapping V1 is not a live emulator config file.

CanonicalGamepadMapping V1 is not an adapter output.

CanonicalGamepadMapping V1 is not generate-configs input.

CanonicalGamepadMapping V1 is not live-write authority.

CanonicalGamepadMapping V1 must not contain emulator config paths, cabinet pins, generated emulator syntax, or instructions to write live emulator files.

## 4. Current Persistence Rule

`gamepad_preferences.json` remains the saved Wizard preference format for now.

CanonicalGamepadMapping V1 is a derived view. A future normalizer will read saved Wizard preferences and controller profile catalog data, then produce CanonicalGamepadMapping output.

Canonicalization must not rewrite `gamepad_preferences.json`. The future normalizer is a read-and-derive step only unless a later slice explicitly changes that rule.

For V1:

- Saved preferences remain the persistence source.
- Controller profile catalog entries remain profile metadata sources.
- CanonicalGamepadMapping output is derived and disposable.
- Derived canonical output must not be treated as proof that live emulator files may be written.

## 5. Human-Readable Design Rules

CanonicalGamepadMapping V1 must be readable by a future developer who has not seen the implementation history.

Use these rules for the schema, fixtures, and future implementations:

- Use plain, explicit names.
- Avoid clever abbreviations.
- Avoid over-compressed structures.
- Prefer stable, predictable field ordering.
- Keep safety fields with the data instead of relying on external tribal knowledge.
- Make ownership boundaries obvious in the document and in every fixture.
- Explain why important fields exist, not just what they contain.
- Make fixtures read like examples a human can audit, not dense machine dumps.
- Do not require implementation code to understand whether a fixture can write live emulator files.
- Repeat critical invariants near the data: no live-write authority, no generate-configs wiring, no adapter output, no Chuck mixing.

## 6. V1 Schema Example

This example shows the full V1 shape. It uses an APEX-compatible manual alias for the `8bitdo_ultimate` selected profile and the stable unknown USB identity shape.

```json
{
  "schema_version": "1.0.0",
  "mapping_kind": "wizard_gamepad",
  "live_write_authority": "none",
  "authoritative_for": [],
  "generated_at": "2026-05-16T00:00:00Z",
  "generated_by": "canonical_gamepad_mapping_v1_fixture",
  "source_preference_version": 2,
  "selected_profile": {
    "profile_id": "8bitdo_ultimate",
    "profile_name": "8BitDo Ultimate",
    "profile_manufacturer": "8BitDo",
    "profile_source": "user_selected",
    "profile_catalog_path": "backend/data/controller_profiles/8bitdo_ultimate.json"
  },
  "physical_alias": {
    "id": "apex",
    "label": "APEX compatible",
    "is_hardware_detected": false,
    "note": "Manual compatibility label; not VID/PID hardware detection."
  },
  "transport_identity": {
    "transport_name": "Xbox 360 Controller (XInput STANDARD GAMEPAD)",
    "transport_source": "browser_gamepad_api",
    "reported_layout": "xinput",
    "confidence": "medium",
    "notes": "XInput can report compatible controllers as Xbox controllers even when the selected physical profile is 8BitDo/APEX-style."
  },
  "usb_identity": {
    "vid": null,
    "pid": null,
    "vid_pid": null,
    "manufacturer": null,
    "product": null,
    "source": "unknown",
    "is_present": false
  },
  "players": [
    {
      "player_index": 1,
      "player_label": "Player 1",
      "mapping_source": "gamepad_preferences.mappings",
      "digital_controls": {
        "south": {
          "input_kind": "button",
          "button_index": 0,
          "source_label": "B",
          "canonical_position": "bottom face button"
        },
        "east": {
          "input_kind": "button",
          "button_index": 1,
          "source_label": "A",
          "canonical_position": "right face button"
        },
        "west": {
          "input_kind": "button",
          "button_index": 3,
          "source_label": "Y",
          "canonical_position": "left face button"
        },
        "north": {
          "input_kind": "button",
          "button_index": 2,
          "source_label": "X",
          "canonical_position": "top face button"
        },
        "left_shoulder": {
          "input_kind": "button",
          "button_index": 4,
          "source_label": "L1",
          "canonical_position": "left shoulder"
        },
        "right_shoulder": {
          "input_kind": "button",
          "button_index": 5,
          "source_label": "R1",
          "canonical_position": "right shoulder"
        },
        "left_trigger_digital": {
          "input_kind": "button",
          "button_index": 6,
          "source_label": "L2",
          "canonical_position": "left trigger digital press"
        },
        "right_trigger_digital": {
          "input_kind": "button",
          "button_index": 7,
          "source_label": "R2",
          "canonical_position": "right trigger digital press"
        },
        "select": {
          "input_kind": "button",
          "button_index": 8,
          "source_label": "Select",
          "canonical_position": "select or back"
        },
        "start": {
          "input_kind": "button",
          "button_index": 9,
          "source_label": "Start",
          "canonical_position": "start or menu"
        },
        "left_stick_press": {
          "input_kind": "button",
          "button_index": 10,
          "source_label": "L3",
          "canonical_position": "left stick press"
        },
        "right_stick_press": {
          "input_kind": "button",
          "button_index": 11,
          "source_label": "R3",
          "canonical_position": "right stick press"
        },
        "guide": {
          "input_kind": "button",
          "button_index": 12,
          "source_label": "Home",
          "canonical_position": "system guide or home"
        }
      },
      "dpad": {
        "dpad_up": {
          "input_kind": "hat",
          "hat_index": 0,
          "hat_direction": "up",
          "source_label": "D-Pad Up"
        },
        "dpad_down": {
          "input_kind": "hat",
          "hat_index": 0,
          "hat_direction": "down",
          "source_label": "D-Pad Down"
        },
        "dpad_left": {
          "input_kind": "hat",
          "hat_index": 0,
          "hat_direction": "left",
          "source_label": "D-Pad Left"
        },
        "dpad_right": {
          "input_kind": "hat",
          "hat_index": 0,
          "hat_direction": "right",
          "source_label": "D-Pad Right"
        }
      },
      "analog_controls": {
        "left_stick_x": {
          "input_kind": "axis",
          "axis_index": 0,
          "axis_range": [-1.0, 1.0],
          "positive_direction": "right",
          "deadzone": 0.15,
          "source_label": "Left Stick X"
        },
        "left_stick_y": {
          "input_kind": "axis",
          "axis_index": 1,
          "axis_range": [-1.0, 1.0],
          "positive_direction": "down",
          "deadzone": 0.15,
          "source_label": "Left Stick Y"
        },
        "right_stick_x": {
          "input_kind": "axis",
          "axis_index": 3,
          "axis_range": [-1.0, 1.0],
          "positive_direction": "right",
          "deadzone": 0.15,
          "source_label": "Right Stick X"
        },
        "right_stick_y": {
          "input_kind": "axis",
          "axis_index": 4,
          "axis_range": [-1.0, 1.0],
          "positive_direction": "down",
          "deadzone": 0.15,
          "source_label": "Right Stick Y"
        }
      },
      "triggers": {
        "left_trigger": {
          "input_kind": "axis",
          "axis_index": 2,
          "axis_range": [0.0, 1.0],
          "resting_value": 0.0,
          "deadzone": 0.0,
          "digital_fallback_control": "left_trigger_digital",
          "source_label": "Left Trigger"
        },
        "right_trigger": {
          "input_kind": "axis",
          "axis_index": 5,
          "axis_range": [0.0, 1.0],
          "resting_value": 0.0,
          "deadzone": 0.0,
          "digital_fallback_control": "right_trigger_digital",
          "source_label": "Right Trigger"
        }
      }
    }
  ],
  "calibration": {
    "source": "gamepad_preferences.calibration",
    "deadzone_source": "gamepad_preferences.deadzone",
    "default_deadzone": 0.15,
    "axis_ranges": {
      "left_stick_x": {
        "minimum": -1.0,
        "center": 0.0,
        "maximum": 1.0
      },
      "left_stick_y": {
        "minimum": -1.0,
        "center": 0.0,
        "maximum": 1.0
      },
      "right_stick_x": {
        "minimum": -1.0,
        "center": 0.0,
        "maximum": 1.0
      },
      "right_stick_y": {
        "minimum": -1.0,
        "center": 0.0,
        "maximum": 1.0
      }
    }
  },
  "compatibility": {
    "current_consumers": [],
    "allowed_future_consumers": [
      "console_wizard_emulator_adapters_after_explicit_wiring"
    ],
    "do_not_feed_into": [
      "generate_configs",
      "chuck_controls_json",
      "live_emulator_config_writers"
    ],
    "contains_emulator_paths": false,
    "contains_chuck_pins": false,
    "contains_emulator_output_syntax": false
  },
  "provenance": {
    "derived_from": [
      {
        "source_name": "gamepad_preferences.json",
        "source_role": "saved Wizard preference format",
        "access_mode": "read_only"
      },
      {
        "source_name": "backend/data/controller_profiles/8bitdo_ultimate.json",
        "source_role": "selected profile catalog data",
        "access_mode": "read_only"
      }
    ],
    "normalizer_status": "not_implemented_in_slice_1",
    "fixture_status": "documentation_example"
  },
  "safety": {
    "live_write_authority": "none",
    "current_consumers": [],
    "allowed_future_consumers": [
      "console_wizard_emulator_adapters_after_explicit_wiring"
    ],
    "do_not_feed_into": [
      "generate_configs",
      "chuck_controls_json",
      "live_emulator_config_writers"
    ],
    "no_live_emulator_write_authority": true,
    "no_chuck_write_authority": true,
    "is_generate_configs_input": false,
    "is_adapter_output": false,
    "can_rewrite_gamepad_preferences": false,
    "can_write_live_emulator_config": false,
    "can_write_chuck_controls_json": false,
    "contains_emulator_config_paths": false,
    "contains_chuck_control_pins": false,
    "chuck_mapping_mixed_into_gamepad_mapping": false,
    "notes": [
      "CanonicalGamepadMapping V1 is a derived view only.",
      "No live-write authority is granted by this data.",
      "No generate-configs wiring is granted by this data.",
      "No Chuck controls.json mixing is allowed."
    ]
  }
}
```

## 7. Field-by-Field Explanation

`schema_version`

Identifies this exact schema contract. Use `1.0.0` for V1 fixtures and future V1 normalizer output.

`mapping_kind`

States the domain of the mapping. V1 uses `wizard_gamepad` to make clear that this is Console Wizard gamepad data, not Chuck cabinet data and not emulator output.

`live_write_authority`

States whether this object grants authority to write live emulator config files. V1 must be `none`. This top-level field is intentionally easy to inspect before reading nested data.

`authoritative_for`

Lists live systems or downstream files for which this object is authoritative. V1 must be an empty array because CanonicalGamepadMapping is not wired into adapters, generate-configs, or live writes yet.

`generated_at`

Records when the derived view was produced. Fixtures may use stable example timestamps. Runtime output should use an ISO 8601 timestamp.

`generated_by`

Names the tool or fixture source that produced the object. This helps separate documentation examples from future normalizer output.

`source_preference_version`

Records the version of `gamepad_preferences.json` that the future normalizer read. This lets maintainers understand which preference schema was canonicalized without treating canonical output as the persistence source.

`selected_profile`

Describes the human-selected controller profile from the Wizard profile catalog. This is the profile the user intends to map as, such as `8bitdo_ultimate`.

`physical_alias`

Describes a manual compatible alias for the selected profile when one was chosen. For example, APEX is a manual compatible alias of `8bitdo_ultimate`. It is not detected hardware.

`transport_identity`

Describes how the controller transport reported itself to the system, browser, or detector. This may be an XInput name even when the selected physical profile is 8BitDo or APEX compatible.

`selected_profile` and `transport_identity` are siblings because they answer different questions:

- `selected_profile` answers "Which physical/profile layout did the user choose?"
- `transport_identity` answers "What did the operating system or browser say this connection is?"

Keeping them as siblings prevents XInput transport names from overwriting the user's selected profile identity.

`usb_identity`

Carries USB VID/PID identity when it is known. When unknown, it must use the stable null shape shown in section 11. Unknown USB identity is not an error and must not be promoted into hardware detection by guessing from profile aliases.

`players`

Contains one object per mapped player. Each player carries canonical control groups: `digital_controls`, `dpad`, `analog_controls`, and `triggers`.

`calibration`

Carries derived deadzone and range data from saved Wizard preferences. Calibration helps future adapters translate analog ranges later, but it does not authorize live writes.

`compatibility`

Names current and future consumption boundaries. In V1, `current_consumers` is empty. Future emulator adapters may consume this object only after later wiring explicitly grants that behavior.

`provenance`

Shows where the data came from and whether those sources were read-only. Provenance is required so maintainers can audit derived fixtures without reading implementation code.

`safety`

Repeats critical safety decisions near the data. `live_write_authority: "none"` appears both top-level and in `safety` so quick readers and automated checks can see the same invariant in the summary and in the safety block. The duplication is intentional.

Emulator paths are forbidden because adding a path would make the object look like a live config target or adapter output. V1 is only neutral mapping data.

Chuck pins are forbidden because cabinet pin assignments belong to Controller Chuck's `controls.json` lane. Mixing pins into CanonicalGamepadMapping would blur the boundary between arcade cabinet wiring and handheld/gamepad preferences.

`authoritative_for` is empty in V1 because no emulator adapter, generate-configs path, or live-write process is allowed to treat this data as authoritative yet.

## 8. Control Vocabulary

Canonical controls use position-based names. Vendor labels may appear in `source_label`, `label`, `note`, notes, or adapter-specific future metadata, but they are not canonical keys.

Allowed digital control keys:

- `south`
- `east`
- `west`
- `north`
- `left_shoulder`
- `right_shoulder`
- `left_trigger_digital`
- `right_trigger_digital`
- `select`
- `start`
- `left_stick_press`
- `right_stick_press`
- `guide`

Allowed dpad keys:

- `dpad_up`
- `dpad_down`
- `dpad_left`
- `dpad_right`

Allowed analog control keys:

- `left_stick_x`
- `left_stick_y`
- `right_stick_x`
- `right_stick_y`

Allowed trigger keys:

- `left_trigger`
- `right_trigger`

## 9. Vendor Alias Table

The canonical keys are position-based. The aliases below help humans and future adapters understand common controller language, but aliases are not canonical keys.

| Canonical key | Xbox common label | PlayStation common label | Nintendo common label | 8BitDo common label | APEX-compatible manual alias |
| --- | --- | --- | --- | --- | --- |
| `south` | A | Cross | B | B or bottom face button | Bottom face button |
| `east` | B | Circle | A | A or right face button | Right face button |
| `west` | X | Square | Y | Y or left face button | Left face button |
| `north` | Y | Triangle | X | X or top face button | Top face button |
| `left_shoulder` | LB | L1 | L | L1 or L | Left shoulder |
| `right_shoulder` | RB | R1 | R | R1 or R | Right shoulder |
| `left_trigger_digital` | LT digital press | L2 digital press | ZL | L2 or ZL digital press | Left trigger digital press |
| `right_trigger_digital` | RT digital press | R2 digital press | ZR | R2 or ZR digital press | Right trigger digital press |
| `select` | Back or View | Share | Minus | Select or Back | Select or Back |
| `start` | Start or Menu | Options | Plus | Start or Menu | Start or Menu |
| `left_stick_press` | LS | L3 | L3 | L3 | Left stick press |
| `right_stick_press` | RS | R3 | R3 | R3 | Right stick press |
| `guide` | Guide | PS | Home | Home | Home or Guide |
| `dpad_up` | D-Pad Up | D-Pad Up | D-Pad Up | D-Pad Up | D-Pad Up |
| `dpad_down` | D-Pad Down | D-Pad Down | D-Pad Down | D-Pad Down | D-Pad Down |
| `dpad_left` | D-Pad Left | D-Pad Left | D-Pad Left | D-Pad Left | D-Pad Left |
| `dpad_right` | D-Pad Right | D-Pad Right | D-Pad Right | D-Pad Right | D-Pad Right |
| `left_stick_x` | Left Stick X | Left Stick X | Left Stick X | Left Stick X | Left Stick X |
| `left_stick_y` | Left Stick Y | Left Stick Y | Left Stick Y | Left Stick Y | Left Stick Y |
| `right_stick_x` | Right Stick X | Right Stick X | Right Stick X | Right Stick X | Right Stick X |
| `right_stick_y` | Right Stick Y | Right Stick Y | Right Stick Y | Right Stick Y | Right Stick Y |
| `left_trigger` | LT analog | L2 analog | ZL analog if available | Left trigger analog if available | Left trigger analog if available |
| `right_trigger` | RT analog | R2 analog | ZR analog if available | Right trigger analog if available | Right trigger analog if available |

## 10. APEX Manual Alias Rule

APEX is a manual compatible alias of `8bitdo_ultimate`.

APEX is not hardware-detected.

APEX must use `is_hardware_detected: false`.

No VID/PID sniffing may promote APEX into a detected hardware identity.

If the USB identity is unknown while APEX is selected, the mapping must keep the unknown USB shape. It must not infer a VID/PID from the APEX alias or from the compatible `8bitdo_ultimate` profile.

## 11. Unknown USB Identity Shape

When USB identity is unknown, use this exact stable shape:

```json
{
  "vid": null,
  "pid": null,
  "vid_pid": null,
  "manufacturer": null,
  "product": null,
  "source": "unknown",
  "is_present": false
}
```

Do not omit fields from the unknown shape. The explicit nulls make fixtures easier to audit and prevent future code from treating missing data as a different state.

## 12. Fixture Examples

Human-readable fixtures live under `docs/examples/canonical_gamepad_mapping_v1/`.

Each fixture must keep the same top-level ordering used in section 6 and must carry safety fields with the data. JSON fixtures cannot contain comments, so field names, labels, provenance, and safety blocks must make the intent visible.

The Slice 1 fixture inventory is:

- `xbox_360_detected_usb.json`: Xbox 360 style controller with detected USB identity.
- `apex_manual_alias_unknown_usb.json`: 8BitDo Ultimate selected profile with manual APEX alias and unknown USB identity.
- `ps4_unknown_usb.json`: PS4 / DualShock style controller with unknown USB identity.
- `switch_pro_hat_dpad.json`: Switch Pro style controller with hat-style D-pad representation.
- `missing_transport_identity.json`: selected profile and mappings are present, but transport identity is explicitly unknown.
- `missing_mappings_minimal.json`: minimal incomplete mapping that preserves the CanonicalGamepadMapping safety envelope.

Every fixture remains a CanonicalGamepadMapping V1 object. None of these fixtures are `gamepad_preferences.json`, Chuck `controls.json`, adapter output, generate-configs input, or live-write authority.
