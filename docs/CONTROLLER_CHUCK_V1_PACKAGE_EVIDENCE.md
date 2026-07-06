# Controller Chuck V1 Package Evidence

Date: 2026-05-28
Package: Controller Chuck V1 - arcade cabinet controls

## Arcade Control Surface

Traced against `codex/2026-04-23-baseline` @ `10265ce` (Chuck V1.1). Legend: ✅ present / verified · ❌ missing · — not applicable (read-only, or no canonical write).

### Read / preview routes (no mutation)

| Feature | Route | Responds? | Voice guard | Backup |
|---------|-------|:---------:|:-----------:|:------:|
| Cabinet mapping read | GET `/api/local/controller/mapping` | ✅ | — | — |
| Mapping preview | POST `/api/local/controller/mapping/preview` | ✅ | — | — |
| Cascade status | GET `/api/local/controller/cascade/status` | ✅ | — | — |
| Cascade preview | POST `/api/local/controller/cascade/preview` | ✅ | — | — |
| Encoder detection | GET `/api/local/controller/devices` | ✅ | — | — |
| Input learn start | GET `/api/local/controller/input/start` | ✅ | — | — |
| Input learn stop | GET `/api/local/controller/input/stop` | ✅ | — | — |
| Chuck config preview | GET `/api/local/chuck/controller-config-preview/{emulator}` | ✅ | — | — |

### Write / mutation routes (all 10 voice-guarded as of V1.1)

| Feature | Route | Responds? | Voice guard | Backup-before-write | Trace |
|---------|-------|:---------:|:-----------:|:-------------------:|-------|
| Mapping apply | POST `/api/local/controller/mapping/apply` | ✅ | ✅ | ✅ | guard `controller.py:774`; `create_backup` `:847` |
| Mapping reset | POST `/api/local/controller/mapping/reset` | ✅ | ✅ | ✅ | guard `:975`; `create_backup` `:997` |
| Mapping override (AI) | POST `/api/local/controller/profiles/mapping-override` | ✅ | ✅ | ✅ | guard `:489`; backup via ControllerBridge atomic validate→backup→write |
| Cascade apply | POST `/api/local/controller/cascade/apply` | ✅ | ✅ | ✅* | guard `:1330`; enqueues with `backup=app.state.backup_on_write` (per-emulator writes) |
| Golden drive reset | POST `/api/local/controller/admin/golden-reset` | ✅ | ✅ | ✅ | guard `:1063`; V1.2 `create_backup` `:1097` before factory-overwrite `:1101` (backup failure aborts the wipe) |
| MAME config apply | POST `/api/local/controller/mame-config/apply` | ✅ | ✅ | ✅ | guard `:1534`; `create_backup` `:1576` |
| MAME hot-swap apply | POST `/api/local/controller/mame-config/hot-swap` | ✅ | ✅ | — | guard `:1687`; writes ephemeral `live_session.cfg`, never touches `default.cfg` |
| MAME hot-swap clear | DELETE `/api/local/controller/mame-config/hot-swap` | ✅ | ✅ | — | guard `:1734`; removes ephemeral config only |
| Chuck config apply | POST `/api/local/chuck/controller-config-apply/{emulator}` | ✅ | ✅ | ✅ | guard `chuck.py:156`; `chuck_config_writer.py:156` backup-before-mutation + rollback on failure |
| Chuck config restore | POST `/api/local/chuck/controller-config-restore/{emulator}` | ✅ | ✅ | — | guard `chuck.py:176`; this route IS the restore-from-backup recovery path |

`*` Cascade apply itself only enqueues; the per-emulator config writes inside the job honor `backup_on_write` (sourced from app state).

**Resolved in V1.2:** `golden-reset` now calls `create_backup(mapping_file, drive_root)` (`controller.py:1097`) immediately before the factory-overwrite (`:1101`). The backup sits inside the surrounding try/except, so a backup failure aborts the wipe and preserves the existing mapping rather than destroying an un-backed-up file. (The golden-reset operator-PIN hardening remains separately deferred.)

## Persona Proof

Legend: ✅ verified by code trace · — not applicable to that column.

