# WIZARD-AUDIT Evidence: Console Wizard Architecture

Date: 2026-06-13
Branch audited: `chore/golden-prep-2026-06`
HEAD audited: `46187c0`
Scope: read-only architecture evidence, one report file, no commit.

## Executive Finding

The live Console Wizard is a broad but coherent console/gamepad configuration workbench. It is not just a thin UI over one emulator. It owns a curated Wizard domain for controller and emulator input configuration, while Chuck remains the owner for arcade/cabinet physical control truth.

Recommendation: **EXTRACT 2-3 SECTIONS**.

The current size is partly justified by the breadth of ownership, guarded write flows, and cross-emulator evidence surfaces. However, `ConsoleWizardPanel.jsx` still carries several separable orchestration systems inline. The lowest-risk extractions are voice/STT plumbing, gamepad diagnostic polling, and the Cemu controller-profile orchestration that already has a separate lane component.

## Preflight Evidence

| Check | Result |
|---|---|
| `pwd` | `W:\Arcade Assistant Master Build\Arcade Assistant Local` |
| `git branch --show-current` | `chore/golden-prep-2026-06` |
| `git rev-parse --short HEAD` | `46187c0` |
| expected branch/HEAD | matched work order |
| initial dirty state | `ROLLING_LOG.md`, `docs/golden-drive-execution-plan-2026-06-09.md`, untracked `%TEMP%/` |

No product source, runtime config, `frontend/dist`, Supabase/RLS, or Website resources were edited for this audit.

## NotebookLM Context And Live Conflicts

NotebookLM Console Wizard context confirms the intended architecture: Wizard is an authorized console/gamepad transformation surface for controller configuration, emulator settings, profile/preset switching, guided workflows, and validation-before-apply.

NotebookLM Architecture context confirms the boundary rule: Wizard configures console/gamepad emulator controls; Chuck owns arcade/cabinet physical truth. The Wizard should not write Chuck core state.

Live repo conflicts with older NotebookLM memory:

