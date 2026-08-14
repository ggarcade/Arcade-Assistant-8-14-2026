# Arcade Assistant ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â Project README
**Last Updated:** 2026-08-06 | **Build:** PS3 Controller Wizard identity/RPCS3 completion in progress | **Branch:** `v2-clean` | **HEAD:** `4158fdf137e435634434049ca8c1712fb32fea2a`

> **For AI Agents:** Read `ROLLING_LOG.md` first for net-progress history. Read `ARCHITECTURE.md` for backend deep-dives. This README is the quick-reference entry point.

---

## Current Handoff - 2026-08-06 - PS3 Controller Wizard

This is the authoritative starting point for the next session. The cabinet PC
was normally restarted at the end of the physical session. The restart cleared
all volatile controller capture/proof state and invalidated all previously
observed process IDs. It did not apply an RPCS3 configuration or change the
three managed RPCS3 files.

### Repository and authority context

- Workspace: `W:\Arcade Assistant Local`
- Remote: `https://github.com/ggarcade/Arcade-Assistant-Basement-Build.git`
- Current branch: `v2-clean` (the target sync branch remains `master`; do not
  switch or merge casually)
- Current HEAD: `4158fdf137e435634434049ca8c1712fb32fea2a`
- Supabase context: Arcade Assistant project `zlkhsxacfyxsctqpvbsh`
- No Supabase schema/data/function deployment was performed in this session.
- The worktree is intentionally large and dirty with user-owned work spanning
  other systems. Do not reset, clean, blanket-stage, or overwrite unrelated
  changes. No session commit, push, branch switch, or broad staging occurred.

### Production work completed in this session

1. **Continuous controller presence and proof lifecycle**
   - Receiver/transport presence, awake endpoints, and proven P1/P2 identities
     are reported as separate facts.
   - Volatile proof expiry and the protected
     `POST /devices/presence-capture/reset` recovery route are implemented.
   - The guided on/off/on state machine remains fail-closed on ambiguous
     deltas, topology drift, proof expiry, or foreign-device changes.

2. **Vendor-neutral Windows identity and RPCS3 binding**
   - P1/P2 ownership comes from a controlled Windows PnP ContainerID delta;
     names, VID/PID, model, XInput ordinal, and RPCS3 controller number do not
     assign a player.
   - RPCS3 binding comes from the simultaneous native `XInputGetState` user-slot
     delta. SDL is general inventory only and is no longer trusted for hot-plug
     identity or player continuity.
   - All pygame/SDL work was moved behind one owner-thread dispatcher so no
     joystick handle or SDL state call crosses thread ownership.
   - Exact duplicate XnaComposite observations from `windows_pnp` and
     `windows_pnp_hid` are canonicalized by ContainerID plus raw interface.
     Distinct identical controllers with different ContainerIDs remain
     distinct.
   - Production Windows awake counts are native-XInput-only; stale SDL rows can
     no longer make the GUI claim a controller is awake.

3. **Pacto / Controller Chuck boundary**
   - The cabinet Pacto hardware remains an always-present baseline incumbent.
   - Exact `controller_domain=controller_chuck` and
     `selectable_by_wizard=false` evidence keeps cabinet hardware excluded.
   - Pacto VID/product text or native slot position is never used to infer a
     handheld identity.
   - Future explicit arcade-stick opt-in remains a separate policy; this RPCS3
     lane excludes Pacto.

4. **RPCS3-only protected transaction lane**
   - `POST /setup/preview` accepts only the optional target
     `target_domain: "rpcs3"`; an omitted target retains the existing all-nine
     transaction and any other target is rejected.
   - The preview privately binds target, roster, source hashes, process
     generation, and the three-file target manifest. Apply cannot retarget it.
   - Existing exclusive lock, idempotency, snapshot, process-closed gate,
     source-drift/readback checks, rollback, recovery, receipt, and exact Undo
     machinery are retained.
   - A proofed `xinput_native` roster is accepted only by the RPCS3 compiler.
     Existing SDL requirements remain intact for Redream, DuckStation, Dolphin,
     and other lanes.
   - Configure All remains locked and unchanged. This workflow never calls
     `/auto-configure-all`.

5. **Controller Wizard GUI**
   - The always-visible "Controller identity and RPCS3 setup" card, serialized
     idle/capture polling, request-generation cancellation, Pacto exclusion,
     proof expiry, reviewed roster, RPCS3-only Preview/Apply/readback/receipt,
     and eligible latest-receipt Undo UI are present.
   - Both players deep-clone the general `8bitdo_ultimate` XInput semantics:
     D-pad `12/13/14/15`, B/A/Y/X `0/1/2/3`, L/R/ZL/ZR `4/5/6/7`,
     Select/Start/L3/R3 `8/9/10/11`, deadzone `0.15`, and full-range sticks.
   - Backend preference readback on the cabinet returned the complete standard
     16-control mapping.

6. **Earlier emulator-lane status retained**
   - DuckStation has its implemented native lane and prior `310/310` automated
     evidence.
   - Redream has identity/source-policy groundwork, but it is **not** registered
     as a complete canonical transaction lane. Do not describe it as finished.

### Verification evidence

- Final PS3-focused backend matrix: `304 passed` with 37 warnings.
- Final scanner suite: `40 passed`.
- Independent native-capture/roster/RPCS3 adversarial slice: `195 passed`.
- Two independent security reviews cleared the final scanner implementation at
  SHA-256
  `65CCC0356A82F9098FBAD92056DB46C53F64B9121513534ECE856C2DBD2D14F1`.
- The reviewed manager bytes were SHA-256
  `870EC96202B6969119485A93866B53CC95E1B6E8728BC30A65DF99DF864C01D1`.
- Prior Controller Wizard frontend evidence remained green at `310/310`, and
  the production Vite build completed before the final physical session.
- Fresh cabinet scans with both handhelds off repeatedly produced two receiver
  transports, native baseline slots 0/1, one canonical Pacto PnP identity, and
  no private identity leakage in public status/roster JSON.

### Physical evidence and reboot state

- With both handhelds off, the cabinet correctly reported two awake native
  endpoints (the Pacto baseline), two external-controller receiver transports,
  and zero proofs.
- A complete P1-left on/off/on cycle succeeded once: awake count moved 2 -> 3
  -> 2 -> 3, the exact ContainerID/native binding returned, and P1 was proven.
  That proof was session-only and was later cleared by a failed/restarted
  capture, then definitively cleared by the PC restart.
- With both handhelds awake, the live cabinet correctly reported four native
  endpoints and three canonical physical identities: Pacto, P1, and P2. This
  proved that Windows was not flooding duplicate controllers.
- One P2 attempt failed closed because an out-of-band API-started capture ran
  while the GUI still performed idle topology polling. It was an orchestration
  mistake, not a P2 identity collision. The next attempt must be started and
  owned entirely by the GUI; do not advance it with separate API observation
  calls.
- The owner reported both handhelds physically off before the final restart.
  Re-verify a fresh native count of two after services restart.

### RPCS3 files remain at the untouched pre-state

- `active_profiles.yml`:
  `7C65249E887D85154368ACE2E797EF972EDDF2575912220D3F8AE44CF88F54D4`
- `global/Default.yml`:
  `A4B6920DBD8E6886FE79965A13A0A4CF9C6DDA61000E6E7E9CD1BE7B1F9A6B51`
- `config.yml`:
  `46AA6BC00852C865B28C98EEB7F10A16EC7A32EEB3F4E38DB7D69AC03A4F3666`
