# ConsoleWizardPanel.jsx — Hook Extraction Plan (executor-ready)

**Author:** Claude (advisor). **Date:** 2026-06-13. **Executor:** Codex.
**Source of truth:** `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx` @ clean HEAD (7,663 lines).
**Verification:** Every line anchor below was produced by a code-reading agent and independently re-checked by an adversarial verifier against the real file (A: 22 anchors, B: 19, C: 63). All three verifiers returned: relocation anchors REAL, **zero shared symbols wrongly moved, zero missed external refs, zero forbidden files touched, interface faithful.** Verdict on each: "minor-fixes" (the minor fixes are folded into this document).

---

## GLOBAL RULES (apply to all three extractions)

1. **Behavior-identical.** Zero UI change, zero API change. Handler/effect/memo **bodies move VERBATIM** — cut the real source spans; do not retype, reorder, or "improve." The only permitted edit to moved code is mechanical: a symbol that lived outside the moved set becomes a destructured prop or a direct import **under the same identifier**.
2. **Anchor-based, not line-based.** A, B, C all edit the same file in sequence; after each commit the absolute line numbers shift. **Relocate every cut by symbol name + the quoted first/last source line**, never by the original-HEAD number.
3. **Commit order: A → B → C.** A is smallest/cleanest and proves the pattern. Each is one commit, independently testable. A's original-HEAD numbers are valid as-is (committed first); B and C must re-locate by content.
4. **Forbidden to touch:** `wizCapabilityConstitution.js`, `wizContextAssembler.js`, `wizChips.js`, any lane component, any `.css`, any backend file. Do **not** rename or restructure existing exports. (Editing `__tests__/*` files is permitted and, as noted per extraction, **required**.)
5. **Three-File Rule (CLAUDE.md §9):** B and C each touch 4 files (panel + new hook + 1–2 test files). The test edits are mandatory in the same commit (or the suite goes red). This is flagged to the architect per §9.

---

## ⚖️ THE ONE DECISION THAT NEEDS YOUR RULING — shared `ENDPOINTS` access (affects B and C)

`ENDPOINTS` (panel L495) and `DEFAULT_SCOPE` (L442) are **non-exported module-scope consts in the panel**, shared by dozens of handlers. B also needs two shared scan-helper fns (`normalizeWizardControllerScanDevice` L855, `isWizardGamepadScanDevice` L800 — the latter is genuinely shared, used inside `getWizardControllerDeviceClass`). The extracted hooks need read access to these. Three compliant ways:

| Option | Mechanism | Cost |
|---|---|---|
| **B — pass as props (RECOMMENDED)** | Panel passes `ENDPOINTS` / `DEFAULT_SCOPE` / scan-helpers as props (named identically → bodies stay verbatim) | propsIn grows a little; **no cycle, no new file, no export change — shared consts stay in the panel exactly as the constraint demands** |
| A — export + import | Add `export` to the 4 consts/fns; hook imports them from the panel | Creates a **panel↔hook circular import** (Vite tolerates it at runtime; fragile, a smell) |
| C — new shared module | Move `ENDPOINTS` to `consoleWizardEndpoints.js` both import | Cleanest long-term but **moves a shared const out of the panel** (violates "shared constants stay in ConsoleWizardPanel.jsx") and adds a file |

**My recommendation: Option B (props).** It is the only option that satisfies *all* the stated constraints literally, introduces no circular import, and keeps the moved bodies byte-identical. This plan is written assuming **Option B**. If you prefer A or C, say so and the per-extraction props/import lines change accordingly. **As written with the placeholder import, C would NOT build — Option B (or A) must be applied.**

---

# EXTRACTION A — `useWizardVoice`

**New file:** `frontend/src/panels/console-wizard/useWizardVoice.js`
**Risk:** lowest. **Verifier:** byte-accurate, executor-ready.

### Interface
- **propsIn (5):** `{ speakReplies, wizSendRef, setChatOpen, setChatInitialMessages, showVoiceToast }`
- **returns (4):** `{ isRecording, toggleMic, speakText, seedSidebarMessage }`
- **Stays in panel (shared):** `wizSendRef` *object* (chat child writes it via `onSendRef` @7472; hook only reads `.current`), `speakReplies` state (`setSpeakReplies` is never called; value also read by the diagnostic TTS @5323), `chatOpen`/`chatInitialMessages` state (render reads them).

### The hook file (bodies are the VERBATIM source spans; cut from source to guarantee byte-identity)

