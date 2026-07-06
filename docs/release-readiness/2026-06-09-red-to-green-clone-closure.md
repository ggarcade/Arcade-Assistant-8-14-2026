# Red-To-Green Clone Closure Manifest - 2026-06-09

## Verdict

Arcade Assistant is demo-ready with known physical waivers, but it is not golden-clone-ready yet.

Golden cloning stays blocked until downstairs physical validation proves Gunner, LEDBlinky, Chuck, Wiz, LoRa/Sam, Dewey, Vicky, and Doc on the real cabinet.

## Source Baseline

- Branch: `codex/appliance-readiness-2026-06-08`
- Recovery backup commit: `0913a6756e5562af183e2da42fb902edaf49b20c`
- Backup commit message: `Back up appliance readiness recovery work`
- Live appliance readiness: `degraded`
- Live appliance readiness owner: `Wiz`
- Live appliance readiness summary: `Cabinet readiness is degraded. Main issue: 29/63 configured emulator paths validated.. 1 warning need review.`
- Live cabinet overview: `blocked`
- Live cabinet overview owner: `Gunner`
- Live cabinet overview summary: `Cabinet overview is blocked; highest-impact issue belongs to Gunner: No Retro Shooter light gun is detected.`
- Physical validation summary: `0 physical_verified`, `8 physical_validation_unknown`, `8 software_verified`, `5 dry_run_verified`

## Clone-Critical Non-Repo Assets

These files are outside the application git repository, but they matter for a full W drive clone.

| Asset | Current state | Evidence |
| --- | --- | --- |
| `W:\Arcade Assistant Master Build\LaunchBox\Data\Emulators.xml` | Present | Length `205450`; last write `2026-06-06T01:16:42`; SHA256 `E4373EC973400FFDB6AF0CFFDD8386C39AE60FC62CE762CBCBAAFE7004BEB88B` |
| `W:\Arcade Assistant Master Build\configs\ledblinky\led_channels.json` | Missing | Expected after downstairs LED channel calibration |
| `W:\Arcade Assistant Master Build\LEDBlinky\LEDBlinkyInputMap.xml` | Missing | Expected after `led_channels.json` exists and LEDBlinky export succeeds |
| `W:\Arcade Assistant Master Build\LEDBlinky\LEDBlinky.exe` | Present | Length `1256960`; last write `2024-05-04T17:15:20`; SHA256 `3ADC433253022936D542CBDA83BB6431329E8EDA7630488C237B429526ADB09B` |

## Red Items Before Golden Clone

- **Gunner:** blocked until a real Retro Shooter gun or receiver is connected, scanned, assigned, calibrated, and status-proven.
- **LEDBlinky:** software-ready/physical-pending. LED-Wiz detection and LEDBlinky.exe process evidence are not the same thing as real LED output proof.
- **Chuck:** degraded/needs setup until the real cabinet encoder is detected, learned, applied, and rolled back successfully.
- **Wiz:** degraded because only `29/63` configured emulator paths validate. The chosen policy is to install or restore missing paths, not waive them.
- **LoRa/Sam:** software-ready, but still need real cabinet launch matrix and score/session capture proof.
- **Dewey/Vicky/Doc:** software-ready, but still need live cabinet voice/media/readiness proof before golden clone.
- **LaunchBox XML drift:** `Emulators.xml` is clone-critical and not protected by app git alone.

## Missing Emulator Path Manifest

Doc's live readiness reports `29/63 configured emulator paths validated`. The saved emulator inventory currently has `64` entries, `30` direct path hits, and `34` missing entries by local path check.

