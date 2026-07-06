# Console Wizard (Chuck) Panel — Audit

**Date**: 2026-05-28
**Owner**: Chuck (Arcade Panel + Emulator Config + Diagnostics)
**Auditor**: Claude Code (Opus 4.7, 1M context)
**Codebase Hash**: `effc880`

> **Persona note**: The arcade ecosystem has two configuration personas with non-overlapping hardware domains. **Wiz** owns *handheld* controllers (Xbox, 8BitDo, etc.) and lives in the Controller Wizard panel. **Chuck** owns the *arcade control panel itself* (encoder boards: PacToTech, Brook; the buttons and joysticks bolted to the cabinet) + emulator configs + diagnostic mode, and *should* be the owner of this Console Wizard panel. The shared `backend/services/chuck/ai.py` service is invoked by both panels because Chuck's hardware-diagnostic expertise is needed in both places. **That sharing is correct architecture — not a name collision.**

---

## Intent Alignment

Chuck's four promises and the verdict on each:

1. **Detect connected encoder boards dynamically** — **🔴 BROKEN at the UI level.** The detection service exists ([chuck/detection.py](backend/services/chuck/detection.py) at 593 LoC, importing from [pactotech.py](backend/services/chuck/pactotech.py)), and there IS a "Detect Controller" button in the Dashboard tab — **but the button is wired to the wrong endpoint.** It calls `/api/local/console/controllers` → [gamepad_detector.py](backend/services/gamepad_detector.py), which finds USB *gamepads* (Wiz's domain), not encoder boards. **Customer clicks "Detect Controller" on Chuck's panel and gets a list of Xbox/PlayStation gamepads instead of their PacToTech encoder.** This is a wiring mismatch, not a missing feature — the right service exists, the wrong service is called.

2. **Read and repair drifted emulator config files** — **🟡 partial.** Drift *detection* works for 10 emulators (RetroArch, Dolphin, CEMU, RPCS3, Redream, DuckStation, PPSSPP, Yuzu, Vita3K, Xenia) via [console_wizard_manager.py:707-746](backend/services/console_wizard_manager.py:707)'s `restore_emulator(emulator, dry_run=False)`. It diffs current configs against snapshots in `configs/console_wizard/defaults/{emulator}`, creates timestamped backups, and writes. Three caveats: **(a)** there's no explicit "Repair" button in the UI — the action is labeled "Restore Wizard Snapshots" which is operationally identical but linguistically different from the customer-facing promise of "Chuck fixes my config." **(b)** TeknoParrot is *excluded* from the restore chain ([console_wizard_manager.py:55-82](backend/services/console_wizard_manager.py:55) hardcodes the emulator list and omits TeknoParrot). **(c)** MAME isn't in the explicit list either; it's restored via the RetroArch path when MAME runs in RetroArch, but standalone MAME drift can't be repaired through this UI today.

3. **Dashboard shows health status of all emulator configs** — **🟢 works.** The Dashboard tab renders 11 emulator "Lane" components (CemuControllerProfileLane, CitraControllerConfigLane, DolphinGcpadNewLane, DuckStationControllerConfigLane, FlycastControllerConfigLane, PCSX2ControllerConfigLane, PPSSPPControllerConfigLane, RPCS3ControllerConfigLane, RedreamControllerConfigLane, Vita3KControllerConfigLane, XeniaControllerConfigLane, YuzuControllerConfigLane). Each shows status via [DashboardTab.jsx:316-332](frontend/src/panels/console-wizard/DashboardTab.jsx:316) `describeHealth()` which maps backend status (`modified`, `corrupted_config`, `missing_config`, `no_default_snapshot`) to user-facing messages. This is the most polished piece of the panel.

4. **Hands-free diagnostic mode** — **🔴 not implemented.** The state flag exists at [ConsoleWizardPanel.jsx:1284](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:1284) (`const [wizDiagnosticModeActive, setWizDiagnosticModeActive] = useState(false)`), the setter is passed as a prop at [ConsoleWizardPanel.jsx:6986](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6986), but **no UI element activates it**, **no STT pipeline is wired**, and **`chuck/diagnostics.py` is a health-check framework, not a natural-language diagnostic engine.** Customer cannot say "my player 2 start button doesn't work" and have Chuck respond. The promise is aspirational.

5. **TeknoParrot profiles managed through this panel** — **🟡 wired but feature-flag disabled.** [TeknoParrotTab.jsx](frontend/src/panels/console-wizard/TeknoParrotTab.jsx) exists (190 lines), the backend has `/api/local/console/teknoparrot/{preview,apply,games,schema/{category}}` endpoints, and it calls the well-built [teknoparrot_config_generator.py](backend/services/teknoparrot_config_generator.py) that the LaunchBox audit found is one of the most polished services in the codebase (1,358 LoC, 4 canonical schemas for RACING/LIGHTGUN/FIGHTING/GENERIC). But it's gated behind `ENABLE_INTERNAL_NON_SHIPPING_EMULATOR_TOOLS = false` at [ConsoleWizardPanel.jsx:416](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:416). Customers don't see it.

6. **Visual diff shows what changed** — **🟢 works for preview, no apply.** [VisualDiffTab.jsx](frontend/src/panels/console-wizard/VisualDiffTab.jsx) (211 lines) renders unified diffs from the backend's preview response. The "Preview from Chuck Mapping" button at line 81 fires `/api/local/console_wizard/sync-from-chuck` and shows what would change. There's no in-tab "Apply this diff" button — apply goes through other paths.

7. **Wiz/Chuck domain boundary (Wiz=handheld controllers, Chuck=arcade panel)** — **🟡 architecturally clean, branded inconsistently.** Backend services respect the split: Wiz's Controller Wizard panel calls `chuck_hardware.py` for *its own* hardware diagnostic needs; Console Wizard talks to `console.py` + `console_wizard.py` for arcade-panel config. The shared `chuck/ai.py` is correctly used by both (Chuck IS a real, distinct persona that handles hardware questions wherever they arise). **But the frontend brands Console Wizard with Wiz's identity** ([ConsoleWizardPanel.jsx:33-34](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:33): `WIZ_PERSONA = { id: 'wiz', ... }`, used at line 6979 for the chat sidebar). On a panel whose intent says "Chuck owns the control panel," the user is shown Wiz's avatar and chat. That's a one-line fix worth doing.

**Gap to "done"**: rebrand the panel to Chuck (one constant change), wire "Detect Controller" to `chuck/detection.py` (or add a separate "Detect Encoder Boards" button), build the diagnostic-mode state machine, add TeknoParrot to the restore chain, and split the 270 KB / 7,172-line `ConsoleWizardPanel.jsx`.

---

## Scorecard

| Dimension | Score | Notes |
|-----------|:---:|-------|
| Structure | 3/10 | **270 KB / 7,172 lines / 105 useState hooks** in one component — the **largest single source file in the codebase**, grew 3.4× past the audit-prompt baseline; backend split is reasonable; chuck/ package well-organized |
| Readability | 5/10 | Each Lane component is small and clear; the master panel is unreadable in isolation; persona branding contradicts intent |
| Duplication Viability | 8/10 | All emulator paths derive from `AA_DRIVE_ROOT` via [console_wizard_manager.py:55-82](backend/services/console_wizard_manager.py:55); encoder VID/PID for PacToTech is stubbed (`0x1234`/`0x5678`); otherwise portable |
| Dead Code | 6/10 | One sidebar exists (audit prompt's WizSidebar.jsx is phantom — only WizNavSidebar.jsx is real); 11 Lane components + 4 helper files were absent from the audit prompt; no obvious orphaned services; TeknoParrot tab gated behind disabled flag |
| Consistency | 5/10 | Backend follows preview/apply pattern; chuck/ai.py uses the same SecureAIClient pattern as Dewey/LoRa; **the panel persona is branded "Wiz" on a "Chuck" panel** |
| Testability | 6/10 | `chuck/` package has 5 test files (`test_chuck_ai.py`, `test_chuck_detection.py`, `test_chuck_diagnostics.py`, `test_chuck_input_detector_raw.py`, `test_chuck_mapping.py`); console_wizard router tests exist; ConsoleWizardPanel.jsx with 105 state hooks is essentially unmockable |
| Security | 7/10 | Path traversal guarded on backup restore ([console.py:976-983](backend/routers/console.py:976)); sanctioned-path checks on all writes; `require_scope(request, "config")` on destructive endpoints; non-cryptographic confirmation phrases (`"APPLY AUTO-CONFIGURE ALL"`) rely on frontend honor; PacToTech VID/PID stub means board detection always fails-closed (incidentally secure) |
| Documentation | 5/10 | [controller_system_context.md](backend/services/chuck/controller_system_context.md) embedded in the chuck package; no "config drift architecture" doc; persona-vs-panel ownership undocumented anywhere; the Lane component architecture (11 emulators!) is undocumented |
| **PANEL AVERAGE** | **5.6/10** | The most-complete config-management substrate in the codebase, buried under the largest monolith in the codebase, branded with the wrong persona |

---

## Live Chain Verdicts

### Chain 1: "Repair my drifted MAME config" → 🟡 PARTIAL
- ✅ Button: "Restore Wizard Snapshots" at [DashboardTab.jsx:913-940](frontend/src/panels/console-wizard/DashboardTab.jsx:913)
- ✅ Handler: [ConsoleWizardPanel.jsx:5778-5810](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:5778) `handleRestoreAll` → fetchJSON
- ✅ Endpoint: `/api/local/console_wizard/restore-all` ([console_wizard.py:5764-5775](backend/routers/console_wizard.py:5764))
- ✅ Service: `console_wizard_manager.restore_all(dry_run)` at [console_wizard_manager.py:707-746](backend/services/console_wizard_manager.py:707)
- 🟡 **Coverage gap**: 10 emulators supported, **MAME standalone and TeknoParrot not in the restore chain.** A customer whose standalone MAME drifted clicks the button, gets a success message, and MAME is still broken.
- 🟡 **Branding gap**: The button says "Restore Wizard Snapshots," not "Repair Configs." Functionally equivalent; linguistically misaligned with Chuck's promise.

### Chain 2: "Detect my arcade encoder boards" → 🔴 BROKEN (wrong wiring)
- ✅ Button: [DashboardTab.jsx:437-445](frontend/src/panels/console-wizard/DashboardTab.jsx:437) "Detect Controller"
- ✅ Handler: [ConsoleWizardPanel.jsx:6350-6388](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6350) `handleDetectControllers`
- 🔴 **Wrong endpoint**: hits `/api/local/console/controllers` → [console.py:169-211](backend/routers/console.py:169) → `gamepad_detector.detect_controllers()` (Wiz's USB gamepad scan)
- 🔴 **Right service exists, not wired**: [chuck/detection.py](backend/services/chuck/detection.py) (593 LoC) detects PacToTech/Brook boards via VID/PID, used by `ai.py` and `chuck_hardware.py`, but **the UI button doesn't call it**.
- Fix: either swap the endpoint to a new `/api/local/console/encoder-boards` that calls `chuck/detection.py`, or split into two buttons. ~3 hours.

### Chain 3: "Hands-free diagnostic mode" → 🔴 NOT IMPLEMENTED
- ✅ State exists: [ConsoleWizardPanel.jsx:1284](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:1284) `wizDiagnosticModeActive`
- ✅ Setter passed as prop: [ConsoleWizardPanel.jsx:6986](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6986) `onDiagnosticModeChange={setWizDiagnosticModeActive}`
- 🔴 **No UI toggle** that calls the setter (grep finds the prop, not the activator)
- 🔴 **No voice input wiring** for diagnostic mode (audio recording scaffold exists in the panel, but not connected to a diagnostic flow)
- 🔴 **No STT endpoint** in the diagnostic path
- 🔴 **No intent classifier**: [chuck/ai.py](backend/services/chuck/ai.py) accepts an `isDiagnosisMode` flag at line 560-564 and switches to a `---DIAGNOSIS---` section of the system prompt, but no NLU layer parses "my player 2 button is broken" into "check encoder pin for P2 start"
- 🔴 **[chuck/diagnostics.py](backend/services/chuck/diagnostics.py) is a health-check framework**, not a diagnostic AI engine — it has `HealthStatus` enum + `HealthCheck` dataclass + structured tests, but no orchestration that turns a customer complaint into a diagnosis
- Effort to implement: ~30-40 hours (toggle button, mic wiring, STT, intent classifier, fix proposer, apply-or-skip UX). Substantial.

---

## File Inventory

### Frontend — Console Wizard Panel (30 files; **audit prompt missed 15**)
| Path | Lines | Status |
|------|------:|:---:|
| [ConsoleWizardPanel.jsx](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx) | **7,172** | 🔴 **270 KB — largest single source file in the codebase** |
| [console-wizard.css](frontend/src/panels/console-wizard/console-wizard.css) | 3,107 | ✅ |
| [DashboardTab.jsx](frontend/src/panels/console-wizard/DashboardTab.jsx) | ~700 | ✅ Most-polished tab |
| [GamepadSetupOverlay.jsx](frontend/src/panels/console-wizard/GamepadSetupOverlay.jsx) | 1,042 | ✅ Modal with controller SVG |
| [TeknoParrotTab.jsx](frontend/src/panels/console-wizard/TeknoParrotTab.jsx) | 190 | 🟡 Gated by `ENABLE_INTERNAL_NON_SHIPPING_EMULATOR_TOOLS = false` |
| [VisualDiffTab.jsx](frontend/src/panels/console-wizard/VisualDiffTab.jsx) | 211 | ✅ Preview works; no apply button |
| [ActivityLogTab.jsx](frontend/src/panels/console-wizard/ActivityLogTab.jsx) | 85 | ✅ In-memory event timeline |
| [ControllerSVG.jsx](frontend/src/panels/console-wizard/ControllerSVG.jsx) | 226 | ✅ Used by GamepadSetupOverlay (3 sites) |
| [WizNavSidebar.jsx](frontend/src/panels/console-wizard/WizNavSidebar.jsx) | 47 | ✅ Sole active sidebar |
| [WizNavSidebar.css](frontend/src/panels/console-wizard/WizNavSidebar.css) | — | ✅ |
| `WizSidebar.jsx` / `WizSidebar.css` | — | 🟡 **Audit prompt listed these — they do not exist** |
| [wizChips.js](frontend/src/panels/console-wizard/wizChips.js) | 28 | ✅ |
| [wizContextAssembler.js](frontend/src/panels/console-wizard/wizContextAssembler.js) | 608 | ✅ Large utility; assembles context for AI |
| [wizCapabilityConstitution.js](frontend/src/panels/console-wizard/wizCapabilityConstitution.js) | 520 | ✅ Enum/const registry — **missed by audit prompt** |
| [AutoConfigureSection.jsx](frontend/src/panels/console-wizard/AutoConfigureSection.jsx) | — | ✅ — **missed by audit prompt** |
| [previewLaneSafety.jsx](frontend/src/panels/console-wizard/previewLaneSafety.jsx) | — | ✅ — **missed by audit prompt** |
| [auto-configure.css](frontend/src/panels/console-wizard/auto-configure.css) | — | ✅ — **missed by audit prompt** |
| **11 emulator Lane components** | — | ✅ — **all missed by audit prompt**: CemuControllerProfileLane, CitraControllerConfigLane, DolphinGcpadNewLane, DuckStationControllerConfigLane, FlycastControllerConfigLane, PCSX2ControllerConfigLane, PPSSPPControllerConfigLane, RPCS3ControllerConfigLane, RedreamControllerConfigLane, Vita3KControllerConfigLane, XeniaControllerConfigLane, YuzuControllerConfigLane |

### Backend — Routers
| Path | Lines | Endpoints | Notes |
|------|------:|----------:|-------|
| [console_wizard.py](backend/routers/console_wizard.py) | 5,819 | 30 | Mounted at `/api` (broad prefix!) at [app.py:690](backend/app.py:690) |
| [console.py](backend/routers/console.py) | 1,852 | 27 | Mounted at `/api/local/console`. Imports `controller_cascade`, `teknoparrot_config_generator`, `retroarch_config_generator` |

**3 endpoint paths overlap** between `chuck.py` (`/api/local/chuck`) and `console_wizard.py` (`/api/local/console_wizard`):
- `GET /controller-config-preview/{emulator}`
- `POST /controller-config-apply/{emulator}`
- `POST /controller-config-restore/{emulator}`

These call **different services** ([chuck_config_writer.py](backend/services/chuck_config_writer.py) vs [wizard_config_writer.py](backend/services/wizard_config_writer.py)) so it's not a functional clash, but it's confusing for the frontend, which has to pick a side per emulator.

### Backend — chuck/ Package (4,826 LoC, 11 files — audit prompt listed 9)
| Path | Lines | Status |
|------|------:|:---:|
| [chuck/__init__.py](backend/services/chuck/__init__.py) | 77 | ✅ Clean public API; exports `BoardDetectionService`, `MappingService`, `DiagnosticsService`, `PactoTechBoard` |
| [chuck/ai.py](backend/services/chuck/ai.py) | 977 | ✅ Real AI brain — LLM chain (Claude → Gemini → offline mock), system prompt from disk + OTA patches |
| [chuck/controller_system_context.md](backend/services/chuck/controller_system_context.md) | 128 | ✅ Loaded by `ai.py` |
| [chuck/detection.py](backend/services/chuck/detection.py) | 593 | ✅ **Encoder board detection (NOT called from UI button)** |
| [chuck/diagnostics.py](backend/services/chuck/diagnostics.py) | 511 | 🟡 Health-check framework, **not** a natural-language diagnostic engine |
| [chuck/encoder_state.py](backend/services/chuck/encoder_state.py) | 223 | ✅ Drift tracker; sets `needs_recalibration` flag after 3 mismatches |
| [chuck/input_detector.py](backend/services/chuck/input_detector.py) | 1,463 | ✅ Real-time input listener (keyboard, XInput, raw) — complementary to detection.py, not duplicative |
| [chuck/ipac_service.py](backend/services/chuck/ipac_service.py) | 99 | ✅ — **missed by audit prompt** |
| [chuck/mame_config.py](backend/services/chuck/mame_config.py) | 118 | ✅ — **missed by audit prompt** |
| [chuck/mapping.py](backend/services/chuck/mapping.py) | 571 | ✅ Pin conflict detection + mapping validation |
| [chuck/pactotech.py](backend/services/chuck/pactotech.py) | 194 | 🔴 **VID/PID stubs at lines 27-28**: `VID = "0x1234"`, `PID = "0x5678"` — comment says "replace with vendor provided" but never has |

### Backend — Service
| Path | Lines | Notes |
|------|------:|-------|
| [console_wizard_manager.py](backend/services/console_wizard_manager.py) | 4,005 | The orchestrator — hardcodes 11 emulator config paths + button mappings at lines 55-256 |

### Backend — Shared Services (cross-panel usage)
| Path | Used By |
|------|---------|
| [controller_cascade.py](backend/services/controller_cascade.py) | console.py (line 39-40) — for background sync |
| [teknoparrot_config_generator.py](backend/services/teknoparrot_config_generator.py) | console.py (line 1175+) and LaunchBox |
| [retroarch_config_generator.py](backend/services/retroarch_config_generator.py) | console.py (lines 30-35) and Controller Wizard |

**No split-brain.** Each shared service has a single canonical caller per concern. Console Wizard correctly delegates to shared infrastructure.

---

## Intent Gaps

| Promised | Reality | Status |
|----------|---------|--------|
| Chuck owns the arcade control panel | Backend correctly uses `chuck/ai.py` for diagnostics, but frontend brands the panel with `WIZ_PERSONA` | 🟡 **Branding bug** |
| Detect connected encoder boards dynamically | Service exists; UI button calls **gamepad detection instead** | 🔴 **Wrong wiring** |
| Read & repair drifted emulator configs | Works for 10 emulators (RetroArch, Dolphin, CEMU, RPCS3, Redream, DuckStation, PPSSPP, Yuzu, Vita3K, Xenia) | 🟡 **MAME standalone + TeknoParrot excluded** |
| Dashboard shows health of all emulator configs | 11 Lane components render per-emulator status with `describeHealth()` | 🟢 **Works** |
| Hands-free diagnostic mode | State flag exists; **no UI toggle, no STT, no NLU, no fix proposer** | 🔴 **Not implemented** |
| TeknoParrot profiles managed here | Tab exists, wired to TP config generator | 🟡 **Gated behind disabled flag** |
| Visual diff of config changes | VisualDiffTab renders unified diffs from backend | 🟢 **Preview works; no apply** |

---

## Issues Found (Ranked by Severity)

### 🔴 High

1. **[ConsoleWizardPanel.jsx](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx) is 270 KB / 7,172 lines / 105 useState hooks — the largest single source file in the codebase.**
   The master audit flagged this at 270 KB three weeks ago; **the panel has not been split.** The audit prompt for this panel listed it as 80 KB — that was the baseline from a much earlier audit; the file has grown 3.4× past that. Holds 11 Lane orchestrators + Dashboard wiring + chat sidebar mount + diagnostic-mode state + restore flows + TeknoParrot + visual diff. Cannot be unit-tested as a whole, cannot be reviewed in a PR, cannot be understood without grep. **Extract aggressively** (see Monolith Alert).

2. **"Detect Controller" button calls the wrong service** ([ConsoleWizardPanel.jsx:6350-6388](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6350)).
   Hits `/api/local/console/controllers` (gamepad detection) instead of an endpoint backed by [chuck/detection.py](backend/services/chuck/detection.py) (encoder board detection). Customer on a Chuck panel clicks a Chuck-themed button and gets Wiz's data. ~3 hours: add a `POST /api/local/console/encoder-boards` route in [console.py](backend/routers/console.py) that wraps `chuck.detection.detect_board()`, swap the frontend's endpoint constant, label the button "Detect Encoder Boards" or add a second button for clarity.

3. **Persona branding contradicts intent**: [ConsoleWizardPanel.jsx:33-34](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:33) hardcodes `WIZ_PERSONA = { id: 'wiz', ... }` and uses it at line 6979 for the `EngineeringBaySidebar`. The panel is Chuck's per intent; the chat sidebar shows Wiz. **One-constant fix** (`CHUCK_PERSONA = { id: 'chuck', ... }`), but it requires confirming the Chuck persona has its own prompt + voice in the `BlinkyPersona` family (the persona registry should already define Chuck since chuck/ai.py has the system prompt). ~1 hour.

4. **Hands-free diagnostic mode is not implemented.**
   The state hook exists, the AI prompt branch exists at [chuck/ai.py:560-564](backend/services/chuck/ai.py:560), and nothing in between. No UI toggle, no STT, no intent classifier, no fix proposer. Customers can't get the "diagnostic mode" advertised in the intent. ~30-40 hours to build the pipeline. **Decision needed**: ship as a roadmap item or scope-cut from the intent doc.

5. **TeknoParrot tab gated behind `ENABLE_INTERNAL_NON_SHIPPING_EMULATOR_TOOLS = false`** ([ConsoleWizardPanel.jsx:416](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:416)).
   The backend integration is real (the [teknoparrot_config_generator.py](backend/services/teknoparrot_config_generator.py) is one of the most polished services in the entire codebase — 4 canonical schemas, 20+ arcade panel layouts, preview/apply/backup). The endpoints work. The frontend tab is built. **One feature flag flip away from shipping.** Either flip it after a smoke test or delete the tab.

6. **TeknoParrot and standalone MAME are excluded from the restore chain** ([console_wizard_manager.py:55-82](backend/services/console_wizard_manager.py:55) hardcodes the emulator list).
   Customer whose TeknoParrot profile drifts can't use Chuck's restore. Customer whose standalone MAME config drifts can't either. ~6 hours to add TeknoParrot to the restore chain (it has preview/apply/backup primitives ready); MAME is a different shape and needs its own integration.

7. **PacToTech VID/PID is a stub** at [pactotech.py:27-28](backend/services/chuck/pactotech.py:27): `VID = "0x1234"`, `PID = "0x5678"` with a comment saying "replace with vendor provided." If this is the only encoder detection Chuck supports, **board detection never finds real hardware on any customer cabinet** until those values are corrected. The "wrong wiring" finding in Issue 2 is partly masked by this — even if the right service is wired in, it currently returns empty because the VID/PID is wrong.

### 🟡 Medium

8. **3 endpoint paths overlap** between `chuck.py` and `console_wizard.py` (controller-config preview/apply/restore for each emulator). Different services on each side; no functional clash; **confusing for the frontend** which has to pick a side. Document which side is canonical for each emulator, or unify.

9. **`controller_cascade.py` imported by [console.py:39-40](backend/routers/console.py:39)** but its primary domain is Controller Wizard. Verify whether this is active background-sync infrastructure or vestigial. If active, document.

10. **Confirmation phrases are non-cryptographic.** Endpoints like `/auto-configure-all` require the literal string `"APPLY AUTO-CONFIGURE ALL"` in the payload ([console_wizard.py:110, 5333](backend/routers/console_wizard.py:110), [console_wizard_manager.py:3495](backend/services/console_wizard_manager.py:3495)). Easy to bypass at the proxy level. Add server-issued confirmation tokens with TTL.

11. **`dry_run_default` is runtime-configurable** ([console.py:1024](backend/routers/console.py:1024)) — if `request.app.state.dry_run_default` is False, restore becomes live by default. Document who can set this state and gate.

12. **No "Repair" or "Heal" UI affordance**, only "Restore Wizard Snapshots." Functionally identical to repair; linguistically off from Chuck's promise. Add an alias label or copy-edit the existing one.

13. **`chuck/diagnostics.py` (511 LoC) is mis-named** — it's a health-check framework (HealthStatus/HealthCheck), not the natural-language diagnostic engine the intent implies. Either rename to `health_checks.py` or build the diagnostic engine inside it.

14. **No `/repair` endpoint** — restore goes through `/restore`, `/restore-all`, `/restore/{emulator}` endpoints. The intent's "Chuck repairs" wording isn't matched by any URL. Document or add a `/repair` alias.

15. **DEBUG `print` statements in production** ([input_detector.py:1230, 1239](backend/services/chuck/input_detector.py:1230)). Use `logger.debug`.

### 🟢 Low

16. **Audit prompt's file list is missing 15 files**: the 11 emulator Lane components, `AutoConfigureSection.jsx`, `previewLaneSafety.jsx`, `wizCapabilityConstitution.js`, `auto-configure.css`. Update the internal doc.

17. **Audit prompt lists `WizSidebar.jsx` + `WizSidebar.css`** — neither exists. Same phantom-file pattern as the LED Blinky and Controller Wizard audit prompts.

18. **`detection.py` and `input_detector.py` look duplicative by name but aren't** (board presence vs. input events). Add a one-line module-docstring distinction.

19. **`encoder_state.py:45`** hardcodes `MISMATCH_THRESHOLD = 3` for "needs_recalibration." Make env-tunable.

20. **No `get_chuck_ai_service()` re-export from `chuck/__init__.py`** — callers go via `from backend.services.chuck.ai import get_controller_ai_service` (note: the function name says "controller_ai" but it's Chuck's service). The mismatched name is a small consistency stain.

---

## Monolith Alert

### [ConsoleWizardPanel.jsx](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx) — 7,172 lines / 270 KB / 105 useState hooks

This is **THE worst single file in the codebase** by every measure. Recommended split:

| Extract | Lines | Notes |
|---------|------:|-------|
| `ConsoleWizardPanel.jsx` (core shell) | ~600 | Mount, layout, tab switcher, persona, error boundary |
| `useConsoleWizardState.js` (custom hook) | ~1,500 | The 105 useState hooks, centralized |
| `ConsoleWizardEndpoints.js` | ~300 | The endpoint constants map (~30 endpoints) |
| `ConsoleWizardSync.js` | ~800 | Chuck-sync flows (sync-from-chuck, cabinet-context, status) |
| `ConsoleWizardRestore.js` | ~700 | restore-all, restore-emulator, baseline lookup |
| `ConsoleWizardLanes.js` | ~600 | Lane orchestration (which emulators are visible, ownership routing) |
| `ConsoleWizardDiagnostic.js` | ~400 | When diagnostic mode is built |
| `ConsoleWizardTeknoParrot.js` | ~400 | When TP tab ships |
| Each tab already extracted | (existing) | Dashboard, VisualDiff, ActivityLog, TeknoParrot |

**Estimated total effort: 25-35 hours** of careful extraction with continuous smoke-testing. This is the most expensive refactor in the codebase, but it's necessary — the file will continue to grow until someone forces a split, and every hour spent on it now saves 10 hours of merge-conflict resolution later.

### [console_wizard.py](backend/routers/console_wizard.py) — 5,819 lines, 30 endpoints

Borderline. Endpoints group by concern (auto-configure, per-emulator config preview/apply/restore, sync-from-chuck, status). Could split per-emulator into `pcsx2_routes.py`, `dolphin_routes.py`, `cemu_routes.py` etc. — but only if there's a sustained pain. **Defer.**

### [console_wizard_manager.py](backend/services/console_wizard_manager.py) — 4,005 lines

Cohesive (single orchestrator class with related methods). Hardcoded emulator config paths + button mappings at lines 55-256 could move to JSON. **Defer monolith split; do JSON extraction.**

### [chuck/ai.py](backend/services/chuck/ai.py) — 977 lines

Cohesive (single `ControllerAIService` class). Fine.

---

## Dead Code Inventory

| File | What | Recommendation |
|------|------|----------------|
| TeknoParrot tab (gated behind `ENABLE_INTERNAL_NON_SHIPPING_EMULATOR_TOOLS = false`) | Real implementation, hidden flag | Flip flag and smoke-test, or delete |
| `wizDiagnosticModeActive` setter at [ConsoleWizardPanel.jsx:6986](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6986) | Set up; no UI activator | Wire the UI toggle OR remove the state hook until the diagnostic pipeline is built |
| PacToTech VID/PID stubs at [pactotech.py:27-28](backend/services/chuck/pactotech.py:27) | `0x1234` / `0x5678` placeholders | Replace with real values OR document that Chuck currently can't detect any encoder boards |
| `chuck/diagnostics.py` if not used by the diagnostic flow | Health-check framework that isn't part of "the diagnostic" | Verify it's used by health endpoints; if so, rename to `health_checks.py` |
| DEBUG `print()` in [input_detector.py:1230, 1239](backend/services/chuck/input_detector.py:1230) | Console noise | Convert to `logger.debug` |

---

## Quick Wins (< 30 min each)

1. **Fix the persona branding.** Change `WIZ_PERSONA = { id: 'wiz', ... }` at [ConsoleWizardPanel.jsx:33-34](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:33) to `CHUCK_PERSONA = { id: 'chuck', ... }`. Verify a Chuck persona exists in the persona registry; if it does, ship. If not, add one. **One commit.**

2. **Flip the TeknoParrot feature flag**, after a 30-minute smoke test on a cabinet with TeknoParrot installed.

3. **Wire the right detection service to the "Detect Controller" button.** Either swap the endpoint or add a separate "Detect Encoder Boards" button. ~3 hours including the new endpoint.

4. **Replace PacToTech VID/PID stubs** with real values, OR document the gap.

5. **Rename or alias the "Restore Wizard Snapshots" button to "Repair Configs"** so the UI matches the intent.

6. **Add TeknoParrot to [console_wizard_manager.py](backend/services/console_wizard_manager.py)'s `restore_emulator` chain** — the primitives (preview/apply/backup) exist in [teknoparrot_config_generator.py](backend/services/teknoparrot_config_generator.py). ~6 hours.

7. **Convert `print()` to `logger.debug()` in [input_detector.py](backend/services/chuck/input_detector.py)**.

8. **Add a 10-line module docstring** to [chuck/detection.py](backend/services/chuck/detection.py) and [chuck/input_detector.py](backend/services/chuck/input_detector.py) clarifying their distinction.

9. **Delete the audit-prompt phantom file refs** (`WizSidebar.jsx`/`WizSidebar.css`) and add the 15 files the prompt missed.

---

## Hardcoded Values

| File | Line | Value | Should Be |
|------|------|-------|-----------|
| [ConsoleWizardPanel.jsx](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx) | 33-34 | `WIZ_PERSONA = { id: 'wiz', ... }` | `CHUCK_PERSONA = { id: 'chuck', ... }` |
| [ConsoleWizardPanel.jsx](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx) | 416 | `ENABLE_INTERNAL_NON_SHIPPING_EMULATOR_TOOLS = false` | Env-overridable; default to true if TeknoParrot ships |
| [ConsoleWizardPanel.jsx](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx) | 425-449 | CHUCK_OWNED + WIZARD_HANDHELD emulator enum lists | OK (routing constants); document |
| [pactotech.py](backend/services/chuck/pactotech.py) | 27-28 | `VID = "0x1234"`, `PID = "0x5678"` stubs | Real PacToTech VID/PID |
| [console_wizard_manager.py](backend/services/console_wizard_manager.py) | 55-82 | 10 emulator config paths | Move to `data/console_wizard_emulators.json` |
| [console_wizard_manager.py](backend/services/console_wizard_manager.py) | 110, 121-256 | Confirmation phrases + per-emulator button mappings | Phrases: server-issued tokens; mappings: data file |
| [console_wizard.py](backend/routers/console_wizard.py) | 54, 72 | `"APPLY CEMU CONTROLLER PROFILE"`, `"APPLY DOLPHIN GCPADNEW"` | Server-issued confirmation tokens |
| [encoder_state.py](backend/services/chuck/encoder_state.py) | 45 | `MISMATCH_THRESHOLD = 3` | Env: `AA_CHUCK_MISMATCH_THRESHOLD` |
| [chuck/ai.py](backend/services/chuck/ai.py) | 52 | Persona prompt prefix "You are Chuck, the Brooklyn-born controller mapping maestro" | Acceptable; document persona registry |

**Critically: no `A:\`, `C:\Users`, IP addresses, MAC addresses, or API keys in shipping Console Wizard code.** All paths via `AA_DRIVE_ROOT` through `console_wizard_manager`'s manifest. The duplication-viability bar is met.

---

## Verdict

The Console Wizard is the most-complete **config-management substrate** in the codebase — 30 endpoints across two routers, 4,005 lines of orchestration in `console_wizard_manager.py`, 11 emulator Lane components rendering real per-emulator state, a Visual Diff tab that works, a Restore chain that covers 10 emulators with backup-before-write safety. The substrate is solid.

The **panel itself**, though, is the worst single artifact in the entire audit series. A 270 KB / 7,172-line monolith with 105 useState hooks, branded with the wrong persona's identity, with a "Detect Controller" button that calls the wrong service, a hands-free diagnostic mode that doesn't exist, a TeknoParrot tab gated behind a disabled flag, and a PacToTech driver pointing at placeholder VID/PIDs.

**5.6/10.** The backend deserves a 7-8; the frontend drags it down. Recommended next sprint: **(1)** fix the persona branding (1 hour, biggest UX win), **(2)** wire the right detection endpoint (3 hours, fixes Chuck's signature feature), **(3)** flip the TeknoParrot flag after smoke test (1 hour), **(4)** replace PacToTech VID/PID stubs (research time + 1 hour), **(5)** add TeknoParrot + standalone MAME to the restore chain (~10 hours). After those, the panel is genuinely shippable and scores ~7.0.

The 270 KB monolith refactor (~25-35 hours) is the work behind the work. It can be deferred but it can't be avoided; every commit it doesn't get touched adds compound interest.

---

## Cross-Panel Pattern Notes

Comparing to prior audits:
- **Chuck's `ai.py`** uses the same SecureAIClient pattern as Dewey and LoRa — good consistency. Provider chain (Claude → Gemini → offline mock) is more robust than Sam's single-shot.
- **The "wrong endpoint wired to the button" pattern** matches LED Blinky's `onCapabilityAction` missing-prop bug. Both are one-line wiring mistakes that block the panel's signature feature. **There's a pattern here**: large monoliths with many useState hooks lose track of which wires go where. Splitting the monoliths fixes the symptom *and* the cause.
- **The "feature flag hides real work" pattern** also matches LED Blinky's `BLINKY_ADVANCED_TABS_ENABLED = false`. Two panels now have ~1,500 lines of real, working code hidden behind hardcoded `false`. Worth a codebase-wide grep.
- **The "phantom files in the audit prompt" pattern** matches every panel audit so far (Controller Wizard's `controller_ai.py`/`controllerAI.js`, Dewey's `useGunnerChat.js`, LED Blinky's `ChatBox.jsx`/`useBlinkyChat.js`, now Console Wizard's `WizSidebar.jsx`/`.css`). **The internal panel-spec docs have drifted from reality at an alarming rate.** This is the most consistent finding across the entire audit series.