| Topic | Older NotebookLM memory | Live repo evidence | Audit conclusion |
|---|---|---|---|
| Active lanes | MAME, RetroArch, Dolphin named as primary Wizard lanes | Default-visible Wizard domains are RetroArch, Dolphin, Cemu, PCSX2, RPCS3, Redream, DuckStation, PPSSPP, and Yuzu in `backend/services/console_wizard_domains.py:52` | Older memory is stale. MAME is Chuck-owned/excluded in the live boundary. |
| Chuck sync UI | Frontend may disable Chuck sync with `chuckStatus: null` | `ConsoleWizardPanel.jsx` has Chuck status state and `/status/chuck` / `sync-from-chuck` flows at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:1642`, `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6013`, and `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6113` | Older memory is stale. Live code has guarded Chuck sync plumbing. |
| File name | References to older `ConsoleWizard.jsx` / ArcadeWizard paths | Live UI entry is `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:1523` | Live repo is source of truth. |
| Xenia/Vita3K | Not consistently classified | Live domain policy marks both deferred/non-actionable at `backend/services/console_wizard_domains.py:590` and `backend/services/console_wizard_domains.py:617` | Deferred lanes exist as evidence/preview surfaces, not default write lanes. |

## Counting Method Note

PowerShell line counts differ by method. `Measure-Object -Line` reports newline-terminated lines. `Get-Content.Count` reports physical records. For `ConsoleWizardPanel.jsx`, the physical count is `7,663` lines and `294,714` bytes, while `Measure-Object -Line` reports `7,178` lines. The work order's previously discovered `7,178` line count was therefore a counting artifact, not the physical file length. The advisor's stale `7,664` estimate is effectively one line off by physical count, but its byte estimate is low.

## Source Inventory

All files under `frontend/src/panels/console-wizard/` were read for inventory. Line counts below use physical `Get-Content.Count`; bytes use `Get-Item.Length`.

| File | Lines | Bytes | Purpose | Emulator ownership | Key exports | API ownership | Local state ownership |
|---|---:|---:|---|---|---|---|---|
| `ActivityLogTab.jsx` | 84 | 3,976 | Activity stream rendering | Shared Wizard UI | `ActivityLogTab` at `frontend/src/panels/console-wizard/ActivityLogTab.jsx:17` | none | 1 local state hook |
| `auto-configure.css` | 220 | 4,601 | Auto-configure section styles | N/A | CSS selectors | none | none |
| `AutoConfigureSection.jsx` | 385 | 14,416 | Controller scan and auto-configure UI | All visible Wizard domains | `AutoConfigureSection` at `frontend/src/panels/console-wizard/AutoConfigureSection.jsx:118` | Calls parent `fetchJSON` against `/devices` and `/auto-configure-all` | 6 local state hooks |
| `CemuControllerProfileLane.jsx` | 1,200 | 46,386 | Guarded Cemu controller-profile lane | Cemu | `CemuControllerProfileLane` at `frontend/src/panels/console-wizard/CemuControllerProfileLane.jsx:361` | prop-driven | none |
| `CitraControllerConfigLane.jsx` | 158 | 8,046 | Citra preview/edit surface | Excluded standalone; 3DS through RetroArch core | `CitraControllerConfigLane` at `frontend/src/panels/console-wizard/CitraControllerConfigLane.jsx:48` | prop-driven | 2 local state hooks |
| `console-wizard.css` | 3,234 | 62,832 | Main Console Wizard styling | N/A | CSS selectors | none | none |
| `ConsoleWizardPanel.jsx` | 7,663 | 294,714 | Main panel, API orchestration, preview/apply/restore, voice, tabs | All Wizard domains and boundary routing | `ConsoleWizardPanel` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:1523` | Owns `ENDPOINTS` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:495` and `fetchJSON` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:1868` | 99 local state hooks |
| `ControllerSVG.jsx` | 308 | 12,040 | Gamepad diagram and live button display | Read-only input diagnostics | default memo export at `frontend/src/panels/console-wizard/ControllerSVG.jsx:308` | none | 1 local state hook |
| `DashboardTab.jsx` | 974 | 49,560 | Health, emulator cards, capability dashboard | All Wizard domains | `DashboardTab` at `frontend/src/panels/console-wizard/DashboardTab.jsx:282` | prop-driven | none |
| `DolphinGcpadNewLane.jsx` | 796 | 37,571 | Dolphin GCPadNew structured lane | Dolphin | `DolphinGcpadNewLane` at `frontend/src/panels/console-wizard/DolphinGcpadNewLane.jsx:254` | prop-driven | 4 local state hooks |
| `DuckStationControllerConfigLane.jsx` | 163 | 7,541 | Generic INI lane | DuckStation | `DuckStationControllerConfigLane` at `frontend/src/panels/console-wizard/DuckStationControllerConfigLane.jsx:37` | prop-driven | 2 local state hooks |
| `FlycastControllerConfigLane.jsx` | 166 | 8,545 | Flycast preview lane | Dreamcast audit fallback only | `FlycastControllerConfigLane` at `frontend/src/panels/console-wizard/FlycastControllerConfigLane.jsx:56` | prop-driven | 2 local state hooks |
| `gamepad-setup.css` | 755 | 17,521 | Guided gamepad setup overlay styles | Read-only input diagnostics | CSS selectors | none | none |
| `GamepadSetupOverlay.jsx` | 1,170 | 45,737 | Guided gamepad setup and preferences | Wizard handheld/gamepad input | `GamepadSetupOverlay` at `frontend/src/panels/console-wizard/GamepadSetupOverlay.jsx:203` | Uses parent/fallback API for profiles, preferences, canonical state | 25 local state hooks |
| `PCSX2ControllerConfigLane.jsx` | 262 | 11,986 | PCSX2 keyboard/SDL lane | PCSX2 | `PCSX2ControllerConfigLane` at `frontend/src/panels/console-wizard/PCSX2ControllerConfigLane.jsx:67` | prop-driven | none |
| `PPSSPPControllerConfigLane.jsx` | 201 | 9,968 | Generic INI lane | PPSSPP | `PPSSPPControllerConfigLane` at `frontend/src/panels/console-wizard/PPSSPPControllerConfigLane.jsx:64` | prop-driven | 2 local state hooks |
| `previewLaneSafety.jsx` | 130 | 5,830 | Preview redaction and safe display helpers | All preview lanes | `safeDisplayText`, `Fact`, metadata helpers at `frontend/src/panels/console-wizard/previewLaneSafety.jsx:80` | none | none |
| `RedreamControllerConfigLane.jsx` | 168 | 7,842 | Generic config lane | Redream | `RedreamControllerConfigLane` at `frontend/src/panels/console-wizard/RedreamControllerConfigLane.jsx:42` | prop-driven | 2 local state hooks |
| `RPCS3ControllerConfigLane.jsx` | 203 | 10,012 | Generic YAML lane | RPCS3 | `RPCS3ControllerConfigLane` at `frontend/src/panels/console-wizard/RPCS3ControllerConfigLane.jsx:66` | prop-driven | 2 local state hooks |
| `VisualDiffTab.jsx` | 211 | 9,949 | Preview diff display | All preview lanes | `VisualDiffTab` at `frontend/src/panels/console-wizard/VisualDiffTab.jsx:28` | prop-driven | 2 local state hooks |
| `Vita3KControllerConfigLane.jsx` | 159 | 8,123 | Deferred preview lane | Vita3K deferred | `Vita3KControllerConfigLane` at `frontend/src/panels/console-wizard/Vita3KControllerConfigLane.jsx:49` | prop-driven | 2 local state hooks |
| `wizCapabilityConstitution.js` | 517 | 21,533 | Capability registry and routing constitution | All Wizard domains plus route-only boundaries | registry exports at `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:69` | none | none |
| `wizChips.js` | 39 | 1,275 | Wizard prompt chips | UI prompts | `WIZ_CHIPS` at `frontend/src/panels/console-wizard/wizChips.js:8` | none | none |
| `wizContextAssembler.js` | 610 | 27,386 | AI context assembler for Wiz | Wizard-owned context and Chuck boundary state | `assembleWizContext` at `frontend/src/panels/console-wizard/wizContextAssembler.js:429` | Owns context fetch surface at `frontend/src/panels/console-wizard/wizContextAssembler.js:23` | none |
| `WizNavSidebar.css` | 151 | 3,701 | Navigation sidebar styles | N/A | CSS selectors | none | none |
| `WizNavSidebar.jsx` | 47 | 2,079 | Wizard navigation shell | UI only | `WizNavSidebar` at `frontend/src/panels/console-wizard/WizNavSidebar.jsx:11` | prop-driven | none |
| `XeniaControllerConfigLane.jsx` | 159 | 8,104 | Deferred preview lane | Xenia deferred | `XeniaControllerConfigLane` at `frontend/src/panels/console-wizard/XeniaControllerConfigLane.jsx:49` | prop-driven | 2 local state hooks |
| `YuzuControllerConfigLane.jsx` | 158 | 8,016 | Generic INI lane | Yuzu | `YuzuControllerConfigLane` at `frontend/src/panels/console-wizard/YuzuControllerConfigLane.jsx:48` | prop-driven | 2 local state hooks |

