# PAUSE-1-AUDIT Evidence - 2026-06-12

Executor: Codex

Scope: read-only reconnaissance for the pause wave. No emulator config, product code, service state, `.env`, or generated app output was written. This folder is the only write target for this order.

## Files Read

- `docs/golden-drive-execution-plan-2026-06-09.md`
- `W:\Arcade Assistant Master Build\LaunchBox\Data\Emulators.xml`
- `frontend/electron/main.cjs`
- `backend/routers/console.py`
- `backend/routers/controller.py`
- `backend/services/wizard_config_writer.py`
- `backend/services/wiz_constitution.py`
- `backend/services/wiz_service.py`
- `backend/services/retroarch_config_generator.py`
- `backend/services/mame_config_generator.py`
- `backend/services/mame_hot_swap.py`
- `backend/services/pcsx2_controller_config.py`
- `backend/services/teknoparrot_config_generator.py`
- `backend/services/canonical_to_cemu_profile_preview.py`
- `backend/services/cemu_controller_config.py`
- `backend/services/cemu_controller_config_apply.py`
- `backend/services/dolphin_controller_config.py`
- `backend/services/dolphin_controller_config_apply.py`
- `backend/services/dolphin_controller_config_renderer.py`
- `backend/services/cemu_controller_config_apply_plan.py`
- `backend/services/cemu_controller_config_preview.py`
- `backend/services/cemu_controller_config_parser.py`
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
- TeknoParrot sample profile reads, first twenty XML files in each sampled `UserProfiles` folder:
  `W:\Arcade Assistant Master Build\Emulators\TeknoParrot\UserProfiles\2Spicy.xml`, `abc.xml`, `ActionDeka.xml`, `AkaiKatanaShinNesica.xml`, `Aleste.xml`, `AquapazzaAquaplusDreamMatch.xml`, `ArcadeLove.xml`, `ArcanaHeart2Nesica.xml`, `ArcanaHeart3Exboard.xml`, `ArcanaHeart3Nesica.xml`, `Batman.xml`, `BattleFantasia.xml`, `BattleGear4Tuned.xml`, `BBCF.xml`, `BBCP.xml`, `BladeArcus.xml`, `BladeStrangers.xml`, `BlazBlueCalaminityTrigger.xml`, `BlazBlueContinuumShift.xml`, `BlazBlueContinuumShift2.xml`;
  `W:\Arcade Assistant Master Build\Emulators\TeknoParrot Gamepad\UserProfiles\abc.xml`, `abcELF2.xml`, `AkaiKatanaShinNesica.xml`, `Aleste.xml`, `AquapazzaAquaplusDreamMatch.xml`, `ArcanaHeart2Nesica.xml`, `ArcanaHeart3Exboard.xml`, `ArcanaHeart3Nesica.xml`, `ArcticThunder.xml`, `Ballistics.xml`, `Batman.xml`, `BattleFantasia.xml`, `BattleGear4Tuned.xml`, `BBCF.xml`, `BBCP.xml`, `BladeArcus.xml`, `BladeStrangers.xml`, `BlazBlueCalaminityTrigger.xml`, `BlazBlueContinuumShift.xml`, `BlazBlueContinuumShift2.xml`;
  `W:\Arcade Assistant Master Build\Emulators\TeknoParrot Latest\UserProfiles\abc.xml`, `abcELF2.xml`, `AkaiKatanaShinNesica.xml`, `Aleste.xml`, `AquapazzaAquaplusDreamMatch.xml`, `ArcanaHeart2Nesica.xml`, `ArcanaHeart3Exboard.xml`, `ArcanaHeart3Nesica.xml`, `ArcticThunder.xml`, `Ballistics.xml`, `Batman.xml`, `BattleFantasia.xml`, `BattleGear4Tuned.xml`, `BBCF.xml`, `BBCP.xml`, `BladeArcus.xml`, `BladeStrangers.xml`, `BlazBlueCalaminityTrigger.xml`, `BlazBlueContinuumShift.xml`, `BlazBlueContinuumShift2.xml`.

Two broad text scans accidentally traversed binary files under RetroArch/PCSX2/DuckStation before being abandoned. Those outputs are not used as evidence below; every claim below is cited to a named text/config/source file.

