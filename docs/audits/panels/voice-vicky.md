# Voice (Vicky) Panel — Audit

**Date**: 2026-05-28
**Owner**: Vicky (Profile & Vocabulary Manager — the household identity system)
**Auditor**: Claude Code (Opus 4.7, 1M context)
**Codebase Hash**: `effc880`

---

> Superseded note (2026-06-03): Vicky now has an appliance-grade active actor
> contract. Current profile saves should use
> `POST /api/local/profile/save-and-broadcast`, and other panels should read
> `GET /api/local/profile/active-actor` instead of treating
> `PUT /profile/primary` as the active-person owner.

---

## Intent Alignment

Vicky's five promises and the verdict on each:

1. **Tenant registration → identity tracked everywhere** — **🟡 implicit, not explicit.** Profile CRUD exists at [profile.py:133-216](backend/routers/profile.py:133) with `GET /profile`, `POST /profile/apply`, and `PUT /profile/primary`. The frontend at [VoicePanel.jsx:1477-1547](frontend/src/panels/voice/VoicePanel.jsx:1477) lets users set `displayName`, `initials`, `favoriteColor`, and (critically) `player_position`. **But there's no dedicated "Register tenant" wizard** — registration happens implicitly when the user fills in the "Primary User" section and saves. The consent dialog at [VoicePanel.jsx:1188](frontend/src/panels/voice/VoicePanel.jsx:1188) gates access but doesn't *guide* registration. The end-to-end save→broadcast→persistence chain works (verified in Chain 1 below), but the UX framing doesn't match the customer-facing promise of "Dad registers."