```js
// useWizardVoice — voice/STT subsystem extracted VERBATIM from ConsoleWizardPanel.jsx
// (orig HEAD: module helpers 69-98, consts 100-105, refs 1782-1790, logic 6525-6887).
// Behaviour-identical extraction: bodies are unchanged; the only edits are that
// component-local symbols that lived outside this subsystem (speakReplies, wizSendRef,
// setChatOpen, setChatInitialMessages, showVoiceToast) now arrive as hook arguments.
// The lazy WS onmessage closure is deliberately indirected through
// handleVoiceTranscriptRef to avoid stale closures — keep that declaration ordering.
import { useCallback, useEffect, useRef, useState } from 'react';
import { speak as ttsSpeak, stopSpeaking as stopTTS } from '../../services/ttsClient';
import { buildGatewayWsIdentityUrl, generateCorrelationId } from '../../utils/network';

// ── MOVED VERBATIM from ConsoleWizardPanel.jsx lines 69-98 (module helpers) ──
//    arrayBufferToBase64 (69-83) and pickRecorderOptions (84-98)  [cut verbatim from source]

// ── MOVED VERBATIM from ConsoleWizardPanel.jsx lines 100-105 (voice-only consts) ──
const WIZ_VOICE_RECORDER_TIMESLICE_MS = 250;
const WIZ_VOICE_VAD_POLL_MS = 200;
const WIZ_VOICE_MIN_CAPTURE_MS = 2500;
const WIZ_VOICE_SILENCE_DURATION_MS = 3500;
const WIZ_VOICE_HARD_STOP_MS = 20000;
const WIZ_VOICE_SILENCE_THRESHOLD = 0.006;

export function useWizardVoice({ speakReplies, wizSendRef, setChatOpen, setChatInitialMessages, showVoiceToast }) {
  // state: VERBATIM from 1573-1574
  const [isRecording, setIsRecording] = useState(false);
  const [listeningLabel, setListeningLabel] = useState(false);   // internal-only (set, never read)

  // refs: VERBATIM from 1782-1790
  const mediaRecorderRef = useRef(null);
  const mediaStreamRef = useRef(null);
  const wsRef = useRef(null);
  const chunkSequenceRef = useRef(0);
  const audioContextRef = useRef(null);
  const silenceCheckIntervalRef = useRef(null);
  const voiceHardStopTimerRef = useRef(null);
  const voiceStopSignalPendingRef = useRef(false);
  const pendingVoiceChunkPromisesRef = useRef(new Set());

  // VERBATIM cuts, in this exact order (declaration order is load-bearing):
  //   speakText                      6525-6535   (deps [speakReplies])
  //   seedSidebarMessage             6537-6567   (deps [speakText])
  //   unmount cleanup effect         6569-6591   (deps [])
  //   cleanupVoiceStream             6593-6601   (keep the "// Voice recording functions" comment)
  //   sendVoiceMessage               6603-6614
  //   handleVoiceTranscript          6616-6643   (deps [showVoiceToast])
  //   handleVoiceTranscriptRef + sync effect  6645-6648   (MUST sit after handleVoiceTranscript, before startVoiceRecording)
  //   stopVoiceRecording             6650-6677   (deps [cleanupVoiceStream, sendVoiceMessage])
  //   startVoiceRecording            6679-6873   (lazy WS onmessage 6712-6738; deps [showVoiceToast, sendVoiceMessage, stopVoiceRecording])
  //   toggleMic                      6875-6887   (deps [isRecording, startVoiceRecording, stopVoiceRecording])

  return { isRecording, toggleMic, speakText, seedSidebarMessage };
}
```
> The full assembled file (with every body inlined verbatim) was produced and verified byte-accurate; the verifier opened all 22 anchors and confirmed exact matches. Codex should cut the cited spans from the live source rather than retype.

### Panel diff (`ConsoleWizardPanel.jsx`)
- **CUT** (relocate by content): `arrayBufferToBase64` (69-83); `pickRecorderOptions` + its JSDoc (84-98); the **6** `WIZ_VOICE_*` consts (100-**105 only** — do NOT touch 106+, those are `WIZ_DIAG_*`); `isRecording`/`listeningLabel` state (1573-1574); the 9 voice refs (1782-1790); `speakText`..`toggleMic` (6525-6887). **Keep** `wizSendRef` (1793) and the chat state/setters.
- **ADD import:** `import { useWizardVoice } from './useWizardVoice';`
- **ADD hook call**, anchored immediately **after** the `showVoiceToast` useCallback (orig ~1866) so all 5 inputs are in scope (TDZ-safe):
  ```js
  const { isRecording, toggleMic, seedSidebarMessage } = useWizardVoice({
    speakReplies, wizSendRef, setChatOpen, setChatInitialMessages, showVoiceToast,
  });
  ```
  **⚠ Fix (verifier):** the panel-side destructure **must omit `speakText`** — the parent never reads it directly (only `seedSidebarMessage` uses it, inside the hook), so including it triggers a `no-unused-vars` error. The hook *return* keeps `speakText`.
