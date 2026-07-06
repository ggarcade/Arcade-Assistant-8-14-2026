# LED Blinky Orientation Wizard Context

## Purpose

The LED Blinky orientation wizard learns how the cabinet LED outputs were wired.
It does not read physical button presses, encoder boards, keyboard events, or
cabinet-control mappings.

The principle is output-first, human-in-the-loop calibration:

1. Blink LED output/channel `N`.
2. The operator looks at the cabinet and clicks the matching logical LED control
   on the screen map, such as `P2 Button 4`.
3. Arcade Assistant records `p2.button4 -> output N`.
4. Repeat for every detected or configured output.
5. Finish writes readable JSON, backs up prior JSON, exports LEDBlinky XML, and
   validates the export.

## Authority Boundary

LEDBlinky.exe remains the gameplay lighting authority. Arcade Assistant learns,
audits, previews, and exports the mapping that LEDBlinky consumes.

LED wiring and control wiring are separate systems:

- LED orientation source of truth: `configs/ledblinky/led_channels.json`
- LEDBlinky export: `<drive>/LEDBlinky/LEDBlinkyInputMap.xml`
- Encoder/control mappings are intentionally outside this wizard.

## API Surface

- `GET /api/local/led/calibrate/wizard/status`
- `POST /api/local/led/calibrate/wizard/start`
- `POST /api/local/led/calibrate/wizard/confirm`
- `POST /api/local/led/calibrate/wizard/skip`
- `POST /api/local/led/calibrate/wizard/preview`
- `POST /api/local/led/calibrate/wizard/finish`
- `POST /api/local/led/calibrate/wizard/cancel`

Compatibility `/api/local/led/learn-wizard/*` routes must remain UI-only wrappers
over the same output-first service.

## Normal Mapping States

- Mapped: the operator clicked a logical control for the blinking output.
- Skipped: no LED is visible or the output is intentionally unused.
- Unknown/custom label: the clicked logical ID is preserved in readable JSON and
  exported with an empty LEDBlinky input code warning.
- Duplicate reassignment: if the same logical control is clicked for a later
  output, the old assignment is removed and the reassignment is reported.

## Roll Call

Roll Call is a diagnostic, not a mapping wizard. It pulses outputs in order via
LEDBlinky.exe and reports the channels tested. It does not write mappings.

## Human-Auditable Standard

Code and config should stay explicit and diffable:

- Keep `led_channels.json` readable.
- Generate XML from JSON, never as the only source.
- Keep write responses reporting exact target, backup, export, and validation
  files.
- Keep temporary lighting effects voice-eligible.
- Keep persistent writes chat-only after preview/confirmation.