| Scenario | Expected | Template exists | Routing trigger | Verified by |
|----------|----------|:---------------:|:---------------:|-------------|
| Voice: "just fix it" | Deflect to chat, no write | ✅ `voice_mode_write_request` | — | backend guard 403 (`reject_voice_write`) + template |
| Chat: capability discovery (customer) | Short, safe response | ✅ `capability_discovery.chat.customer` | — | template registry (`chuck_constitution.py:145`) |
| Chat: capability discovery (master_prep) | Detailed, diagnostic | ✅ `capability_discovery.chat.master_prep` | — | template registry (`chuck_constitution.py:147`) |
| Voice: "fix my light gun" | Handoff to Gunner | ✅ `handoff_gunner` | ✅ `ROUTING_TRIGGERS` → `lightguns.gunner` | `route_for_text` (`chuck_constitution.py:368`) |
| Voice: "my PCSX2 controller" | Handoff to Wiz | ✅ `handoff_wiz` | ✅ pattern `\bpcsx2\b` → `handheld_gamepad.wiz` | `route_for_text` trigger (`:314`) |
| Voice write attempt | 403 "Switch to chat" | ✅ `backend_rejected_voice_write` | — | `test_chuck_voice_write_rejection.py` (26 passed) |
| Chuck prompt action schema | Uses `chuck_capability_action` | — | — | prompt grep: 2 occurrences in `controller_chuck.prompt` |
| UI action bridge | Chuck passes `onCapabilityAction` | — | — | `ControllerChuckPanel.jsx:1729` + sidebar dispatch (`EngineeringBaySidebar.jsx:480`) |

**Live-wiring note:** `route_for_text` and `detect_direct_template` run in the real chat path (`chuck_service.py:164,177`) before any LLM call, so the deterministic routing and templates above are on the live request path — not only unit-tested in isolation.

## Implemented

- `backend/services/chuck_constitution.py` built with mode normalization, audience normalization, capability registry, template resolver, routing triggers, and write enforcement helper.
- `backend/services/chuck_service.py` now runs deterministic routing/direct-template checks before LLM calls and injects compact constitution context into the system prompt.
- `frontend/src/panels/controller/ControllerChuckPanel.jsx` now wires `onCapabilityAction` into `EngineeringBaySidebar`.
- `frontend/src/panels/_kit/EngineeringBaySidebar.jsx` now accepts `chuck_capability_action` blocks as capability actions.
- `prompts/controller_chuck.prompt` now says voice is read-only, defines audience/mode rules, uses the Chuck action schema, and routes out-of-lane requests.
- Backend write routes reject `x-turn-mode: voice`. V1 covered 5 routes via two duplicated local guards; V1.1 (commit `10265ce`) consolidated to one shared `reject_voice_write` in `controller_shared.py` and extended coverage to all 10 mutation routes (adds golden-reset, mapping-override, MAME config apply, and MAME hot-swap apply/clear).
- V2 stubs are annotated without implementation: PacToTech VID/PID, encoder catalog, and README board table.
- `frontend/src/panels/controller/MicButton.jsx` and `.css` were deleted because no active import referenced them.
- `DiagnosisToggle.jsx` and `ContextChips.jsx` were not deleted because `EngineeringBaySidebar.jsx` imports them directly.

## Removed / Deferred

| Item | Status | Reason |
|------|--------|--------|
| TeknoParrot | Permanently dropped | Removed in Wiz Package V1 |
| PacToTech real VIDs | V2 stub | Hardware enumeration needed |
| known_encoders expansion | V2 stub | 6+ boards to add |
| mapping_recovery drift detection | V2 stub | Chuck-owned, already annotated |
| MAME XML/INI split | V2 | Format decision needed |
| golden-reset PIN | V2 | Security hardening |
| Per-person cabinet mappings | V2 | Not part of Chuck V1 |

## Verification Commands

- `pytest backend/tests/test_chuck_constitution.py backend/tests/test_chuck_service_constitution.py`
- `pytest backend/tests/test_chuck_voice_write_rejection.py`
- Static greps for `chuck_capability_action`, `onCapabilityAction`, `x-turn-mode`, V2 annotations, and prompt stale terms.