- **Render JSX unchanged** — `isRecording`/`toggleMic` @7471, `wizSendRef` @7472, and the init effect's `seedSidebarMessage` (6994/6998/7017 + dep array 7029) all resolve to the same identifiers.

### Mandatory same-commit test edit
`__tests__/wizardVoiceCapture.test.js` is a **source-assertion** test: tests #2 (L33-45) and #3 (L47-63) assert the `WIZ_VOICE_*` consts, the silence guard, `pendingVoiceChunkPromisesRef`, `recorder.onstop`, `Promise.allSettled`, and the `stop_recording`+`lastSequence` line live **in the panel** — exactly what moves out. **Repoint** `readSource('ConsoleWizardPanel.jsx')` → `readSource('useWizardVoice.js')` in tests #2/#3 (the `../${fileName}` helper resolves the same dir). Test #1 (reads EngineeringBaySidebar.jsx) is untouched. (Verifier note: test #3's `doesNotMatch` for the no-`lastSequence` variant still passes after repoint.)

### Verification checklist
1. Repoint the two `wizardVoiceCapture.test.js` assertions (above).
2. `npm test -- …/wizardVoiceCapture.test.js` → 3 pass.
3. `npm test -- …/console-wizard/__tests__/` → all green (only `wizardVoiceCapture` references voice symbols).
4. `npx vite build` (from `frontend/`) → succeeds (import resolves, no TDZ).
5. `npm run lint` → no unused/undefined (`generateCorrelationId`/`ttsSpeak`/`stopTTS` panel imports STAY — still used by non-voice paths).
6. **Grep panel** → zero matches for the moved symbols; `wizSendRef`/`speakReplies`/`setChatOpen`/`setChatInitialMessages`/`showVoiceToast` still present.
7. **Manual:** mic toggle start/stop; TTS cuts on mic press; transcript routes to the Wiz drawer; unmount tears down ws/timers.

---

# EXTRACTION B — `useWizardGamepadDiagnostics`

**New file:** `frontend/src/panels/console-wizard/useWizardGamepadDiagnostics.js`
**Note:** one hook per your spec, but it bundles **three loosely-coupled clusters** (B1 pure helpers, B2 input-test machine, B3 controller scan/routing). The UI seam (`wizardLiveControllerLabel`) bridges B2↔B3, which is why they ship together.

### Interface (corrected — your sketch's "interval/enabled flag" do not exist in the code)
- **propsIn (Option B):** `{ speakReplies, tendenciesData, wizDiagnosticModeActive, setWizDiagnosticModeActive, fetchJSON, logEvent, showErrorToast, setToast, activeUserProfileId, ENDPOINTS, DEFAULT_SCOPE, normalizeWizardControllerScanDevice, isWizardGamepadScanDevice }`
  *(the last 4 are the shared-symbol props per the Option-B ruling; under Option A they become `export`+import instead)*
- **Hook imports directly:** `ttsSpeak`/`stopTTS` from `../../services/ttsClient`.
- **returns (15):** `wizardDiagnosticInputTest, wizardDiagnosticStatusLabel, wizardSavedGamepadLabel, wizardLiveControllerLabel, startWizardDiagnosticInputTest, cancelWizardDiagnosticInputTest, detectedControllers, ignoredWizardControllers, controllerDetectionLoading, controllerDetectionError, wizardDeviceRoutingSaving, wizardDeviceRoutingError, backendControllerLabel, handleDetectControllers, handleWizardDeviceRoutingChange`
- **`wizDiagnosticModeActive` STAYS in the panel** (panel-wide flag, ~20 readers + child toggle @7477); passed in as value **and** setter.