## LaunchBox Emulator Map

Evidence source: `W:\Arcade Assistant Master Build\LaunchBox\Data\Emulators.xml`.

| Lane | LaunchBox entry and executable evidence | Status |
| --- | --- | --- |
| RetroArch Controller | `Retroarch-Controller` invokes `Emulators\RetroArch\RetroArch-Controller\retroarch.exe` at lines 2132 and 2136. | Live path exists under `LaunchBox\Emulators`. |
| RetroArch Gamepad | `RetroArch Gamepad` invokes `..\Emulators\RetroArch Gamepad\retroarch.exe` at lines 2247 and 2251. | Live path exists under drive-level `Emulators`. |
| RetroArch | `Retroarch` invokes `..\Emulators\RetroArch\retroarch.exe` at lines 4667 and 4671. | Live path exists under drive-level `Emulators`. |
| Yuzu | `Yuzu` invokes `Emulators\yuzu\yuzu.exe` at lines 2175 and 2179. | Live path exists under `LaunchBox\Emulators`. |
| Hypseus | `Hypseus Singe` invokes `..\Emulators\Hypseus\Hypseus Singe\hypseus.exe` with fullscreen command at lines 2290-2294. | Live path exists under drive-level `Emulators`. |
| Dolphin | `Dolphin` invokes `..\Emulators\Dolphin\Dolphin.exe` at lines 2323 and 2327. | Referenced executable path is missing locally; scoped `LaunchBox\Emulators\dolphin-emu` exists but is not the mapped entry. |
| Dolphin Triforce | `Dolphin Triforce` invokes `..\Emulators\Dolphin Tri-Force\Dolphin.exe` at lines 2630 and 2634. | Live path exists under drive-level `Emulators`. |
| Dolphin Controller | `Dolphin-Controller` invokes `Emulators\dolphin-2412-x64\Dolphin-x64\Dolphin.exe` at lines 2663 and 2667. | Live path exists under `LaunchBox\Emulators`. |
| Redream | `Redream` invokes `Emulators\redream.x86_64-windows-v1.5.0\redream.exe` at lines 2372 and 2376. | Live path exists under `LaunchBox\Emulators`. |
| PCSX2 | `PCSX2` invokes `Emulators\PCSX2\pcsx2-qt.exe` with `-fullscreen -batch` at lines 2588-2592; `PCSX2-Controller` invokes the same executable with `-fullscreen` at lines 3942-3946. | Live path exists under `LaunchBox\Emulators`. |
| PCSX2 Joystick | `PCSX2 Joystick` invokes `..\Emulators\PCSX2 Joystick\pcsx2-qt.exe` at lines 2412 and 2416. | Referenced executable path is missing locally. |
| PPSSPP | `PPSSPP-Controller` invokes `Emulators\PPSSPPGold\PPSSPPWindows64.exe` at lines 3978 and 3982; `PPSSPP` invokes `..\Emulators\PPSSPP\PPSSPPWindows64.exe` at lines 4374 and 4378. | Controller path exists; drive-level `PPSSPP` path is missing locally. |
| MAME | `MAME` invokes `..\Emulators\MAME\mame.exe` with command line at lines 3815-3819; `MAME Gamepad` invokes `..\Emulators\MAME Gamepad\mame.exe` at lines 2497-2501. | Both scoped paths exist. |
| DuckStation | `DuckStation` invokes `..\Emulators\Duckstation\duckstation-qt-x64-ReleaseLTCG.exe` at lines 2931 and 2935. | Live path exists under drive-level `Emulators`. |
| Cemu | `Cemu` invokes `..\Emulators\Cemu\Cemu.exe` at lines 3550 and 3554. | Referenced drive-level path is missing locally. |
| Cemu Controller | `Cemu-Controller` invokes `Emulators\cemu_1.26.2\Cemu.exe` at lines 4589 and 4593. | Live path exists under `LaunchBox\Emulators`. |
| RPCS3 | `RPCS3` invokes `Emulators\rpcs3\rpcs3.exe` at lines 4302 and 4306. | Live path exists under `LaunchBox\Emulators`. |
| Model 2 | `Model 2` invokes `..\Emulators\Sega Model 2\emulator_multicpu.exe` at lines 2964 and 2968. | Live path exists under drive-level `Emulators`. |
| Super Model | `Super Model` invokes `..\Emulators\Super Model\Supermodel.exe` at lines 3679 and 3683. | Live path exists under drive-level `Emulators`. |
| TeknoParrot | `Teknoparrot` invokes `..\Emulators\TeknoParrot\TeknoParrotUi.exe` at lines 4222 and 4226; `Teknoparrot Latest` invokes `..\Emulators\TeknoParrot Latest\TeknoParrotUi.exe` at lines 3637 and 3641. | Both scoped paths exist. |
| TeknoParrot old entries | `Teknoparrot Initial D Zero` invokes `..\Emulators\TeknoParrot .140\TeknoParrotUi.exe` at lines 2890-2894; `Teknoparrot 237` invokes `..\Emulators\TeknoParrot .237\TeknoParrotUi.exe` at lines 3018-3022. | Both referenced executable paths are missing locally. |