- No RPCS3 preview, Apply, readback receipt, Undo, manual YAML edit, or final
  SoulCalibur IV verification was completed.

### Newly identified blocker - spoken guidance is not wired

The physical session exposed a real GUI promise gap. The setup card displays
changing text instructions, but `ConsoleWizardPanel.jsx` does not pass the
existing `speechCoordinator` into `AutoConfigureSection.jsx`. Therefore the
RPCS3 identity workflow cannot speak any of its capture instructions, even
though Mute/Replay/Stop controls are visible. This was diagnosed immediately
before the restart; **no source patch for it has been applied yet**.

The wording also caused operator confusion: the checkbox is only an
acknowledgement and does not power off a controller, while the generic "No
handheld gamepad" badge looks like an error during the intentionally-off
baseline.

### Exact next-session starting point

1. Re-run `pwd`, branch, remote, HEAD, and dirty-worktree checks. Start Arcade
   Assistant normally and wait for backend/gateway health after the reboot.
2. In a maximum-three-file checkpoint, wire `speechCoordinator` from
   `ConsoleWizardPanel.jsx` to `AutoConfigureSection.jsx`, narrate each distinct
   RPCS3 capture instruction once with owner/token cancellation, and add focused
   tests in `ConsoleWizardPanel.test.jsx`.
3. Clarify visible/off-state copy: LEDs must be dark; the checkbox confirms the
   physical state but does not control power; an absent handheld row is expected
   during baseline capture.
4. Run focused narration/capture tests, the complete Controller Wizard frontend
   suite, and a production frontend build. Activate/restart the GUI only after
   those checks pass, then prove Mute, Replay Voice, Stop Speaking, and each
   spoken transition on the cabinet.
5. Start the identity capture **from the GUI only** with both controllers off.
   Follow P1-left on -> off -> on/held, then P2-right on -> off -> on/held.
   Do not issue separate API scans during physical transitions.
6. Confirm two current, distinct proofs and the standard mapping. Create an
   RPCS3-only preview, Apply with readback, immediately Undo and prove exact
   three-file restoration, then create a fresh preview/key and reapply.
7. Launch SoulCalibur IV through LaunchBox. Verify Pacto has no effect and P1/P2
   independently navigate, join, and control separate fighters without doubled
   or crossed input. Exit normally, confirm RPCS3 is closed/recovery clear, and
   prove final files match the receipt.

### Fail-closed rules to preserve

- Never assign identity from VID/PID, name, model, ordinal, SDL instance, or
  RPCS3 controller number.
- Never expose ContainerID, raw PnP instance IDs, native user-index evidence, or
  private digests in public API responses.
- Never force capture through ambiguity, expiry, process detection, source
  drift, readback failure, recovery-required state, or managed-file drift.
- Never manually edit the three RPCS3 YAML files or force Undo.
- Never unlock Configure All as part of this work.

Full dated handoff: `logs/2026-08-06.md`.

---

## What Is Arcade Assistant?

A **self-hosted AI control hub** for a physical arcade cabinet. It runs locally on a Windows PC (A: drive) and provides:
- A React frontend served via a Node.js gateway
- A FastAPI Python backend
- 9 specialized AI personas, each with their own panel, chat sidebar, and hardware hooks
- Hardware integrations: LED-Wiz boards (3x), encoder boards, LaunchBox, light guns

---

## Daily Slice - 2026-04-19

### LaunchBox LoRa - Customer-Facing Stabilization

This session brought LaunchBox LoRa back to a fast, usable state without replacing the existing LaunchBox architecture.

**What landed:**
- Redesign alignment pass so the shipped panel follows the intended cinematic LaunchBox LoRa layout more closely.
- Search now keeps focus while typing because refetches no longer replace the panel with a blocking loading screen.
- Platform browsing is practical again: the center library area scrolls correctly and game tiles support double-click launch.
- Placeholder nav cleanup: removed mock items like `Store`, `Social`, `Cloud`, and later removed the Collections block from the sidebar entirely.
- Big Box launch replaced the old Pegasus action inside this surface.
- Left sidebar now shows the full platform list instead of stopping after the first 10 entries.
- LoRa-specific exclusions were expanded to keep difficult ecosystems out of this frontend: American Laser Games, Daphne, gun-game platforms, TeknoParrot Arcade, and Taito Type X.

### Artwork Notes - Preserve This Diagnosis

The artwork problem looked like a resolver bug at first, but the final root cause was visual layering in the card UI.

**The architecture that stayed correct:**
- LaunchBox XML remains the source of truth.
- `launchbox_parser.py` still builds the in-memory library.
- `ImageScanner` still resolves media paths.
- The panel still requests artwork by `game_id` through `/api/launchbox/image/{id}`.

**Fixes that were still necessary along the way:**
- Image scanner updated to index nested regional folders such as `North America`, `World`, and `Europe`.
- Safer title-variant matching added in the scanner.
- Gateway image proxy fixed to forward query params, restoring `variant=card`.
- Placeholder image responses changed to `no-store`, and the frontend gained a `cache_key` on image URLs to break stale placeholder caching.
- Card-art selection tightened so LoRa cards prefer `box_front` and `screenshot`, not `clear_logo`.

**Critical final fix:**
- The card fallback layer was rendering on top of the real image.
- Fix was to correct z-index order so fallback stays behind the image, while overlay and title stay above it.

**Important carry-forward note:**
- If artwork disappears again, verify the live image URL first, then inspect the rendered card layer order before rewriting backend resolver logic.

### Layout Notes

- The LoRa chat drawer was changed from `absolute` to `fixed` positioning so it anchors to the visible viewport instead of the full scrolling panel height.
- The sidebar Collections block was removed to keep the left rail shorter and focused on actual platform selection.

### Verification Used

- Repeated `npm run build:frontend`
- Full `stop-aa.bat` / `start-aa.bat` recycle when backend and gateway state needed refreshing
- Direct gateway image URL checks
- Headless Chrome screenshots against `http://127.0.0.1:8787/assistants?agent=launchbox`

---

## Quick Start

```powershell
# From A:\Arcade Assistant Local\
.\start-aa.bat

# Or manually:
# Terminal 1 ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â Gateway (Node)
cd gateway && node server.js

# Terminal 2 ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â Backend (Python)
cd backend && python app.py

# Terminal 3 ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â Frontend (Vite dev server)
cd frontend && npm run dev
```

**Access:** `http://127.0.0.1:8787`

---

## Infrastructure

| Component | Location | Port | Notes |
|-----------|----------|------|-------|
| Gateway (Node.js) | `gateway/server.js` | 8787 | Serves frontend static, proxies to backend |
| Backend (FastAPI) | `backend/app.py` | 8000 | AI, LED, scoring, hotkey APIs |
| Frontend (Vite/React) | `frontend/` | 5173 (dev) | Built to `dist/` for prod |
| Supabase | Cloud | ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â | Ref: `zlkhsxacfyxsctqpvbsh` (**Arcade Assistant only**) |

> ÃƒÂ¢Ã…Â¡Ã‚Â ÃƒÂ¯Ã‚Â¸Ã‚Â **NEVER** use Supabase ref `hjxzbicsjzyzalwilmlj` ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â that is the G&G Website project.

---

---

## Daily Slice — 2026-04-13 NIGHT

### Console Wizard — Functional Milestone ✅

Console Wizard now behaves like a real product surface. Work completed today:

- **Diagnostic Mode** — Felt excellent in live runtime. DIAG integrity and voice de-dupe were improved. A DIAG greeting is now posted into the visible chat history so mode transitions are explicit to the user.
- **Unified chat path** — Typed and mic flows now land in the same visible sidebar conversation via a `wizSendRef` bridge from `EngineeringBaySidebar.sendMessage`. Previously mic transcripts routed to a separate, hidden path.
- **Mic capture hardened** — `EngineeringBaySidebar` now accepts an optional `micHandlers` prop (`{ isRecording, onToggle }`). When present, the sidebar mic button delegates entirely to the panel's own capture stack. Console Wizard uses this to bypass the brittle shared Web Speech path and route directly through `getUserMedia` + `MediaRecorder` + `/ws/audio`.
- **WS lazy connect** — The `/ws/audio` WebSocket now opens on first mic press, not on panel mount. Prevents early gateway rejection during dev startup.
- **Silence detection** — Web Audio API `AnalyserNode` RMS polling auto-stops recording after 1.5s of silence (with a 1.5s lead-in), so the user only presses mic once per utterance.
- **Visible failure feedback** — All mic/WS failure modes surface an explicit `⚠️` message in chat instead of silently resetting state.

**Remaining Wizard work (polish, not rescue):**
- Controller-configuration UI edge cases need sharpening
- Speech/transcript latency could be tightened

**Files touched:** `EngineeringBaySidebar.jsx`, `ConsoleWizardPanel.jsx`

---

### Controller Chuck — Major Progress, Not Yet Finished

Chuck made significant gains today but requires one final reconciliation pass before it can be declared done.

**What landed:**
- Status semantics improved — "NO BOARD" / "NO SIGNAL" replace misleading "OFFLINE" labels
- SCAN now refreshes backend detection before refetch
- Focused PlayerCard overflow is substantially better (minor tuning may remain)
- Canonical board lane progressively hardened:
  - XInput-spoofed arcade-encoder detection cases added
  - Discovery widened with WMI / device-scanner supplementation
  - Existing Pacto-style grouped XInput topology logic wired into the canonical lane

**What remains:**
- GUI truth vs AI truth are not yet fully reconciled around logical board identity
- Chuck still needs one final pass to unify board identity across: visible GUI card, AI response, and DIAG entry sequencing
- Prior Chuck logic was not wasted — the issue is that fragmented/backend intelligence is not fully surfacing in the live panel

**Status: Close but not finished. Truth-surface reconciliation pass is the next and final Chuck task.**

---

### Session Doctrine (Carry Forward)

- One panel at a time
- Codex pre-audit first → narrow implementation → runtime verification
- Finish by panel promise and canonical path, not by random symptom chasing

### Tomorrow's First Move

1. Fresh thread
2. Focus only on Controller Chuck
3. Task: final truth-surface reconciliation pass
   - Logical board identity unified across GUI card + AI response + DIAG sequencing
   - Slight focused-card tuning only if still needed after identity is resolved

---

## Daily Slice — 2026-04-12 NIGHT

### What landed tonight

Narrow transport-layer recovery for the F9 / Dewey summon path. No architectural changes, no new features, no panel rewrites.

#### F9 Hotkey WebSocket Path Repaired
- Root cause: the Electron-side WebSocket client in `frontend/electron/main.cjs` was broken. The client connecting `main.cjs` to the backend `/ws/hotkey` endpoint was not attaching with a valid device identity.
- Fix: corrected the connection path and device identity handshake in `main.cjs`.
- Result: Electron now connects successfully and the backend hotkey manager receives F9 events from the Electron process.

#### Dewey Overlay Routing Validated
- After the transport fix, Dewey overlay connected and summoned on F9 press.
- User told Dewey the controller was not working → Dewey routed correctly to Controller Wizard.

#### Live Launch Confirmed
- User launched a game from the recovered Dewey summon flow.
- Launch succeeded.

### Scope discipline
- This was a **narrow** fix — only the WebSocket client in `frontend/electron/main.cjs`.
- Backend hotkey router, hotkey manager, frontend panel logic, and LaunchBox plumbing were **not changed**.

### Known remaining follow-ups
| Item | Notes |
|------|-------|
| Shift+F9 global shortcut registration | ⚠️ OS-level shortcut conflict still unresolved |
| Electron console window polish | 🔶 Deferred — not customer-ready |
| PS3 multi-launch cascade | 🔶 Separate backend fix, not tonight |
| LaunchBox duplicate PS3 record cleanup | 🔶 LaunchBox data hygiene, separate task |

---

## Daily Slice — 2026-04-11

### What landed today

We completed a major infrastructure-stabilization sequence across Arcade Assistant:

#### Campaign 1 — Gateway Enclosure
- Removed direct frontend backend-bypass behavior.
- Removed direct frontend Supabase browser-client usage from active runtime paths.
- Reconciled backend port drift to the canonical `:8000` contract.
- Added the missing backend websocket termination point for `/api/local/hardware/ws/encoder-events`.
- Removed dead legacy Gunner panel code and cleaned stale backend-port guidance.

#### Campaign 2 — Identity & Device-ID Standardization
- Centralized frontend device identity through `frontend/src/utils/identity.js`.
- Eliminated synthetic frontend device-id fallbacks such as `CAB-0001`, `cabinet-001`, `demo_001`, `controller_chuck`, and `unknown-device`.
- Removed unsanctioned localStorage-based device identity resolution.
- Standardized `x-device-id`, `x-panel`, and `x-scope` header usage across frontend runtime paths.
- Verified `playerTrackingClient.js` scope header (`x-scope: 'local'`) as correct and intentional.