| Emulator | Configured path | Expected resolved path |
| --- | --- | --- |
| Vita3K | `..\Emulators\Vita3K\Vita3K.exe` | `W:\Arcade Assistant Master Build\Emulators\Vita3K\Vita3K.exe` |
| Dolphin | `..\Emulators\Dolphin\Dolphin.exe` | `W:\Arcade Assistant Master Build\Emulators\Dolphin\Dolphin.exe` |
| PCSX2 Joystick | `..\Emulators\PCSX2 Joystick\pcsx2-qt.exe` | `W:\Arcade Assistant Master Build\Emulators\PCSX2 Joystick\pcsx2-qt.exe` |
| Ryujink Joystick | `..\Emulators\Ryujinx JS\Ryujinx.lnk` | `W:\Arcade Assistant Master Build\Emulators\Ryujinx JS\Ryujinx.lnk` |
| OpenBOR | `..\Roms\OPENBOR\Start OpenBOR.bat` | `W:\Arcade Assistant Master Build\Roms\OPENBOR\Start OpenBOR.bat` |
| Xenia | `..\Emulators\Xenia\xenia.exe` | `W:\Arcade Assistant Master Build\Emulators\Xenia\xenia.exe` |
| Rocket Launcher | `..\Emulators\RocketLauncher\RocketLauncher.exe` | `W:\Arcade Assistant Master Build\Emulators\RocketLauncher\RocketLauncher.exe` |
| Fusion | `..\Emulators\Fusion\Fusion.exe` | `W:\Arcade Assistant Master Build\Emulators\Fusion\Fusion.exe` |
| Teknoparrot Initial D Zero | `..\Emulators\TeknoParrot .140\TeknoParrotUi.exe` | `W:\Arcade Assistant Master Build\Emulators\TeknoParrot .140\TeknoParrotUi.exe` |
| Teknoparrot 237 | `..\Emulators\TeknoParrot .237\TeknoParrotUi.exe` | `W:\Arcade Assistant Master Build\Emulators\TeknoParrot .237\TeknoParrotUi.exe` |
| Mupen64 | `..\Emulators\Mupen64\RMG.exe` | `W:\Arcade Assistant Master Build\Emulators\Mupen64\RMG.exe` |
| Demul Arcade | `..\Emulators\Demul 0.7\demul.exe` | `W:\Arcade Assistant Master Build\Emulators\Demul 0.7\demul.exe` |
| ScummVM | `..\Roms\SCUMMVM\ScummVMLauncher.exe` | `W:\Arcade Assistant Master Build\Roms\SCUMMVM\ScummVMLauncher.exe` |
| MFME 19 | `..\Emulators\MFME 19\MFME\MFME.exe` | `W:\Arcade Assistant Master Build\Emulators\MFME 19\MFME\MFME.exe` |
| Play! 2x6 | `..\Emulators\Play2x6\Play.exe` | `W:\Arcade Assistant Master Build\Emulators\Play2x6\Play.exe` |
| RetroArch FBNeo RA | `..\Emulators\RetroArch FBNeo RA\retroarch.exe` | `W:\Arcade Assistant Master Build\Emulators\RetroArch FBNeo RA\retroarch.exe` |
| Dolphin Joystick | `..\Emulators\Dolphin Joystick\Dolphin.exe` | `W:\Arcade Assistant Master Build\Emulators\Dolphin Joystick\Dolphin.exe` |
| Demul CDI | `..\Emulators\Demul 0.7 CDI\demul.exe` | `W:\Arcade Assistant Master Build\Emulators\Demul 0.7 CDI\demul.exe` |
| Cemu | `..\Emulators\Cemu\Cemu.exe` | `W:\Arcade Assistant Master Build\Emulators\Cemu\Cemu.exe` |
| Demul | `..\Emulators\Demul 0.7\demul.exe` | `W:\Arcade Assistant Master Build\Emulators\Demul 0.7\demul.exe` |
| Messen | `..\Emulators\Messen\Mesen.exe` | `W:\Arcade Assistant Master Build\Emulators\Messen\Mesen.exe` |
| Dolphin MKA 2 | `..\Emulators\Sega Triforce\Mario Kart Arcade GP 2\DolphinWX.exe` | `W:\Arcade Assistant Master Build\Emulators\Sega Triforce\Mario Kart Arcade GP 2\DolphinWX.exe` |
| Xemu | `..\Emulators\Xemu\xemu.exe` | `W:\Arcade Assistant Master Build\Emulators\Xemu\xemu.exe` |
| AAE | `..\Emulators\AAE\aae.exe` | `W:\Arcade Assistant Master Build\Emulators\AAE\aae.exe` |
| MFME | `..\Emulators\MFME\MFME\MFME.exe` | `W:\Arcade Assistant Master Build\Emulators\MFME\MFME\MFME.exe` |
| Pinball FX | `..\Roms\PINBALL-FX\PinballFX\Binaries\Win64\PinballFX-Win64-Shipping.exe` | `W:\Arcade Assistant Master Build\Roms\PINBALL-FX\PinballFX\Binaries\Win64\PinballFX-Win64-Shipping.exe` |
| PSX MAME | `..\Emulators\PSX MAME\mame.exe` | `W:\Arcade Assistant Master Build\Emulators\PSX MAME\mame.exe` |
| Dolphin MKA 1 | `..\Emulators\Sega Triforce\Mario Kart Arcade GP 1\DolphinWX.exe` | `W:\Arcade Assistant Master Build\Emulators\Sega Triforce\Mario Kart Arcade GP 1\DolphinWX.exe` |
| PPSSPP | `..\Emulators\PPSSPP\PPSSPPWindows64.exe` | `W:\Arcade Assistant Master Build\Emulators\PPSSPP\PPSSPPWindows64.exe` |
| Ryujinx | `..\Emulators\Ryujinx\Ryujinx.exe` | `W:\Arcade Assistant Master Build\Emulators\Ryujinx\Ryujinx.exe` |
| Pinball M | `..\Roms\PINBALL-M\PinballM\Binaries\Win64\PinballM-Win64-Shipping.exe` | `W:\Arcade Assistant Master Build\Roms\PINBALL-M\PinballM\Binaries\Win64\PinballM-Win64-Shipping.exe` |
| CXBX | `..\Emulators\CXBX\cxbxr-ldr.exe` | `W:\Arcade Assistant Master Build\Emulators\CXBX\cxbxr-ldr.exe` |
| Citra | `..\Emulators\Citra\nightly\citra-qt.exe` | `W:\Arcade Assistant Master Build\Emulators\Citra\nightly\citra-qt.exe` |
| Xenia Canary | `..\Emulators\Xenia\xenia_canary.exe` | `W:\Arcade Assistant Master Build\Emulators\Xenia\xenia_canary.exe` |

