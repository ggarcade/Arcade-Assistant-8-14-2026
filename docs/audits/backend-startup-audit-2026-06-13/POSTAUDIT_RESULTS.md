# Post-Audit Results — Backend Startup Orders (2026-06-14)

**Auditor:** Claude Code (11 parallel agents, ~19 min, 424k tokens)
**HEAD:** `4a7de3d` (STARTUP-CLEANUP-01)
**Commits verified:** `641c2ee` DIST-REBUILD-01, `fc0f90a` REG-TIMEOUT-01, `4a7de3d` STARTUP-CLEANUP-01

---

## Verdict: CLEAN

All three orders correctly and completely implemented. Zero regressions attributable to the orders. All 9 order-specific checks pass.

## Agent Results

| Agent | Task | Result | Details |
|-------|------|--------|---------|
| 1 | Backend pytest | FAIL (0 order-attributable) | 2136 passed, 20 failed, 2 skipped (178s). All 20 in untouched subsystems. |
| 2 | Gateway npm test | FAIL (0 order-attributable) | 573 passed, 20 failed (8 suites). 3 = SAM-EXTRACT fallout; 17 = pre-existing infra. |
| 3 | Frontend build + dist gate | **PASS** | Bundle `index-3ecb4c50.js` carries all gate markers; build clean (4.41s); byte-identical to fresh build. |
| 4 | Dead-code deletion | **PASS** | `_legacy_blocking_lifespan` = 0 matches; live lifespan intact at `:824`; dup-reg block gone. |
| 5 | Localhost bind | **PASS** | `start_backend.ps1:11` default `127.0.0.1` (env-overridable); `app.py:1029` `__main__` now `127.0.0.1`; `start-aa.bat:158` echo truthful. |
| 6 | Registration timeout | **PASS** | `asyncio.wait_for(15s)` at `app.py:605-608`; `startup_warnings` exposed in all `/health` branches; gate renders non-blocking. New tests: 4 passing. |
| 7 | Module load | **PASS** | `from backend.app import app` → OK, no traceback. |
| 8 | Git state | **PASS** | Exactly 3 commits on `db88ba6`; 38 files +455/-399; tree clean. |
| 9 | Docstring honesty | **PASS** | "<3 seconds / 14k games" gone; now honest "300-400 seconds cold, CPU-bound". |
| 10 | Gate bypass (B3) | **PASS** | Only open path is `details?.ready === true`; connected-without-details shortcut removed. |
| 11 | Adversarial hunt | **PASS** | No debug/secret leaks; no collateral deletion; -227 line delta reconciled; dist md5-identical. |

## Pre-Existing Issues Surfaced (not caused by orders)

### 1. ScoreKeeper Spec Failures (3 specs, SAM-EXTRACT fallout — closes freshness backlog #8)
- `scorekeeperActionSafety.spec.js` — FAIL (1): asserts `submitChatMessageRef.current` exists in `ScoreKeeperPanel.jsx`; moved to `useSamVoice` hook (SAM-EXTRACT R3, commit `39e4474`)
- `scorekeeperLivePathStatic.spec.js` — FAIL (2): asserts `data.status || 'active'` and `archiveTournament`; moved to `useTournament` hook (SAM-EXTRACT R4, commit `5ea1737`)
- **Fix:** Update assertions to target new hook files, or convert to behavioral tests.

### 2. Backend Test Hygiene (20 pre-existing failures)
- 6× asyncio `get_event_loop` deprecation (test_sys_announce, test_remediation)
- 2× missing spacy dep (test_voice_nlp_pipeline)
- 2× network refused (test_chuck_ai)
- Plus hardware/voice/teknoparrot/board-sanity/sam4 mock & assertion failures
- None reference the changed files.

### 3. Gateway Test Infra (17 pre-existing failures)
- 3 suites fail to load on ESM config ("Cannot use import statement outside a module")
- 2 dewey specs hit the gateway write-policy guard
- `launchboxScores.spec.js` ESM + proxy-undefined
- Same frontend-test-infra gap the freshness audit flagged (backlog #10).

## Order-Doc Corrections (for future reference)
1. `scripts/start_backend.ps1` doesn't exist — canonical file is repo-root `start_backend.ps1`
2. "app.py should be 900-950 lines" was wrong — 1041 is correct after REG-TIMEOUT-01 additions
3. "All tests pass (122+)" was a targeted subset, not the full suite (2136 backend / 593 gateway)

## Key Wins
- **REG-TIMEOUT-01 over-delivered:** Also closes bonus B4 (silent failures now visible to gate), not just B3
- **Dist reproducibility proven:** Committed bundle is byte-identical to fresh build (md5 match)
- **Rule-2 committed≠deployed gap: CLOSED**

---

*Post-audit run id: wf_7ea0ee36-ab0. 11 agents, 66 completed shells, 3 failed, 3 stopped. 424k tokens.*