## `ConsoleWizardPanel.jsx` Section Map

| Lines | Section | Evidence |
|---:|---|---|
| 1-6 | Extraction TODO and monolith warning | File header says this is a ~7100-line monolith with Dolphin, PCSX2, generic lanes, and voice/STT plumbing in `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:1` |
| 7-67 | Imports and persona context | React imports, lane imports, `WIZ_PERSONA`, context assembler, capability registry |
| 69-218 | Voice/audio constants and base64 helpers | Voice constants and audio conversion helpers begin at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:69` |
| 219-330 | Gamepad diagnostic helpers | `readWizardDiagnosticGamepadSnapshot()` and `navigator.getGamepads()` logic at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:276` and `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:288` |
| 331-438 | Utility helpers and status helpers | Mixed panel utility layer before API constants |
| 439-532 | API constants and endpoint constitution | `API_BASE` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:439`; `ENDPOINTS` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:495` |
| 533-883 | Ownership filters and Wizard/Chuck boundaries | `CHUCK_OWNED_EMULATOR_IDS` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:667`; deferred set starts at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:691`; executable actions at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:882` |
| 884-1522 | Preview/apply helper types and lane utility functions | Cemu and lane helper functions live before the component body |
| 1523-1703 | Component start and state declarations | `ConsoleWizardPanel()` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:1523`; health, Chuck, preview, voice, diagnostic, and lane states follow |
| 1795-1905 | Activity log and fetch wrapper | `logEvent()` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:1795`; `fetchJSON()` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:1868` |
| 1919-2780 | Generic and emulator preview handlers | Dolphin, Yuzu, Citra, Xenia, Vita3K, Flycast, RPCS3, PPSSPP, generic preview/apply/restore, DuckStation, Redream handlers |
| 2787-4375 | Cemu guarded controller-profile orchestration | Cemu preview, backup list/create, proposed config, apply plan, apply, and restore flows |
| 4378-5155 | Dolphin apply/restore and PCSX2 handlers | Dolphin apply/restore and PCSX2 preview/apply/restore flows |
| 5514-5845 | Capability action dispatcher | `recordActivity()` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:5514`; `handleWizardCapabilityAction()` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:5526`; auto-execution guard at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:5837` |
| 5873-6511 | Refresh, preview, apply, restore orchestration | `refreshAll()` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:5873`; `handlePreview()` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6070`; `handleApplyPreview()` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6207`; `handleRestoreAll()` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6407` |
| 6525-6889 | Voice, TTS, STT, and chat plumbing | `speakText()` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6525`; `sendVoiceMessage()` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6603`; `handleVoiceTranscript()` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6616`; microphone hardening comment at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6680` |
| 6889-6958 | Device scan and device routing | `handleDetectControllers()` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6889`; `handleWizardDeviceRoutingChange()` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6940` |
| 6979-7078 | Effects and Dewey handoff | Dewey handoff fetch to `/api/local/dewey/handoff/console_wizard` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:7006` |
| 7084-7310 | Memoized render state and tab orchestration | `filteredEmulators` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:7104`; `DashboardTab` render starts at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:7155`; `GamepadSetupOverlay` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:7304` |
| 7316-7476 | Outer JSX, AutoConfigure, engineering sidebar | Header states Wizard/Chuck split at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:7324`; `chuckMappingMissing` banner at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:7364`; `AutoConfigureSection` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:7419`; `EngineeringBaySidebar` uses `assembleWizContext` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:7470` |
| 7485-7644 | Preview modal nested component | `PreviewModal` nested component begins at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:7485` |

