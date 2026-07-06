# Console Wizard V1 Package Evidence

Date: 2026-05-28
Package: Console Wizard V1 - cabinet console wizard panel

Traced against `codex/2026-04-23-baseline` after CW-1..CW-7. Legend: ✅ present / verified · ❌ missing · — not applicable.

## Persona fix proof

The Console Wizard panel surfaces cabinet controls and arcade encoder boards, which is Chuck's lane. Before V1 it shipped with a `WIZ_PERSONA` config wired into the EngineeringBaySidebar — wrong persona, wrong voice profile, wrong chat endpoint. V1 swaps it to `CHUCK_PERSONA`.

| Item | Before | After | File:Line |
|------|--------|-------|-----------|
| Persona constant | `WIZ_PERSONA` | `CHUCK_PERSONA` | [ConsoleWizardPanel.jsx:37](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:37) |
| `id` | `'wiz'` | `'chuck'` | same |
| `name` | `'WIZ'` | `'CHUCK'` | same |
| `accentColor` | `#a78bfa` | `#22c55e` (Chuck green) | same |
| `voiceProfile` | `'wiz'` | `'chuck'` | same |
| `chatEndpoint` | `/api/local/wiz/chat` | `/api/local/chuck/chat` | same |
| `scannerLabel` | `'CONJURING...'` | `'ANALYZING...'` | same |
| Sidebar mount | `persona={WIZ_PERSONA}` | `persona={CHUCK_PERSONA}` | [ConsoleWizardPanel.jsx:6892](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6892) |
| Chuck route registered | — | `/api/local/chuck/chat` mounted via `backend/routers/chuck.py` | [backend/routers/chuck.py:57](backend/routers/chuck.py:57) |

Verification: `grep -n "WIZ_PERSONA\|CHUCK_PERSONA" ConsoleWizardPanel.jsx` returns exactly two `CHUCK_PERSONA` hits (declaration + mount) and zero `WIZ_PERSONA` hits.

## onCapabilityAction proof

The Console Wizard panel already wired `onCapabilityAction={handleWizardCapabilityAction}` on the sidebar mount. V1 extends the existing dispatcher with Chuck-style capability action branches before the Wiz fallback. No new endpoints are created — the dispatcher maps to endpoints that already exist on `console` and `console_wizard` routers.

| Action verb | Capability ID | HTTP method + path | Route source |
|-------------|---------------|--------------------|--------------|
| `status` | `chuck.status` | GET `/api/local/console/health` | [console.py:428](backend/routers/console.py:428) |
| `detect` | `chuck.encoder.detect` | POST `/api/local/console/encoder-boards` | added in CW-3, [console.py:284](backend/routers/console.py:284) |
| `preview` | `chuck.config.preview` | GET `/api/local/console_wizard/controller-config-preview/{emulator}` | [console_wizard.py:3218](backend/routers/console_wizard.py:3218) |
| `restore` | `chuck.config.restore` | POST `/api/local/console_wizard/controller-config-restore/{emulator}` | [console_wizard.py:3251](backend/routers/console_wizard.py:3251) |

The dispatcher forwards `x-turn-mode` so the backend voice-write guard stays authoritative. The client does not pretend to enforce the boundary.

Sidebar mount still passes the prop:

```jsx
<EngineeringBaySidebar
  persona={CHUCK_PERSONA}
  contextAssembler={assembleWizContext}
  ...
  onCapabilityAction={handleWizardCapabilityAction}
  ...
/>
```

## Detection wiring proof