#### Campaign 3 — Path Determinism & Root Unification
- Aligned `.env` and `.aa/manifest.json` to the same `AA_DRIVE_ROOT` value.
- Unified sanctioned-path bootstrap defaults through `backend/constants/sanctioned_paths.py`.
- Replaced inline drive-root fallbacks in backend services with canonical `get_drive_root()` helper from `backend/constants/drive_root.py`.
- Gateway now uses `requireDriveRoot()` and `resolveDriveRoot()` utilities from `gateway/utils/driveDetection.js`.
- Removed hardcoded `A:\` / `W:\` runtime literals from active backend and gateway paths.
- Classified remaining `process.cwd()` shims in 4 gateway adapter/utility files as acceptable compatibility shims (deferred to Gateway Pass 2).

#### Safety Model Hardening
- Hardened 5 mutation surfaces to support preview, dry-run, backup, and request-aware JSONL audit logging:
  - `/api/local/config/restore`
  - `/api/local/profile/primary`
  - `/api/local/controller/cascade/apply`
  - `/api/local/controller/mapping/set`
  - `/api/scores/reset/{rom_name}`

### Contracts established today
- **Golden Drive Contract**: All modules must use `backend.constants.drive_root` or `gateway.utils.driveDetection` helpers. Hardcoded drive literals are prohibited in runtime code.
- **Gateway Mediation**: All frontend-to-backend communication must flow through the Node Gateway.
- **Identity Source**: Frontend identity is strictly mediated through `frontend/src/utils/identity.js`.

### Deferred / Known Backlog
- 4 `process.cwd()` gateway adapter shims remain (Gateway Pass 2).
- LaunchBox LoRa GUI regression (light guns / American Laser Games titles reappearing in AA GUI) — intentionally deferred; direct LaunchBox access functional.

---

## 2026-04-10 — LoRa Platform Routing Complete ✅ MILESTONE

**LaunchBox LoRa is the first completed panel in Arcade Assistant V1.** Every platform on the cabinet now launches directly through its correct emulator.

### Platform Status
| Platform | Status | Emulator |
|----------|--------|----------|
| Arcade MAME | ✅ Working | MAME direct |
| Atari 2600 | ✅ Working | RetroArch (stella) |
| Sega Dreamcast | ✅ Working | Redream standalone |
| Sony PlayStation 2 | ✅ Working | PCSX2 (44 confirmed titles) |
| Sony PlayStation 3 | ✅ Working | RPCS3 standalone |
| Sega Model 2 | ✅ Working | Model 2 Emulator |
| Sega Model 3 | ✅ Working | Supermodel standalone |
| Sony PSP | ✅ Working | PPSSPP standalone |
| Nintendo GameCube / Wii | ✅ Working | Dolphin standalone |
| Nintendo Wii U | ✅ Working | Cemu standalone |
| Pinball FX2 / FX3 | ✅ Working | Direct app launch |
| Full RetroArch stack | ✅ Working | NES/SNES/Genesis/GBA/PS1/etc. |

### Key Fixes Applied
- `launchers.json` — All hardcoded `A:\` paths replaced with `${AA_DRIVE_ROOT}` — unblocked PS3, Model 2, Wii U, Hypseus
- RetroArch adapter — Sony PSP removed from `INSTANCE_REGISTRY`; PPSSPP standalone now handles PSP
- Dolphin adapter — `launchers.json` block added; adapter reads manifest first
- Cemu adapter — reads exe from `launchers.json` directly, bypasses broken `emulator_paths.json` first-match
- `emulator_paths.json` — stale `A:\LaunchBox` reference replaced with W drive path
- `arcade_launcher_agent.py` — Processes now launch fully detached (`DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`) with DEVNULL stdio; fixes Supermodel OpenGL startup
- `launcher.py` — `has_registered_adapter` check added; `skip_agent=True` prevents port 9123 failures from blocking launches
- **Bezel drift fixed permanently** — Root cause: `LaunchBox\Emulators\RetroArch\RetroArch-Controller\retroarch.cfg` had GameCube overlay hardcoded globally. All three RetroArch instances now have overlays stripped and `config_save_on_exit = "false"`
- **CRT shader applied globally** — `crt-easymode.slangp` active on all three RetroArch instances
- `retroarch_adapter.py` — Runtime base config isolation: clean config generated per launch, `--appendconfig` applies platform override; prevents bezel carryover
- Frontend — gun games, Nintendo Switch, Nintendo DS, Dev2 hidden from LoRa sidebar
- PS2 library cleaned to 44 confirmed working titles

### Architecture Reminders
- ⚠️ NEVER change `config_save_on_exit` in any RetroArch cfg — intentionally `"false"`
- Three RetroArch instances: Standard, Gamepad, RetroArch-Controller (LaunchBox tree) — all must stay in sync
- Launcher Agent on port 9123 — required for no_pipe adapter launches (Model 3, etc.)

---

## 2026-03-20 — Security Hardening + Pre-Duplication Validation

### Security (Pillar 2 — Local Physical Security)
- DPAPI vault implemented: `secrets_loader.py` + `encrypt_secrets.py` deployed at repo root
- Tier 1 secrets (SUPABASE_URL, SUPABASE_ANON_KEY, AA_PROVISIONING_TOKEN, AA_SERVICE_TOKEN) moved to DPAPI-encrypted `.aa/credentials.dat`
- `app.py` patched to load vault before router init
- `health.py` updated to report vault status
- `clean_for_clone.bat` extended with Step 9 security scrub — removes all AI agent docs, dev tooling, and loose test files from golden image
- `pywin32>=306` added to requirements.txt

### Pre-Existing Bug Fixes
- `backend/requirements.txt` — duplicate supabase dependency removed (kept `supabase==2.23.2`)
- `backend/app.py` — duplicate doc_diagnostics import removed
- `backend/app.py` — `dur_init_blinky` unassigned reference fixed with safe `0.0` default

### Startup + Gateway Fixes
- `start-aa.bat` — `AA_UPDATES_ENABLED=0` added
- `gateway/config/env.js` — default AI provider corrected from 'claude' to 'gemini'
- `clean_for_clone.bat` — `:RemoveTree` quoting fixed (paths with spaces now handled correctly)

### AHK Script Remediation
- 21 files corrected: `D:\` → `A:\`
- Sinden Lightgun launch blocks removed from all affected scripts
- `SINGE2.backup-$(date +%Y%m%d-%H%M%S)\` deleted (broken Linux-named backup directory)
- `Marbella Vice - Sinden.ahk` renamed to `Marbella Vice.ahk` (script was already clean — filename only was misleading)
- `Lethal Enforcers RC2021-04-07.ahk` Sinden bezel references removed
- Final state: 0 `D:\` refs, 0 Sinden refs across all 302 AHK files

### Identity Reconciliation
- `.aa` state reconciled across both drive roots
- All four identity values now match: UUID `e9478fe3-bbba-48b2-9d2f-22d446b5a8bc`
- `cabinet_manifest.json` created in repo-local `.aa`

### Supabase Validation
- Project `zlkhsxacfyxsctqpvbsh` confirmed healthy
- All 5 Edge Functions deployed and secrets confirmed
- MAC allowlist: cabinet approved
- RLS status: fully hardened — anon writes blocked
- Pillar 1 (JWT auth) scheduled for next session after basement validation

### Known Open Items (Post-Duplication)
- Pillar 1: Per-cabinet JWT authentication
- Pillar 3: OTA bundle signing
- Heartbeat/telemetry blocked until JWT implemented
- DPAPI vault initialization (operator manual step)
- `BASEMENT_BRIEFING.md` added to repo root

### Drive Status
- Golden image: READY TO DUPLICATE
- Basement validation: PENDING

---

## Session Update (2026-03-18)

This session focused on two live-cabinet reliability areas on the A: drive: bezel / artwork display across RetroArch and MAME, and the current Daphne / Hypseus direct-launch path for Dragon's Lair. The work mixed deep read-only audits with a few targeted corrections where the runtime state was already clearly wrong.

### A-Drive Bezel / Overlay Audit
- Audited all three RetroArch installs on `A:\` and verified global overlay state, per-core overrides, and overlay asset locations.
- Confirmed bezel assets already exist locally, including large `ArcadeBezels` and `GameBezels` packs under `A:\Emulators\RetroArch\overlays\`.
- Verified that `A:\Emulators\RetroArch\overlays\ArcadeBezels\` is populated with per-game CFG/PNG pairs rather than being empty.
- Audited LaunchBox image, ThirdScreen, and overlay-related folders to separate actual bezel sources from unrelated artwork caches.
- Confirmed the main LaunchBox emulator XML does not contain direct bezel / overlay / third-screen wiring for the paths reviewed.

### RetroArch / MAME Runtime Corrections
- Added `scripts/wire_mame_bezels.py` to map RetroArch per-game MAME configs to matching `ArcadeBezels` CFGs, with dry-run mode, sibling `.bezel_backup` creation, and a report written to `logs/bezel_wiring_report.txt`.
- Ran the script in dry-run only and measured the current match rate before any bulk write: `4595` MAME CFGs scanned, `3015` matches, `1580` unmatched.
- Corrected the wrong core-level overlay pointers for Sega 32X and Master System in RetroArch and verified the TurboGrafx-16 core-level pointer already targeted the correct overlay CFG.
- Normalized global RetroArch overlay visibility settings on the primary, gamepad, and gun-build installs so overlay enablement, opacity, and scale are explicitly set for bezel display.
- Switched the primary RetroArch instance from exclusive fullscreen to borderless windowed fullscreen to preserve Windows overlay rendering.
- Enabled native MAME artwork toggles in both `A:\Emulators\MAME\mame.ini` and `A:\Emulators\MAME Gamepad\mame.ini` by setting `use_backdrops`, `use_overlays`, `use_bezels`, `use_cpanels`, and `use_marquees` to `1`.

### Daphne / Hypseus Diagnostics
- Audited `backend/services/launcher.py` and confirmed the only launcher-side Daphne / Hypseus direct branch lives inside `_launch_direct()`, before the generic adapter loop.
- Traced Dragon's Lair end to end from LaunchBox XML and confirmed the main `Daphne` platform record points to `..\Roms\SINGE-HYPSEUS\Dragons Lair.ahk`.
- Verified the self-healing remediation chain is already wired through `game_lifecycle.py`, but also confirmed the local `.env` currently has no `GEMINI_API_KEY` or `GOOGLE_API_KEY`, which blocks live Gemini-based remediation.
- Confirmed `game_lifecycle.py` is already passing the `tracked.emulator` value into `attempt_remediation()`, so emulator context is not the missing link there.

### Targeted Launcher Fix
- Identified the exact Dragon's Lair direct-launch failure: the hardcoded Daphne map in `backend/services/launcher.py` handled `"dragon's lair hd"` but not the AHK stem `"dragons lair"`.
- Added the missing Daphne map key `"dragons lair": ("lair", r"A:\Roms\DAPHNE\vldp\lair\lair.txt")` so the hardcoded Hypseus path can resolve that title instead of raising and falling through.
- Added explicit warning logging when a launch method returns a non-success result, so future fallback to later methods is visible in logs instead of appearing silent.
- Created a backup of `backend/services/launcher.py` before the patch as `backend/services/launcher.py.daphne_backup`.

### Audit Scope Notes
- Most of the bezel and artwork work today was performed directly against live A: drive emulator/config state rather than inside this repository.
- The only repo-local code changes from this slice were the new MAME bezel wiring script, the `launcher.py` Dragon's Lair mapping / logging patch, and this README update.

---

## Session Update (2026-03-17)

This session focused on cabinet launch reliability from the LaunchBox LoRa panel. The main outcome was hardening the shared backend launch spine so platform-specific launch behavior no longer falls through to generic LaunchBox fallback when a direct path is actually required.

### Daphne / Laserdisc Launch Spine
- Added a dedicated `SINGE2` direct-launch path in `backend/services/launcher.py`.
- Corrected `SINGE2` dispatch so it keys off `ApplicationPath` containing `\SINGE2\` instead of a nonexistent `platform_key == "singe2"` value.
- Injected `SDL_VIDEODRIVER=windows` into the `SINGE2` subprocess environment to avoid the known render-driver failure on backend-launched Singe titles.
- Added a dedicated `SINGE-HYPSEUS` block so Daphne entries routed through `\SINGE-HYPSEUS\` no longer fall through to `LaunchBox.exe`.
- Added dedicated American Laser Games handling so Gun Build `.ahk` launchers resolve correctly through AutoHotkey and `.cue` outliers fail gracefully with a clear backend message.
- Added `sdq` and `tq` alias keys to the Daphne Hypseus map so `Super Don Quix-ote` and `Thayer's Quest` work even when LaunchBox points directly at framefiles instead of `.ahk` stems.

