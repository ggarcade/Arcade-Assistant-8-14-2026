# ScoreKeeper Sam Panel — Audit

**Date**: 2026-05-28
**Owner**: Sam (Tournament Keeper / High-Score Truth Teller)
**Auditor**: Claude Code (Opus 4.7, 1M context)
**Codebase Hash**: `effc880`

---

## Intent Alignment

Sam's promise: **(1) MAME high-score truth-teller** ("who has the high score on Pac-Man?" → definitive answer), **(2) tournament keeper with live mode** (real-time bracket advancement as matches are played on the cabinet). Reality:

- **MAME high-score truth-teller — substantially delivered.** [hiscore_watcher.py](backend/services/hiscore_watcher.py) (789 LoC) polls four `.hi` directories every 5s, shells out to `hi2txt.exe` for parsing, persists to `mame_scores.json` + `scores.jsonl`, broadcasts new top-scores via WebSocket, fires a Gemini-driven commentary line through Sam's TTS voice via [score_announcer.py](backend/services/score_announcer.py), and mirrors to Supabase. Player-name hydration ([hiscore_watcher.py:296-323](backend/services/hiscore_watcher.py:296)) maps unknown initials ("???") to the active session player from [player_tendencies.py](backend/services/player_tendencies.py). **The end-to-end pipeline works.** Caveat: when a game's `.hi` records `"GGA"`, the leaderboard shows `"GGA"` — there's no initials→profile reverse-lookup (`InitialsMappingService` exists in [sam_enhanced.py](backend/services/scorekeeper/sam_enhanced.py:82) but isn't wired into the watcher path).

- **Tournament management — works for the static case.** Single-elimination brackets for 4/8/16/32 players via [ScoreKeeperPanel.jsx](frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx) with the standard preview/apply pattern (`previewTournamentCreate` → `applyTournamentCreate`, `previewTournamentReport` → `applyTournamentReport`). Brackets persist to Supabase via [persistence.py](backend/services/scorekeeper/persistence.py); local JSON fallback when Supabase is unreachable. Voice command parsing (`parseTournamentWinnerIntent()` at [ScoreKeeperPanel.jsx:1271](frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx:1271)) supports "Player X wins" → action queue. **Single-elimination only; no double-elim, Swiss, or round-robin.**

- **Live tournament — 35-45% built. Real engineering needed.** The pieces:
  - ✅ [match_watcher.py](backend/services/match_watcher.py) (173 LoC) — polls `.aa/state/scorekeeper/match_results.json` every 2s, fires registered callbacks on new winner
  - ✅ [tournament_router.py](backend/routers/tournament_router.py) — `POST /api/tournament/match/{set,clear}`, `GET /match/{current,result}` for MAME Lua plugin
  - ✅ WebSocket broadcast layer ([gateway/routes/scorekeeperBroadcast.js](gateway/routes/scorekeeperBroadcast.js), `ws://localhost:8787/scorekeeper/ws`) supports `tournament_advanced` events
  - ✅ Voice intent parsing for "player wins" with action confirmation queue
  - ❌ **Match watcher's callbacks are never registered with bracket-advance logic.** [match_watcher.py](backend/services/match_watcher.py) is purely a notification fanout; nothing in the codebase calls `register_callback()` with a bracket-update handler.
  - ❌ **No `game_lifecycle.py` ↔ tournament bridge.** When a game session ends (real signal that a tournament match is over), the lifecycle event broadcasts a score but does not advance the bracket.
  - ❌ **`scorekeeper.py:3042`** has an explicit `TODO: Implement automatic match result update`.
  - ❌ **No round-progression lock** — frontend has no enforcement that a round is complete before the next round opens.
  - ❌ **No spectator/broadcast view** for an audience screen.
  - ❌ **No timer UI** (per-match countdown, time-lock).
  - **The "live tournament" feature is wired through the data plane but not connected to the bracket state machine.** See the dedicated estimation section below.

- **Three-service-file mystery — solved.** [service.py](backend/services/scorekeeper/service.py) is canonical (1,359 lines, exported in `__init__.py`, used by router + tests). [service_optimized.py](backend/services/scorekeeper/service_optimized.py) (766 lines) has **zero imports anywhere** — confirmed dead by grep. [sam_enhanced.py](backend/services/scorekeeper/sam_enhanced.py) (488 lines) **IS actively used** — imported via 25+ lazy local imports inside [scorekeeper.py](backend/routers/scorekeeper.py) (lines 3573-3941) for `InitialsMappingService`, `HiddenScoresService`, `HouseholdService`. It's not in `__init__.py`'s public exports, which is what made it look orphaned. **Verdict: service.py canonical, service_optimized.py dead, sam_enhanced.py canonical-but-hidden.**