## Native Quiet Capability by Lane

| Lane | Native quiet/focus evidence | Grammar | Finding |
| --- | --- | --- | --- |
| RetroArch Controller | `input_audio_mute = "f9"` at `RetroArch-Controller\retroarch.cfg:185`; `input_pause_toggle = "p"` at lines 370-373; `pause_nonactive = "true"` at line 3045. Per-core `stella_libretro.cfg` repeats F9 mute at line 185, pause toggle at lines 369-372, and `pause_nonactive = "true"` at line 3043. | cfg key/value | Already pauses when inactive; F9 is also bound to audio mute, so F9 summon will mute by happy accident unless deliberately rebound. |
| RetroArch | `input_audio_mute = "f9"` at `Emulators\RetroArch\retroarch.cfg:182`; `input_pause_toggle = "p"` at lines 342-345; `pause_nonactive = "true"` at line 3023. | cfg key/value | Already pauses when inactive; F9 audio mute collision present. |
| RetroArch Gamepad | `input_audio_mute = "f9"` at `RetroArch Gamepad\retroarch.cfg:185`; `input_pause_toggle = "p"` at lines 370-373; `pause_nonactive = "true"` at line 3045. Per-core `stella_libretro.cfg` repeats F9 mute at line 185, pause toggle at lines 369-372, and `pause_nonactive = "true"` at line 3043. | cfg key/value | Already pauses when inactive; F9 audio mute collision present. |
| Dolphin `dolphin-emu` | `Fullscreen = True` at `Dolphin.ini:8`; `PauseOnFocusLost = False` at line 22. | INI | Native focus-loss pause exists and is off. This folder exists but is not the mapped `Dolphin` entry in `Emulators.xml`. |
| Dolphin Controller 2412 | `Dolphin.ini` has only 10 lines; `[Core]` starts at line 8 and contains `SIDevice0 = 6` and `AdapterRumble0 = True` at lines 9-10. No `PauseOnFocusLost` key was found. | INI | Native key not present in this live file; adding `PauseOnFocusLost` requires a fixture-grade Dolphin 2412 grammar decision. |
| Dolphin Tri-Force | `Fullscreen = True` and `RenderToMain = True` at `Dolphin.ini:20-21`; `PauseOnFocusLost = False` at line 38. | INI | Native focus-loss pause exists and is off. |
| Cemu Controller | `settings.xml` contains `<fullscreen>false</fullscreen>` at line 14 and audio block at lines 99-108; no pause/focus/inactive/mute key matched. | XML | No native focus-loss quiet key found in local live config. |
| PCSX2 | `PCSX2.ini` has `StartPaused = false`, `PauseOnFocusLoss = false`, and `StartFullscreen = false` at lines 5-7; `OutputMuted = false` at line 283; `TogglePause = Keyboard/Space` at line 512. | Qt unified INI | Native focus-loss pause exists and is off. |
| PPSSPPGold | `ppsspp.ini` has `PauseOnLostFocus = False` at line 73, `PauseWhenMinimized = False` at line 78, `RunBehindPauseMenu = False` at line 84, and `FullScreen = True` at line 136. `controls.ini` maps `Pause = 1-111` at line 21. | INI | Native focus-loss and minimize pause exist and are off. |
| Redream | `redream.cfg` has `fullmode=borderless fullscreen` at line 15 and `mode=borderless fullscreen` at line 18; no pause/focus/inactive/mute key matched. | cfg key/value | No native focus-loss quiet key found in local live config. |
| RPCS3 | `config.yml` has `Start Paused: false` at line 214, `Start games in fullscreen mode: true` at line 221, and `Pause Emulation During Home Menu: false` at line 229. | YAML | No focus-loss quiet key found. `Start Paused` is not an F9 focus-loss pause equivalent. |
| Yuzu | `qt-config.ini` has default mute shortcut `Ctrl+M` at lines 1043-1050, pause shortcut `F4` at lines 1099-1106, `fullscreen=true` at line 1244, `pauseWhenInBackground=false` at line 1260, and `muteWhenInBackground=false` at line 1262. | Qt INI | Native background pause/mute exists and is off. |
| DuckStation | `settings.ini` has `PauseOnFocusLoss = false` at line 16, `StartPaused = false` at line 27, `OutputMuted = false` at line 297, and `TogglePause = Keyboard/Space` at line 434. | INI | Native focus-loss pause exists and is off. |
| MAME | `mame.ini` has `pause_brightness 0.65` at line 109 and `update_in_pause 0` at line 170. `background_input 0` is line 224, `window 0` is line 264, and `defocus 0.0,0.0` is line 413. `MAME Gamepad\mame.ini` has the same pause/update/background/window keys at lines 109, 170, 224, 264, with `defocus 1.0,1.0` at line 413. Both `cfg\default.cfg` files had no match for `UI_PAUSE`, `KEYCODE_PAUSE`, `KEYCODE_P`, `KEYCODE_F9`, `pause`, or `mute`. | INI plus XML controller cfg | Local config exposes pause appearance/update behavior, not a focus-loss pause key. Named gap for automatic pause-on-F9 focus loss. |
| Hypseus | `hypinput.ini` maps `KEY_PAUSE = SDLK_p` at line 22. README search found fullscreen-window evidence at line 74, but no focus-loss pause key. | INI-style key/value | Manual pause hotkey exists; no native focus-loss quiet key found. |
| Model 2 | `EMULATOR.INI` has `FullMode=4` at line 40 and `Sound=1` at line 41. `README.TXT` documents `PAUSE - Pauses the emulator` at line 241 and `SPACE - Unpause while held` at line 244. | INI plus text docs | Manual pause key exists; no native focus-loss quiet key found. |
| Super Model | `Supermodel.ini` has `EmulateSound=1` at line 425, `FullScreen=1` at line 426, `MusicVolume=100` at line 445, and `SoundVolume=100` at line 446. README documents `Pause Alt-P` at line 386, F9/F10 music volume and F11/F12 sound volume at lines 394-397, `-no-sound` at lines 1238-1241, and volume range settings at lines 1245-1252. | INI plus text docs | Manual pause and volume keys exist; no native focus-loss quiet key found. F9 already decreases music volume, so it conflicts with Dewey summon. |
| TeknoParrot | No global `Settings.json` was present under `TeknoParrot`, `TeknoParrot Gamepad`, or `TeknoParrot Latest`. Sampled UserProfiles show fullscreen/volume fields only: `TeknoParrot\UserProfiles\2Spicy.xml:29,35-36`; `TeknoParrot Gamepad\UserProfiles\ArcticThunder.xml:319,352`; `TeknoParrot Latest\UserProfiles\ArcticThunder.xml:342,375`; `TeknoParrot Latest\UserProfiles\Batman.xml:439,461`. | XML user profiles | No native focus-loss pause/mute key found in local sampled profiles. Named gap. |

