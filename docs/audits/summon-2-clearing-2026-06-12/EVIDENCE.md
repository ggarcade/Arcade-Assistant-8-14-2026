# SUMMON-2 R0 Evidence - Backslash Clearing Sweep

Executor: Codex

Scope: R0 evidence for the amended SUMMON-2 order on 2026-06-12. Product code
and emulator configs were not changed during R0. The only repository write in
this rung is this evidence file.

## Order Re-read

- `docs/golden-drive-execution-plan-2026-06-09.md:3044-3192` is the amended
  SUMMON-2 order.
- `docs/golden-drive-execution-plan-2026-06-09.md:3080-3085` records the prior
  correct stop and the disposition: Hypseus owns backslash only as
  `KEY_CONSOLE`, a service/debug toggle, and Greg authorized eviction in R0.5.
- `docs/golden-drive-execution-plan-2026-06-09.md:3090-3103` authorizes the
  drive-level R0.5 backup and single-line rebind.
- `docs/golden-drive-execution-plan-2026-06-09.md:3105-3123` codifies the
  `Ctrl+\` quit chord, registration self-check logging, and
  `aa:overlay-hidden` dispatch for R1.
- `docs/golden-drive-execution-plan-2026-06-09.md:3125-3136` pre-authorizes the
  gateway hotkey bridge file for R2 if key surfaces are found there.
- `docs/golden-drive-execution-plan-2026-06-09.md:3145-3160` codifies
  disarm-on-hide for R4.

## Files Read

Repository and order context:

- `CODE_STANDARD.md`
- `AGENTS.md`
- `ROLLING_LOG.md`
- `docs/golden-drive-execution-plan-2026-06-09.md`
- `docs/audits/pause-1-audit-2026-06-12/EVIDENCE.md`

Own actors:

- `frontend/electron/main.cjs`
- `backend/services/hotkey_manager.py`
- `backend/routers/hotkey.py`
- `gateway/ws/hotkey.js`
- `scripts/aa_pause_overlay.ahk`

Live emulator configuration and documentation lanes:

- `W:\Arcade Assistant Master Build\LaunchBox\Data\Emulators.xml`
- `W:\Arcade Assistant Master Build\LaunchBox\Emulators\RetroArch\RetroArch-Controller\retroarch.cfg`
- `W:\Arcade Assistant Master Build\LaunchBox\Emulators\RetroArch\RetroArch-Controller\config\stella_libretro.cfg`
- `W:\Arcade Assistant Master Build\Emulators\RetroArch\retroarch.cfg`
- `W:\Arcade Assistant Master Build\Emulators\RetroArch Gamepad\retroarch.cfg`
- `W:\Arcade Assistant Master Build\Emulators\RetroArch Gamepad\config\stella_libretro.cfg`
- `W:\Arcade Assistant Master Build\LaunchBox\Emulators\dolphin-emu\dolphin-emu\User\Config\Dolphin.ini`
- `W:\Arcade Assistant Master Build\LaunchBox\Emulators\dolphin-2412-x64\Dolphin-x64\User\Config\Dolphin.ini`
- `W:\Arcade Assistant Master Build\Emulators\Dolphin Tri-Force\User\Config\Dolphin.ini`
- `W:\Arcade Assistant Master Build\LaunchBox\Emulators\cemu_1.26.2\settings.xml`
- `W:\Arcade Assistant Master Build\LaunchBox\Emulators\PCSX2\portable.ini`
- `W:\Arcade Assistant Master Build\LaunchBox\Emulators\PCSX2\inis\PCSX2.ini`
- `W:\Arcade Assistant Master Build\LaunchBox\Emulators\PPSSPPGold\memstick\PSP\SYSTEM\ppsspp.ini`
- `W:\Arcade Assistant Master Build\LaunchBox\Emulators\PPSSPPGold\memstick\PSP\SYSTEM\controls.ini`
- `W:\Arcade Assistant Master Build\LaunchBox\Emulators\redream.x86_64-windows-v1.5.0\redream.cfg`
- `W:\Arcade Assistant Master Build\LaunchBox\Emulators\rpcs3\config\config.yml`
- `W:\Arcade Assistant Master Build\LaunchBox\Emulators\rpcs3\GuiConfigs\CurrentSettings.ini`
- `W:\Arcade Assistant Master Build\LaunchBox\Emulators\yuzu\user\config\qt-config.ini`
- `W:\Arcade Assistant Master Build\LaunchBox\Emulators\yuzu\user\config\sdl2-config.ini`
- `W:\Arcade Assistant Master Build\Emulators\Duckstation\settings.ini`
- `W:\Arcade Assistant Master Build\Emulators\MAME\mame.ini`
- `W:\Arcade Assistant Master Build\Emulators\MAME Gamepad\mame.ini`
- `W:\Arcade Assistant Master Build\Emulators\MAME\cfg\default.cfg`
- `W:\Arcade Assistant Master Build\Emulators\MAME Gamepad\cfg\default.cfg`
- `W:\Arcade Assistant Master Build\Emulators\Hypseus\Hypseus Singe\hypinput.ini`
- `W:\Arcade Assistant Master Build\Emulators\Hypseus\Hypseus Singe\README.txt`
- `W:\Arcade Assistant Master Build\Emulators\Sega Model 2\EMULATOR.INI`
- `W:\Arcade Assistant Master Build\Emulators\Sega Model 2\README.TXT`
- `W:\Arcade Assistant Master Build\Emulators\Super Model\Config\Supermodel.ini`
- `W:\Arcade Assistant Master Build\Emulators\Super Model\README.txt`
- `W:\Arcade Assistant Master Build\Emulators\Super Model\Docs\README.txt`

TeknoParrot profile sweep:

- Every `*.xml` profile under
  `W:\Arcade Assistant Master Build\Emulators\TeknoParrot\UserProfiles` was
  scanned; current count: 180 files.
- Every `*.xml` profile under
  `W:\Arcade Assistant Master Build\Emulators\TeknoParrot Gamepad\UserProfiles`
  was scanned; current count: 218 files.
- Every `*.xml` profile under
  `W:\Arcade Assistant Master Build\Emulators\TeknoParrot Latest\UserProfiles`
  was scanned; current count: 220 files.

## Search Discipline

The sweep searched each lane using keybinding grammar, not ordinary Windows path
separators. Patterns included `backslash`, `BACKSLASH`, `Keyboard/Backslash`,
`Keyboard\\Backslash`, `KEYCODE_BACKSLASH`, `ITEM_ID_BACKSLASH`, `VK_OEM_5`,
`OEM_5`, `SDLK_BACKSLASH`, and `KEY_BACKSLASH`.

The R0.5 fallback key was also checked with `SDLK_END`, `KEYCODE_END`,
`Keyboard/End`, and `VK_END` terms. The local Hypseus README does not document a
disabled/none form for `KEY_CONSOLE`, so amended SUMMON-2 selects `SDLK_END`.

## Lane Verdicts

| Lane | Verdict |
| --- | --- |
| RetroArch Controller, RetroArch, RetroArch Gamepad | CLEAR for backslash keybinding terms in the audited cfg files. |
| Dolphin, Dolphin Controller, Dolphin Tri-Force | CLEAR for backslash keybinding terms in the audited INI files. |
| Cemu Controller | CLEAR for backslash keybinding terms in `settings.xml`. |
| PCSX2 | CLEAR for backslash keybinding terms in `portable.ini` and `PCSX2.ini`. |
| PPSSPPGold | CLEAR for backslash keybinding terms in `ppsspp.ini` and `controls.ini`. |
| Redream | CLEAR for backslash keybinding terms in `redream.cfg`. |
| RPCS3 | CLEAR for backslash keybinding terms in `config.yml` and `CurrentSettings.ini`. |
| Yuzu | CLEAR for backslash keybinding terms in `qt-config.ini` and `sdl2-config.ini`. |
| DuckStation | CLEAR for backslash keybinding terms in `settings.ini`. |
| MAME and MAME Gamepad | CLEAR for backslash keybinding terms in `mame.ini` and `cfg\default.cfg`; see MAME input map section. |
| Hypseus | DISPOSITIONED COLLISION: `KEY_CONSOLE = SDLK_BACKSLASH` at `hypinput.ini:23`; service/debug toggle, not gameplay. |
| Model 2 | CLEAR for backslash keybinding terms in `EMULATOR.INI` and `README.TXT`. |
| Super Model | CLEAR for backslash keybinding terms in `Supermodel.ini`, `README.txt`, and `Docs\README.txt`. |
| TeknoParrot lanes | CLEAR for backslash keybinding terms across all scanned profile XML files in the three UserProfiles roots. |

## Hypseus Finding And Disposition

Current line:

```text
W:\Arcade Assistant Master Build\Emulators\Hypseus\Hypseus Singe\hypinput.ini:23:KEY_CONSOLE    = SDLK_BACKSLASH  0         0
```

Disposition: amended SUMMON-2 treats this as a service/debug collision, not
gameplay. Greg authorized R0.5 to back up `hypinput.ini` and rebind
`KEY_CONSOLE` away from `SDLK_BACKSLASH`. Because the local README provides no
documented disabled/none form, R0.5 will preserve the line grammar and replace
only `SDLK_BACKSLASH` with `SDLK_END`.

## MAME Input Map Verdict

Backslash is not a player button in the audited MAME defaults. Searches for
`BACKSLASH`, `KEYCODE_BACKSLASH`, `OEM_5`, `ITEM_ID_BACKSLASH`, and literal
keybinding backslash values returned no matches in:

- `W:\Arcade Assistant Master Build\Emulators\MAME\cfg\default.cfg`
- `W:\Arcade Assistant Master Build\Emulators\MAME Gamepad\cfg\default.cfg`

Representative live MAME arcade mappings use joystick codes instead:

- `W:\Arcade Assistant Master Build\Emulators\MAME\cfg\default.cfg:5-71`
  maps P1 coin/start/buttons/joystick directions to `JOYCODE_*` values.
- `W:\Arcade Assistant Master Build\Emulators\MAME Gamepad\cfg\default.cfg:7-152`
  contains the gamepad default player `standard` sequences; no backslash terms
  matched.

## Own-Actor Verdict

- `frontend/electron/main.cjs:390-404` currently owns F9 and Shift+F9, not
  backslash; R1 migrates these to `\` and `Ctrl+\`.
- `backend/services/hotkey_manager.py:21` currently defaults `HOTKEY_OVERLAY`
  to `F9`; R2 migrates the default.
- `backend/routers/hotkey.py:174` forwards `manager.hotkey.upper()` and is
  key-agnostic. Docstrings at lines 3 and 39 still mention F9 and are migrated
  by R2/R3.
- `gateway/ws/hotkey.js:134-136` logs forwarded key names from backend events;
  it has no hardcoded backslash binding. The file is pre-authorized for R2 if
  wording needs to move with the backend listener.
- `scripts/aa_pause_overlay.ahk:7` and `:22` document F1 for the legacy pause
  menu and do not bind backslash.

## R0 Conclusion

Backslash remains the SUMMON-2 summon key after the amended disposition. The
only discovered collision is the Hypseus `KEY_CONSOLE` service/debug toggle,
which R0.5 is explicitly authorized to evict with a backed-up, single-line
drive-level config write. Any later discovery of another non-dispositioned
backslash owner still stops the batch.