- **Sam Gem exists but is minimal.** [gateway/gems/aa-sam/](gateway/gems/aa-sam/) has just `index.js`, `identity.js`, `dedup.js` — provides Supabase session hydration + score deduplication. **No `system_prompt.js`, `tool_loop.js`, or `parsers.js`** like LoRa's Gem. Sam's actual AI persona lives in [backend/services/sam_service.py](backend/services/sam_service.py) (171 LoC) + [backend/routers/sam.py](backend/routers/sam.py) (92 LoC) — a single-shot Gemini chat with no tool calling, 0.7 temperature, 12-turn history cap, knowledge base loaded from `prompts/sam_knowledge.md`. **Sam can talk; Sam cannot act.**

**Gap to "done"**: wire `match_watcher` callbacks into the tournament bracket service, connect `game_lifecycle` exit events to "advance match," build the spectator view, add round-progression locks, and decide whether to delete `service_optimized.py` or revive it from the `PERFORMANCE_ANALYSIS.md` plan.

---

## Scorecard

| Dimension | Score | Notes |
|-----------|:---:|-------|
| Structure | 6/10 | The 4,539-line router splits along four clean seams; three competing service files is real refactor debt; Sam Gem doesn't match LoRa's depth |
| Readability | 6/10 | Hi-score pipeline traceable; bracket logic readable; `sam_enhanced.py` hidden behind lazy imports makes it hard to discover |
| Duplication Viability | 8/10 | All paths via `AA_DRIVE_ROOT`; broadcast URL hardcoded to `localhost:8787` (acceptable for cabinet-local arch); no machine-specific values |
| Dead Code | 4/10 | `service_optimized.py` (766 LoC, 27 KB) is fully orphaned; `mame_hiscore_parser.py` (430 LoC) is a legacy fallback never called; `PERFORMANCE_ANALYSIS.md` describes work that never landed |
| Consistency | 6/10 | Backend follows the same router/service pattern; Sam Gem is shallow compared to LoRa Gem; preview/apply pattern is clean and consistent with LaunchBox |
| Testability | 6/10 | `test_scorekeeper_*` tests exist (service, endpoints, live_score, tracking); hi-file parsing not unit-tested (subprocess); no tests for `match_watcher` or live tournament flow |
| Security | 6/10 | Score submissions append-only (good); `/sam/*` endpoints scoped; **no signature on tournament result submission** (a player could edit their own result); broadcast endpoint unrate-limited |
| Documentation | 5/10 | `PERFORMANCE_ANALYSIS.md` is detailed but **never landed** (stale aspiration, not current state); no architecture doc for the hi-score pipeline; `__init__.py` doc lists 3 files when 4 are active |
| **PANEL AVERAGE** | **5.9/10** | Strong hi-score pipeline; tournament foundation is real; live tournament is the headline gap |

---

## Live Tournament Readiness Assessment

### Current State

**What exists:**
- **Match coordination** ([tournament_router.py](backend/routers/tournament_router.py), 150 LoC): `POST /api/tournament/match/set` writes `current_match.json` so the MAME Lua plugin shows player names in the in-game Tab menu. `GET /api/tournament/match/result` polls back the result. `DELETE /api/tournament/match/clear` cleans up.
- **Match watcher** ([match_watcher.py](backend/services/match_watcher.py), 173 LoC): polls `match_results.json` every 2s, dedupes by timestamp, fires registered callbacks with `{winner_name, game, timestamp}`.
- **WebSocket broadcast** ([gateway/routes/scorekeeperBroadcast.js](gateway/routes/scorekeeperBroadcast.js) + [gateway/ws/scorekeeper.js](gateway/ws/scorekeeper.js)): supports event types `score_updated`, `bracket_update`, `tournament_advanced`. Per-game subscription filtering. Identity headers attached.
- **Frontend voice intent** ([ScoreKeeperPanel.jsx:1271](frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx:1271)): `parseTournamentWinnerIntent()` recognizes "Player X wins" / "X beat Y" with confidence score; queues an action awaiting user confirm.
- **Manual bracket advancement** ([ScoreKeeperPanel.jsx:1373](frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx:1373)): `advancePlayer(matchIndex, winner)` → preview/apply → bracket updates → WebSocket broadcast.
- **LiveScoreWidget** ([LiveScoreWidget.jsx](frontend/src/panels/scorekeeper/LiveScoreWidget.jsx), 3 KB): polls live MAME score every 2.5s; renders in sidebar.

**What's wired through the data plane:**
- A Lua plugin can write `match_results.json` and the match watcher will detect it.
- The watcher will fire callbacks — **but nothing registers a callback that advances the bracket.**

**What's scaffolded but not connected:**
- The frontend has voice-driven bracket advance with confirmation. Works manually. Not auto-driven.
- The backend has `tournament_advanced` broadcast event. Works manually. Not auto-driven.

### Gap Analysis