## Emulator Coverage Matrix

| Emulator/domain | Live Wizard status | UI lane/evidence | Backend policy/evidence | Write shape |
|---|---|---|---|---|
| RetroArch | Default-visible Wizard domain | Generic capability path through `WIZ_GENERIC_WRITER_CAPABILITY_TO_EMULATOR` in `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:69` | Default-visible at `backend/services/console_wizard_domains.py:52`; policy begins `backend/services/console_wizard_domains.py:284` | Generic preview/apply/restore |
| Dolphin | Default-visible Wizard domain | `DolphinGcpadNewLane.jsx`; endpoints at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:500` | Policy begins `backend/services/console_wizard_domains.py:307`; route handlers at `backend/routers/console_wizard.py:3752`, `backend/routers/console_wizard.py:3786`, `backend/routers/console_wizard.py:3854` | Structured GCPadNew preview/apply/restore |
| Cemu | Default-visible guarded Wizard domain | `CemuControllerProfileLane.jsx`; endpoints at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:516` | Policy begins `backend/services/console_wizard_domains.py:345`; guarded route family begins `backend/routers/console_wizard.py:3896` | Structured controller profile with backups and apply plan |
| PCSX2 | Default-visible Wizard domain | `PCSX2ControllerConfigLane.jsx`; endpoints at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:503` | Policy begins `backend/services/console_wizard_domains.py:432`; routes begin `backend/routers/console_wizard.py:3658` | Dedicated keyboard/SDL Pad1 preview/apply/restore |
| RPCS3 | Default-visible Wizard domain | `RPCS3ControllerConfigLane.jsx`; preview endpoint at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:511` | Policy begins `backend/services/console_wizard_domains.py:374` | Generic YAML preview/apply/restore |
| DuckStation | Default-visible Wizard domain | `DuckStationControllerConfigLane.jsx`; endpoint at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:513` | Policy begins `backend/services/console_wizard_domains.py:457` | Generic INI preview/apply/restore |
| PPSSPP | Default-visible Wizard domain and handheld | `PPSSPPControllerConfigLane.jsx`; endpoint at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:512` | Handheld set at `backend/services/console_wizard_domains.py:64`; policy begins `backend/services/console_wizard_domains.py:485` | Generic INI preview/apply/restore |
| Yuzu | Default-visible Wizard domain | `YuzuControllerConfigLane.jsx`; endpoint at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:506` | Policy begins `backend/services/console_wizard_domains.py:508` | Generic INI preview/apply/restore |
| Redream | Default-visible Wizard domain | `RedreamControllerConfigLane.jsx`; endpoint at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:514` | Policy begins `backend/services/console_wizard_domains.py:409` | Generic controller CFG preview/apply/restore |
| Flycast Dreamcast | Audit-only/read-only fallback | `FlycastControllerConfigLane.jsx`; endpoint at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:510` | Audit-only set at `backend/services/console_wizard_domains.py:69`; read-only fallback begins `backend/services/console_wizard_domains.py:784` | Preview-only; not live write |
| Citra | Excluded standalone; 3DS through RetroArch core | `CitraControllerConfigLane.jsx`; endpoint at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:507` | Exclusion begins `backend/services/console_wizard_domains.py:536` | Not default Wizard write |
| Xenia | Deferred | `XeniaControllerConfigLane.jsx`; endpoint at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:508` | Deferred policy begins `backend/services/console_wizard_domains.py:590` | Hidden/non-actionable |
| Vita3K | Deferred handheld | `Vita3KControllerConfigLane.jsx`; endpoint at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:509` | Deferred policy begins `backend/services/console_wizard_domains.py:617` | Hidden/non-actionable |
| MAME | Chuck-owned/excluded | Route-only to Chuck in `WIZ_CAPABILITY_REGISTRY` at `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:263` | Chuck-owned exclusion begins `backend/services/console_wizard_domains.py:664` | No Wizard write |
| MAME gamepad | Chuck-owned/excluded | `CHUCK_OWNED_EMULATOR_IDS` includes gamepad-owned arcade lanes at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:667` | Chuck-owned exclusion begins `backend/services/console_wizard_domains.py:684` | No Wizard write |
| Model 2 / Supermodel / TeknoParrot / Demul / Project64 | Profile inventory exists, not active Wizard default lanes | Profiles exist under `backend/profiles/console_wizard/` | Not default-visible in `backend/services/console_wizard_domains.py:52` | No evidence of active Wizard live-write lane |

The backend live-write list is explicit: `retroarch`, `dolphin`, `cemu`, `pcsx2`, `duckstation`, `ppsspp`, `rpcs3`, `yuzu`, and `redream` are included in `LIVE_WRITE_DOMAIN_IDS` at `backend/services/console_wizard_domains.py:1031`; `flycast_dreamcast` is deliberately excluded at `backend/services/console_wizard_domains.py:1042`.

## Capability Constitution

| Capability ID | Category | Owner / route | Actions | Evidence |
|---|---|---|---|---|
| `gamepad.input_test` | read-only handheld/gamepad diagnostics | `console_wizard_panel_local` | start, cancel | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:94` |
| `retroarch.cfg_autoconfig` | emulator config | Wizard generic writer | preview, apply, restore | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:110` |
| `dolphin.gcpadnew` | emulator config | Wizard structured route | preview, apply, restore | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:125` |
| `cemu.controller_profile` | emulator config | Wizard structured route, guarded | preview, apply, restore | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:140` |
| `pcsx2.keyboard_sdl_pad1` | emulator config | PCSX2 dedicated service | preview, apply, restore | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:155` |
| `rpcs3.pad_yaml` | emulator config | Wizard generic writer | preview, apply, restore | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:176` |
| `redream.controller_cfg` | emulator config | Wizard generic writer | preview, apply, restore | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:191` |
| `duckstation.controller_ini` | emulator config | Wizard generic writer | preview, apply, restore | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:206` |
| `ppsspp.controls_ini` | emulator config | Wizard generic writer | preview, apply, restore | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:221` |
| `yuzu.controller_ini` | emulator config | Wizard generic writer | preview, apply, restore | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:236` |
| `launchbox.platform_xml` | route-only boundary | LoRa | explain | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:251` |
| `mame.arcade_controls` | route-only boundary | Chuck | open_chuck, explain | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:263` |
| `pcsx2.ui_ini` | read-only context | Wizard context | explain | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:275` |