## Downstairs Golden Clone Gate

Golden clone can proceed only after:

- Doc readiness has no software warnings or blockers.
- Gunner reaches hardware-proven ready with a real Retro Shooter device.
- LEDBlinky has a real channel map, valid XML export, roll-call, output proof, and voice-triggered lighting proof.
- Chuck has real cabinet encoder detection, input learn, apply, and rollback proof.
- Wiz has complete emulator path coverage and a successful handheld controller preview/apply/restore proof.
- LoRa launches the selected games on cabinet paths and Sam captures real score/session evidence.
- Dewey, Vicky, and Doc pass live browser voice/media/readiness proof on the cabinet.

## Software Verification Run

Completed after the recovery backup commit and closure manifest work:

- Backend focused gates: `145 passed`, with known Pydantic/FastAPI deprecation warnings only.
- Wizard frontend Jest gate: `6 passed`.
- LoRa launch-version parser gate: `3 passed`.
- LoRa gateway compatibility gate: `65 passed`.
- Blinky Node appliance source gate: `9 passed`.
- Gateway Blinky verification: passed, LED-Wiz `FAFA:00F0` detected, shim pipe unavailable as expected upstairs.
- Frontend production build: passed, serving SPA build `ea13cd14`.
- Appliance preflight: `READY TO COMMIT`, `0` blockers, `0` warnings.
- Post-closure RC report: `NEEDS ATTENTION` only because physical validation remains `physical_validation_unknown`.
- Live gateway health: `200`, `status: ok`.
- Live Blinky TTS probe through `/api/voice/tts`: `200 audio/mpeg`, non-empty MP3 response.
- Live Doc appliance readiness: `degraded`, owner `Wiz`, due `29/63 configured emulator paths validated.`
- Live cabinet overview: `blocked`, owner `Gunner`, due `No Retro Shooter light gun is detected.`