| # | Missing Piece | Where | Effort |
|---|---------------|-------|--------|
| 1 | Match-watcher callback that calls bracket-advance | New service `tournament_orchestrator.py`; register callback on startup | M |
| 2 | `game_lifecycle.py` → tournament bridge | Hook into existing `_on_game_exit` to check `is_tournament_match` and fan out | S |
| 3 | Round-progression lock (no advancing round N+1 until round N complete) | Frontend state + backend validation; reject preview if previous round incomplete | M |
| 4 | Spectator/broadcast view (large-screen, read-only) | New route `agent=scorekeeper&mode=spectator`; new component `<SpectatorBracketView>` | M |
| 5 | Per-match countdown timer UI + time-lock | New `<MatchTimer>` component; backend tracks `match_started_at` and computes time-left server-authoritatively | M |
| 6 | Auto-advance from MAME score (winner = highest score) | Read `mame_scores.json` at match-end timestamp; compare to opponent's score; resolve winner | S |
| 7 | Result signing/verification (anti-tamper) | HMAC the result payload with a per-tournament secret; reject mismatches | S |
| 8 | Confidence threshold for voice intent | Add setup-panel slider; reject `parseTournamentWinnerIntent` results below threshold | XS |
| 9 | Tournament event log (audit trail of every advance with who/when/why) | New JSONL `tournament_events.jsonl`; backend writes on every bracket mutation | XS |
| 10 | Resume-in-progress flow (cabinet restart mid-tournament) | Already partly present (`getTournament(null)` resumes most recent); needs explicit "in-progress" filter + match watcher restart | S |
| 11 | Multi-format brackets (double elim, round-robin, Swiss) | Major refactor in bracket generator; new schemas, new UI | XL — defer |
| 12 | Tournament admin scope check on bracket-mutating endpoints | Add `require_scope(request, "tournament_admin")` to preview/apply tournament endpoints | XS |

### Effort Estimation

Hours assume one experienced full-stack engineer, with code review, no surprises.

**Minimum-viable live tournament (Tier 1):**