2. **P1-P4 physical position assignment → Sam attribution** — **🔴 broken in a load-bearing place.** The UI works ([VoicePanel.jsx:1315-1423](frontend/src/panels/voice/VoicePanel.jsx:1315), pull-down menus at lines 1380-1391 for user assignment + 1395-1412 for controller assignment + 1528-1533 for the primary user's seat). The profile save broadcasts `player_position` to the gateway event bus at [profile.py:367-378](backend/routers/profile.py:367). But **two breaks downstream**:
   - **No runtime position-swap endpoint.** Position can only be set via `PUT /profile/primary` (whole-profile write) or `POST /sessions/create` (whole-session write). Mid-session swap ("Kid, take over P1 for a sec") requires a profile rewrite. **No `POST /seat-assignment`, no `POST /active-player`.**
   - **`hiscore_watcher.py:303-318`** is the key collision: a comment at line 304 explicitly says *"This preserves game initials (AAA, JON, etc.) for historical entries and only attributes new unknown scores to the active player."* So when MAME records the score under "DAD" (because Dad typed his initials into the MAME prompt), the watcher *deliberately keeps "DAD"* rather than hydrating from Vicky's profile name. **This is a design choice, not a bug** — but it directly contradicts the Vicky→Sam promise that "Sam records under Dad." The user-facing intent says the position-tagged identity wins; the code says the in-game initials win. **Real disagreement needing a policy decision.**
   - Compounding this: [InitialsMappingService](backend/services/scorekeeper/sam_enhanced.py:82) exists *specifically* to map "DAD" → "Dad" given an initials-to-profile registry, but `grep -n "InitialsMappingService\|resolve_initials" backend/services/hiscore_watcher.py` returns **empty**. The bridge exists, the bridge isn't crossed. **Same finding as the ScoreKeeper audit; still unfixed.**

3. **Vocabulary expansion (system learns household vocabulary)** — **🟡 wired but in-memory only.** The backend endpoint exists at [voice_advanced.py:319-354](backend/routers/voice_advanced.py:319) (`POST /voice/update-user-vocab?user_id=...&alias=boo&canonical=blue`). It calls [nlp_parser.py:436-445](backend/services/voice/nlp_parser.py:436) which writes to `self.user_vocab[user_id][alias] = canonical` — **an in-memory dict that's lost on every service restart**. No Supabase write, no disk persistence, no event-bus broadcast. **Vocabulary doesn't survive a reboot.** The frontend at [VoicePanel.jsx:1496-1516](frontend/src/panels/voice/VoicePanel.jsx:1496) lets the user enter free-text vocab notes that persist via the profile (`POST /profile/primary`), but those are static notes injected into the AI prompt, not part of the NLP parser's intent-resolution pipeline. **Two parallel vocabulary stores that don't talk to each other.**

4. **Library expansion** — **🟢 explicitly out of scope, correctly.** [vickyPrompt.js:24](frontend/src/panels/voice/vickyPrompt.js:24) declares "Game library management or launching games (that's LoRa's job)" and the routing instruction at line 30 says "If someone asks about games … politely tell them 'That's not my area.'" The audit prompt asked about library expansion; the code's answer is "different panel." Correct.

5. **Voice settings per tenant** — **🟡 backend-ready, frontend stub.** Per-persona voice IDs are mapped in [tts.py:25-38](backend/routers/tts.py:25) (`vicky → 21m00Tcm4TlvDq8ikWAM`, `dewey → pNInz6obpgDQGcFmaJgB`, `sam → bIHbv24MWmeRgasZH58o`, etc.) and overridable via env. The profile schema has a `voice_prefs` / `voiceAssignments` field that the save payload includes ([VoicePanel.jsx:982](frontend/src/panels/voice/VoicePanel.jsx:982)) — but **no UI form populates it**. The state exists at [VoicePanel.jsx:146](frontend/src/panels/voice/VoicePanel.jsx:146); the form to assign voices per user does not. So today every tenant gets Vicky's default voice for Vicky's persona; per-tenant voice override is a backend stub.

6. **Chat sidebar wiring** — **🔴 same `onCapabilityAction` bug as LED Blinky.** [VoicePanel.jsx:1567-1570](frontend/src/panels/voice/VoicePanel.jsx:1567):
   ```jsx
   <EngineeringBaySidebar
     persona={VICKY_PERSONA}
     contextAssembler={vickyContextAssembler}
   />
   ```
   **No `onCapabilityAction` prop.** This is the *exact same* missing-prop bug I flagged on LED Blinky's panel at line 1373. Console Wizard wires it correctly. Vicky doesn't. Customer asks Vicky "can you set my preferred voice?", the LLM returns a valid action JSON, the sidebar parses it, the sidebar checks `if (typeof onCapabilityAction !== 'function')` and silently no-ops. **~4 hours to fix; second occurrence of an identical pattern.**

7. **Two parsers in `backend/services/voice/`** — **🟡 vestigial wrapping, not duplicate dead code.** [parser.py](backend/services/voice/parser.py) (243 lines, `LightingCommandParser`) defines 6 regex patterns for lighting intents. [nlp_parser.py](backend/services/voice/nlp_parser.py) (519 lines) is canonical and is what `pipeline.py` calls. **But nlp_parser's `KeywordStage` literally wraps `parser.get_parser()` and calls `await self.regex_parser.parse()`** (around line 97-98). So parser.py isn't dead — it's the first-stage primitive that nlp_parser's pipeline layers on top of. Vestigially exposed in `__init__.py` and unit-tested independently (`test_voice_lighting.py`), but not unreachable. Document the layering or fold parser.py into nlp_parser as a private module.

**Gap to "done"**: fix the `onCapabilityAction` prop, persist vocabulary to disk/Supabase, build the per-tenant voice-assignment UI, settle the initials→profile-name policy disagreement (and either change the watcher comment + behavior, or change Vicky's intent doc to match the code), add a runtime `POST /seat-assignment` endpoint, and document parser.py's layered role.

---

## Scorecard

| Dimension | Score | Notes |
|-----------|:---:|-------|
| Structure | 6/10 | Frontend is one large component (1,574 lines, 26 useState — manageable); backend cleanly splits voice/profile/sessions/tts; parser layering needs a doc; **`onCapabilityAction` missing same as LED Blinky** |
| Readability | 6/10 | vickyPrompt.js is clear and load-bearing; the hiscore_watcher hydration comment is informative; chain across `profile.py` → `sessions.py` → `aa_lora_sessions` → `hiscore_watcher.py` requires grep to trace |
| Duplication Viability | 7/10 | All persistence under `AA_DRIVE_ROOT/.aa/state/`; voice IDs env-overridable; vocab in-memory only is a problem if cabinets sync content |
| Dead Code | 6/10 | parser.py looks dead but is layered (mild stain); `voice/service.py` exists but is not imported by the active router path (pipeline.py is the real path); voiceAssignments UI is wired in state, no form |
| Consistency | 5/10 | `onCapabilityAction` missing here AND on LED Blinky AND on Console Wizard (wrong endpoint, same family of bug); position keys mix `"p1"` (string) and `1` (int) across modules |
| Testability | 6/10 | `test_voice_nlp_pipeline.py`, `test_voice_lighting.py` exist; profile.py has audit log; the `onCapabilityAction` missing prop has no test catching it |
| Security | 6/10 | Profile writes audited; **`/voice/update-user-vocab` is unauthenticated** ([voice_advanced.py:319-354](backend/routers/voice_advanced.py:319) — no `require_scope`); lighting commands accept `user_id` query param without validation; voice IDs hardcoded but env-overridable |
| Documentation | 5/10 | vickyPrompt.js documents Vicky's scope cleanly; hiscore_watcher hydration logic is commented; **no architecture doc explains the tenant→Sam pipeline** — that's the headline customer feature, and it has no design doc |
| **PANEL AVERAGE** | **5.9/10** | The identity substrate works; the headline promise of "Dad's score appears under 'Dad'" depends on a policy disagreement and an uncalled service |

---

## Tenant-to-Sam Pipeline — End-to-End Verdict

The user-facing promise: **Dad registers via Vicky → Vicky assigns him to P1 → Dad plays Pac-Man → gets a new high score → Sam records it under "Dad" at P1.**

Six chains traced; one is broken, two are partial, three work:

| Chain | What | Verdict | Where it breaks |
|------:|------|:---:|------------------|
| 1 | VoicePanel "Save" → Profile written + broadcast | ✅ COMPLETE | n/a |
| 2 | Broadcast → active session populated | 🟡 PARTIAL | Broadcast fires; **no listener visible** that writes `active_session.json` from the broadcast. Active session is written by other code paths (game launch, manual creation) — not by Vicky's save. |
| 3 | Game launch → player context captured | ✅ COMPLETE | `game_lifecycle.track_game(player=...)` accepts and threads the player name |
| 4 | MAME .hi update → hydrate to profile name | 🔴 **DELIBERATELY GATED** | [hiscore_watcher.py:303-318](backend/services/hiscore_watcher.py:303): hydration is gated on `normalized_player in {"", "??", "???", "unknown"}` — comment at line 304 explains: *"This preserves game initials (AAA, JON, etc.) for historical entries and only attributes new unknown scores to the active player."* When Dad types "DAD" into MAME, the watcher keeps "DAD" — by design. |
| 5 | Broadcast score record to Sam | 🟡 PARTIAL | The broadcast fires; the payload's `player_name` is whatever the watcher decided in chain 4 (either profile name OR raw initials). [InitialsMappingService.resolve_initials()](backend/services/scorekeeper/sam_enhanced.py:82) exists for exactly this case — never called. |
| 6 | Sam UI displays under "Dad" | 🟡 PARTIAL | Display fidelity = upstream fidelity. If "Dad" → "Dad". If "DAD" → "DAD". Customer sees what the watcher wrote. |

### The single biggest blocker

**Chain 4 is the load-bearing collision.** The code's stated policy is *"keep what MAME stored"*; the intent's stated policy is *"normalize to the profile name."* Both are defensible:

- **Watcher's argument**: Historical records have intrinsic value — if Grandma's score from 1992 says "GMA", you don't want to retroactively rename it to a profile that didn't exist then.
- **Intent's argument**: For *new* scores set by a registered tenant in an *active* session, the profile name is the source of truth — that's the whole point of the position tracking.

Both can be true. The fix isn't a code change; it's a **decision and a code change**. Options:

- **Option A (intent wins)**: change [hiscore_watcher.py:303](backend/services/hiscore_watcher.py:303) to always hydrate when there's an active session, regardless of whether MAME wrote initials. Tradeoff: historical records get retroactively renamed if a profile registers later.
- **Option B (watcher wins, with mapping)**: keep MAME's initials, but call [InitialsMappingService.resolve_initials()](backend/services/scorekeeper/sam_enhanced.py:82) so the leaderboard displays "Dad" while the stored record retains "DAD" as a metadata field. Tradeoff: needs a one-time registration step where Dad tells the system "my initials are DAD."
- **Option C (best of both)**: hydrate only when the active session is *also live* (game launched in the last 30 minutes by a profile whose initials match what MAME wrote). Conservative; preserves historical records; correctly attributes live play.

**Recommendation**: Option C. ~6 hours to implement. Add a `session_started_at` field to active_session, and only hydrate if `now() - session_started_at < 30min` AND `session.profile.initials.upper() == mame_initials.upper()`.

### What's also needed even after fixing Chain 4

- **Chain 2 needs a listener.** Vicky's save broadcasts `player:profile_changed`, but nothing visible in the codebase writes `active_session.json` from that event. The session gets created when a game launches via `game_lifecycle.track_game(player=...)`. So if Dad registers and walks away without launching a game, the active session never exists, and Chain 4's hydration has nothing to hydrate from. **Add a listener** that subscribes to `player:profile_changed` and writes a "registered, not yet playing" session record.
- **Add the runtime position-swap endpoint.** `POST /api/local/profile/seat-assignment` with body `{ position: "P1", profile_id: "..." }`. Currently the only way to swap is rewriting the whole profile. ~3 hours.

---

## Scorecard for the Sub-Question: Vocabulary Expansion

| Aspect | Status | Evidence |
|--------|--------|----------|
| Backend endpoint exists | ✅ | [voice_advanced.py:319-354](backend/routers/voice_advanced.py:319) `POST /voice/update-user-vocab` |
| Storage | 🔴 **In-memory dict** | [nlp_parser.py:372](backend/services/voice/nlp_parser.py:372) `self.user_vocab: Dict[str, Dict[str, str]]` |
| Survives restart | 🔴 | No disk write, no Supabase write |
| Authentication | 🔴 | No `require_scope` on the endpoint — anyone can write to anyone's vocab |
| UI to add vocab | 🟡 Two parallel surfaces | (a) Free-text vocab note in profile ([VoicePanel.jsx:1508](frontend/src/panels/voice/VoicePanel.jsx:1508)) — persists in profile JSON, used in AI prompt only; (b) The alias endpoint above — never wired to UI |
| Used by intent classifier | 🟡 | `ContextResolver.user_vocab` is read during parse, but **`ContextResolver` itself is never instantiated by `pipeline.py`** — verify whether the pipeline actually exercises this code path or it's dormant |
| **Verdict** | 🔴 **Aspirational** | The system *could* learn vocab; the system *does not* learn vocab in any persistent way |

**Fix**: wire `ContextResolver` into the pipeline (~4 hours), persist user_vocab to disk under `.aa/state/voice/vocab/{user_id}.json` and rehydrate on startup (~4 hours), add `require_scope(request, "config")` to the endpoint (~30 min), build the UI to manage learned aliases (~6 hours). Total: ~15 hours for real vocabulary expansion.

---

## File Inventory

### Frontend
| Path | Lines | Purpose |
|------|------:|---------|
| [VoicePanel.jsx](frontend/src/panels/voice/VoicePanel.jsx) | 1,574 | Main panel: profile, P1-P4 grid, vocab text, chat sidebar (26 useState) |
| [voice.css](frontend/src/panels/voice/voice.css) | 895 | Glassmorphism + arcade neon |
| [vickyPrompt.js](frontend/src/panels/voice/vickyPrompt.js) | 40 | Vicky persona prompt — IS used by the chat endpoint |
| [vickyContextAssembler.js](frontend/src/panels/voice/vickyContextAssembler.js) | 111 | Context payload for Vicky chat — **missed by audit prompt** |

### Backend Routers
| Path | Lines | Endpoints | Purpose |
|------|------:|----------:|---------|
| [voice.py](backend/routers/voice.py) | ~150 | 3 | Lighting-command SSE + parse-command + history (Supabase optional) |
| [voice_advanced.py](backend/routers/voice_advanced.py) | ~430 | 5 | Multi-stage NLP pipeline, vocab update, pipeline stats, cache clear |
| [vicky.py](backend/routers/vicky.py) | ~110 | 1 | `POST /api/local/vicky/chat` — Vicky AI chat — **missed by audit prompt** |
| [tts.py](backend/routers/tts.py) | ~150 | 1 | `POST /voice/tts` → ElevenLabs proxy with per-persona voice IDs |
| [profile.py](backend/routers/profile.py) | ~400 | 4 | Tenant profile CRUD + primary user broadcast |
| [sessions.py](backend/routers/sessions.py) | ~150 | 3 | Gaming session create/get/player-lookup |

### Backend Voice Service Package
| Path | Lines | Status |
|------|------:|:---:|
| [voice/__init__.py](backend/services/voice/__init__.py) | 15 | ✅ public API |
| [voice/models.py](backend/services/voice/models.py) | 133 | ✅ |
| [voice/parser.py](backend/services/voice/parser.py) | 243 | 🟡 Layered (wrapped by nlp_parser's `KeywordStage`) — not dead but appears so |
| [voice/nlp_parser.py](backend/services/voice/nlp_parser.py) | 519 | ✅ **CANONICAL** — but `ContextResolver` may be dormant |
| [voice/command_buffer.py](backend/services/voice/command_buffer.py) | 134 | ✅ has a TODO at line 121 for LED Blinky integration |
| [voice/service.py](backend/services/voice/service.py) | 266 | 🟡 `VoiceService` not imported by active router — verify if dead |
| [voice/pipeline.py](backend/services/voice/pipeline.py) | 366 | ✅ **PRIMARY** orchestrator |

---

## Intent Gaps

| Promised | Reality | Status |
|----------|---------|--------|
| Tenant registration | Implicit save flow; works | 🟡 functional, framing off |
| P1-P4 position assignment | Pull-downs in UI; broadcast on save | 🟢 |
| Runtime position swap | No `/seat-assignment` endpoint | 🔴 missing |
| Sam records score under "Dad" | Watcher *deliberately* preserves MAME initials | 🔴 **policy collision** |
| Vocabulary learning | Endpoint exists; in-memory only; UI not wired | 🔴 aspirational |
| Library expansion | Out of scope (correctly) | 🟢 |
| Per-tenant voice settings | Backend ready; UI form missing | 🟡 |
| Chat acts on user requests | `onCapabilityAction` not passed to sidebar | 🔴 **same bug as LED Blinky** |

---

## Issues Found (Ranked by Severity)

### 🔴 High

1. **[VoicePanel.jsx:1567-1570](frontend/src/panels/voice/VoicePanel.jsx:1567) — `onCapabilityAction` not passed to EngineeringBaySidebar.**
   ```jsx
   <EngineeringBaySidebar
     persona={VICKY_PERSONA}
     contextAssembler={vickyContextAssembler}
   />
   ```
   This is the *exact same bug* I found at [LEDBlinkyPanelNew.jsx:1373](frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx:1373). The Console Wizard wires it correctly; this and LED Blinky both don't. **Customer asks Vicky to do something actionable** ("set my voice to Lily," "swap me with Kid for P2") **and Vicky silently no-ops.** ~4 hours to fix. **Second occurrence of this pattern in the audit series — codebase-wide grep for `<EngineeringBaySidebar` without `onCapabilityAction` is now overdue.**

2. **[hiscore_watcher.py:303-318](backend/services/hiscore_watcher.py:303) — hydration policy collides with Vicky→Sam intent.**
   The watcher deliberately preserves MAME's recorded initials when present. The intent says scores should appear under the registered profile name. **Decision needed** (see Option A/B/C above). Both positions are defensible; the current behavior contradicts the customer-facing promise.

3. **InitialsMappingService never called by hiscore_watcher.** [sam_enhanced.py:82](backend/services/scorekeeper/sam_enhanced.py:82) defines `InitialsMappingService.resolve_initials()` for exactly the "DAD → Dad" mapping problem. Grep confirms zero callers in `hiscore_watcher.py`. **Same finding as the ScoreKeeper audit; still not fixed.** Wire it in (~3 hours, depends on policy choice above).

4. **Vocabulary learning has no persistence.** [nlp_parser.py:436-445](backend/services/voice/nlp_parser.py:436) writes to an in-memory dict. The "system learns household vocabulary" promise dies on every service restart. ~8 hours to fix (disk persistence + rehydrate + add to existing voice context).

5. **No runtime position-swap endpoint.** Position can only be reset via whole-profile rewrite or session creation. Mid-session swap requires manual JSON surgery. Customer-facing promise is "pull-down assigns Kid to P2 right now." ~3 hours to add `POST /api/local/profile/seat-assignment`.

6. **[voice_advanced.py:319-354](backend/routers/voice_advanced.py:319) — `POST /voice/update-user-vocab` is unauthenticated.** No `require_scope` call. Anyone on the local network can overwrite any user's vocabulary aliases. Defense-in-depth fix; cabinet-local risk only. ~30 min.

### 🟡 Medium

7. **No listener writes `active_session.json` from Vicky's broadcast.** Vicky publishes `player:profile_changed`; nothing in the audited code consumes it to create an active session. If Dad registers and walks away without launching a game, Sam has nothing to hydrate from. ~4 hours.

8. **[voice/service.py](backend/services/voice/service.py) may be dead code.** `VoiceService` class isn't imported by the active router path. [pipeline.py](backend/services/voice/pipeline.py) is the canonical orchestrator. Confirm by full grep; if dead, delete.

9. **`ContextResolver` may not be instantiated by the pipeline.** [nlp_parser.py:370](backend/services/voice/nlp_parser.py:370) defines it, [voice_advanced.py:319](backend/routers/voice_advanced.py:319) writes to it via `update_user_vocab()`, but the question is whether `pipeline.parse()` actually invokes `ContextResolver.extract_intent()`. If not, the user_vocab is being written to and never read. ~30 min to verify.

10. **Position key format inconsistency**: [voice/service.py:210-218](backend/services/voice/service.py:210) uses `"p1"`, [sessions.py:63-71](backend/routers/sessions.py:63) uses `1` (int), [profile.py:30](backend/routers/profile.py:30) accepts `str` (max 4 chars, could be either). Pick one canonical format; document; convert at boundaries.

11. **Per-tenant voice assignment UI is a stub.** State exists ([VoicePanel.jsx:146](frontend/src/panels/voice/VoicePanel.jsx:146)), payload field exists (line 982), no form to populate. ~6 hours.

12. **TODO: command buffer can't apply LED patterns** ([command_buffer.py:121](backend/services/voice/command_buffer.py:121)) — voice→LED integration is the part of the LED Blinky audit's "voice swoosh" chain that breaks at the *backend* end. So even if LED Blinky's `onCapabilityAction` gets fixed, the action might still fall on the floor here. Coordinate fixes.

13. **Doc Health WebSocket listener disabled** at [VoicePanel.jsx:81](frontend/src/panels/voice/VoicePanel.jsx:81) (`VICKY_DOC_EVENTS_WS_ENABLED = false`). Same "hidden behind a feature flag" pattern as LED Blinky and Console Wizard's TeknoParrot tab. **Codebase-wide grep for feature flags hardcoded to `false` is now also overdue.**

14. **No tenant-deletion / household-removal flow.** Once Dad is in `primary_user.json`, the UI doesn't expose "remove this tenant." Operational gap.

### 🟢 Low

15. **Audit prompt missed `vicky.py` router and `vickyContextAssembler.js`** — same phantom-file/missed-file pattern as every previous audit.

16. **`#c8ff00` color repeated 20+ times** in CSS+JSX. Move to CSS variable.

17. **26 useState hooks** in VoicePanel. Manageable but consider consolidating consent state (`guestMode`/`consent`/`showConsent`/`consentReady`/`consentError` could be one enum).

18. **Welcome message duplicated** at [VoicePanel.jsx:618-644](frontend/src/panels/voice/VoicePanel.jsx:618) and `637-643`. Minor redundancy.

19. **No tests for the tenant→Sam chain.** That's the headline customer feature; if you don't have an end-to-end test for it, regressions will happen.

20. **Lighting commands accept `user_id` query param without validation.** Cabinet-local risk only, but still.

---

## Monolith Alert

### [VoicePanel.jsx](frontend/src/panels/voice/VoicePanel.jsx) — 1,574 lines / 26 useState

Manageable for now. Extract candidates: `TenantProfileForm`, `P1P4PositionGrid`, `VocabularyEditor`, `VoiceAssignmentsForm` (when built), `VickyChatSidebar`. ~10 hours of careful refactor. **Defer until the headline bugs above are fixed.**

### Backend routers

`voice_advanced.py` (430 lines) + `voice.py` (150 lines) + `vicky.py` (110 lines) + `tts.py` (150 lines) + `profile.py` (400 lines) + `sessions.py` (150 lines) = ~1,400 lines spread across 6 files. **Cleanly factored.** No monolith here.

---

## Dead Code Inventory

| File / Region | What | Recommendation |
|---------------|------|----------------|
| [voice/service.py](backend/services/voice/service.py) `VoiceService` class | Not imported by active router path | Confirm by full repo grep; if dead, delete (~266 lines) |
| [voice/parser.py](backend/services/voice/parser.py) | Looks orphaned but is wrapped by `KeywordStage` in nlp_parser | **Don't delete** — add a module docstring explaining the layering |
| [VoicePanel.jsx:81](frontend/src/panels/voice/VoicePanel.jsx:81) `VICKY_DOC_EVENTS_WS_ENABLED = false` + the WS listener it gates | Hidden behind hardcoded `false` flag | Flip it or delete the listener (lines 646-717) |
| `voiceAssignments` state at [VoicePanel.jsx:146](frontend/src/panels/voice/VoicePanel.jsx:146) | UI form to populate it doesn't exist | Build the form OR remove the state |
| `ContextResolver` (if confirmed unwired in pipeline) | Class exists; pipeline may not exercise it | Wire it into `pipeline.parse()` OR remove |

---

## Quick Wins (< 30 min each)

1. **Add `onCapabilityAction={handleVickyCapabilityAction}` to [VoicePanel.jsx:1567-1570](frontend/src/panels/voice/VoicePanel.jsx:1567)** with a stubbed handler that at least `console.warn`s on action requests. Even the stub unblocks LLM-driven actions. **Same fix as LED Blinky.** Single line plus a ~10-line callback.

2. **Add `require_scope(request, "config")` to [voice_advanced.py:319](backend/routers/voice_advanced.py:319)** `POST /voice/update-user-vocab`. One line.

3. **Add a module docstring to [voice/parser.py](backend/services/voice/parser.py)** explaining it's the primitive that `KeywordStage` in `nlp_parser.py` wraps. ~10 min.

4. **Codebase-wide grep**: `grep -rn "EngineeringBaySidebar" frontend/src --include="*.jsx" | grep -v "onCapabilityAction"` — finds every panel with this same missing-prop bug.

5. **Codebase-wide grep**: `grep -rn "_ENABLED\s*=\s*false" frontend/src --include="*.jsx"` — finds every feature-flag-hardcoded-false the audit series keeps surfacing (LED Blinky's 4 tabs, Console Wizard's TeknoParrot, Vicky's Doc WS).

6. **Verify `ContextResolver` is exercised by `pipeline.parse()`.** ~30 min with grep + a read.

7. **Confirm `voice/service.py` is dead.** Full repo grep for `VoiceService`. ~5 min.

8. **Update audit-prompt internal doc** to add `vicky.py`, `vickyContextAssembler.js`, drop phantom files.

---

## Hardcoded Values

| File | Line | Value | Should Be |
|------|------|-------|-----------|
| [tts.py](backend/routers/tts.py) | 25-38 | Per-persona ElevenLabs voice IDs | OK; env-overridable; document the registry |
| [tts.py](backend/routers/tts.py) | 79 | `eleven_turbo_v2` model | OK; env-overridable |
| [voice/service.py](backend/services/voice/service.py) | 210-218 | `"p1"`/`"p2"`/`"p3"`/`"p4"` strings | Use a shared `Position` enum |
| [sessions.py](backend/routers/sessions.py) | 63-71 | `1`/`2`/`3`/`4` integers | Same — pick one format |
| [profile.py](backend/routers/profile.py) | 30 | `playerPosition: Optional[str]` (max 4) | Stricter validation: `Literal["P1","P2","P3","P4"]` |
| [voice.css](frontend/src/panels/voice/voice.css) | many | `#c8ff00` Vicky cyan accent | CSS variable |
| [VoicePanel.jsx](frontend/src/panels/voice/VoicePanel.jsx) | 81 | `VICKY_DOC_EVENTS_WS_ENABLED = false` | Env or delete |
| [VoicePanel.jsx](frontend/src/panels/voice/VoicePanel.jsx) | 77 | Default vocabulary seed strings | OK as example seed |

**Critically: no `A:\`, `C:\Users`, IPs, MACs, API keys** in Vicky's shipping code. All paths via `AA_DRIVE_ROOT`. Duplication-viability bar met.

---

## Cross-Panel Pattern Notes — Now a List of Five

This is the **6th panel audit**. The patterns recurring across panels are now stable enough to call out as codebase-wide phenomena:

1. **`onCapabilityAction` missing from EngineeringBaySidebar** — LED Blinky ([LEDBlinkyPanelNew.jsx:1373](frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx:1373)), Vicky ([VoicePanel.jsx:1567](frontend/src/panels/voice/VoicePanel.jsx:1567)). Console Wizard wires it correctly. Run a codebase-wide grep to find the remaining cases.

2. **Feature flag hardcoded to `false` hiding real work** — LED Blinky's 4 advanced tabs ([LEDBlinkyPanelNew.jsx:206](frontend/src/components/led-blinky/LEDBlinkyPanelNew.jsx:206)), Console Wizard's TeknoParrot tab ([ConsoleWizardPanel.jsx:416](frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx:416)), Vicky's Doc WS listener ([VoicePanel.jsx:81](frontend/src/panels/voice/VoicePanel.jsx:81)). Grep for all `_ENABLED = false`.

3. **Phantom files in audit prompts** — every panel audit has hit this (Controller Wizard's `controller_ai.py`, Dewey's `useGunnerChat.js`, LED Blinky's `ChatBox.jsx`, Console Wizard's `WizSidebar.jsx`, Vicky's correctly listed but missed `vicky.py`/`vickyContextAssembler.js`). **The panel-spec docs have drifted from reality at every panel.**

4. **`*_optimized.py` is the canonical "this refactor never finished" marker** — ScoreKeeper, LED Blinky both had these. Voice service has no `_optimized` variant but does have `service.py` + `pipeline.py` parallel orchestrators (one is likely dead).

5. **InitialsMappingService never called by hiscore_watcher** — flagged in ScoreKeeper audit (issue #8), confirmed unfixed in this audit. The exact 10-line wiring that would deliver Vicky's headline "Dad's score is Dad's" promise is documented in two audits now and still unwritten.

The convergence is telling: most panel-specific defects in this codebase are *the same defect copy-pasted with local variation*. A coordinated one-week sweep targeting these five patterns would lift every panel score by 0.5-1.0 point and unblock the headline customer features in Vicky, LED Blinky, and Console Wizard simultaneously.

---

## Verdict

Vicky's identity-substrate **mostly works**. Profile persistence, P1-P4 broadcast, voice TTS, and Vicky's chat persona are all functional. The two failure modes are headline-customer-facing and *both* are documented in this codebase as conscious choices:

- **The hydration policy** in [hiscore_watcher.py:303](backend/services/hiscore_watcher.py:303) deliberately preserves MAME's recorded initials. The intent says profile names should win. Pick a side, change the code (or the intent), and call it done.
- **The `onCapabilityAction` prop** is the second identical instance of the same bug; the codebase clearly has a missing-prop pattern that's worth a one-line `eslint` rule.

**5.9/10.** The intent is good, the substrate is competent, the integration is half-finished, and most of the remaining work is *making decisions and copy-pasting fixes that exist elsewhere in the codebase.* Recommended next sprint: **(1)** the codebase-wide `onCapabilityAction` sweep (~2 hours), **(2)** wire `InitialsMappingService` into `hiscore_watcher` with the Option C policy (~6 hours), **(3)** add the active-session listener for `player:profile_changed` (~4 hours), **(4)** persist vocabulary to disk (~8 hours), **(5)** add `POST /seat-assignment` runtime endpoint (~3 hours), **(6)** build the per-tenant voice form (~6 hours). After those ~29 hours, Vicky genuinely delivers her promises and would score ~7.5.

The headline customer scenario — "Dad's high score appears under Dad's name on Sam's leaderboard" — is **deliverable today only in the narrow case where Dad doesn't type his initials into MAME**. The fix for the general case has been catalogued in two consecutive panel audits. It's time to ship it.