### Hook file assembly (verbatim cuts — do not retype ~250 scattered lines)
**Module scope (above the hook fn), in source order:** `WIZ_DIAG_*` consts + `INPUT_TEST_IDLE` (106-217); `normalizeWizardDiagnosticControlKey` (219-226); `formatWizardDiagnosticControlLabel` (228-237); `isWizardDiagnosticEncoderGamepad` (239-242); `collectWizardDiagnosticPressedInputs` (244-274); `readWizardDiagnosticGamepadSnapshot` (276-332).
**Signature:** `export function useWizardGamepadDiagnostics({ …propsIn… }) {`
**Body order (declare-before-use):** state/refs 1584-1588 → 7 scan-state decls 1772-1778 → memos 5276-5319 (`wizardSavedGamepadLabel` 5276-5294, `wizardLiveControllerLabel` 5296-5299, `wizardDiagnosticStatusLabel` 5301-5319) → `speakWizardDiagnosticMessage` 5321-5338 → `startWizardDiagnosticInputTest` 5339-5379 → `cancelWizardDiagnosticInputTest` 5380-5388 → auto-cancel effect 5390-5394 → rAF poll effect 5396-5464 → miss-timeout effect 5466-5512 → `handleDetectControllers` 6889-6938 → `handleWizardDeviceRoutingChange` 6940-6977 → return.
**Return:** the 15 names above (B2 surface + B3 surface).

### Panel diff
- **CUT** (5 contiguous spans, by content): 106-332 (consts+pure fns); 1584-1588 (`wizardDiagnosticInputTest`+2 refs — **NOT** 1583 `wizDiagnosticModeActive`); 1772-1778 (7 scan states — **NOT** 1779 `autoConfigSummary`); 5276-5512 (memos+machine+3 effects); 6889-6977 (both scan handlers).
- **ADD import:** `import { useWizardGamepadDiagnostics } from './useWizardGamepadDiagnostics';`
- **ADD hook call** anchored **after the `fetchJSON` useCallback closes (orig ~1917)** — all 9 base inputs are declared above, and the returned `start/cancel` callbacks must exist before `handleWizardCapabilityAction` (orig ~5526) references them. Destructure all 15 returns; pass the propsIn (incl. the 4 shared-symbol props under Option B).
- **Render JSX unchanged** — header TEST button (7327-7336), diagnostic section (7382-7416), DashboardTab props (7187-7195), AutoConfigureSection (7421), and the dispatch sites + dep array (5561/5564, 5809/5834) all read the same destructured names.

### Mandatory same-commit test edits (source-assertion tests — repoint moved symbols to the hook file)
- `__tests__/autoConfigurePrimaryFlow.test.js`: test #2 (`indexOf('const handleDetectControllers = useCallback')` L24 + the `/normalizeWizardControllerScanDevice/` slice match L31) **and** test #5 **L65 `assert.match(panelSource, /primaryWizardGamepad/)`** (verifier-caught — `primaryWizardGamepad` lives only inside the moved `handleDetectControllers` @6906). Keep the endpoint-path (L30) and DashboardTab (L33-36) assertions on the panel.
- `__tests__/wizCapabilityConstitution.test.js`: L196 `/readWizardDiagnosticGamepadSnapshot/`, L199 `/Controller Chuck device detected…/`, L200 `/No live controller detected; saved/` → repoint to the hook file. L194/195/197/198 stay on the panel.

### Verification checklist
Lint (no undefined/unused, no new exhaustive-deps) → `npx vite build` (a Vite circular-dependency warning is only possible under Option A) → repoint+run the two source-text tests → full `console-wizard/__tests__` suite → grep panel (zero moved defs; `wizDiagnosticModeActive` still ~20 hits incl. 7477) → manual: diagnostic input-test (detect / first+second miss / encoder / cancel, 1.2s speak cooldown), controller detect + device routing, and the diagnostic-mode write-gate still blocks writes.

---

# EXTRACTION C — `useCemuControllerProfile`

**New file:** `frontend/src/panels/console-wizard/useCemuControllerProfile.js`
**Note:** the cleanest of the three (contiguous handler block 2787-4376, clean boundary at 4378, self-contained state).

### Interface (corrected — Cemu uses raw `fetch`, NOT the `fetchJSON` wrapper)
- **propsIn (5, + ENDPOINTS under Option B):** `{ wizDiagnosticModeActive, setPanelError, setToast, logEvent, showErrorToast, ENDPOINTS }`
- **Hook imports directly:** `getGatewayUrl` (`../../services/gateway`), `buildStandardHeaders` (`../../utils/identity`), `generateCorrelationId` (`../../utils/network`); and computes `const API_BASE = getGatewayUrl();` at hook-module scope (same value, idempotent).
- **returns (28):** 7 loading flags + 8 state objects/selection + `cemuApplyArmed`/`setCemuApplyArmed`/`cemuRestoreArmed`/`setCemuRestoreArmed` + **`cemuIntentAvailable`** (new derived, see below) + the 8 handlers.