| Component | Effort | Hours |
|-----------|:---:|---:|
| Match watcher → bracket advance bridge (#1, #2, #6) | M | 14 |
| Round-progression lock (#3) | M | 10 |
| Tournament event log + audit trail (#9) | XS | 3 |
| Voice confidence threshold (#8) | XS | 2 |
| Result signing (#7) | S | 5 |
| Admin scope check (#12) | XS | 2 |
| Unit + integration tests | — | 10 |
| Manual end-to-end test on real cabinet | — | 4 |
| **Tier 1 total** | **M-L** | **~50 hours (~1.5 weeks)** |

**Production-ready live tournament (Tier 2 adds):**

| Component | Effort | Hours |
|-----------|:---:|---:|
| Spectator/broadcast view (#4) | M | 14 |
| Per-match timer UI + server time-lock (#5) | M | 12 |
| Resume-in-progress polish (#10) | S | 6 |
| Tests for spectator + timer | — | 6 |
| **Tier 2 incremental** | **L** | **~38 hours (~1 week)** |

**Tier 1 + Tier 2 (genuinely shippable live tournaments)**: ~88 hours, ~2.5 weeks (~T-shirt size: L).

**Multi-format brackets (Tier 3 — defer)**: XL, 3-4 weeks. Don't do this until single-elim live is proven on actual customers.

### Recommended Sequencing

1. **Day 1-3**: Wire the match-watcher callback (#1) + game_lifecycle bridge (#2) + auto-resolve (#6). This is the load-bearing piece — get it working with manual MAME match-result triggering before adding polish.
2. **Day 4-5**: Round-progression lock (#3) + audit log (#9) + result signing (#7). Now the data is trustworthy.
3. **Day 6-7**: Voice confidence threshold (#8) + admin scope (#12). Quality-of-life.
4. **Day 8-10**: Tests + cabinet end-to-end.
5. **Week 2**: Spectator view (#4) + timer (#5) + resume polish (#10). User-visible polish.

**Critical risk to flag for the customer**: live tournaments rely on the Lua plugin writing `match_results.json` correctly. If the Lua plugin doesn't ship or is unreliable, **the whole live flow is gated on something this audit didn't verify exists**. Confirm the Lua plugin's state before starting Tier 1.

---

## File Inventory

### Frontend
| Path | Lines | Purpose |
|------|------:|---------|
| [ScoreKeeperPanel.jsx](frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx) | **~2,600** | Main panel: high-score table, tournament bracket, voice intent, chat sidebar (24+ useState hooks) |
| [scorekeeper.css](frontend/src/panels/scorekeeper/scorekeeper.css) | 2,234 | Glassmorphism + neon design; rank gold/silver/bronze styling |
| [CabinetHighScoresPanel.jsx](frontend/src/panels/scorekeeper/CabinetHighScoresPanel.jsx) | ~700 | High-score display widget (also used outside Sam) |
| [LiveScoreWidget.jsx](frontend/src/panels/scorekeeper/LiveScoreWidget.jsx) | 95 | Sidebar live MAME score; 2.5s poll |
| [scorekeeperClient.js](frontend/src/services/scorekeeperClient.js) | 539 | Backend client; preview/apply pattern; 14+ endpoints |
| [playerTrackingClient.js](frontend/src/services/playerTrackingClient.js) | 166 | Session lifecycle + tendency hooks (used by Vicky, not Sam) |

### Backend Routers
| Path | Lines | Purpose |
|------|------:|---------|
| [backend/routers/scorekeeper.py](backend/routers/scorekeeper.py) | **4,539** | 62 endpoints across 12 concerns — THE second monolith |
| [backend/routers/score_router.py](backend/routers/score_router.py) | 337 | `/api/scores/*` — MAME .hi reset/sync/backup |
| [backend/routers/hiscore.py](backend/routers/hiscore.py) | 422 | `/api/local/hiscore/*` — watcher reads + AI Vision endpoints |
| [backend/routers/tournament_router.py](backend/routers/tournament_router.py) | 150 | `/api/tournament/*` — MAME plugin bridge (4 endpoints) |
| [backend/routers/sam.py](backend/routers/sam.py) | 92 | `POST /api/local/sam/chat` — Sam AI persona |

### Backend Services (scorekeeper package)
| Path | Lines | Status | Purpose |
|------|------:|:---:|---------|
| [service.py](backend/services/scorekeeper/service.py) | 1,359 | ✅ **CANONICAL** | `TournamentService` — seeding (6 strategies), bracket generation, Glicko-2 rating |
| [service_optimized.py](backend/services/scorekeeper/service_optimized.py) | 766 | 🔴 **DEAD** | Duplicate `TournamentService` with batched/heap optimizations — **zero imports** |
| [sam_enhanced.py](backend/services/scorekeeper/sam_enhanced.py) | 488 | ✅ **CANONICAL (hidden)** | `InitialsMappingService`, `HiddenScoresService`, `HouseholdService` — imported via 25+ lazy local imports in scorekeeper.py |
| [models.py](backend/services/scorekeeper/models.py) | 533 | ✅ Active | Pydantic schemas (PlayerProfile, BracketRound, TournamentBracket, etc.) |
| [persistence.py](backend/services/scorekeeper/persistence.py) | 456 | ✅ Active | Supabase CRUD + local JSON fallback; concurrent submission locking |
| [score_write_contract.py](backend/services/scorekeeper/score_write_contract.py) | 509 | ✅ Active | `append_score_entry`, `log_scorekeeper_change` — **not listed in audit prompt** but active |
| [__init__.py](backend/services/scorekeeper/__init__.py) | 53 | ✅ Active | Public exports — **lists only 3 files; doesn't acknowledge sam_enhanced or score_write_contract** |
| [PERFORMANCE_ANALYSIS.md](backend/services/scorekeeper/PERFORMANCE_ANALYSIS.md) | ~475 | 🟡 Stale | Design doc for never-landed optimization (the source of service_optimized.py's existence) |

### Backend Services (score pipeline)
| Path | Lines | Purpose |
|------|------:|---------|
| [hiscore_watcher.py](backend/services/hiscore_watcher.py) | 789 | **PRIMARY**: 5s poll of 4 `.hi` directories; hi2txt subprocess; broadcast + Supabase mirror |
| [score_tracking.py](backend/services/score_tracking.py) | 564 | Multi-source game session tracking; strategy resolution; scoring attempt records |
| [vision_score_service.py](backend/services/vision_score_service.py) | 464 | Gemini Vision OCR for non-MAME emulators (RetroArch, Dolphin, Teknoparrot) |
| [mame_hiscore_parser.py](backend/services/mame_hiscore_parser.py) | 430 | **LEGACY/FALLBACK** binary `.hi` parser — only 9 games hardcoded; not called in production |
| [score_service.py](backend/services/score_service.py) | 297 | Score reset/backup/restore (cleanup-focused) |
| [leaderboard.py](backend/services/leaderboard.py) | 269 | Launch-log analysis for play-count (not high-score ranking) |
| [score_announcer.py](backend/services/score_announcer.py) | 259 | Gemini commentary → Sam TTS via gateway |
| [hi2txt_parser.py](backend/services/hi2txt_parser.py) | 242 | hi2txt.exe wrapper; pipe-delimited parser |
| [match_watcher.py](backend/services/match_watcher.py) | 173 | Live match watcher (notification-only, no bracket integration) |
| [sam_service.py](backend/services/sam_service.py) | 171 | Sam AI persona — single-shot Gemini chat, no tools |

### Gateway
| Path | Purpose |
|------|---------|
| [gateway/routes/scorekeeperBroadcast.js](gateway/routes/scorekeeperBroadcast.js) | `POST /api/scorekeeper/broadcast` (HTTP) + `POST /supabase-sync` |
| [gateway/routes/launchboxScores.js](gateway/routes/launchboxScores.js) | Pure gateway bridge; hydrates player identity from Supabase session |
| [gateway/ws/scorekeeper.js](gateway/ws/scorekeeper.js) | `ws://localhost:8787/scorekeeper/ws` — broadcasts to all clients with per-game filtering |
| [gateway/gems/aa-sam/index.js](gateway/gems/aa-sam/index.js) | Identity hydration + tournament-result file watcher (no AI) |
| [gateway/gems/aa-sam/dedup.js](gateway/gems/aa-sam/dedup.js) | 5-min TTL in-memory dedup cache + Supabase verification |
| [gateway/gems/aa-sam/identity.js](gateway/gems/aa-sam/identity.js) | Active-player hydration shared with LoRa via aa-lora/session_store |

---

## Intent Gaps

| Promised | Reality | Status |
|----------|---------|--------|
| Reads MAME `.hi` automatically | hi2txt-based watcher, 5s poll, 4 directories, multi-source merge | 🟢 **Works** |
| "Who has the high score on Pac-Man?" definitive answer | `mame_scores.json` is authoritative; Sam chat can answer (sam_knowledge.md injected into prompt) | 🟢 **Works** |
| Tracks who set the score and when | Stored in `scores.jsonl` with `device_id`, `frontend_source`, `player_userId` | 🟢 **Works** |
| Initials → real player name resolution | Service exists (`InitialsMappingService` in [sam_enhanced.py:82](backend/services/scorekeeper/sam_enhanced.py:82)) **but isn't called from the watcher path** | 🟡 **Half-wired** |
| Tournament brackets (single-elim 4/8/16/32) | Preview/apply CRUD; persists to Supabase + local fallback | 🟢 **Works** |
| Live tournament mode (real-time match tracking) | Match watcher + WebSocket exist but **not bridged to bracket logic** | 🔴 **Half-wired; needs the work itemized in the Live Tournament section** |
| Sam talks to LoRa | Shared `active_player` via `aa-lora/session_store`; same `game_lifecycle` broadcasts | 🟢 **Works via shared state** |
| Sam queryable by Dewey ("Who has the hi-score on Galaga?") | Sam has `/api/local/sam/chat` but **Dewey's PANEL_TARGET_MAP doesn't list `sam`** | 🔴 **Missing chip route** |
| Non-MAME high scores (future) | `vision_score_service.py` exists, Gemini Vision integration ready | 🟡 **Built but not wired into live flow** |

---

## Issues Found (Ranked by Severity)

### 🔴 High

1. **[match_watcher.py](backend/services/match_watcher.py) has no caller registering bracket-advance callbacks.**
   Match watcher fires registered callbacks on new winner — but `grep -rn "register_callback" backend/` shows nothing calling it with a bracket-update handler. **The live tournament data pipe is hooked up; the consumer end isn't.** This is the single biggest gap to ship live tournaments.

2. **[scorekeeper.py:3042](backend/routers/scorekeeper.py:3042) — explicit `TODO: Implement automatic match result update`.**
   Confirms the live tournament loop is unfinished in the canonical source.

3. **[service_optimized.py](backend/services/scorekeeper/service_optimized.py) is 766 LoC / 27 KB of unimported code.**
   Confirmed dead by repo-wide grep. Created from a never-merged optimization plan in [PERFORMANCE_ANALYSIS.md](backend/services/scorekeeper/PERFORMANCE_ANALYSIS.md). Either commit to landing it (the plan is good — batched profile fetch, heap-based seeding, single-pass fairness) or delete it.

4. **[sam_enhanced.py](backend/services/scorekeeper/sam_enhanced.py) is hidden from public exports despite being canonical.**
   Used by 25+ lazy local imports in [scorekeeper.py](backend/routers/scorekeeper.py) (lines 3573-3941). Not listed in [__init__.py](backend/services/scorekeeper/__init__.py)'s `__all__`. This is what made one of my exploration agents call it "vestigial" — the discoverability is broken. **Add to `__init__.py` and switch to top-of-file imports.**

5. **Tournament result submission is unsigned and unscoped.**
   `POST /api/local/scorekeeper/tournaments/report/apply` writes the winner to the bracket. There's no HMAC, no operator-PIN, no scope check beyond what's already there. A compromised device-id header could rig a tournament. Add `require_scope(request, "tournament_admin")` + result signing (matched to my Tier 1 estimate above).

6. **[ScoreKeeperPanel.jsx](frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx) is ~2,600 lines with 24+ useState hooks.**
   Similar shape to LaunchBoxPanel's 3,000-line monolith. Includes high-score table + tournament setup + bracket + chat sidebar + voice intent in one component. Extract: `HighScoreLeaderboard`, `TournamentSetup`, `BracketView`, `SamChatSidebar`.

7. **Sam is missing from Dewey's chip system.**
   The Dewey audit found PANEL_TARGET_MAP covers chuck, wiz, gunner, blinky, lora, voice — but **not sam**. The intent says "Sam should be queryable by Dewey ('Who has the high score on Galaga?')." A user asking Dewey that question today gets no routing. One-line frontend fix.

### 🟡 Medium

8. **No initials → profile mapping in the live hi-score flow.**
   When `.hi` records "GGA," the leaderboard shows "GGA." `InitialsMappingService` ([sam_enhanced.py:82](backend/services/scorekeeper/sam_enhanced.py:82)) exists but isn't called from [hiscore_watcher.py](backend/services/hiscore_watcher.py). Wire it in `_refresh_scores_jsonl` so the leaderboard shows "Greg" not "GGA."

9. **[mame_hiscore_parser.py](backend/services/mame_hiscore_parser.py) (430 LoC) is dead.**
   The watcher uses [hi2txt_parser.py](backend/services/hi2txt_parser.py) exclusively. mame_hiscore_parser was meant as a fallback but is never called. Either wire it as a real fallback (when hi2txt.exe is missing) or delete it.

10. **[PERFORMANCE_ANALYSIS.md](backend/services/scorekeeper/PERFORMANCE_ANALYSIS.md) is current-looking but stale.**
    Reads as if it's documenting current architecture; actually documents an aspirational refactor that didn't land. Rename to `_ABANDONED_OPTIMIZATION_PROPOSAL.md` or finish the work.

11. **Sam Gem is shallow vs LoRa Gem.**
    LoRa has full tool-loop, system prompt, fast path, shader handler — Sam has identity + dedup. Sam's AI is a single-shot Gemini chat (12-turn history cap, no tools). This is fine for a Q&A persona but means Sam **cannot act** (e.g., can't actually advance a bracket via chat — the user has to use the bracket UI). Decide if this is permanent or a future gap.

12. **Broadcast endpoint has no rate limit.**
    `POST /api/scorekeeper/broadcast` accepts arbitrary events and floods all connected WebSocket clients. No throttle on the HTTP side. Cabinet-local, so low real risk, but should have a token-bucket guard.

13. **No deduplication of Vision-extracted scores.**
    `vision_score_service.py` keeps top 10 by score; can capture the same end-of-game screen twice if the game-exit timing races. Add timestamp-based dedup.

14. **Tournament list in `scorekeeperClient.js` doesn't have a "live" filter.**
    `listTournaments({ status })` exists but the frontend's auto-resume on mount only filters by "most recent." When live tournaments work, customers will need to find an "in-progress" tournament to resume.

15. **Score-dedup TTL is 5 minutes and in-memory.**
    [aa-sam/dedup.js:19](gateway/gems/aa-sam/dedup.js:19) `HASH_TTL_MS = 5 * 60 * 1000`. Cache doesn't survive gateway restart. Supabase fallback prevents persistent duplicates within the same record, but cabinet reboot could allow re-scoring. Document or persist.

### 🟢 Low

16. **CSS file is 2,234 lines.** Large but cohesive (single design system for Sam's neon look). Consider co-located modules per extracted sub-component.

17. **Polling intervals are hardcoded** (leaderboard 10s, game context 2s, MAME status 10s, live score 2.5s, match watcher 2s, hi-score watcher 5s). Move to env vars for cabinets that want tuning.

18. **Chat messages accumulate without pagination.** Long Sam sessions grow the in-memory array. Add a 50-message cap or pagination.

19. **No WebSocket auto-reconnect on unexpected disconnect** in the frontend. Falls back to polling but with added latency.

20. **No round-robin / Swiss / double-elim brackets** (already noted, deferred).

---

## Monolith Alert

### [scorekeeper.py](backend/routers/scorekeeper.py) — 4,539 lines / 165 KB

**Verdict: partially justified, splits cleaner than LaunchBox's monolith.**

| Concern | Endpoints | Approx Lines | Split Target |
|---------|----------:|--------------|--------------|
| Score reading / leaderboard views | 6 | 1773-3218 | `scorekeeper_leaderboard.py` (~500 lines) |
| Score submission + coverage + review | 6 | 1831-2030 | Keep in main |
| Tournament CRUD + report | 9 | 2030-2568 | `scorekeeper_tournament.py` (~450 lines) |
| Player session + tendency tracking | 6 | 3218-3496 | Already overlaps `player_tendencies.py`; review |
| Sam admin (initials/households/hidden) | 8 | 3562-3930 | `scorekeeper_sam_admin.py` (~300 lines) |
| Stats / champions | 4 | 3964-4190 | Fold into leaderboard split |
| Legacy / MAME compat | 3 | 4190-4429 | Keep in main with `# COMPAT:` markers |
| Restore / undo / backup | 2 | 1630-1679 | Keep in main |

**Suggested split order**: `sam_admin.py` (cleanest seam) → `tournament.py` (separate domain) → `leaderboard.py` (read-heavy). After three extractions, main shrinks to ~1,500 lines.

### Other monoliths in the Sam subsystem
| File | Lines | Recommendation |
|------|------:|----------------|
| [ScoreKeeperPanel.jsx](frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx) | ~2,600 | Extract 4 components: HighScoreLeaderboard, TournamentSetup, BracketView, SamChatSidebar |
| [scorekeeper.css](frontend/src/panels/scorekeeper/scorekeeper.css) | 2,234 | Co-locate CSS per extracted component |
| [service.py](backend/services/scorekeeper/service.py) | 1,359 | Cohesive (TournamentService + seeding) — leave alone for now |
| [hiscore_watcher.py](backend/services/hiscore_watcher.py) | 789 | Cohesive (polling loop + parse + broadcast + announce) — leave alone |
| [service_optimized.py](backend/services/scorekeeper/service_optimized.py) | 766 | **Delete or merge** (see Dead Code below) |

---

## Dead Code Inventory

| File | What | Recommendation |
|------|------|----------------|
| [backend/services/scorekeeper/service_optimized.py](backend/services/scorekeeper/service_optimized.py) | 766 LoC / 27 KB. Duplicate `TournamentService` from a never-landed optimization plan. Zero imports anywhere. | **Delete** unless someone signs up to land the perf work this quarter. |
| [backend/services/mame_hiscore_parser.py](backend/services/mame_hiscore_parser.py) | 430 LoC legacy binary parser. Never called in production (watcher uses hi2txt exclusively). 9 hardcoded game decoders. | Wire as `if hi2txt.exe is missing` fallback, or delete. |
| [backend/services/scorekeeper/PERFORMANCE_ANALYSIS.md](backend/services/scorekeeper/PERFORMANCE_ANALYSIS.md) | 19 KB design doc for never-landed perf work; reads as current but is aspirational | Rename to `_ABANDONED_OPTIMIZATION_PROPOSAL.md` or finish the work |
| [frontend/src/panels/scorekeeper/LiveScoreWidget.jsx](frontend/src/panels/scorekeeper/LiveScoreWidget.jsx) lower section | Some scaffolded "stale" / "idle" states that never trigger because `getLiveScore` returns either live data or null | Verify all states reachable; trim unreachable branches |
| stitch-style design mockups | None found in scorekeeper dir (LaunchBox audit noted those there only) | N/A |
| [backend/services/scorekeeper/__init__.py](backend/services/scorekeeper/__init__.py) docstring | Lists 3 files (models, service, persistence) when 5 are active (also score_write_contract, sam_enhanced) | Update doc and `__all__` |

---

## Quick Wins (< 30 min each)

1. **Delete [service_optimized.py](backend/services/scorekeeper/service_optimized.py).** Zero imports; 766 lines of confusion. If you keep `PERFORMANCE_ANALYSIS.md`, rename it `_ABANDONED_OPTIMIZATION_PROPOSAL.md` so the next dev knows it's aspirational, not current.

2. **Add `sam` to Dewey's PANEL_TARGET_MAP.** One-line frontend change. Makes "Who has the high score on Galaga?" routable.

3. **Wire `InitialsMappingService` into [hiscore_watcher.py:_refresh_scores_jsonl](backend/services/hiscore_watcher.py:258).** ~10 LoC. Turns "GGA" into "Greg" in the leaderboard. The service exists; it just isn't called.

4. **Add `sam_enhanced` to [__init__.py](backend/services/scorekeeper/__init__.py)'s public exports + switch the 25 lazy imports in [scorekeeper.py](backend/routers/scorekeeper.py) to top-of-file.** Discoverability fix. ~15 min.

5. **Add `require_scope(request, "tournament_admin")`** to the four tournament-report endpoints. Two-line additions per endpoint.

6. **Add a `track_consent` field** to session tracking (same posture flag flagged in Dewey + LoRa audits). Default `true`; the flag's existence is the win.

7. **Cap chat message history** at 50 in [ScoreKeeperPanel.jsx](frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx). Prevent unbounded memory on long sessions.

8. **Move polling intervals to env-driven config** (5 intervals across watcher + frontend). Single `state/scorekeeper/intervals.json` or env-prefixed vars.

---

## Hardcoded Values

| File | Line | Value | Should Be |
|------|------|-------|-----------|
| [scorekeeper.py](backend/routers/scorekeeper.py) | 86 | `GATEWAY_BROADCAST_URL = "http://localhost:8787/api/scorekeeper/broadcast"` | OK for cabinet-local; env-overridable would be cleaner |
| [hiscore_watcher.py](backend/services/hiscore_watcher.py) | 87-92 | Hardcoded list of 4 watched directories | Move to `data/hiscore_watch_paths.json` |
| [hiscore_watcher.py](backend/services/hiscore_watcher.py) | 101 | `poll_interval = 5` | Env: `AA_HISCORE_POLL_INTERVAL_SEC` |
| [match_watcher.py](backend/services/match_watcher.py) | — | `poll_interval = 2` | Env: `AA_MATCH_POLL_INTERVAL_SEC` |
| [vision_score_service.py](backend/services/vision_score_service.py) | — | `gemini-2.0-flash-exp` model id | OK; already env-overridable via `GEMINI_VISION_MODEL` |
| [sam_service.py](backend/services/sam_service.py) | 63 | `MAX_HISTORY = 12` | Env: `AA_SAM_HISTORY_TURNS` |
| [sam_service.py](backend/services/sam_service.py) | 148-149 | `temperature=0.7, max_tokens=1024` | OK as defaults; document |
| [ScoreKeeperPanel.jsx](frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx) | 44-57 | `ROUND_KEY_MAP` only supports 4/8/16/32 players | Generate dynamically from `playerCount` |
| [aa-sam/dedup.js](gateway/gems/aa-sam/dedup.js) | 19 | `HASH_TTL_MS = 5 * 60 * 1000` | Env-overridable |
| [scorekeeper.css](frontend/src/panels/scorekeeper/scorekeeper.css) | — | `--sam-primary: #0dccf2`, `--sam-secondary: #ff4d00` | OK |
| [score_announcer.py](backend/services/score_announcer.py) | — | Sam's ElevenLabs voice id | Should match backend `.env`; verify against ttsClient.js mismatch flagged in Dewey audit |

**Critically: no `A:\`, `C:\Users`, IP addresses (other than localhost), MAC addresses, or API keys in shipping Sam code.** All file paths derive from `AA_DRIVE_ROOT`. Sam passes the duplication-viability bar.

---

## Endpoint Summary

| Layer | Path | Method | Notes |
|-------|------|--------|-------|
| backend | `/api/local/scorekeeper/leaderboard` | GET | Multi-game leaderboard |
| backend | `/api/local/scorekeeper/by-game` | GET | Per-game scores |
| backend | `/api/local/scorekeeper/submit/{preview,apply}` | POST | Score submission |
| backend | `/api/local/scorekeeper/tournaments/{create,report}/{preview,apply}` | POST | Tournament CRUD |
| backend | `/api/local/scorekeeper/tournaments/{id}` | GET | Resume |
| backend | `/api/local/scorekeeper/sam/{initials,households,hidden,...}` | GET/POST | Sam admin (player identity) |
| backend | `/api/local/scorekeeper/restore` | POST | Backup/restore |
| backend | `/api/local/scorekeeper/coverage` | GET | % games tracked |
| backend | `/api/local/hiscore/*` | GET | Watcher direct reads + AI vision |
| backend | `/api/scores/*` | GET/POST/DELETE | MAME `.hi` reset/sync |
| backend | `/api/tournament/match/{set,clear,current,result}` | GET/POST/DELETE | MAME Lua plugin bridge |
| backend | `/api/local/sam/chat` | POST | Sam AI persona |
| gateway | `/api/scorekeeper/broadcast` | POST | HTTP → fanout to WebSocket clients |
| gateway | `/scorekeeper/ws` | WebSocket | Real-time events |
| gateway | `/api/launchbox/scores/{submit,by-game,leaderboard,events/launch-{start,end}}` | various | Identity-hydrated proxy |

---

## Verdict

Sam is the **third-most-developed panel in the codebase** after LoRa and Controller Wizard. The MAME hi-score pipeline genuinely works — `.hi` change → hi2txt parse → JSON write → WebSocket broadcast → Gemini commentary → Sam TTS — and it's tested. The tournament CRUD with preview/apply is solid and consistent with other panels. The score is held down by three things: (1) **live tournament mode is half-built and is the highest-value gap** (~50 hours to MVP, ~88 hours to fully shippable per the estimation above); (2) **the three-service-file mystery** finally got an answer, but `service_optimized.py` should be deleted and `sam_enhanced.py` should be promoted to top-level exports; (3) **Sam is missing from Dewey's chip routing** — the single biggest "this contradicts the panel intent" finding.

Recommended next sprint: settle the three-file question (delete `service_optimized.py`, promote `sam_enhanced.py`), wire Sam into Dewey's chips, plug `InitialsMappingService` into the hi-score path so the leaderboard shows real names, and then commit a focused 2-week sprint to land the Tier 1 live tournament work (the match-watcher→bracket bridge is the load-bearing piece). After that, Sam would be ~7.5/10 and the live tournament feature would be a real customer-facing demo.