## Overlay Focus Rung

Current reveal deliberately avoids focus. `frontend/electron/main.cjs` lines 97-104 call `win.setAlwaysOnTop`, `win.show`, and `win.moveTop`, then explicitly comment that `win.focus()` is not called to avoid stealing focus from the active game/emulator.

Current hide path calls `win.hide()` at line 249 and does not restore focus to a game window. Reveal dispatches `aa:overlay-revealed` with `webContents.executeJavaScript` at lines 264-274. Expanded handoff and second-instance activation already call `win.focus()` at lines 314 and 419.

For PAUSE-1 write wave, the focus flip likely touches `forceRevealWindow()` lines 97-104 to focus Dewey on reveal. Windows focus restoration on hide remains a live-verification question, not an assertion from this audit.

## Wiz and Chuck Writer Surface

Wizard-owned write blast radius is explicit: `backend/services/wizard_config_writer.py` says it applies targeted key/value patches, backs up before write, validates sanctioned paths, and avoids Chuck-owned configs at lines 1-31. Its write domain set includes `retroarch`, `dolphin`, `cemu`, `duckstation`, `ppsspp`, `rpcs3`, `yuzu`, and `redream` at lines 56-65; `dolphin` and `cemu` are structured-route domains at lines 67-71 and must not use the generic patch route.

