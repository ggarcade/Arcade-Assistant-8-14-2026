# WIZ-4 R0 Native Config Sources

Captured read-only on 2026-06-11 from `W:\Arcade Assistant Master Build`.
No emulator was launched and no live-drive file was written.

## Live Targets Found

- DuckStation install: `<DRIVE_ROOT>/Emulators/Duckstation`
- DuckStation config: `<DRIVE_ROOT>/Emulators/Duckstation/settings.ini`
- Redream install: `<DRIVE_ROOT>/LaunchBox/Emulators/redream.x86_64-windows-v1.5.0`
- Redream config: `<DRIVE_ROOT>/LaunchBox/Emulators/redream.x86_64-windows-v1.5.0/redream.cfg`
- RPCS3 install: `<DRIVE_ROOT>/LaunchBox/Emulators/rpcs3`
- RPCS3 main config: `<DRIVE_ROOT>/LaunchBox/Emulators/rpcs3/config/config.yml`
- RPCS3 active profile pointer: `<DRIVE_ROOT>/LaunchBox/Emulators/rpcs3/config/input_configs/active_profiles.yml`
- RPCS3 active global profile: `<DRIVE_ROOT>/LaunchBox/Emulators/rpcs3/config/input_configs/global/Default.yml`
- Yuzu install: `<DRIVE_ROOT>/LaunchBox/Emulators/yuzu`
- Yuzu config: `<DRIVE_ROOT>/LaunchBox/Emulators/yuzu/user/config/qt-config.ini`
- Yuzu SDL syntax reference: `<DRIVE_ROOT>/LaunchBox/Emulators/yuzu/user/config/sdl2-config.ini`

## Repo State at R0

- `AUTO_CONFIGURE_BATCH_CERTIFIED` includes `retroarch`, `dolphin`, `cemu`, `pcsx2`, `ppsspp`, `redream`, `duckstation`, `rpcs3`, and `yuzu`.
- `configs/console_wizard/current/` contains only `retroarch/mapping.json`; there are no current snapshots for `duckstation`, `redream`, `rpcs3`, or `yuzu`.
- `_config_writer_for_emulator("duckstation", "ini")` falls through to the generic INI writer.
- `_config_writer_for_emulator("redream", "cfg")` falls through to the generic CFG writer.
- `_config_writer_for_emulator("rpcs3", "yaml")` falls through to the generic YAML writer.
- `_config_writer_for_emulator("yuzu", "ini")` falls through to the generic INI writer.

## Native Grammar Verdicts

- DuckStation: generic INI does not match. The real file reads sectioned `[InputSources]` and `[Pad1]` keys such as `Cross = Keyboard/K`. The live file also contains stale flat `p1.*` keys that look like an earlier generic write and must be removed, not certified.
- Redream: generic CFG does not match. The current manager shape would flatten `profile0.btna` style keys, while Redream uses single slot values such as `profile0=` and `input0=`. The live file has blank profile slots, so R2 must not guess a non-empty profile format from this live evidence alone.
- RPCS3: generic YAML does not match the active controller profile. `config.yml` contains a stale Wizard-shaped `rpcs3_preview`/`pad0` block, while `active_profiles.yml` points the global input profile at `input_configs/global/Default.yml`, whose native shape is `Player 1 Input -> Handler/Device/Config`.
- Yuzu: generic INI does not match. Native controls live in `[Controls]` as `player_0_*` keys with companion `player_0_*\\default` flags and SDL value strings; the adapter must preserve those companions and existing SDL templates.
