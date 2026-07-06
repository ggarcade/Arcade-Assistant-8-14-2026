# ScoreKeeper Sam V1 Package Evidence

Date: 2026-05-29
Package: ScoreKeeper Sam V1 - local-first arcade scorekeeper governance layer
Branch: codex/2026-04-23-baseline

Legend (ASCII, chosen for human-audible review): PRESENT = verified in code | N/A = not applicable by architecture | DISABLED = endpoint currently returns the disabled response.

Sam already shipped the deepest backend of any panel (a 4,539-line router, a score-write contract, a MAME hiscore watcher, tournaments, leaderboards, sessions, tendencies, vision OCR, Supabase mirror). What it was missing was the safety/governance layer every other persona received: a constitution, voice-write guards, and prompt-level safety rules. This package adds exactly that, and is written to AGREE with Sam's two existing safety layers rather than fork a third:

- Frontend `frontend/src/panels/scorekeeper/samActionSafety.js` already classifies chat/voice action intents (switch_view, score_submit, create_tournament, ...).
- Backend `backend/services/scorekeeper/score_write_contract.py` already owns HOW a score is written to `scores.jsonl`.
- This package adds `backend/services/sam_constitution.py`, which owns WHO and WHICH MODE may trigger a write endpoint, using the same vocabulary as the two above.

## 1. Constitution proof

New file: `backend/services/sam_constitution.py`. Four access tiers, 36 capabilities, deterministic templates, routing, and a hard voice-write guard.

| Item | Result | Evidence |
|------|--------|----------|
| Four access tiers (readable, session, writable, route_only) | PRESENT | `capability_tier_summary()` returns all four; 13 readable, 1 session, 11 writable, 11 route_only |
| Capability registry | PRESENT | `SAM_CAPABILITY_REGISTRY` ([sam_constitution.py:185](backend/services/sam_constitution.py:185)), 36 entries (28 Sam-owned + 8 cross-persona handoff lanes) |
| Per-capability action specs | PRESENT | `_read_actions` / `_session_actions` / `_writable_actions` define write/session/modeAllowed/requiresConfirmation |
| Voice-write rule | PRESENT | `enforce_capability_action` ([sam_constitution.py:837](backend/services/sam_constitution.py:837)) and `reject_voice_write` ([sam_constitution.py:902](backend/services/sam_constitution.py:902)) |
| Prompt-context export | PRESENT | `capability_registry_for_prompt` ([sam_constitution.py:916](backend/services/sam_constitution.py:916)) |
| Test suite | PRESENT | `backend/tests/test_sam_constitution.py` - 28 tests pass |

Tier definitions in plain language:

- readable - anyone, including voice, may read it (leaderboards, top scores, coverage, stats, MAME status). No file write.
- session - voice may start or end a play session. This is operational play state, not score truth, so voice is allowed. It does not submit, change, or delete a score.
- writable - persistent score and tournament writes. Voice is rejected; these go preview then chat confirmation; the HTTP route is hard-guarded.
- route_only - cabinet-initiated events (autosubmit, launch start/end, MAME sync). A person does not voice-trigger these; the cabinet does.

## 2. Voice-write guard proof

`reject_voice_write` imported from `controller_shared` at [scorekeeper.py:50](backend/routers/scorekeeper.py:50) - the same shared helper used by the LED, Dewey, console, and controller routers. The guard reads `x-turn-mode`; a `voice` turn returns 403, anything else passes (fail-open by design, matching the other personas). Every guard is placed BEFORE the function's `try:` block so the 403 always propagates cleanly instead of being reshaped by an `except` handler.

Nineteen write lanes are guarded:

| Capability | Method | Path | Guard line | State |
|------------|--------|------|-----------:|-------|
| score_undo | POST | `/undo` | [1637](backend/routers/scorekeeper.py:1637) | live |
| score_restore | POST | `/restore` | [1687](backend/routers/scorekeeper.py:1687) | live |
| score_submit (apply) | POST | `/submit/apply` | [1885](backend/routers/scorekeeper.py:1885) | live |
| score_submit (alias) | POST | `/submit` | [1974](backend/routers/scorekeeper.py:1974) | live pass-through to apply |
| score_review | POST | `/attempts/{attempt_id}/review` | [2003](backend/routers/scorekeeper.py:2003) | live |
| tournament_create (apply) | POST | `/tournaments/create/apply` | [2164](backend/routers/scorekeeper.py:2164) | live |
| tournament_create (legacy) | POST | `/tournament/create` | [2175](backend/routers/scorekeeper.py:2175) | live |
| tournament_report (apply) | POST | `/tournaments/report/apply` | [2296](backend/routers/scorekeeper.py:2296) | live |
| tournament_archive | POST | `/tournaments/{tournament_id}/archive` | [2407](backend/routers/scorekeeper.py:2407) | live |
| tournament_generate | POST | `/tournament/generate` | [2525](backend/routers/scorekeeper.py:2525) | DISABLED (future-proofed) |
| tournament_report (match) | PUT | `/submit` | [2639](backend/routers/scorekeeper.py:2639) | DISABLED (future-proofed) |
| tournament_archive (delete) | DELETE | `/tournaments/{tournament_id}/archive` | [2744](backend/routers/scorekeeper.py:2744) | DISABLED (future-proofed) |
| initials_mapping (create) | POST | `/sam/initials` | [3627](backend/routers/scorekeeper.py:3627) | live |
| initials_mapping (delete) | DELETE | `/sam/initials/{mapping_id}` | [3701](backend/routers/scorekeeper.py:3701) | live |
| hidden_scores (hide) | POST | `/sam/hidden-scores` | [3761](backend/routers/scorekeeper.py:3761) | live |
| hidden_scores (unhide) | DELETE | `/sam/hidden-scores/{score_id}` | [3794](backend/routers/scorekeeper.py:3794) | live |
| households_manage (create) | POST | `/sam/households` | [3846](backend/routers/scorekeeper.py:3846) | live |
| households_manage (add) | POST | `/sam/households/{household_id}/members` | [3929](backend/routers/scorekeeper.py:3929) | live |
| households_manage (remove) | DELETE | `/sam/households/{household_id}/members/{profile_id}` | [3972](backend/routers/scorekeeper.py:3972) | live |

Note on the three DISABLED lanes: `generate_tournament_stream`, `submit_match_result` (PUT `/submit`), and `archive_tournament_route` (DELETE) all return `_advanced_tournament_service_disabled_response()` as their first statement (the advanced tournament service is off). They never write today. The guard is placed before that disabled return, with a comment, so re-enabling the advanced service cannot accidentally open a voice-write hole. This is future-proofing, not a behavior change.

## 3. Endpoints intentionally NOT guarded (voice may call / out of scope)