Wiz capability registry confirms:
- RetroArch cfg/autoconfig is Wiz writable via `wizard_generic_config_writer` at `backend/services/wiz_constitution.py:143-155`.
- Dolphin GCPadNew is a guarded Wiz lane at lines 157-169.
- Cemu controller profile is a guarded, process-close-required Wiz lane at lines 171-183.
- PCSX2 keyboard/SDL Pad1 is a dedicated preview/apply/restore lane targeting `LaunchBox/Emulators/PCSX2/inis/PCSX2.ini` at lines 185-203.
- RPCS3 pad YAML is a Wiz generic writer lane at lines 205-216.
- Redream, DuckStation, PPSSPP, and Yuzu are Wiz generic writer lanes at lines 219-272.
- MAME arcade controls are route-only to Chuck, not Wiz writable, at lines 286-295.
- The all-emulator check prompt names RetroArch, Dolphin, Cemu, PCSX2, RPCS3, Redream, DuckStation, PPSSPP, and Yuzu at lines 413-416.

Console router target metadata mirrors those Wiz lanes: `WIZARD_TARGET_CANDIDATE_PATHS` lists Dolphin, Cemu, RPCS3, Redream, DuckStation, PPSSPP, and Yuzu targets at `backend/routers/console.py:653-664`, and portable PCSX2 candidate paths at lines 666-669. The read-only wizard-target preview says it writes no emulator configs at lines 776-783 and defers non-RetroArch targets to the guarded first-screen Auto-Configure flow at lines 835-855.

Chuck-owned MAME writer surface is separate: `backend/routers/controller.py` previews MAME XML without writing at lines 1483-1529, writes `Emulators/MAME/cfg/default.cfg` only after config scope/path checks at lines 1543-1603, and has an ephemeral hot-swap lane writing `live_session.cfg` rather than overwriting `default.cfg` at lines 1698-1724. `backend/services/mame_hot_swap.py` documents the same ephemeral strategy at lines 4-13 and line 16.

Per-emulator launch adapter files present for the wave context: `backend/services/adapters/retroarch_adapter.py`, `dolphin_adapter.py`, `cemu_adapter.py`, `pcsx2_adapter.py`, `ppsspp_adapter.py`, `duckstation_adapter.py`, `rpcs3_adapter.py`, `yuzu_adapter.py`, `redream_adapter.py`, `hypseus_adapter.py`, `model2_adapter.py`, `supermodel_adapter.py`, `teknoparrot_adapter.py`, `teknoparrot_loader_adapter.py`, and `teknoparrot_universal_adapter.py`.

## Named Gaps

- `LaunchBox\Emulators\dolphin-emu` has `PauseOnFocusLost = False`, but LaunchBox's `Dolphin` entry points at missing `..\Emulators\Dolphin\Dolphin.exe`; write-wave scope must decide whether `dolphin-emu` is live through another path.
- Dolphin Controller 2412 has no `PauseOnFocusLost` key in the 10-line live `Dolphin.ini`; adding a key should be fixture-gated.
- Cemu, Redream, RPCS3, MAME, Hypseus, Model 2, Super Model, and TeknoParrot did not expose a local focus-loss pause/mute key in the audited live configs.
- Super Model binds F9 to decrease music volume in docs, which collides with Dewey summon.
- RetroArch binds F9 to audio mute in all audited RetroArch configs; advisor lean was to keep this for v1, but it is an explicit behavior collision.
- Several LaunchBox emulator entries point to missing local executable paths: `..\Emulators\Dolphin\Dolphin.exe`, `..\Emulators\PCSX2 Joystick\pcsx2-qt.exe`, `..\Emulators\PPSSPP\PPSSPPWindows64.exe`, `..\Emulators\Cemu\Cemu.exe`, `..\Emulators\TeknoParrot .140\TeknoParrotUi.exe`, and `..\Emulators\TeknoParrot .237\TeknoParrotUi.exe`.