The encoder-detection button used to call `/api/local/console/controllers` — that endpoint is gamepad detection (Wiz's domain) and was misleading the cabinet operator. V1 rewires it to a new POST endpoint that wraps `chuck.detection.detect_board` over the registered encoder-board profiles.

| Item | Before | After |
|------|--------|-------|
| Frontend call | `GET /api/local/console/controllers` (gamepad) | `POST /api/local/console/encoder-boards` |
| Backend implementation | `gamepad_detector.detect_controllers` | `chuck.detection.detect_board` over `encoder_board_profiles()` |
| Frontend file | [ConsoleWizardPanel.jsx:6340](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6340) | same line, body rewritten |
| Backend route | — | [console.py:284](backend/routers/console.py:284) — `detect_encoder_boards` |
| Toast copy | "controllers" | "encoder boards" |
| V2 marker | — | `TODO(console-wizard-v2): detection returns empty until real PacToTech VIDs are set` (both frontend and backend) |

The endpoint is intentionally permissive: if `configs/encoder_boards.json` has no VID/PID entries, the endpoint returns an empty list rather than 500. Real PacToTech VIDs land in V2 — that boundary is preserved verbatim in the route docstring.

Verification: `python -c "from backend.routers import console; print([r.path for r in console.router.routes if 'encoder' in r.path])"` → `['/encoder-boards']`.

## Voice-write guard proof

Persistent write endpoints under `console.py` and `console_wizard.py` are guarded with `controller_shared.reject_voice_write(request, "<action>")`. Read-only endpoints (status, preview, detection, GETs) intentionally stay open to voice.

### console.py (4 guards)

| Route | Method | Path | Guard line | Category |
|-------|--------|------|-----------:|----------|
| Apply Wiz config preview | POST | `/api/local/console/apply-config` | [581](backend/routers/console.py:581) | config-apply |
| RetroArch apply | POST | `/api/local/console/retroarch/apply` (alias of `/retroarch/config/apply`) | [930](backend/routers/console.py:930) | config-apply |
| RetroArch restore | POST | `/api/local/console/retroarch/restore` | [1058](backend/routers/console.py:1058) | restore |
| TeknoParrot apply | POST | `/api/local/console/teknoparrot/apply` (alias of `/teknoparrot/config/apply`) | [1376](backend/routers/console.py:1376) | config-apply |

### console_wizard.py (14 guards)

| Route | Method | Path | Guard line | Category |
|-------|--------|------|-----------:|----------|
| Auto-configure all (apply branch) | POST | `/api/local/console_wizard/auto-configure-all` | [3090](backend/routers/console_wizard.py:3090) | auto-configure |
| Auto-configure Dolphin | POST | `/api/local/console_wizard/auto-configure/dolphin` | [3117](backend/routers/console_wizard.py:3117) | auto-configure |
| Auto-configure Cemu | POST | `/api/local/console_wizard/auto-configure/cemu` | [3176](backend/routers/console_wizard.py:3176) | auto-configure |
| Controller config apply | POST | `/controller-config-apply/{emulator}` | [3244](backend/routers/console_wizard.py:3244) | config-apply |
| Controller config restore | POST | `/controller-config-restore/{emulator}` | [3259](backend/routers/console_wizard.py:3259) | restore |
| PCSX2 keyboard apply | POST | `/pcsx2/keyboard/apply` | [3298](backend/routers/console_wizard.py:3298) | config-apply |
| PCSX2 keyboard restore | POST | `/pcsx2/keyboard/restore` | [3333](backend/routers/console_wizard.py:3333) | restore |
| Dolphin gcpadnew apply | POST | `/dolphin/gcpadnew/apply` | [3401](backend/routers/console_wizard.py:3401) | config-apply |
| Dolphin gcpadnew restore | POST | `/dolphin/gcpadnew/restore` | [3469](backend/routers/console_wizard.py:3469) | restore |
| Cemu controller-profile apply | POST | `/cemu/controller-profile/apply` | [4027](backend/routers/console_wizard.py:4027) | config-apply |
| Cemu controller-profile restore | POST | `/cemu/controller-profile/restore` | [4780](backend/routers/console_wizard.py:4780) | restore |
| Restore single emulator (apply branch) | POST | `/restore/{emulator}` | [5772](backend/routers/console_wizard.py:5772) | restore |
| Restore all (apply branch) | POST | `/restore-all` | [5786](backend/routers/console_wizard.py:5786) | restore |
| Sync from Chuck (apply branch) | POST | `/sync-from-chuck` | [5800](backend/routers/console_wizard.py:5800) | config-apply |

Branching detail: `/auto-configure-all`, `/restore/{emulator}`, `/restore-all`, and `/sync-from-chuck` accept a `dry_run` flag. The guard fires only when `dry_run=False`, preserving voice's ability to preview without persisting.

### Endpoints intentionally NOT guarded (voice may call)

- All GETs (status, health, profiles, devices, platforms, gamepad/preferences, cabinet-context, controller-config-preview, cemu/backups/list, status/chuck, config/{emulator})
- POST `/api/local/console/encoder-boards` — detection (read-only enumeration)
- POST previews (`/retroarch/config/preview`, `/teknoparrot/config/preview`, `/dolphin/gcpadnew/preview`, `/cemu/controller-profile/preview`, `/pcsx2/keyboard/preview`, `/gamepad/wizard-targets/preview`, `/cemu/controller-profile/proposed-config`, `/cemu/controller-profile/apply-plan`)
- POST `/cemu/controller-profile/backups/create` — backup creation does not race with voice (intentionally left to V2 hardening)

Verification: `grep -c "reject_voice_write" backend/routers/console.py backend/routers/console_wizard.py` → `console.py:5` (1 import + 4 guards), `console_wizard.py:15` (1 import + 14 guards) — 20 lines total.

## Deferred / V2 items

| Item | Status | Marker / location | Reason |
|------|--------|-------------------|--------|
| Monolith split (~7100 lines → ~8 modules) | V2 stub | [ConsoleWizardPanel.jsx:1](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:1) `TODO(console-wizard-v2)` | Splitting now would churn the working surface; V2 enables per-lane tests |
| `ENABLE_INTERNAL_NON_SHIPPING_EMULATOR_TOOLS` TeknoParrot flag | Already removed by prior refactor | n/a — no live constant | The audit doc referenced line 416, but a prior commit removed the flag and the TeknoParrot tab files. CW V1 leaves this as-is per the "DO NOT flip TeknoParrot flag" rule. |
| `wizDiagnosticModeActive` plumbing | V2 stub | [ConsoleWizardPanel.jsx:1292](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:1292) `TODO(console-wizard-v2)` | UI toggle, STT path, and intent classifier are V2 |
| Real PacToTech VIDs | V2 stub | [console.py:296](backend/routers/console.py:296) and [ConsoleWizardPanel.jsx:6348](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:6348) `TODO(console-wizard-v2)` | Encoder detection returns empty until real VIDs land in `configs/encoder_boards.json` |
| Encoder catalog expansion | V2 (carried from Chuck V1) | Same registry file | 6+ boards to characterize |
| `print()` debug noise in `input_detector.py` (key press paths) | Fixed in CW-5 | [input_detector.py:1230,1239](backend/services/chuck/input_detector.py:1230) converted to `logger.debug` | Other `print()` calls remain in the listener-startup paths; out of scope per task |

## Verification commands

- `grep -n "WIZ_PERSONA\|CHUCK_PERSONA" frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx` → 2 hits, both `CHUCK_PERSONA`
- `grep -c "reject_voice_write" backend/routers/console.py backend/routers/console_wizard.py` → `console.py:5`, `console_wizard.py:15`
- `grep -n "TODO(console-wizard-v2)" frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx backend/routers/console.py` → 4 hits across monolith, wizDiagnosticModeActive, detect (frontend), detect (backend)
- `python -c "from backend.routers import console, console_wizard; print('OK')"` → OK
- `python -c "from backend.routers import console; print([r.path for r in console.router.routes if 'encoder' in r.path])"` → `['/encoder-boards']`