- Read-only GETs: leaderboard, top-score, highscores/*, by-game, coverage, attempts/review-queue, tournaments list/active/{id}, resume, current-game/context, sam/stats, tendencies/*, leaderboard/*, champions, topdog, sam/initials (read + resolve), sam/hidden-scores (read), sam/households (read), mame/status, plugin/health, session/current.
- Preview (no persist): `POST /submit/preview`, `POST /tournaments/create/preview`, `POST /tournaments/report/preview`. Voice may stage a preview; only the apply writes.
- Session (operational, not score truth): `POST /session/start`, `POST /session/end`. This is Sam's `session` access tier - voice is allowed because a play session is not a score.
- System-initiated (route_only): `POST /autosubmit` (game lifecycle), `POST /events/launch-start`, `POST /events/launch-end`, `POST /mame/sync`. These are cabinet-driven, not user-voice-driven.

## 4. onCapabilityAction proof - N/A by architecture (Dewey-consistent)

The plan asked to wire `onCapabilityAction`. Investigation showed Sam is in the same position as Dewey: it ships a bespoke chat UI and does NOT mount `EngineeringBaySidebar`, which is the only consumer of the `onCapabilityAction` prop.

| Check | Result | Evidence |
|-------|--------|----------|
| `onCapabilityAction` consumer | sidebar only | `EngineeringBaySidebar.jsx` calls it (`frontend/src/panels/_kit/EngineeringBaySidebar.jsx`) |
| `EngineeringBaySidebar` in ScoreKeeperPanel.jsx | N/A | not imported or mounted |
| Sam's actual capability dispatch | PRESENT (in-panel) | `samActionSafety.js` via `classifySamFreeformIntent` + `normalizeSamAIAction` -> `queueSamActionIntent` in ScoreKeeperPanel.jsx |

Decision (user-confirmed): mark N/A and document, rather than add an unconsumed `handleCapabilityAction` (which would be dead code, contrary to the no-dead-code stance applied across the prior six packages). A documentation comment was added at the in-panel dispatch site explaining this and pointing to Sam's real path. Sam's capability actions (switch_view, create_tournament, undo, restore, score_submit) already flow through `samActionSafety.js`, with the backend remaining authoritative via `reject_voice_write`.

## 5. Prompt enrichment proof

Sam's system prompt lives in `prompts/sam.json` (loaded by `backend/services/sam_service.py` and used as the `system=` for Sam's AI call). It was kept as the source of truth (not converted to a separate `.prompt` file, which would have been a redundant load path). The `system_prompt` was enriched with four new sections:

- Voice and chat safety - what Sam can/cannot do by voice (read + session by voice; saving a score, tournament write, review decision, undo/restore, initials/hidden/household changes are chat-only).
- Score review queue - read by voice; approve/reject is a write and chat-only.
- Routing to teammates - hand off non-score topics to Chuck, Wiz, Gunner, LoRa, Blinky, Vicky, Doc, Dewey.
- Communication style - short and practical, no emoji unless the user uses one first, plain human-readable language.

## 6. Persona name/role fix proof

| Field | Before | After | Location |
|-------|--------|-------|----------|
| name | `Historian / Scorekeeper` | `ScoreKeeper Sam` | [Assistants.jsx:44](frontend/src/components/Assistants.jsx:44) |
| role | `AI Agent: Scores` | `AI Agent: Scorekeeper` | [Assistants.jsx:45](frontend/src/components/Assistants.jsx:45) |

The role was kept in the roster's function-based form (matching "AI Agent: Voice / Controls / ...") rather than the plan's "AI Agent: Sam", which would have been the only roster role named after the persona instead of its function.

## 7. V2 stubs (TODO(sam-v2))

Seven markers were placed (the six in the plan, reworded to match what the code actually does, plus one cleanup item discovered during the audit):

| # | File | Subject | Note |
|---|------|---------|------|
| 1 | ScoreKeeperPanel.jsx:372 | Monolith extract | Split ~2,755-line component into LeaderboardView / TournamentView / ScoreSubmitForm / BracketDisplay |
| 2 | ScoreKeeperPanel.jsx:425 | gameFilter has no UI | State is declared but never read or set; add a game picker or remove it |
| 3 | ScoreKeeperPanel.jsx (sam-view listener) | Orphaned event hook | Nothing dispatches `sam-view`; wire a dispatcher or remove the listener |
| 4 | ScoreKeeperPanel.jsx (time filters) | Time-scoped leaderboards | Only All-Time is shown (static label, no Today/Weekly buttons); backend has no time-window query yet |
| 5 | scorekeeper.py:170 | Kid Shield | `enable_kid_shield` is accepted but balancing lives only in the disabled advanced service |
| 6 | scorekeeper.py (GameAutoSubmit) | Initials auto-capture | InitialsMappingService is wired for CRUD + manual resolve; auto-capture does not yet resolve initials to a profile |
| 7 | service.py:64 | Rating variant | `rating_variant` (standard/glicko/family_adjusted) is validated config but runs only in the disabled advanced service |

## 8. Corrections to the package plan (verified against the real code)

The plan was authored against a different copy of the repo and several claims did not match this codebase. Each was verified and corrected:

- The plan warned that `reject_voice_write` and the constitutions might not exist here. They do: `controller_shared.reject_voice_write` and the Blinky/Chuck/Wiz constitutions are present on this branch. This package follows that existing pattern.
- The plan said the system prompt was hardcoded in JSX at L1093-L1112. It is not in the JSX at all; it is in `prompts/sam.json`.
- The plan said InitialsMappingService is unwired. It is wired for CRUD and manual resolve; only auto-capture resolution is deferred (stub #6).
- The plan listed 17 write endpoints (and 18 bullets) and missed `POST /tournaments/{id}/archive`. The true count is 19 guarded lanes, three of which are currently disabled.
- The plan labeled PUT `/submit` as "game autosubmit". It is `submit_match_result` (a tournament match result), and it is currently disabled.
- The plan placed Elo/Glicko endpoints in `sam_enhanced.py`. There are none there; rating variants live in `service.py` and run only in the disabled advanced service.
- The plan said Today/Weekly/All-Time buttons are rendered but non-functional. Only a static All-Time label is rendered; there are no time-scope buttons.

## 9. Verification commands

```
# Constitution: compile, import, tier counts, tests
python -m py_compile backend/services/sam_constitution.py
python -c "from backend.services import sam_constitution as s; print({k: len(v) for k,v in s.capability_tier_summary().items()})"
python -m pytest backend/tests/test_sam_constitution.py -q          # 28 passed

# Router: compile, import, guard count, no regression
python -m py_compile backend/routers/scorekeeper.py
python -c "from backend.routers import scorekeeper; print(len(scorekeeper.router.routes))"   # 62
grep -c "reject_voice_write(request" backend/routers/scorekeeper.py   # 19
python -m pytest backend/tests/test_scorekeeper_endpoints.py -q       # 43 passed

# Prompt: valid JSON, loaded by sam_service
python -c "import json; d=json.load(open('prompts/sam.json', encoding='utf-8')); print('Voice and chat safety' in d['system_prompt'])"

# Frontend: parse the edited JSX
frontend/node_modules/.bin/esbuild frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx frontend/src/components/Assistants.jsx --bundle=false --loader:.jsx=jsx --outdir=/tmp/check

# Stubs
grep -rn "TODO(sam-v2)" frontend/src backend | grep -v pycache       # 7 markers
```