Special maps:

| Map | Live values | Evidence |
|---|---|---|
| Executable config actions | `preview`, `apply`, `restore` | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:1` |
| Generic writer map | RetroArch, RPCS3, Redream, DuckStation, PPSSPP, Yuzu | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:69` |
| Structured writer map | Dolphin, Cemu | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:78` |
| PCSX2 special capability | `pcsx2.keyboard_sdl_pad1` | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:83` |
| Input test special capability | `gamepad.input_test` | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:88` |
| Routing triggers | Arcade terms route to Chuck; light gun terms route to Gunner; LED terms route to Blinky | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:398` |
| Context registry export | capability registry prepared for AI context | `frontend/src/panels/console-wizard/wizCapabilityConstitution.js:503` |

## AI Context Surface

`wizContextAssembler.js` is the live context surface for the engineering bay. It is domain-aware rather than raw-file-aware.

| Surface | Evidence | Notes |
|---|---|---|
| Fetch endpoints | `frontend/src/panels/console-wizard/wizContextAssembler.js:23` | Health, emulators, generate-configs status, controllers, Chuck sync, and cabinet context |
| Chuck-owned set | `frontend/src/panels/console-wizard/wizContextAssembler.js:48` | Includes `mame_gamepad` and other Chuck/cabinet domains |
| Wizard-owned set | `frontend/src/panels/console-wizard/wizContextAssembler.js:58` | RetroArch, Dolphin, Cemu, PCSX2, RPCS3, Redream, DuckStation, PPSSPP, Yuzu |
| Deferred set | `frontend/src/panels/console-wizard/wizContextAssembler.js:69` | `retroarch_gamepad`, `xenia`, `vita3k` |
| Default-domain filter | `frontend/src/panels/console-wizard/wizContextAssembler.js:106` | Hides Chuck-owned and deferred domains by default |
| Fetch discipline | `frontend/src/panels/console-wizard/wizContextAssembler.js:401` | `safeFetch` returns structured status/failure data rather than throwing through the caller |
| Main assembler | `frontend/src/panels/console-wizard/wizContextAssembler.js:429` | Assembles mode, session, capability registry, behavior rules, ownership model, fetched statuses, actions |
| Parallel fetch block | `frontend/src/panels/console-wizard/wizContextAssembler.js:493` | Pulls health, emulator list, controllers, Chuck sync, cabinet context, and write status |
| Available actions | `frontend/src/panels/console-wizard/wizContextAssembler.js:590` | Exposes refresh, open Chuck, run diagnostics, open emulator lane, and route specialist actions |