### Gun Platform Routing
- Fixed gun-platform detection to happen before `normalize_key()` strips `Gun Games` from platform names.
- Added Gun Build RetroArch override support so RetroArch-backed gun platforms route to `A:\Gun Build\Emulators\RetroArch\retroarch.exe` instead of the default gamepad RetroArch instance.
- Added graceful backend failure for currently unsupported direct gun platforms instead of silent LaunchBox fallback.
- Added a Gun Build-safe NES core path by wiring `NES Gun Games` to `fceumm` and adding the missing core mapping in `config/launchers.json`.
- Verified `Duck Hunt` and `Baby Boomer` launching through the Gun Build RetroArch path from LoRa after the core-routing fix.

### Sega Model 2 / Model 3
- Fixed Sega Model 2 command construction so the emulator receives the ROM driver name instead of a full ZIP path.
- Validated Sega Model 3 / Supermodel launch behavior against the local Supermodel runtime and README.
- Aligned both detected-emulator and direct Supermodel paths around the working contract: launch from the emulator directory and pass the absolute ROM ZIP path on the command line.
- Re-verified live backend command output for `Dirt Devils`, `Virtua Fighter 3`, and `Sega Rally 2` after the Model 3 corrections.

### Verification
- Repeated targeted `py_compile` checks passed for the launcher and adapter files touched during the session.
- Repeated live backend launch probes were run through `http://127.0.0.1:8000/api/launchbox/launch/...` to confirm command construction after each fix.
- Confirmed working live launch paths from LoRa for representative titles across the repaired slices, including `Asterix - Mansion of the Gods`, `Dragon Trainer`, `Duck Hunt`, and `Baby Boomer`.

---

## Session Update (2026-03-16)

This session focused on persona stabilization, duplication-readiness cleanup, and runtime-path verification across the assistant roster. Several panels that previously relied on frontend-only prompts, dead routes, placeholder cabinet IDs, or half-wired flows now follow the backend/state architecture more cleanly.

### Dewey
- Externalized Dewey's main system prompt into `prompts/dewey.prompt` and added `prompts/dewey_knowledge.md`.
- Added backend chat route `POST /api/local/dewey/chat` in `backend/routers/dewey.py` so the main Dewey panel no longer calls the AI provider directly from the browser.
- Updated `frontend/src/panels/dewey/DeweyPanel.jsx` to stream from the backend route while preserving gallery parsing, lore search, routing chips, trivia mode, and handoff behavior.
- Added real LaunchBox-backed "Your Collection" trivia generation via `get_collection_sample()` and `POST /api/local/dewey/trivia/collection` in `backend/routers/dewey.py`.
- Updated `frontend/src/panels/dewey/trivia/TriviaExperience.jsx` so only the `collection` category uses the new endpoint and shows a friendly library-unavailable message when LaunchBox cache is not available.
- Hardened Dewey device identity usage by replacing direct fallback headers with guarded `window.AA_DEVICE_ID` resolution, corrected the knowledge doc route reference, and added a TODO note on Dewey's hardcoded frontend voice override in `ttsClient.js`.

### Vicky
- Fixed the opt-in / consent gate in `frontend/src/panels/voice/VoicePanel.jsx` so it now checks both stored consent and the saved primary profile.
- Fixed the Vicky sidebar header icon encoding by replacing garbled literals with escaped Unicode values.
- Repaired the Save & Broadcast path in `VoicePanel.jsx`; the payload now includes `display_name`, `initials`, `player_position`, `controller_assignment`, `custom_vocabulary`, and `consent_active`, and the frontend logs broadcast completion.
- Extended `backend/routers/profile.py` so `primary_user.json` now persists the extra Vicky fields instead of dropping them.
- Standardized Vicky cabinet identity fallbacks in the Voice panel and `frontend/src/services/profileClient.js`, and kept the Vicky ElevenLabs restoration as an explicit TODO note in `ttsClient.js`.