### Hook file assembly (verbatim cuts — ~1590 lines; do not retype)
**Module scope (above hook fn):** `const API_BASE = getGatewayUrl();` then VERBATIM 909-1179 — the 7 `CEMU_*` consts/patterns/ack-phrases + 18 `cemu*` pure helpers (incl. `buildCemuProposedConfigIntent` @981, `cemuBackupMetadataRelativePath` @993).
**Signature:** `export function useCemuControllerProfile({ wizDiagnosticModeActive, setPanelError, setToast, logEvent, showErrorToast, ENDPOINTS }) {`
**Body:** 17 `useState` atoms VERBATIM 1707-1769 → 8 handlers VERBATIM (Preview 2787-2935, BackupsList 2937-3061, BackupCreate 3063-3324, ProposedConfig 3326-3483, SelectBackup 3485-3516, ApplyPlan 3518-3705, Apply 3707-4071, Restore 4073-4376) → `const cemuIntentAvailable = Boolean(buildCemuProposedConfigIntent(cemuPreviewState.result));` → return.
**Preserve exactly (do NOT refactor):** the **3 inline backup-list-refresh blocks** (BackupCreate 3198-3301, Apply 3959-4035, Restore 4266-4338 — duplicated on purpose); `ProposedConfig`'s inconsistent return (object @3355, undefined elsewhere); Apply's 4-state pre-flight cross-check; every `useCallback` dep array.

### Panel diff
- **CUT** (by content): 909-1179 (consts+helpers); the 17 Cemu states 1707-1769; the 8 handlers 2787-4376 (stop at 4376 — 4378 `handleDolphinGcpadNewApply` STAYS).
- **ADD import + hook call**, anchored **after the `showErrorToast` useCallback closes (orig ~1859)**; destructure all 28 returns; pass the 5 props (+ `ENDPOINTS` under Option B).
- **The single unavoidable JSX edit — L7274:**
  `cemuIntentAvailable={Boolean(buildCemuProposedConfigIntent(cemuPreviewState.result))}` → `cemuIntentAvailable={cemuIntentAvailable}` (the helper left the panel module; the hook now provides the derived value — same expression, same input).
- Lane props (7254-7281) + dispatch (5707-5730 + dep array 5810-5815) read the same destructured names → unchanged.

### Mandatory same-commit test edit
`__tests__/cemuControllerProfileReadLane.test.js` (~30 source assertions, baseline **42 pass**): repoint the **moved** symbols (8 handlers, 7 `CEMU_*` consts, the `cemu*` helpers, `ENDPOINTS.cemu*` usage, request bodies, ack constants) to `readWizardSource('useCemuControllerProfile.js')`. Keep panel-only assertions on the panel: endpoint-paths test (L71-81), `isCemuSelected` render-gate (L83-89). **Update the L222 assertion** (`cemuIntentAvailable={Boolean(buildCemuProposedConfigIntent…` ) to match the new `{cemuIntentAvailable}` form. Lane-source tests (read `CemuControllerProfileLane.jsx`) are unchanged. ⚠ This spec is **not** in `preflight_appliance.py`'s gate — run it explicitly.

### Verification checklist
Baseline `jest cemuControllerProfileReadLane` (42 pass) → update the guard test (above) → `vite build` (catches the ENDPOINTS import if unresolved) → grep panel (zero moved defs; `buildCemuProposedConfigIntent` count == 0) → grep hook for the 3 `…backups-list-after-{create,apply,restore}` markers (all present, not de-duped) → lint → manual: full guarded Cemu lane (Preview→backup→proposed→pre-flight→arm→Apply→arm→Restore) + diagnostic-mode block + dispatch arm-guards.

---

## APPENDIX — verifier verdicts
| Extraction | Verdict | Anchors checked | Shared wrongly moved | Missed refs | Forbidden touched | Interface |
|---|---|---|---|---|---|---|
| A useWizardVoice | minor-fixes | 22 | none | none | no | faithful |
| B useWizardGamepadDiagnostics | minor-fixes | 19 | none | none | no | faithful |
| C useCemuControllerProfile | minor-fixes | 63 | none | none | no | faithful |

"minor-fixes" content, all folded in above: **A** — drop `speakText` from the panel destructure (lint). **B** — add the `autoConfigurePrimaryFlow` L65 `primaryWizardGamepad` repoint. **C** — resolve the `ENDPOINTS` import (Option B/A) before building; update the L222 guard assertion.
