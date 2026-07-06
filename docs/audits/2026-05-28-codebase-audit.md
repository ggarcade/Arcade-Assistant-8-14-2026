# Arcade Assistant — Codebase Health Audit

**Date**: 2026-05-28
**Auditor**: Claude Code (Opus 4.7, 1M context)
**Codebase Hash**: `effc880` (Initialize LLM knowledge base structure, 2026-04-30)
**Working Root**: `W:\Arcade Assistant Master Build\Arcade Assistant Local\`
**Audit Type**: First baseline — no prior audit to compare against

---

## Executive Summary

The codebase is **architecturally sound but in mid-stride**: it has a strong three-root doctrine, a centralized drive-root abstraction used by 158 files, and an accurate panel registry — but a handful of monolithic files (ConsoleWizardPanel.jsx at 270 KB, launchbox.py router at 188 KB) have grown well past healthy limits and one script (`install_mame_plugin.py`) still contains hardcoded `A:\` paths that would block the "arcade cartridge" duplication test. Testing coverage is shallow (~24% backend, ~27% frontend) with critical hot paths untested. API conventions and frontend state management are fragmented across panels, suggesting the project would benefit from a consolidation sprint before the next major feature push.

---

## Scorecard

| Dimension | Score (1-10) | Trend | Notes |
|-----------|:---:|:---:|-------|
| Structure & Organization | 6 | — | Strong tier layout; orphaned parent-dir copies + monolithic files drag it down |
| Human Readability | 7 | — | Names are descriptive; 7K-line ConsoleWizardPanel is unreadable in isolation |
| Duplication Viability | 6 | — | One blocker (`install_mame_plugin.py`); otherwise clean |
| Dead Code & Tech Debt | 7 | — | Only 12 backend TODOs / 2 frontend TODOs; root-level test scripts + 5 `.bak-*` files |
| Consistency & Patterns | 5 | — | Mixed router prefixes (`/api/local/` vs `/local/` vs bare); no WS abstraction |
| Test Coverage | 4 | — | ~24% backend, ~27% frontend; launchbox/marquee/wizard_mapping untested |
| Security & Secrets | 7 | — | `.env` properly gitignored; no SQL injection; minor RLS gaps unverified |
| Documentation | 7 | — | README/ARCHITECTURE/CLAUDE.md consistent; docs/ cluttered with codex-era artifacts |
| **OVERALL** | **6.1** | **—** | Solid bones, real debt, no fires |

> Trend column: ⬆️ improved, ⬇️ regressed, ➡️ unchanged, — first audit.

---

## Panel-by-Panel Health

### console-wizard (Owner: Wiz / Chuck)
- **Frontend Score**: 3/10
- **Backend Score**: 5/10
- **Key Issues**:
  - `ConsoleWizardPanel.jsx` is **270 KB / 7,172 lines** — the single largest source file in the codebase, ~3.5× larger than the audit-prompt baseline of 78 KB
  - Heavy inline `style={{}}` mixed with 4 CSS files; 44 JSX files crammed into one panel directory
  - Backend router (`console_wizard.py`) is 5.8K lines but currently modified in working tree
- **Refactor Priority**: 🔴 High

### controller (Owner: Wiz)
- **Frontend Score**: 7/10
- **Backend Score**: 7/10
- **Key Issues**: 29 JSX files but reasonable separation; `controller.py` router at 67 KB is approaching refactor threshold; `chuck_hardware` extraction is in flight
- **Refactor Priority**: 🟡 Medium

### dewey (Owner: Dewey)
- **Frontend Score**: 8/10
- **Backend Score**: 8/10
- **Key Issues**: Cleanest panel architecture — `useProfileContext`, custom hooks, dedicated service client, router at 35 KB / 820 lines. Trivia scheduler endpoints (4) appear unwired to frontend
- **Refactor Priority**: 🟢 Low

### launchbox (Owner: LoRa)
- **Frontend Score**: 5/10
- **Backend Score**: 3/10
- **Key Issues**:
  - Backend router is **188 KB / 4,665 lines** — grew ~31 KB beyond the audit baseline of 157 KB
  - 17 JSX files but `LaunchBoxPanel.jsx` is 117 KB — tightly coupled
  - No frontend service-client separation
- **Refactor Priority**: 🔴 High

### led-blinky (Owner: Blinky)
- **Frontend Score**: 2/10
- **Backend Score**: 4/10
- **Key Issues**: Only `commandExecutor.js` exists in the panel dir — no component, no hook, no service client. Either incomplete migration or panel should be officially retired
- **Refactor Priority**: 🟡 Medium (decide: build out or remove)

### lightguns (Owner: Gunner)
- **Frontend Score**: N/A (retired)
- **Backend Score**: N/A
- **Key Issues**: Panel registry explicitly marks `frontend/src/panels/lightguns/` as "retired/deleted; do not reference as live" — but the directory still exists. Canonical implementation is now `frontend/src/components/gunner/GunnerPanel.jsx`
- **Refactor Priority**: 🟢 Low (just delete the dead dir)

### marquee (Owner: Marquee)
- **Frontend Score**: 7/10
- **Backend Score**: 6/10
- **Key Issues**: Router at 60 KB / 1.7K lines is acceptable. **16 of 20 router endpoints appear uncalled by frontend** — either dead code or external consumers (Pixelcade, Third-Screen). Needs an inventory pass
- **Refactor Priority**: 🟡 Medium

### scorekeeper (Owner: Sam)
- **Frontend Score**: 4/10
- **Backend Score**: 4/10
- **Key Issues**:
  - `ScoreKeeperPanel.jsx` at **119 KB / 2,755 lines** — grew ~31 KB beyond the 88 KB baseline
  - Backend router at 165 KB — grew ~33 KB beyond the 132 KB baseline
  - Shares backend with launchbox.py (cross-panel coupling)
- **Refactor Priority**: 🔴 High

### system-health (Owner: Doc)
- **Frontend Score**: 7/10
- **Backend Score**: 6/10
- **Key Issues**: Focused, 4 frontend files at 112 KB total. `doc_diagnostics.py` backend looks thin
- **Refactor Priority**: 🟢 Low

### voice (Owner: Vicky)
- **Frontend Score**: 6/10
- **Backend Score**: 6/10
- **Key Issues**: `VoicePanel.jsx` is 67 KB — manageable. Router is only 154 lines; most logic lives in `services/voice/` modules. WebSocket integration not abstracted (each panel reinvents)
- **Refactor Priority**: 🟢 Low

### _kit (Shared)
- **Frontend Score**: 6/10
- **Backend Score**: N/A
- **Key Issues**: `EngineeringBaySidebar` (used by 5 panels), `PanelShell` (2 panels), `DiffPreview` (2 panels). Several utilities (`ActionEnvelope.ts`, `ApplyBar.tsx`, `index.ts`) show no grep hits — possibly orphaned
- **Refactor Priority**: 🟡 Medium (audit unused exports)

---

## Top 10 Issues (Ranked by Impact)

1. **`backend/scripts/install_mame_plugin.py:21-24`** — Hardcoded `A:\` paths for `SOURCE_PLUGIN`, `MAME_PLUGINS_DIR`, `MAME_PLUGIN_INI`, `SCORES_OUTPUT_DIR`. **Blocks the arcade cartridge test.** Fix: read from `AA_DRIVE_ROOT` via `backend/constants/drive_root.py`.

2. **`frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx`** — 270 KB, 7,172 lines. Single file holds platform selection, wizard flow, calibration tabs, mapping UI, and remap dialogs. Must be split into 5-8 sub-components/lazy chunks.

3. **`backend/routers/launchbox.py`** — 188 KB, 4,665 lines. Mixes game search, metadata, launch orchestration, and config generation. Extract into `services/launchbox/{search,metadata,launch}.py`.

4. **`backend/routers/scorekeeper.py`** — 165 KB, 4,539 lines. Same monolith pattern. Extract match logic into a state manager.

5. **No unit tests for critical routers** — `launchbox.py`, `marquee.py`, `wizard_mapping.py` (77 KB), `led.py`, `voice.py`, `controller.py` (67 KB) have zero unit tests. Integration tests exist but unit gaps mean refactors risk silent regressions.

6. **API prefix inconsistency** — Mix of `/api/local/*` (controller, marquee, dewey), `/local/*` (console_wizard), and bare `/*` (voice). Frontend service clients must hardcode each variant. Pick one and unify.

7. **WebSocket boilerplate duplicated 11 ways** — No shared `useWebSocket` hook or service abstraction. Every panel that uses live data (console-wizard, controller, dewey, voice, scorekeeper, marquee-v2, launchbox) reimplements connection, reconnect, and message dispatch.

8. **Orphaned parent-directory copies** at `W:\Arcade Assistant Master Build\` — `Arcade Assistant/` (Apr 23), `Arcade Assistant OLD/` (Dec 14), `ArcadeAssistant/` (Oct 15), `arcade-assistant/` (Apr 30), `Dev/ArcadeAssistant/`. Confusing for humans and AI agents alike. Archive or delete.

9. **State management is fragmented** — No global store (no Zustand/Redux). Some panels use React Context (`ProfileContext`, `ControllerMappingContext`); others rely on prop drilling and local `useState`. Document the official pattern in `ARCHITECTURE.md`.

10. **Monolithic `frontend/src/index.css`** — 119 KB / 5,458 lines loaded on every page render. No CSS code-splitting. Move per-panel styles into co-located CSS modules.

---

## Top 5 Quick Wins (< 30 min each)

1. **Fix `install_mame_plugin.py` hardcoded paths** — Replace four `Path(r"A:\...")` constants with `get_drive_root() / "Emulators" / "MAME Gamepad" / "plugins"` etc. ~10 lines changed.

2. **Delete the retired `frontend/src/panels/lightguns/` directory** — Panel registry already says it's dead. Remove the dir, confirm no imports remain.

3. **Move root-level test scripts to `tests/integration/`** — `test_fresh_config.py`, `test_gamepad.py`, `test_heartbeat.py`, `test_joystick_detection.py`, `test_mame_p2_debug.py`, `test_p2_input.py`, `test_phase_a5.py`, `test_port_collision.py`, `cabinet_smoke_test.py`, `ledwiz_test.py` are cluttering the repo root.

4. **Delete `.bak-0f` / `.bak-0g` files** — `launchbox.py.bak-0f`, `launcher.py.bak-0f`, `game.py.bak-0f`, `game_lifecycle.py.bak-0g`, `launch_remediation.py.bak-0g`, `LEDBlinkyPanel.jsx.backup`. Git is the backup system.

5. **Add `HOTKEY_OVERLAY`, `V2_HOTKEY_LAUNCHER`, and other feature-flag env vars to `.env.example`** — They're read by code but undocumented in the example, so cloners won't know they exist.

---

## Dead Code Inventory

| File / Dir | Type | Recommendation |
|------|------|----------------|
| `backend/routers/launchbox.py.bak-0f` | stale backup | delete |
| `backend/services/launcher.py.bak-0f` | stale backup | delete |
| `backend/services/game.py.bak-0f` | stale backup | delete |
| `backend/services/game_lifecycle.py.bak-0g` | stale backup | delete |
| `backend/services/launch_remediation.py.bak-0g` | stale backup | delete |
| `frontend/src/components/LEDBlinkyPanel.jsx.backup` | stale backup | delete |
| `frontend/src/panels/lightguns/` | retired panel | delete (canonical lives at `components/gunner/`) |
| `frontend/src/panels/diagnostics/` | stub (1 file) | finish or remove |
| `Arcade Assistant/` (parent dir) | stale copy | archive |
| `Arcade Assistant OLD/` (parent dir) | stale copy | archive |
| `ArcadeAssistant/` (parent dir) | stale copy | archive |
| `arcade-assistant/` (parent dir) | stale copy | archive |
| `Dev/ArcadeAssistant/` | stale copy | archive |
| `_untracked_quarantine/` (parent dir) | quarantine | review then delete |
| `nonexistent/` (parent dir) | confusing empty dir | delete |
| `test_*.py` (10 files at repo root) | one-off scripts | move to `tests/integration/` |
| `*.cfg.bak.2026-05-04` (~20 files in `.aa/state/`) | timestamped config backups | acceptable; consider rotation policy |

---

## Hardcoded Values Found

| File | Line | Value | Should Be |
|------|------|-------|-----------|
| `backend/scripts/install_mame_plugin.py` | 21 | `Path(r"A:\Arcade Assistant Local\backend\mame\plugins\arcade_assistant_scores")` | `get_drive_root() / "Arcade Assistant Local" / "backend" / "mame" / "plugins" / "arcade_assistant_scores"` |
| `backend/scripts/install_mame_plugin.py` | 22 | `Path(r"A:\Emulators\MAME Gamepad\plugins")` | `get_drive_root() / "Emulators" / "MAME Gamepad" / "plugins"` |
| `backend/scripts/install_mame_plugin.py` | 23 | `Path(r"A:\Emulators\MAME Gamepad\plugin.ini")` | derived from above |
| `backend/scripts/install_mame_plugin.py` | 24 | `Path(r"A:\.aa\state\scorekeeper")` | `get_drive_root() / ".aa" / "state" / "scorekeeper"` |
| `CLAUDE.md` | ~14 | references `A:\Arcade Assistant Local` | should clarify variable per-machine root (current workspace is `W:`) |

**No hardcoded IP addresses, MAC addresses, or `C:\Users\Dad's PC` paths found in shipping code.** Ports (5173, 8787, 8000) are present but expected. `FASTAPI_URL` is in `.env.example` and overridable.

---

## Supplementary Findings (the 7 questions you forgot to ask)

### 1. 🔥 Startup Reliability — **Robust**
- `backend/startup_manager.py` validates env vars, manifest, and sanctioned-paths allowlist before serving traffic
- `AA_DRIVE_ROOT_NOT_SET/` mock directory exists for development without the A: drive
- No hard Supabase dependency at boot — LaunchBox XML parsing works offline
- Three-tier sequential start (FastAPI → Gateway → browser) avoids race conditions but has no formal health-check gate

### 2. 🔌 Dependency Freshness — **Healthy**
- `backend/requirements.txt`: 33 pinned packages, no `==dev`/`==latest`, FastAPI ≥0.104.1, anthropic ≥0.75.0, supabase==2.23.2 (pinned with rationale in comment)
- `frontend/package.json`: react 18.2, vite 4.5, @supabase/supabase-js 2.86 — all current
- No abandoned packages detected

### 3. 📦 Build & Bundle Health — **Needs Eyes**
- `frontend/dist/` shows 20+ deleted JS bundles in git status — last build was on older code
- `frontend/src/index.css` at 119 KB is loaded eagerly, no per-panel splitting
- No bundle-size budget enforced

### 4. 🔄 State Management — **Fragmented**
- No global store. Each panel uses `useState` + occasional `useContext` (`ProfileContext`, `ControllerMappingContext`)
- No prop-drilling beyond 2 levels observed in sampled panels
- Single source of truth lives backend-side via atomic file writes (`controls.json`, `baseline.json`)

### 5. 🌐 API Contract Drift — **Real, but bounded**
- 16 of 20 marquee endpoints appear unused by frontend (verify against gateway + external scripts before deleting)
- 4 dewey scheduler endpoints (`/trivia/scheduler/*`) have no obvious frontend caller
- No OpenAPI spec generated from FastAPI — would catch this automatically

### 6. ⚡ Performance Hot Spots — **One real concern**
- LaunchBox XML parsing in `services/launcher.py` — no visible caching layer, likely re-parses per request
- WebSocket events in `hardware.py` use delta diffs (good)
- 119 KB monolithic CSS is a load-time tax, not a runtime one

### 7. 🧩 Cross-Panel Coupling
- **Heavy shared services**: `policies` (14 importers), `drive_a_ai_client` (10), `launchbox_parser` (7), `game_lifecycle` (7) — changes here ripple
- **Frontend providers**: `ProfileContext`, `ControllerMappingContext` are the only app-level coupling points
- **No global event bus** — panels don't bleed into each other except via shared backend state

---

## Regression Watch List

Track these in the next audit:

1. **`frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx`** — if it crosses 300 KB before a split, escalate.
2. **`backend/routers/launchbox.py`** — currently 188 KB and trending up. Cap at 200 KB or force the split.
3. **`backend/routers/scorekeeper.py`** — same story at 165 KB.
4. **Test coverage ratio** — currently ~24% backend / ~27% frontend. Target ≥40% by next audit.
5. **API prefix consistency** — if any new router lands without picking a side, flag it.
6. **`docs/` clutter** — does the codex-era cruft get archived, or does it grow?
7. **Parent-directory orphan copies** — do they get archived, or do new ones appear?
8. **WebSocket abstraction** — does a shared `useWebSocket` hook appear before the 12th panel is added?

---

## Methodology

- Read-only audit across five parallel exploration agents, each scoped to 2-3 dimensions
- Key claims spot-verified by hand (file sizes via `stat`, hardcoded paths via direct file read, git tracking via `git ls-files`)
- No source code was modified during this audit
- Time-boxed: ~10 minutes of exploration + ~5 minutes of verification + synthesis