Chuck comparison:

| Assembler | Focus | Evidence | Difference |
|---|---|---|---|
| Wiz | Emulator capability/write context | `frontend/src/panels/console-wizard/wizContextAssembler.js:429` | Builds Wizard capability cards, write status, visible emulators, and boundary posture |
| Chuck | Controller hardware and mapping truth | `frontend/src/panels/controller/chuckContextAssembler.js:1`; status API at `frontend/src/panels/controller/chuckContextAssembler.js:27` | Builds board identity, hardware inventory, mapping state, and physical controller truth from `/api/local/controller/status` |

This split matches the live boundary: Wiz can read Chuck sync status and route to Chuck, but Chuck remains the source of physical controller truth.

## Backend Endpoint Cross-Reference

Frontend endpoints are declared in `ConsoleWizardPanel.jsx` at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:495`. The backend implementation is split between `console_wizard.py` and `console.py`.

| Frontend endpoint | Backend route evidence | Status |
|---|---|---|
| `/api/local/console_wizard/emulators` | `backend/routers/console_wizard.py:3198` | implemented |
| `/api/local/console_wizard/generate-configs` | `backend/routers/console_wizard.py:3206` | implemented |
| `/api/local/console_wizard/auto-configure-all` | `backend/routers/console_wizard.py:3465` | implemented |
| `/api/local/console_wizard/sync-from-chuck` | `backend/routers/console_wizard.py:6184` | implemented |
| `/api/local/console_wizard/dolphin/gcpadnew/preview` | `backend/routers/console_wizard.py:3752` | implemented |
| `/api/local/console_wizard/dolphin/gcpadnew/apply` | `backend/routers/console_wizard.py:3786` | implemented |
| `/api/local/console_wizard/dolphin/gcpadnew/restore` | `backend/routers/console_wizard.py:3854` | implemented |
| `/api/local/console_wizard/pcsx2/keyboard/preview` | `backend/routers/console_wizard.py:3658` | implemented |
| `/api/local/console_wizard/pcsx2/keyboard/apply` | `backend/routers/console_wizard.py:3683` | implemented |
| `/api/local/console_wizard/pcsx2/keyboard/restore` | `backend/routers/console_wizard.py:3718` | implemented |
| `/api/local/console_wizard/controller-config-preview/{emulator}` | `backend/routers/console_wizard.py:3613` | implemented |
| `/api/local/console_wizard/controller-config-apply/{emulator}` | `backend/routers/console_wizard.py:3627` | implemented |
| `/api/local/console_wizard/controller-config-restore/{emulator}` | `backend/routers/console_wizard.py:3643` | implemented |
| `/api/local/console_wizard/cemu/controller-profile/preview` | `backend/routers/console_wizard.py:5983` | implemented |
| `/api/local/console_wizard/cemu/controller-profile/backups/list` | `backend/routers/console_wizard.py:6074` | implemented |
| `/api/local/console_wizard/cemu/controller-profile/backups/create` | `backend/routers/console_wizard.py:5382` | implemented |
| `/api/local/console_wizard/cemu/controller-profile/proposed-config` | `backend/routers/console_wizard.py:5736` | implemented |
| `/api/local/console_wizard/cemu/controller-profile/apply-plan` | `backend/routers/console_wizard.py:3896` | implemented |
| `/api/local/console_wizard/cemu/controller-profile/apply` | `backend/routers/console_wizard.py:4412` | implemented |
| `/api/local/console_wizard/cemu/controller-profile/restore` | `backend/routers/console_wizard.py:5165` | implemented |
| `/api/local/console_wizard/set-defaults` | `backend/routers/console_wizard.py:3225` | implemented |
| `/api/local/console_wizard/restore/{emulator}` | `backend/routers/console_wizard.py:6155` | implemented |
| `/api/local/console_wizard/restore-all` | `backend/routers/console_wizard.py:6170` | implemented |
| `/api/local/console_wizard/health` | `backend/routers/console_wizard.py:3237` | implemented |
| `/api/local/console_wizard/devices` | `backend/routers/console_wizard.py:3314` | implemented |
| `/api/local/console_wizard/controllers/all` | `backend/routers/console_wizard.py:3245` | implemented |
| `/api/local/console/gamepad/cabinet-exclusions` | `backend/routers/console.py:1876` | implemented |
| `/api/local/console/profiles` | `backend/routers/console.py:351` | implemented |

Cross-check notes:

- `backend/routers/wizard_mapping.py` and `backend/routers/wizard_router.py` were read for ownership context. They provide older/adjacent Wizard mapping and `/api/wizard` style surfaces, but they are not the owner of the `ConsoleWizardPanel.jsx` `ENDPOINTS` table.
- No missing route was found for the declared `ConsoleWizardPanel.jsx` endpoint table. Parameterized generic endpoints are implemented as `{emulator}` routes.

## Size Justification Analysis

Approximate live breakdown for `ConsoleWizardPanel.jsx`:

| Area | Approximate lines | Architecture reading |
|---|---:|---|
| Imports, persona, audio constants, helper definitions before component | 1,500 | Mixed setup and helper layer. Some helpers are domain-specific enough to justify locality, but gamepad and audio helpers are extractable. |
| State declarations | 180 | Large but understandable given many lanes, preview state, voice state, health, Chuck status, and Cemu guarded flow. |
| Fetch/logging and general UI helpers | 110 | Reasonable panel-level ownership. |
| Generic/emulator-specific preview/apply/restore handlers | 3,500+ | The heaviest region. It reflects real domain breadth, but Cemu alone is a strong extraction candidate. |
| Refresh/apply/restore orchestration | 600+ | Central panel coordination; extraction should be careful because this is the main workflow graph. |
| Voice/STT/TTS plumbing | 360+ | Clear extraction candidate. It has coherent ownership and limited UI coupling. |
| Device scan and routing | 70+ | Could move with gamepad diagnostics. |
| Effects, memoized tab data, outer JSX, modal | 650+ | Mostly acceptable panel composition work, though nested `PreviewModal` is also extractable. |

Verdict: **EXTRACT 2-3 SECTIONS**.

Why not `JUSTIFIED`: the file is almost 300 KB with 99 state hooks, an inline voice subsystem, an inline gamepad diagnostic subsystem, and a very large inline Cemu orchestration block despite having a separate Cemu lane component.

Why not `MAJOR REFACTOR NEEDED`: the architecture already has meaningful seams: lane components, capability registry, preview safety helpers, context assembler, navigation sidebar, auto-configure section, gamepad overlay, and backend domain policy. The risk is local complexity, not a broken ownership model.

Recommended extraction order:

1. Extract voice/STT/TTS plumbing from `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6525` into a hook such as `useWizardVoice`.
2. Extract read-only diagnostic gamepad polling from `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:219` and the scan/routing handlers at `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6889` into `useWizardGamepadDiagnostics`.
3. Extract Cemu controller-profile orchestration from `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:2787` into a companion hook for `CemuControllerProfileLane.jsx`.

## Verification And Scope Check

Static/read-only checks performed:

- Preflight `pwd`, branch, HEAD, and status.
- NotebookLM Console Wizard and Architecture queries.
- Full file inventory under `frontend/src/panels/console-wizard/`.
- Line and byte counts for every Console Wizard file.
- `rg -n` and numbered reads for cited evidence.
- Endpoint cross-reference from frontend `ENDPOINTS` to backend decorators in `backend/routers/console_wizard.py` and `backend/routers/console.py`.
- Backend ownership cross-checks in `backend/routers/wizard_mapping.py`, `backend/routers/wizard_router.py`, and `backend/services/console_wizard_domains.py`.
- Chuck context comparison against `frontend/src/panels/controller/chuckContextAssembler.js`.

Security/scope result:

- Product code/source was not changed.
- Backend source was not changed.
- Frontend source was not changed.
- Config/runtime files were not changed.
- `frontend/dist` was not changed.
- Supabase/RLS was not touched.
- G&G Arcade Website resources were not touched.
- `%TEMP%/` remains untracked and preserved.
- No commit was created for this audit.
