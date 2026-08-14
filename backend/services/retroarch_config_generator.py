"""RetroArch Configuration Generator

Generates RetroArch .cfg files from Console Wizard controller profiles.
Supports Xbox, PlayStation, and Nintendo Switch controllers with proper
button mappings, analog deadzone configuration, and hotkey assignments.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class RetroArchConfigError(Exception):
    """Raised when RetroArch config generation fails"""
    pass


class RetroArchValidationError(RetroArchConfigError):
    """Raised when RetroArch config validation fails"""
    pass


@dataclass(frozen=True)
class HotkeyMapping:
    """Standard RetroArch hotkey assignments"""
    menu_toggle: str = "6+7"  # Select + Start
    save_state: str = "6+5"   # Select + R1
    load_state: str = "6+4"   # Select + L1
    fast_forward: str = "6+7" # Select + R2 (mapped to triggers if available)
    rewind: str = "6+6"       # Select + L2
    screenshot: str = "6+3"   # Select + Y
    pause: str = "6+9"        # Select + Guide/Home
    reset: str = "6+2"        # Select + X


_GLOBAL_HOTKEY_SUFFIXES = (
    "enable_hotkey",
    "menu_toggle",
    "save_state",
    "load_state",
    "screenshot",
    "pause_toggle",
    "reset",
    "fast_forward",
    "rewind",
    "exit_emulator",
    "state_slot",
    "shader_",
    "cheat_",
    "recording_",
    "ai_service",
    "netplay_",
)

_NATIVE_MAPPING_KEYS = frozenset({
    "up", "down", "left", "right",
    "a", "b", "x", "y",
    "l", "r", "zl", "zr",
    "select", "start", "l3", "r3",
})


def _is_ascii_digits(value: str) -> bool:
    return value.isascii() and value.isdigit()


def _mapping_suffix(key: str) -> Optional[str]:
    """Return the control suffix for supported profile-template keys."""
    if key.startswith("input_player1_"):
        return key[len("input_player1_"):]
    if key.startswith("input_player"):
        return None
    if key.startswith("input_"):
        return key[len("input_"):]
    return None


def _is_global_hotkey_key(key: str) -> bool:
    suffix = _mapping_suffix(key)
    return bool(suffix and suffix.startswith(_GLOBAL_HOTKEY_SUFFIXES))


def _player_mapping_key(key: str, player: int) -> Optional[str]:
    """Scope an unscoped or player-one template key to ``player``."""
    suffix = _mapping_suffix(key)
    if not suffix or not suffix.endswith(("_btn", "_axis")):
        return None
    return f"input_player{player}_{suffix}"


def _validated_profile_defaults(profile: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(profile, dict):
        raise RetroArchConfigError("Controller profile must be an object")
    if not isinstance(profile.get("name"), str) or not profile["name"].strip():
        raise RetroArchConfigError("Profile missing required field: name")
    defaults = profile.get("retroarch_defaults")
    if not isinstance(defaults, dict) or not defaults:
        raise RetroArchConfigError("Profile has no supported retroarch_defaults")
    return defaults


def build_retroarch_player_mapping(
    profile: Dict[str, Any],
    *,
    player: int,
    mappings: Dict[str, Any],
    deadzone: float,
    joystick_index: int,
) -> Dict[str, str]:
    """Build one native RetroArch P1/P2 mapping without global authority.

    Controller profiles are templates: their unscoped ``input_*`` keys and
    legacy ``input_player1_*`` keys are both projected into the requested
    player namespace. Device identity remains server-owned, so only the
    supplied, validated joystick index is emitted.
    """
    defaults = _validated_profile_defaults(profile)
    if isinstance(player, bool) or player not in (1, 2):
        raise RetroArchValidationError(f"Player number must be 1 or 2, got {player}")
    if not isinstance(mappings, dict):
        raise RetroArchValidationError("Mappings must be an object")
    unknown_mappings = set(mappings) - _NATIVE_MAPPING_KEYS
    if unknown_mappings:
        raise RetroArchValidationError(
            "Mappings contain unsupported controls: " + ", ".join(sorted(unknown_mappings))
        )
    for logical_key, raw_value in mappings.items():
        valid = type(raw_value) is int and raw_value >= 0
        if isinstance(raw_value, str):
            normalized = raw_value.strip().lower()
            parts = normalized.split("-")
            valid = _is_ascii_digits(normalized) or (
                len(parts) == 3
                and parts[0] == "axis"
                and _is_ascii_digits(parts[1])
                and parts[2] in {"neg", "pos"}
            )
        if not valid:
            raise RetroArchValidationError(
                f"Mapping {logical_key} must be a nonnegative button index or axis-N-neg/pos"
            )
    if isinstance(joystick_index, bool) or not isinstance(joystick_index, int) or joystick_index < 0:
        raise RetroArchValidationError("Joystick index must be a nonnegative integer")
    if isinstance(deadzone, bool) or not isinstance(deadzone, (int, float)):
        raise RetroArchValidationError("Deadzone must be a number")
    normalized_deadzone = float(deadzone)
    if not math.isfinite(normalized_deadzone) or not 0.0 <= normalized_deadzone <= 1.0:
        raise RetroArchValidationError("Deadzone must be between 0 and 1")

    player_mappings: Dict[str, Any] = {}
    for key, value in defaults.items():
        if not isinstance(key, str) or key == "input_device" or _is_global_hotkey_key(key):
            continue
        scoped_key = _player_mapping_key(key, player)
        if scoped_key is None:
            continue
        if isinstance(value, bool) or value is None or isinstance(value, (dict, list)):
            raise RetroArchConfigError(f"Invalid RetroArch mapping value for {key}")
        text_value = str(value).strip()
        if not text_value:
            raise RetroArchConfigError(f"Invalid RetroArch mapping value for {key}")
        player_mappings[scoped_key] = text_value

    if not player_mappings:
        raise RetroArchConfigError("Profile has no supported RetroArch controls")

    player_mappings = _apply_custom_mapping_overrides(
        player_mappings,
        mappings,
        player=player,
    )

    deadzone_text = format(normalized_deadzone, ".15g")
    axes = profile.get("axes", {})
    if axes is not None and not isinstance(axes, dict):
        raise RetroArchConfigError("Profile axes must be an object")
    if isinstance(axes, dict):
        stick_axes = {
            "left_stick_x": ("l", "x"),
            "left_stick_y": ("l", "y"),
            "right_stick_x": ("r", "x"),
            "right_stick_y": ("r", "y"),
        }
        for axis_name, (stick, direction) in stick_axes.items():
            if axis_name not in axes:
                continue
            axis_data = axes[axis_name]
            if not isinstance(axis_data, dict):
                raise RetroArchConfigError(f"Profile axis {axis_name} must be an object")
            axis_index = axis_data.get("index")
            if isinstance(axis_index, bool) or not isinstance(axis_index, int) or axis_index < 0:
                raise RetroArchConfigError(f"Profile axis {axis_name} has an invalid index")
            axis_prefix = f"input_player{player}_{stick}_{direction}"
            player_mappings[f"{axis_prefix}_minus_axis"] = f"-{axis_index}"
            player_mappings[f"{axis_prefix}_plus_axis"] = f"+{axis_index}"

        if "left_stick_x" in axes or "left_stick_y" in axes:
            player_mappings[f"input_player{player}_analog_dpad_mode"] = "0"
            player_mappings[f"input_player{player}_l_x_deadzone"] = deadzone_text
            player_mappings[f"input_player{player}_l_y_deadzone"] = deadzone_text
        if "right_stick_x" in axes or "right_stick_y" in axes:
            player_mappings[f"input_player{player}_r_x_deadzone"] = deadzone_text
            player_mappings[f"input_player{player}_r_y_deadzone"] = deadzone_text

    player_mappings[f"input_player{player}_joypad_index"] = str(joystick_index)

    # An omitted opposite form can leave a stale live binding active. Emit a
    # neutral counterpart for every button/axis binding and fail closed if a
    # malformed profile activates both forms for the same control.
    for key in tuple(player_mappings):
        if key.endswith("_btn"):
            stem = key[:-4]
            opposite = f"{stem}_axis"
        elif key.endswith("_axis"):
            stem = key[:-5]
            opposite = f"{stem}_btn"
        else:
            continue
        # RetroArch analog-stick directions have only native +/- axis forms;
        # synthesizing *_minus_btn or *_plus_btn would create false readback
        # evidence for keys the runtime does not consume.
        if stem.endswith(("_minus", "_plus")):
            continue
        if (
            opposite in player_mappings
            and player_mappings[key] != "nul"
            and player_mappings[opposite] != "nul"
        ):
            raise RetroArchConfigError(f"Profile has conflicting RetroArch forms for {key}")
        player_mappings.setdefault(opposite, "nul")

    return {key: str(player_mappings[key]) for key in sorted(player_mappings)}


def generate_retroarch_config(
    profile: Dict[str, Any],
    player: int = 1,
    system: Optional[str] = None,
    include_hotkeys: bool = True,
    include_deadzones: bool = True,
    custom_mappings: Optional[Dict[str, Any]] = None,
    deadzone_override: Optional[float] = None,
) -> str:
    """Generate RetroArch .cfg file content from controller profile

    Args:
        profile: Controller profile dictionary (loaded from JSON)
        player: Player number (1-4)
        system: Optional system override (e.g., 'snes', 'genesis', 'ps1')
        include_hotkeys: Include hotkey mappings (menu, save/load state, etc.)
        include_deadzones: Include analog deadzone settings
        custom_mappings: Optional wizard-captured overrides keyed by logical control name
        deadzone_override: Optional wizard-captured deadzone override

    Returns:
        RetroArch .cfg file content as string

    Raises:
        RetroArchConfigError: If profile is invalid or generation fails
        RetroArchValidationError: If player number is out of range

    Example:
        >>> profile = load_profile('xbox_360')
        >>> cfg_content = generate_retroarch_config(profile, player=1)
        >>> # Write to file: config/retroarch/xbox_360_p1.cfg
    """
    try:
        # Validate player number range
        if not 1 <= player <= 4:
            raise RetroArchValidationError(
                f"Player number must be 1-4, got {player}"
            )

        # Validate profile structure
        retroarch_defaults = _validated_profile_defaults(profile)

        # Start building config lines
        config_lines = []

        # Header comment
        config_lines.append(f"# RetroArch Controller Configuration")
        config_lines.append(f"# Profile: {profile['name']}")
        config_lines.append(f"# Player: {player}")
        if system:
            config_lines.append(f"# System: {system.upper()}")
        config_lines.append(f"# Generated by Arcade Assistant - Console Wizard")
        config_lines.append("")

        # Device identification
        device_name = profile.get('name', 'Unknown Controller')
        config_lines.append(f'input_device = "{device_name}"')
        config_lines.append("")

        # Hotkey keys that will be generated separately
        HOTKEY_KEYS = {
            'input_menu_toggle_btn',
            'input_save_state_btn',
            'input_load_state_btn',
            'input_screenshot_btn',
            'input_pause_toggle_btn',
            'input_reset_btn',
            'input_fast_forward_btn',
            'input_rewind_btn'
        }

        # Apply player number substitution to base mappings
        # Convert input_player1_* to input_player{player}_*
        player_mappings = {}
        for key, value in retroarch_defaults.items():
            # Skip the input_device key (already added)
            if key == 'input_device':
                continue

            # Skip hotkey keys if we're generating them separately
            if include_hotkeys and _is_global_hotkey_key(key):
                continue
            if not include_hotkeys and key in HOTKEY_KEYS:
                player_mappings[key] = value
                continue

            # Scope both real unscoped profiles and legacy player-one
            # templates. Global hotkeys intentionally retain their legacy
            # behavior when include_hotkeys is false.
            new_key = _player_mapping_key(key, player)
            if new_key:
                player_mappings[new_key] = value

        player_mappings = _apply_custom_mapping_overrides(
            player_mappings,
            custom_mappings,
            player=player,
        )

        # Single-pass key categorization for better performance
        button_keys = []
        axis_keys = []
        for key in player_mappings.keys():
            if '_btn' in key:
                button_keys.append(key)
            elif '_axis' in key:
                axis_keys.append(key)

        # Add button mappings
        config_lines.append("# Button Mappings")
        for key in sorted(button_keys):
            value = player_mappings[key]
            config_lines.append(f'{key} = "{value}"')

        config_lines.append("")

        # Add axis mappings
        config_lines.append("# Analog Axis Mappings")
        for key in sorted(axis_keys):
            value = player_mappings[key]
            config_lines.append(f'{key} = "{value}"')

        config_lines.append("")

        # Add deadzone settings if requested
        if include_deadzones and 'axes' in profile:
            config_lines.append("# Analog Deadzone Settings")
            axes = profile.get('axes', {})

            # Extract deadzone values from profile
            deadzones = {}
            for axis_name, axis_data in axes.items():
                if isinstance(axis_data, dict) and 'deadzone' in axis_data:
                    deadzones[axis_name] = axis_data['deadzone']

            # Apply deadzones
            if deadzones:
                # Left analog stick deadzone
                if 'left_stick_x' in deadzones or 'left_stick_y' in deadzones:
                    deadzone = deadzone_override if isinstance(deadzone_override, (int, float)) else deadzones.get('left_stick_x', 0.15)
                    config_lines.append(f'input_player{player}_analog_dpad_mode = "0"')
                    config_lines.append(f'input_player{player}_l_x_deadzone = "{deadzone}"')
                    config_lines.append(f'input_player{player}_l_y_deadzone = "{deadzone}"')

                # Right analog stick deadzone
                if 'right_stick_x' in deadzones or 'right_stick_y' in deadzones:
                    deadzone = deadzone_override if isinstance(deadzone_override, (int, float)) else deadzones.get('right_stick_x', 0.15)
                    config_lines.append(f'input_player{player}_r_x_deadzone = "{deadzone}"')
                    config_lines.append(f'input_player{player}_r_y_deadzone = "{deadzone}"')

                config_lines.append("")

        # Add hotkey mappings if requested (only for player 1)
        if include_hotkeys and player == 1:
            config_lines.append("# Hotkey Mappings")
            config_lines.append("# Combo: Select + Button")

            hotkeys = HotkeyMapping()

            config_lines.append(f'input_menu_toggle_btn = "{hotkeys.menu_toggle}"')
            config_lines.append(f'input_save_state_btn = "{hotkeys.save_state}"')
            config_lines.append(f'input_load_state_btn = "{hotkeys.load_state}"')
            config_lines.append(f'input_screenshot_btn = "{hotkeys.screenshot}"')
            config_lines.append(f'input_pause_toggle_btn = "{hotkeys.pause}"')
            config_lines.append(f'input_reset_btn = "{hotkeys.reset}"')
            config_lines.append("")

        # Add system-specific overrides if provided
        if system:
            config_lines.append(f"# System-Specific Overrides: {system.upper()}")
            config_lines.append("# (System overrides would go here in future enhancement)")
            config_lines.append("")

        # Join all lines (deduplicate keys defensively)
        seen = set()
        deduped = []
        for ln in config_lines:
            stripped = ln.strip()
            # Only check non-empty, non-comment lines for duplicates
            if stripped and not stripped.startswith('#') and '=' in stripped:
                k = stripped.split('=', 1)[0].strip()
                if k in seen:
                    continue  # Skip duplicate key
                seen.add(k)
            deduped.append(ln)
        config_content = '\n'.join(deduped)

        return config_content

    except RetroArchValidationError:
        # Re-raise validation errors as-is
        raise
    except KeyError as e:
        raise RetroArchConfigError(f"Missing required profile field: {str(e)}")
    except ValueError as e:
        raise RetroArchValidationError(f"Invalid value in profile: {str(e)}")
    except Exception as e:
        logger.error(f"Unexpected error in config generation: {e}", exc_info=True)
        raise RetroArchConfigError(f"Failed to generate RetroArch config: {str(e)}")


def _normalize_mapping_value(value: Any) -> Optional[tuple[str, str]]:
    """Translate wizard-captured values into RetroArch button/axis syntax."""
    if isinstance(value, bool) or value is None:
        return None

    if isinstance(value, (int, float)):
        return ("btn", str(int(value)))

    if isinstance(value, str):
        raw = value.strip().lower()
        if _is_ascii_digits(raw):
            return ("btn", raw)
        if raw.startswith('axis-'):
            remainder = raw[len('axis-'):]
            try:
                axis_index, direction = remainder.rsplit('-', 1)
            except ValueError:
                return None
            if _is_ascii_digits(axis_index) and direction in {'neg', 'pos'}:
                prefix = '-' if direction == 'neg' else '+'
                return ("axis", f"{prefix}{axis_index}")

    return None


def _override_mapping_key(
    player_mappings: Dict[str, Any],
    *,
    player: int,
    suffix: str,
    value_kind: str,
    value: str,
) -> None:
    btn_candidates = [
        f'input_player{player}_{suffix}_btn',
        f'input_{suffix}_btn',
    ]
    axis_candidates = [
        f'input_player{player}_{suffix}_axis',
        f'input_{suffix}_axis',
    ]

    if value_kind == 'btn':
        for key in axis_candidates:
            player_mappings.pop(key, None)
        target_key = next((key for key in btn_candidates if key in player_mappings), btn_candidates[0])
        player_mappings[target_key] = value
        return

    for key in btn_candidates:
        player_mappings.pop(key, None)
    target_key = next((key for key in axis_candidates if key in player_mappings), axis_candidates[0])
    player_mappings[target_key] = value


def _apply_custom_mapping_overrides(
    player_mappings: Dict[str, Any],
    custom_mappings: Optional[Dict[str, Any]],
    *,
    player: int,
) -> Dict[str, Any]:
    if not custom_mappings:
        return player_mappings

    mapping_specs = {
        'up': 'up',
        'down': 'down',
        'left': 'left',
        'right': 'right',
        'a': 'a',
        'b': 'b',
        'x': 'x',
        'y': 'y',
        'l': 'l',
        'r': 'r',
        'zl': 'l2',
        'zr': 'r2',
        'select': 'select',
        'start': 'start',
        'l3': 'l3',
        'r3': 'r3',
    }

    overridden = dict(player_mappings)
    for logical_key, suffix in mapping_specs.items():
        if logical_key not in custom_mappings:
            continue
        normalized = _normalize_mapping_value(custom_mappings.get(logical_key))
        if not normalized:
            continue
        value_kind, value = normalized
        _override_mapping_key(
            overridden,
            player=player,
            suffix=suffix,
            value_kind=value_kind,
            value=value,
        )

    return overridden


def validate_retroarch_config(config_content: str) -> List[str]:
    """Validate RetroArch .cfg file content

    Checks for:
    - Required input_device line
    - Valid key=value format
    - Presence of button/axis mappings
    - No duplicate keys

    Args:
        config_content: RetroArch .cfg file content

    Returns:
        List of validation error messages (empty if valid)

    Example:
        >>> errors = validate_retroarch_config(cfg_content)
        >>> if errors:
        ...     print(f"Validation failed: {errors}")
        ... else:
        ...     print("Config is valid")
    """
    errors = []

    if not config_content or not config_content.strip():
        errors.append("Config content is empty")
        return errors

    lines = config_content.split('\n')
    config_keys = set()
    has_device = False
    has_buttons = False
    has_axes = False

    for line_num, line in enumerate(lines, start=1):
        # Skip comments and empty lines
        stripped = line.strip()
        if not stripped or stripped.startswith('#'):
            continue

        # Check for key=value format
        if '=' not in line:
            errors.append(f"Line {line_num}: Invalid format (missing '='): {line}")
            continue

        # Parse key=value
        try:
            key_part, value_part = line.split('=', 1)
            key = key_part.strip()
            value = value_part.strip()

            # Check for empty key or value
            if not key:
                errors.append(f"Line {line_num}: Empty key")
            if not value:
                errors.append(f"Line {line_num}: Empty value for key '{key}'")

            # Check for duplicate keys
            if key in config_keys:
                errors.append(f"Line {line_num}: Duplicate key '{key}'")
            config_keys.add(key)

            # Check for required elements
            if key == 'input_device':
                has_device = True
            if '_btn' in key:
                has_buttons = True
            if '_axis' in key:
                has_axes = True

        except ValueError:
            errors.append(f"Line {line_num}: Invalid key=value format: {line}")

    # Check for required elements
    if not has_device:
        errors.append("Missing required 'input_device' line")

    if not has_buttons and not has_axes:
        errors.append("No button or axis mappings found")

    return errors


def get_retroarch_config_summary(config_content: str) -> Dict[str, Any]:
    """Extract summary information from RetroArch config content

    Args:
        config_content: RetroArch .cfg file content

    Returns:
        Dictionary with config summary (button count, axis count, etc.)

    Example:
        >>> summary = get_retroarch_config_summary(cfg_content)
        >>> print(f"Device: {summary['device_name']}")
        >>> print(f"Buttons: {summary['button_count']}")
    """
    summary = {
        "valid": False,
        "device_name": "Unknown",
        "player": None,
        "system": None,
        "button_count": 0,
        "axis_count": 0,
        "has_deadzones": False,
        "has_hotkeys": False,
        "total_lines": 0,
        "config_keys": []
    }

    try:
        lines = config_content.split('\n')
        summary["total_lines"] = len(lines)

        button_keys = []
        axis_keys = []
        deadzone_keys = []
        hotkey_keys = []

        for line in lines:
            stripped = line.strip()

            # Skip comments and empty lines
            if not stripped or stripped.startswith('#'):
                # Try to extract metadata from comments
                if '# Player:' in line:
                    try:
                        summary["player"] = int(line.split('Player:')[1].strip())
                    except (IndexError, ValueError):
                        pass
                if '# System:' in line:
                    try:
                        summary["system"] = line.split('System:')[1].strip()
                    except IndexError:
                        pass
                continue

            if '=' not in line:
                continue

            key_part, value_part = line.split('=', 1)
            key = key_part.strip()
            value = value_part.strip().strip('"')

            summary["config_keys"].append(key)

            # Extract device name
            if key == 'input_device':
                summary["device_name"] = value

            # Count buttons
            if '_btn' in key and not key.startswith('input_menu') and not key.startswith('input_save') and not key.startswith('input_load'):
                button_keys.append(key)

            # Count axes
            if '_axis' in key and 'deadzone' not in key:
                axis_keys.append(key)

            # Check for deadzones
            if 'deadzone' in key:
                deadzone_keys.append(key)

            # Check for hotkeys
            if key in ['input_menu_toggle_btn', 'input_save_state_btn',
                      'input_load_state_btn', 'input_screenshot_btn']:
                hotkey_keys.append(key)

        summary["button_count"] = len(button_keys)
        summary["axis_count"] = len(axis_keys)
        summary["has_deadzones"] = len(deadzone_keys) > 0
        summary["has_hotkeys"] = len(hotkey_keys) > 0
        summary["valid"] = summary["button_count"] > 0 or summary["axis_count"] > 0

    except Exception as e:
        logger.error(f"Failed to generate RetroArch config summary: {e}")

    return summary


# Module-level test function
def main() -> None:
    """Run RetroArch config generator tests"""
    print("RetroArch Config Generator Test")
    print("=" * 60)

    # Test profile (minimal Xbox 360 structure)
    test_profile = {
        "profile_id": "xbox_360",
        "name": "Xbox 360 Controller",
        "manufacturer": "Microsoft",
        "type": "console_gamepad",
        "buttons": {
            "a": {"index": 0, "label": "A"},
            "b": {"index": 1, "label": "B"}
        },
        "dpad": {},
        "axes": {
            "left_stick_x": {"index": 0, "label": "Left Stick X", "deadzone": 0.15},
            "left_stick_y": {"index": 1, "label": "Left Stick Y", "deadzone": 0.15},
            "right_stick_x": {"index": 2, "label": "Right Stick X", "deadzone": 0.15},
            "right_stick_y": {"index": 3, "label": "Right Stick Y", "deadzone": 0.15}
        },
        "retroarch_defaults": {
            "input_device": "Xbox 360 Controller",
            "input_player1_b_btn": "0",
            "input_player1_y_btn": "2",
            "input_player1_select_btn": "6",
            "input_player1_start_btn": "7",
            "input_player1_up_btn": "h0up",
            "input_player1_down_btn": "h0down",
            "input_player1_left_btn": "h0left",
            "input_player1_right_btn": "h0right",
            "input_player1_a_btn": "1",
            "input_player1_x_btn": "3",
            "input_player1_l_btn": "4",
            "input_player1_r_btn": "5",
            "input_player1_l2_axis": "+4",
            "input_player1_r2_axis": "+5",
            "input_player1_l3_btn": "8",
            "input_player1_r3_btn": "9",
            "input_player1_l_x_plus_axis": "+0",
            "input_player1_l_x_minus_axis": "-0",
            "input_player1_l_y_plus_axis": "+1",
            "input_player1_l_y_minus_axis": "-1",
            "input_player1_r_x_plus_axis": "+2",
            "input_player1_r_x_minus_axis": "-2",
            "input_player1_r_y_plus_axis": "+3",
            "input_player1_r_y_minus_axis": "-3"
        }
    }

    try:
        print("\nGenerating RetroArch config for Player 1...")
        cfg_content = generate_retroarch_config(test_profile, player=1)

        print("\nGenerated Config (first 30 lines):")
        print("-" * 60)
        lines = cfg_content.split('\n')[:30]
        for line in lines:
            print(line)
        if len(cfg_content.split('\n')) > 30:
            print("... (truncated)")

        print("\n" + "=" * 60)
        print("\nValidating generated config...")
        errors = validate_retroarch_config(cfg_content)

        if errors:
            print(f"Validation FAILED with {len(errors)} error(s):")
            for error in errors:
                print(f"  - {error}")
        else:
            print("Validation PASSED - Config is well-formed")

        print("\n" + "=" * 60)
        print("\nConfig Summary:")
        summary = get_retroarch_config_summary(cfg_content)
        print(f"  Valid: {summary['valid']}")
        print(f"  Device: {summary['device_name']}")
        print(f"  Player: {summary['player']}")
        print(f"  Button Count: {summary['button_count']}")
        print(f"  Axis Count: {summary['axis_count']}")
        print(f"  Has Deadzones: {summary['has_deadzones']}")
        print(f"  Has Hotkeys: {summary['has_hotkeys']}")
        print(f"  Total Lines: {summary['total_lines']}")

        print("\n" + "=" * 60)
        print("\nTest PASSED - RetroArch config generator is operational")

    except RetroArchConfigError as e:
        print(f"\nERROR: {e}")


if __name__ == "__main__":
    main()