## Proposed Flip List

Proposal only; no config was changed.

| File | Key | Current -> proposed | Writer | Risk notes |
| --- | --- | --- | --- | --- |
| `W:\Arcade Assistant Master Build\LaunchBox\Emulators\dolphin-emu\dolphin-emu\User\Config\Dolphin.ini` | `PauseOnFocusLost` | `False` -> `True` | Wiz Dolphin guarded lane or explicit pause-wave Dolphin writer | Path may not be invoked by LaunchBox; verify before writing. |
| `W:\Arcade Assistant Master Build\Emulators\Dolphin Tri-Force\User\Config\Dolphin.ini` | `PauseOnFocusLost` | `False` -> `True` | Wiz Dolphin guarded lane or explicit pause-wave Dolphin writer | Live mapped lane; validate focus-trigger behavior on hardware. |
| `W:\Arcade Assistant Master Build\LaunchBox\Emulators\dolphin-2412-x64\Dolphin-x64\User\Config\Dolphin.ini` | `PauseOnFocusLost` | missing -> `True` | Needs fixture-gated Dolphin 2412 writer decision | Key is absent; do not add blind without grammar fixture. |
| `W:\Arcade Assistant Master Build\LaunchBox\Emulators\PCSX2\inis\PCSX2.ini` | `PauseOnFocusLoss` | `false` -> `true` | Dedicated PCSX2 preview/apply/restore lane | Same file carries other UI/VM settings; use preview hash gate. |
| `W:\Arcade Assistant Master Build\LaunchBox\Emulators\PPSSPPGold\memstick\PSP\SYSTEM\ppsspp.ini` | `PauseOnLostFocus` | `False` -> `True` | Wizard generic patch writer | Controller entry is live; drive-level PPSSPP entry is missing. |
| `W:\Arcade Assistant Master Build\LaunchBox\Emulators\PPSSPPGold\memstick\PSP\SYSTEM\ppsspp.ini` | `PauseWhenMinimized` | `False` -> `True` | Wizard generic patch writer | Minimize semantics are separate from overlay focus; bench verify. |
| `W:\Arcade Assistant Master Build\LaunchBox\Emulators\yuzu\user\config\qt-config.ini` | `pauseWhenInBackground` | `false` -> `true` | Wizard generic patch writer | Strong native fit for focus-on-reveal. |
| `W:\Arcade Assistant Master Build\LaunchBox\Emulators\yuzu\user\config\qt-config.ini` | `muteWhenInBackground` | `false` -> `true` | Wizard generic patch writer | Useful fallback if pause timing is imperfect; verify no double-mute annoyance. |
| `W:\Arcade Assistant Master Build\Emulators\Duckstation\settings.ini` | `PauseOnFocusLoss` | `false` -> `true` | Wizard generic patch writer | Strong native fit for focus-on-reveal. |
| `frontend/electron/main.cjs` | `forceRevealWindow()` focus behavior | no `win.focus()` -> call `win.focus()` on reveal | Product code wave, not Wiz | This is the trigger for native pause-on-focus-loss lanes; hide focus restoration must be live-verified. |
| RetroArch audited configs | `pause_nonactive` | already `true` -> no flip | Wizard generic patch writer if future drift | Keep as-is for v1. |
| RetroArch audited configs | `input_audio_mute` | `f9` -> keep for v1 unless Greg rebinding ruling changes | Wizard generic patch writer if changed | Collision is currently beneficial instant silence; document user-facing behavior. |
| Super Model | `Pause` / audio volume hotkeys | manual `Alt-P`; F9 decreases music volume -> no automatic flip found | Needs ownership ruling | No focus-loss key found; F9 collision likely argues against using F9 inside Supermodel itself. |
| MAME, Hypseus, Model 2, Cemu, Redream, RPCS3, TeknoParrot | no local focus-loss pause key found | no proposed config flip | Needs ownership ruling | Use named honest gaps or a separate app-level mute/pause strategy after live verification. |