### Controller Chuck
- Fixed the dead SCAN route in `frontend/src/panels/controller/ControllerChuckPanel.jsx` to use the real hardware endpoint `/api/local/hardware/arcade/boards`.
- Fixed the dead DETECT flow in `frontend/src/hooks/useInputDetection.js` to use the real start / latest / stop input-detection routes.
- Corrected the PacDrive board identity mismatch in `config/mappings/controls.json` so Chuck no longer identifies an Xbox 360 VID/PID as the cabinet encoder board.
- Added production-fleet TODO markers for dormant `CAB-0001` usage in Chuck helper files.
- Repaired the active mapping flow: successful input capture now sets `hasPending`, preview/apply payloads now match the backend mapping schema, `MappingOverlay.jsx` is mounted into the active Chuck panel, and the panel reloads mapping after save.

### Gunner
- Confirmed and preserved the real scan path: `handleScan()` now uses `gunnerClient.listDevices()` rather than a stub.
- Added `prompts/gunner_knowledge.md` so Gunner no longer runs without its knowledge file.
- Standardized Gunner cabinet identity fallback handling in `frontend/src/services/gunnerClient.js`.
- Flagged placeholder MAC/fleet display values in `frontend/src/components/gunner/GunnerHeader.jsx`.
- Added visible in-UI amber notices and console warnings to the currently unwired modular Gunner tabs: `CalibrationTab.jsx`, `ProfilesTab.jsx`, and `RetroModesTab.jsx`.

### LaunchBox LoRa / ScoreKeeper Sam / LED Blinky
- Updated LoRa chat identity in `frontend/src/panels/launchbox/LaunchBoxPanel.jsx` to use the cabinet UUID path instead of a browser-local cloned session ID.
- Replaced Sam-related `demo_001` cabinet defaults in `useAIAction.ts` and `scorekeeperClient.js`, and flagged dormant `CAB-0001` defaults in `gateway/gems/aa-sam/index.js`.
- Added the missing gateway scorekeeper route so MAME hiscore Supabase mirroring no longer posts to a dead endpoint.
- Wired `backend/services/game_lifecycle.py` so LEDBlinky is notified on the common game lifecycle path for both launch and exit.

### Audit / Verification Work
- Completed read-only runtime audits for LoRa, ScoreKeeper Sam, LED Blinky, Controller Chuck, Gunner, Dewey, and Vicky.
- Verified actual request paths, prompt locations, storage locations, duplication blockers, and places where frontend assumptions diverged from real backend behavior.
- Used those audits to close several small but important duplication risks: hardcoded cabinet IDs, dead panel routes, stale prompt/knowledge references, and schema gaps between frontend payloads and persisted state.

### Validation
- Frontend builds passed after the panel and client changes.
- Targeted backend syntax checks passed for the scoped Python files touched during the session, including `backend/services/game_lifecycle.py` and `backend/routers/profile.py`.

---

## Persona Roster

| # | Persona | Panel File | EB Sidebar | TTS |
|---|---------|-----------|------------|-----|
| 1 | **Dewey** (Arcade Historian) | `panels/dewey/` | N/A (custom) | ÃƒÂ¢Ã…â€œÃ¢â‚¬Â¦ ElevenLabs |
| 2 | **LaunchBox LoRa** | `panels/launchbox/` | ÃƒÂ°Ã…Â¸Ã¢â‚¬ÂÃ‚Â¶ Stub | ÃƒÂ¢Ã…â€œÃ¢â‚¬Â¦ ElevenLabs |
| 3 | **ScoreKeeper Sam** | `panels/scorekeeper/` | N/A | ÃƒÂ¢Ã…â€œÃ¢â‚¬Â¦ ElevenLabs |
| 4 | **Controller Chuck** | `panels/controller/` | ÃƒÂ¢Ã…â€œÃ¢â‚¬Â¦ Standardized | ÃƒÂ¢Ã…â€œÃ¢â‚¬Â¦ ElevenLabs |
| 5 | **LED Blinky** | `components/led-blinky/` | ÃƒÂ¢Ã…â€œÃ¢â‚¬Â¦ Standardized | ÃƒÂ¢Ã…â€œÃ¢â‚¬Â¦ ElevenLabs |
| 6 | **Gunner** | `components/gunner/` | ÃƒÂ¢Ã…â€œÃ¢â‚¬Â¦ Standardized | ÃƒÂ¢Ã…â€œÃ¢â‚¬Â¦ ElevenLabs |
| 7 | **Console Wizard** | `panels/console-wizard/` | ÃƒÂ¢Ã…â€œÃ¢â‚¬Â¦ Standardized | ÃƒÂ¢Ã…â€œÃ¢â‚¬Â¦ ElevenLabs |
| 8 | **Vicky** (Voice) | `panels/voice/` | ÃƒÂ¢Ã…â€œÃ¢â‚¬Â¦ Standardized | ÃƒÂ¢Ã…â€œÃ¢â‚¬Â¦ ElevenLabs |
| 9 | **Doc** (Diagnostics) | `panels/system-health/` | ÃƒÂ¢Ã…â€œÃ¢â‚¬Â¦ Standardized | ÃƒÂ¢Ã…â€œÃ¢â‚¬Â¦ ElevenLabs |

Route: `http://127.0.0.1:8787/assistants?agent=chuck` (replace `chuck` with persona ID)

---

## Controller Chuck ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â Current State (as of 2026-03-03)

The most actively developed panel. Status: **Diagnosis Mode Phase 1 + Standardized Sidebar + Gemini AI.**

### Implemented
- **4P / 2P mode switcher** ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â identical compact card sizing in both modes
- **FLIP focus animation** ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â click any player card, it springs from its exact grid corner to the panel center (`getBoundingClientRect()` + CSS vars `--flip-x/y/w`, spring easing `cubic-bezier(0.34, 1.56, 0.64, 1)`)
- **Premium return animation** ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â card breathes out to scale(1.52) then dissolves back to its grid corner
- **Directional arrow overlay + Button click-to-map** ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â SVG arrows, cyan pulse while waiting for cabinet input
- **Mapping confirmation animations** ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â physical press ÃƒÂ¢Ã¢â‚¬Â Ã¢â‚¬â„¢ `latestInput` ÃƒÂ¢Ã¢â‚¬Â Ã¢â‚¬â„¢ white flash ÃƒÂ¢Ã¢â‚¬Â Ã¢â‚¬â„¢ green ring burst ÃƒÂ¢Ã¢â‚¬Â Ã¢â‚¬â„¢ `ÃƒÂ¢Ã…â€œÃ¢â‚¬Å“ GPIO XX` badge
- **Top strip** ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â SCAN + DETECT buttons visible in both 2P and 4P modes

### Diagnosis Mode (Phase 1 ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â 2026-03-02)
Diagnosis Mode is a context-aware, config-writing co-pilot mode. Toggle the amber pill in the Chuck sidebar header to activate.

**Frontend:**
| File | Role |
|------|------|
| `hooks/useDiagnosisMode.js` | Shared hook ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â toggle, TTS greeting, 30s context refresh, 5-min soft-lock |
| `chuckContextAssembler.js` | 3-tier context payload (<1500 tokens, Chuck-only) |
| `chuckChips.js` | 6 suggestion chips |
| `DiagnosisToggle.jsx/.css` | Amber pill toggle with animated thumb |
| `ContextChips.jsx/.css` | Horizontal scrollable amber chip bar |
| `MicButton.jsx/.css` | Push-to-talk, 0.7 confidence threshold, ripple rings |
| `ChuckSidebar.jsx` | Full chat panel ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â assembles all components |
| `chuck-sidebar.css` | Amber left-border pulse in Diagnosis Mode |
| `chuck-layout.css` | Flex layout: player grid + sidebar side-by-side |

**Backend:**
| File | Role |
|------|------|
| `services/controller_bridge.py` | `ControllerBridge` ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â sole GPIO merge authority, 5-step atomic commit, 4 conflict types, sacred law validation, rollback |
| `routers/controller.py` | `POST /api/profiles/mapping-override` ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â 2-phase proposal+commit |
| `services/chuck/ai.py` | `remediate_controller_config()` ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â Gemini 2.0 Flash AI tool |

**Sacred Button Law (immutable):**
```
P1/P2: Top row ÃƒÂ¢Ã¢â‚¬Â Ã¢â‚¬â„¢ 1, 2, 3, 7  |  Bottom row ÃƒÂ¢Ã¢â‚¬Â Ã¢â‚¬â„¢ 4, 5, 6, 8
P3/P4: Top row ÃƒÂ¢Ã¢â‚¬Â Ã¢â‚¬â„¢ 1, 2         |  Bottom row ÃƒÂ¢Ã¢â‚¬Â Ã¢â‚¬â„¢ 3, 4
```
This is the Rosetta Stone for all 45+ emulator configs. `ControllerBridge` hard-blocks any deviation.

### Pending / Next
- Assign correct ElevenLabs voice ID for Chuck (`CHUCK_VOICE_ID` in `.env`)
- Diagnosis Mode Phase 2: Supabase tables (`controller_mappings`, `encoder_devices`, `controller_mappings_history`)
- Cascade diff UI inside the Diagnosis Mode sidebar
- Wire real hardware data into `chuckContextAssembler.js`

### Key Files
```
frontend/src/panels/controller/
  ÃƒÂ¢Ã¢â‚¬ÂÃ…â€œÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ ControllerChuckPanel.jsx     ÃƒÂ¢Ã¢â‚¬Â Ã‚Â Main component (FLIP, state machine, PlayerCard)
  ÃƒÂ¢Ã¢â‚¬ÂÃ…â€œÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ ChuckSidebar.jsx             ÃƒÂ¢Ã¢â‚¬Â Ã‚Â Chat panel + Diagnosis Mode
  ÃƒÂ¢Ã¢â‚¬ÂÃ…â€œÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ controller-chuck.css         ÃƒÂ¢Ã¢â‚¬Â Ã‚Â All animations, 2P/4P layout
  ÃƒÂ¢Ã¢â‚¬ÂÃ…â€œÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ chuck-sidebar.css            ÃƒÂ¢Ã¢â‚¬Â Ã‚Â Sidebar styles (amber in diag mode)
  ÃƒÂ¢Ã¢â‚¬ÂÃ…â€œÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ chuck-layout.css             ÃƒÂ¢Ã¢â‚¬Â Ã‚Â Flex layout wrapper
  ÃƒÂ¢Ã¢â‚¬ÂÃ…â€œÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ DiagnosisToggle.jsx/.css     ÃƒÂ¢Ã¢â‚¬Â Ã‚Â Amber pill toggle
  ÃƒÂ¢Ã¢â‚¬ÂÃ…â€œÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ ContextChips.jsx/.css        ÃƒÂ¢Ã¢â‚¬Â Ã‚Â Suggestion chips
  ÃƒÂ¢Ã¢â‚¬ÂÃ…â€œÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ MicButton.jsx/.css           ÃƒÂ¢Ã¢â‚¬Â Ã‚Â Push-to-talk
  ÃƒÂ¢Ã¢â‚¬ÂÃ…â€œÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ chuckContextAssembler.js     ÃƒÂ¢Ã¢â‚¬Â Ã‚Â 3-tier context builder
  ÃƒÂ¢Ã¢â‚¬ÂÃ¢â‚¬ÂÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ chuckChips.js                ÃƒÂ¢Ã¢â‚¬Â Ã‚Â Chip definitions

backend/
  ÃƒÂ¢Ã¢â‚¬ÂÃ…â€œÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ services/controller_bridge.py   ÃƒÂ¢Ã¢â‚¬Â Ã‚Â GPIO merge authority
  ÃƒÂ¢Ã¢â‚¬ÂÃ…â€œÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ routers/controller.py           ÃƒÂ¢Ã¢â‚¬Â Ã‚Â mapping-override endpoint
  ÃƒÂ¢Ã¢â‚¬ÂÃ¢â‚¬ÂÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ÃƒÂ¢Ã¢â‚¬ÂÃ¢â€šÂ¬ services/chuck/ai.py            ÃƒÂ¢Ã¢â‚¬Â Ã‚Â remediate_controller_config tool
```

---

## LED System

- **Stack**: Python ctypes driver (`ledwiz_direct.py`) speaks directly to Windows HID ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â **no node-hid, no LEDBlinky dependency for color control**
- **LEDBlinky.exe**: Still used for per-game profiles via subprocess call
- **PWM Safety**: All values clamped 0ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Å“48 (49ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Å“129 triggers strobe/crash modes)
- **Boards**: 3ÃƒÆ’Ã¢â‚¬â€ LED-Wiz units auto-discovered on startup
- **Gamma**: 2.5 correction + Electric Ice color balance (Red 65%, Blue 75%, Green 100%)

---

## Marquee System (Third Screen)

The marquee display shows game artwork/videos on a secondary monitor (the physical cabinet marquee). Two implementations exist:

| Component | Type | File | Notes |
|-----------|------|------|-------|
| Python Watcher | Standalone tkinter app | `scripts/marquee_display.py` | Borderless fullscreen on secondary monitor, file-watches `.aa/state/marquee_current.json` |
| React Display | Browser route | `frontend/src/panels/marquee/MarqueeDisplayV2.jsx` | Route: `/marquee-v2`, launched via button in Content Display Manager |
| Preview Hook | Batch script | `scripts/aa_marquee_preview.bat` | Called by Pegasus on game scroll |
| Backend API | FastAPI router | `backend/routers/marquee.py` | Config, media resolution, message queue, now-playing |

**Auto-Launch:** `start-aa.bat` on the A: drive launches `marquee_display.py` automatically via `AA_MARQUEE_ENABLED` env var.

> âš ï¸ **TEMPORARILY DISABLED (2026-03-16):** `AA_MARQUEE_ENABLED=0` in `start-aa.bat` on A: drive.
> The Python marquee display opens a borderless, topmost, fullscreen black window on the secondary monitor.
> On a dev machine with a regular second monitor, this blacks out the screen with no close button.
> **RE-ENABLE before drive duplication for live cabinet hardware** â€” the cabinet will have a dedicated marquee display.
> Future improvement: add GUI toggle in Content Display Manager to enable/disable at runtime.

---

## Supabase Edge Functions

| Function | JWT Verify | Purpose |
|----------|-----------|---------| 
| `anthropic-proxy` | OFF | Claude API proxy |
| `elevenlabs-proxy` | OFF | TTS proxy |
| `openai-proxy` | OFF | GPT proxy |
| `gemini-proxy` | OFF | Gemini proxy |
| `admin-gateway` | ON | Admin operations |

---

## Known Issues / Open Items

| Issue | Priority | Notes |
|-------|----------|-------|
| LED Blinky panel + RAG KB | High | Primary target -- arbiter built, needs frontend + sidebar |
| Gunner Phase 2 | Medium | Calibration tab, profiles tab, retro modes |
| Doc (Diagnostics) panel | Medium | Full system diagnostic panel |
| B6/B7 Wake Word & TTS Dropping | Medium | Voice panel fixes |
| Handoff Protocol URL standard | Medium | Inter-panel communication |
| Diagnosis Mode Phase 2 (Supabase tables) | Medium | `controller_mappings`, `encoder_devices`, `controller_mappings_history` |
| Marquee auto-launch disabled (dev) | Low | `AA_MARQUEE_ENABLED=0` in A: `start-aa.bat` â€” re-enable before duplication |
| F9 Overlay Z-Index | Backlog | Electron `setAlwaysOnTop` |
| LaunchBox LoRa deep build | Backlog | Most complex panel -- future session |

### Recently Closed Blockers (2026-03-12)
| Blocker | Fix | File |
|---------|-----|------|
| Gateway stale `index.html` | `sendSpaShell()` re-reads per request, `no-store` + `X-AA-SPA-Build` | `gateway/server.js` |
| `blinky/__init__.py` eager imports | Pure `__getattr__` lazy exports via `importlib` | `blinky/__init__.py` |
| Dewey News Chat verification | Resolved by SPA shell fix | `gateway/server.js` |
| TTS echo on Dewey exit | Verified working after stale-cache fix | `main.cjs` |

### Previously Closed (2026-03-05)
| Blocker | Fix | File |
|---------|-----|------|
| B2 -- HttpBridge outbound | `NotifyBackendGameStart()` fire-and-forget POST | `HttpBridge.cs` |
| B4 -- Voice Hardware Unlock | `_sync_led_state()` + Supabase fleet mirroring | `voice/service.py` |
| B5 -- Genre LED Animation | `GENRE_ANIMATION_MAP` (8 genre codes) | `game_lifecycle.py` |
| Console Wizard RAG KB | `wiz_knowledge.md` (500+ lines) + enhanced prompt | `prompts/` |
| LED Priority Arbiter | Circuit breaker (VOICE>GAME>ATTRACT>IDLE) + throttle | `led_priority_arbiter.py` |

### Parked Post-V1 Follow-Ups (2026-03-14)
| Item | Priority | Notes |
|------|----------|-------|
| `app.py` double-mount cleanup | Medium | Doc and Gunner routers are each mounted twice; defer cleanup until after V1 |
| Chuck shared-sidebar parity | Medium | Legacy `ChuckSidebar` still has greeting hooks, Supabase chat logging, and legacy mic path not exposed by `EngineeringBaySidebar` |
| Genre tag propagation into lifecycle tracking | High | `aa_launch.py` and `launchbox.py` do not forward `tags` into `track_game_launch()` yet; genre-aware LED mapping will not fire from those launch paths until fixed |

---

## Duplication-Readiness Master Checklist

> This tracks everything needed to clone the A: drive and have it boot on new hardware as a working Arcade Assistant cabinet.

### Code-Complete (Codex -- verified by Antigravity audit 2026-03-12)

| # | Item | Status | Key File(s) |
|---|------|--------|-------------|
| 1 | First-boot identity provisioning (UUID -> `.aa/device_id.txt`) | DONE | `cabinet_identity.py`, `bootstrap_local_cabinet.py` |
| 2 | Cabinet manifest sync (`.aa/cabinet_manifest.json`) | DONE | `cabinet_identity.py` |
| 3 | Controls skeleton bootstrap (`config/mappings/controls.json`) | DONE | `cabinet_identity.py` |
| 4 | Device ID resolution chain (file -> manifest -> env) | DONE | `cabinet_identity.py`, `cabinetIdentity.js` |
| 5 | Startup manager calls `ensure_local_identity()` | DONE | `startup_manager.py` |
| 6 | Provisioning status endpoint | DONE | `system.py` (`GET /api/local/system/provisioning_status`) |
| 7 | `start-aa.bat` serve-only (no build on boot) | DONE | `start-aa.bat` |
| 8 | `start-aa.bat` drive letter auto-detect via `%~d0` | DONE | `start-aa.bat` |
| 9 | SPA shell cache-busting (`no-store`, `X-AA-SPA-Build`) | DONE | `server.js` |
| 10 | SPA shell device ID injection (`window.AA_DEVICE_ID`) | DONE | `server.js`, `cabinetIdentity.js` |
| 11 | `prepare_golden_image.bat` (clean build + hash verify) | DONE | `scripts/prepare_golden_image.bat` |
| 12 | `clean_for_clone.bat` (preserves dist, node_modules, manifest) | DONE | `clean_for_clone.bat` |
| 13 | `.env` label sanitization (DEVICE_NAME -> generic) | DONE | `clean_for_clone.bat` |
| 14 | Blinky lazy imports (no HID/XML at import) | DONE | `blinky/__init__.py` |
| 15 | Electron overlay documented as separate launch | DONE | `frontend/electron/main.cjs` |
| 16 | Provisioning test suite (3 tests) | DONE | `test_cabinet_provisioning.py` |
| 17 | SPA shell contract test | DONE | `spa_shell.spec.js` |
| 18 | TTS proxy-first (Supabase, no direct ElevenLabs key required) | DONE | `.env`, `tts.js` |

### Hardware Validation Required (live cabinet)

| # | Item | Status | Notes |
|---|------|--------|-------|
| H1 | Clone simulation: remove identity -> boot -> verify new UUID + current frontend | PENDING | Core smoke test |
| H2 | LoRa game launch flow (pick game -> launch -> exit) | PENDING | |
| H3 | Daphne/Hypseus real launch | PARTIAL | Road Blaster confirmed via LoRa direct launch. Astron Belt, Dragon's Lair HD still need spot-check. SINGE2 games separate fix. |
| H4 | 8BitDo physical gamepad mapping + cascade | PENDING | Gamepad API + wizard flow |
| H5 | F9 Electron overlay inside Big Box fullscreen | PENDING | |
| H6 | Console Wizard emulator config generation | PENDING | |
| H7 | Vicky Voice + LED priority arbiter live test | PENDING | |
| H8 | ScoreKeeper Sam live session (MAME exit -> score -> leaderboard) | PENDING | |
| H9 | Controller Chuck mapping flow on arcade panel | PENDING | |

### Separate Effort (not Codex)

| # | Item | Status | Notes |
|---|------|--------|-------|
| S1 | Supabase Service Role Key handling on golden image | PENDING | Sanitize, replace, or provision |
| S2 | Device ID mismatch fix (`.env` vs Supabase `00000000-...`) | PENDING | Us or admin portal |
| S3 | ElevenLabs placeholder API key replacement | PENDING | |
| S4 | Drive letter `A:\` auto-detection robustness | DONE | `start-aa.bat` uses `%~d0` |
| S5 | Re-enable marquee auto-launch (`AA_MARQUEE_ENABLED=1`) | PENDING | Disabled 2026-03-16 for dev â€” re-enable before golden image |

---
## Git / Deployment

```powershell
# Standard commit + push
git add .
git commit -m "Description"
git push origin master
```

**Remote:** `https://github.com/ggarcadeV4/Arcade-Assistant-Basement-Build.git`
**Branch:** `master` (always)

> ÃƒÂ¢Ã…Â¡Ã‚Â ÃƒÂ¯Ã‚Â¸Ã‚Â A: drive is a USB drive ÃƒÂ¢Ã¢â€šÂ¬Ã¢â‚¬Â large `git commit` operations can take 5+ minutes. This is normal.

---

## Session History

> **Full session history archived to NotebookLM** (June 5, 2026).
> Notebook: "AI-Hub Agent Memory Archive" on `gregferguson@gandgarcade.net`
> Query: `nlm query 6310fbfb-fbf2-4cc4-80af-bec510d0d3bd "your question" --profile default`

See `ROLLING_LOG.md` for recent progress (June 5+ only).
See `logs/` directory for session logs from the last 15 days.
