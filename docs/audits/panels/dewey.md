# Dewey Panel — Audit

**Date**: 2026-05-28
**Owner**: Dewey (customer-facing AI liaison)
**Auditor**: Claude Code (Opus 4.7, 1M context)
**Codebase Hash**: `effc880`

---

## Intent Alignment

Dewey's promise is a **three-part front door**: (1) customer presses F9 → Dewey overlay appears, (2) customer describes the problem in plain English → Dewey routes to the right specialist via chips, (3) trivia/news/knowledge-base/card system polish the experience. Reality:

- **Chip routing — delivered.** `POST /api/local/dewey/chat` ([dewey_chat.py:1780](backend/routers/dewey_chat.py)) returns a `target_gem` field, and [DeweyPanel.jsx](frontend/src/panels/dewey/DeweyPanel.jsx) maps it through `PANEL_TARGET_MAP` → renders an interactive chip → on click, opens a WebSocket handoff on `/ws/session` and transfers the conversation to the specialist panel. The five core specialists (Chuck, Wiz, LoRa, Blinky, Gunner) are all wired. **This is real, not theater.**

- **F9 → overlay — currently broken.** [HotkeyOverlay.jsx:16](frontend/src/components/HotkeyOverlay.jsx:16) carries an explicit `AA_HANDOFF_QUARANTINED — 2026-04-13` comment stating the component is **NOT mounted** in App.jsx or any active component. The backend half is alive (`/api/hotkey/ws`, `/api/hotkey/bootstrap-overlay` exist in [hotkey.py](backend/routers/hotkey.py)), and `hotkeyClient.js` is ready to consume the WebSocket stream — but no component listens. **The "front door" door is closed.** This is the single biggest gap between intent and reality.

- **Trivia — delivered with caveats.** Local DB ([triviaDatabase.json](frontend/src/panels/dewey/trivia/triviaDatabase.json), 90+ questions across 7 categories) drives the in-panel game. AI-generated trivia ([trivia_generator.py](backend/services/dewey/trivia_generator.py), 623 LoC) appends questions from headlines via Claude. The scheduler ([trivia_scheduler.py](backend/services/dewey/trivia_scheduler.py)) runs every 24h. **Caveat**: `/trivia/collection-questions` is an explicit stub at [dewey.py:406](backend/routers/dewey.py:406) — `note: "LaunchBox integration coming soon"`.

- **News — delivered.** [gaming_news.py](backend/routers/gaming_news.py) aggregates 7 hardcoded RSS sources (IGN, GameSpot, Polygon, PC Gamer, Kotaku, Eurogamer, Destructoid) with a 12-hour cache. [useNewsChat.js](frontend/src/panels/dewey/news/useNewsChat.js) wires the sidebar chat to `/api/local/dewey/chat` with TTS.

- **Card system — does not exist as advertised.** The audit prompt describes "visual demonstration cards (pictures of arcade cabinets, games, hardware) that appear when the user asks about something specific." [ContentDisplayManager.jsx](frontend/src/panels/launchbox/ContentDisplayManager.jsx) (the file the prompt pointed at) is **950 lines of path/RetroFE/marquee configuration UI** — not a card display engine. It has no card data model, no image trigger logic, and is mounted under `agent === 'launchbox' && action=import`, never under Dewey. The carousel inside DeweyPanel.jsx (`DeweyGalleryCarousel`, ~180 lines) is closer in spirit but only displays curated gallery items, not on-demand contextual demos.

- **Knowledge base — delivered, focused.** [rag_slicer.py](backend/services/rag_slicer.py) is a deterministic markdown section extractor with a clean persona → section mapping (dewey → `## ROUTING_VOCAB`, chuck → `## CONTROLLER_CONFIG`, etc.). No vector embedding index — and that's appropriate for the scope.

**Gap to "done"**: re-mount HotkeyOverlay (or build its replacement) and wire it to the backend's existing hotkey stream; build the actual card-trigger system (even a simple "if user mentions a known game, surface a card" pipeline); finish `/trivia/collection-questions`. Until F9 works, this isn't a customer-shippable front door yet.

---

## Scorecard

| Dimension | Score | Notes |
|-----------|:---:|-------|
| Structure | 7/10 | Clear sub-system separation (trivia/news/gallery); two monoliths (DeweyPanel 74 KB, dewey_chat 1,927 lines); F9 path half-wired |
| Readability | 7/10 | `PANEL_TARGET_MAP` is clean; chip routing traceable end-to-end; 14+ useState in DeweyPanel and heavy prop drilling weaken the score |
| Duplication Viability | 8/10 | No hardcoded `A:\` in shipping Dewey code; voice IDs hardcoded in frontend with a TODO; otherwise portable |
| Dead Code | 5/10 | HotkeyOverlay quarantined, audit-prompt phantom files (`useGunnerChat.js`, `controllerAI.js`), `/trivia/collection-questions` stub, 6 unimplemented Dewey client TODOs |
| Consistency | 7/10 | Endpoint naming clean (`/api/local/dewey/*`); chip pattern is reusable; chat infrastructure (SecureAIClient + SSE) matches other panels |
| Testability | 4/10 | RAG slicer + a couple chat prompt tests exist; no tests for trivia generator, scheduler, model_router, tendencies; chip-routing logic untested |
| Security | 5/10 | No path traversal in serving code; **medium prompt-injection risk** (raw headlines & user input fed to LLM); no Dewey endpoint authentication; tracking has no opt-out |
| Documentation | 5/10 | PANEL_TARGET_MAP is self-documenting; quarantine comment is excellent; F9 architecture, card system, and "how to add a new specialist chip" undocumented anywhere |
| **PANEL AVERAGE** | **6.0/10** | Strong routing core, broken front door, missing card system, undertested |

---

## File Inventory

### Frontend — Dewey Panel
| Path | Lines | Purpose |
|------|------:|---------|
| [DeweyPanel.jsx](frontend/src/panels/dewey/DeweyPanel.jsx) | 1,845 | Main panel — chat, chip dispatch, gallery carousel, trivia/news entry, SSE streaming, WS handoff |
| [DeweyPanel.css](frontend/src/panels/dewey/DeweyPanel.css) | 1,639 | Glass UI, carousel animation, chat bubbles, mic Knight Rider effect |

### Frontend — News
| Path | Lines | Purpose |
|------|------:|---------|
| [GamingNews.jsx](frontend/src/panels/dewey/news/GamingNews.jsx) | 346 | Headlines display, trending, search, chat-sidebar toggle |
| [NewsChatSidebar.jsx](frontend/src/panels/dewey/news/NewsChatSidebar.jsx) | 68 | Fixed sidebar chat window |
| [useNewsChat.js](frontend/src/panels/dewey/news/useNewsChat.js) | 282 | Chat state + TTS + Web Speech + SSE stream parsing |

### Frontend — Trivia
| Path | Lines | Purpose |
|------|------:|---------|
| [TriviaExperience.jsx](frontend/src/panels/dewey/trivia/TriviaExperience.jsx) | 250 | Category → Difficulty → Questions → Results state machine |
| [CategorySelector.jsx](frontend/src/panels/dewey/trivia/CategorySelector.jsx) | 101 | 7 categories + collection/mixed; last-played badge |
| [DifficultySelector.jsx](frontend/src/panels/dewey/trivia/DifficultySelector.jsx) | 110 | Easy/Medium/Hard timers + multipliers |
| [QuestionScreen.jsx](frontend/src/panels/dewey/trivia/QuestionScreen.jsx) | 360 | Narration, timer, streak tracking, Dewey reactions |
| [ResultsScreen.jsx](frontend/src/panels/dewey/trivia/ResultsScreen.jsx) | 179 | Performance rating, badges, lifetime stats |
| [triviaDatabase.json](frontend/src/panels/dewey/trivia/triviaDatabase.json) | 2,566 (JSON) | 90+ questions; schema `{id, category[], difficulty, question, choices[4], correct_index, metadata{year, creator, game}}` |

### Frontend — Hotkey / Overlay
| Path | Lines | Purpose |
|------|------:|---------|
| [HotkeyOverlay.jsx](frontend/src/components/HotkeyOverlay.jsx) | 256 | **QUARANTINED** — pause-menu reference impl, not mounted |
| [HotkeyOverlay.css](frontend/src/components/HotkeyOverlay.css) | 141 | Overlay styling |
| [hotkeyClient.js](frontend/src/services/hotkeyClient.js) | 74 | WebSocket consumer for `/ws/hotkey`; auto-reconnect; **no active subscriber in app** |

### Frontend — Shared Services / Hooks
| Path | Lines | Purpose |
|------|------:|---------|
| [deweyClient.js](frontend/src/services/deweyClient.js) | 171 | Trivia API client; 6 unimplemented TODO stubs ("Session 2") |
| [deweySearchClient.js](frontend/src/services/deweySearchClient.js) | 31 | `searchArcadeLore()` POST `/api/local/dewey/search` |
| [newsClient.js](frontend/src/services/newsClient.js) | 100 | Headlines + trending |
| [ttsClient.js](frontend/src/services/ttsClient.js) | 625 | ElevenLabs + browser fallback; per-persona voice profiles; **TODO on Dewey voice ID** |
| [useGemSpeech.js](frontend/src/hooks/useGemSpeech.js) | 329 | Microphone STT via `/ws/audio`; VAD auto-stop; Dewey-exclusive |
| `useGunnerChat.js` | — | **DOES NOT EXIST** — audit prompt referenced phantom file |

### Frontend — Content / Routing
| Path | Lines | Purpose |
|------|------:|---------|
| [ContentDisplayManager.jsx](frontend/src/panels/launchbox/ContentDisplayManager.jsx) | 950 | LaunchBox path / RetroFE / marquee config UI — **NOT a card system** |
| [Assistants.jsx](frontend/src/components/Assistants.jsx) | 345 | Agent → panel router (lazy-loads DeweyPanel at `agent==='dewey'`) |

### Gateway
| Path | Purpose |
|------|---------|
| [gateway/routes/deweySearch.js](gateway/routes/deweySearch.js) | Legacy Wikipedia lore + image search (comment notes live Dewey now uses FastAPI) |
| [gateway/routes/deweyResolve.js](gateway/routes/deweyResolve.js) | Media URL resolver (LaunchBox + web fallback) |
| [gateway/security/whitelist.js](gateway/security/whitelist.js) | Dewey can edit `.ini` files under MAME / Arcade Assistant / configs (regex-gated) |

### Backend Routers
| Path | Lines | Purpose |
|------|------:|---------|
| [dewey.py](backend/routers/dewey.py) | 821 | Profiles, trivia DB, trivia scheduler, handoff |
| [dewey_chat.py](backend/routers/dewey_chat.py) | 1,927 | `/chat`, `/search`, `/interpret`, `/trivia/collection`; chip-routing classifier |
| [content_manager.py](backend/routers/content_manager.py) | 1,236 | LaunchBox/RetroFE/marquee config (not card serving) |
| [gaming_news.py](backend/routers/gaming_news.py) | 419 | 7-feed RSS aggregator, 12 h cache |
| [hotkey.py](backend/routers/hotkey.py) | 228 | `/api/hotkey/ws`, `/health`, `/trigger`, `/bootstrap-overlay` |
| [tendencies.py](backend/routers/tendencies.py) | 290 | Profile preference + game-launch tracking |

### Backend Services
| Path | Lines | Purpose |
|------|------:|---------|
| [services/dewey/service.py](backend/services/dewey/service.py) | 269 | Profile CRUD (Supabase + local fallback) |
| [services/dewey/trivia_generator.py](backend/services/dewey/trivia_generator.py) | 623 | AI + pattern-based trivia generation |
| [services/dewey/trivia_scheduler.py](backend/services/dewey/trivia_scheduler.py) | 344 | 24h background refresh + fleet telemetry |
| [services/rag_slicer.py](backend/services/rag_slicer.py) | 221 | Persona → markdown section extraction |
| [services/model_router.py](backend/services/model_router.py) | 485 | Haiku/Sonnet/Opus tier classifier + budget guard |
| [services/drive_a_ai_client.py](backend/services/drive_a_ai_client.py) | 539 | Multi-LLM proxy via Supabase Edge Functions |
| [services/player_tendencies.py](backend/services/player_tendencies.py) | 475 | Legacy session tracking |
| [services/tendency_service.py](backend/services/tendency_service.py) | 481 | V2 unified per-profile preferences |

---

## Intent Gaps

| Promised | Reality | Status |
|----------|---------|--------|
| F9 from LaunchBox → Dewey overlay | HotkeyOverlay quarantined ([HotkeyOverlay.jsx:14-19](frontend/src/components/HotkeyOverlay.jsx:14)); backend WS + bootstrap endpoints exist but nothing consumes them | 🔴 **Broken** |
| Customer says "joystick" → routed to Chuck | `target_gem` field in `/chat` response → chip → WS handoff to `/ws/session` ([DeweyPanel.jsx:1562](frontend/src/panels/dewey/DeweyPanel.jsx)) | 🟢 **Works** |
| All five specialists reachable via chips | PANEL_TARGET_MAP covers chuck, wiz, gunner, blinky, lora, voice. Doc not in the map | 🟡 **5 of 6** |
| Visual demonstration cards on demand | Gallery carousel exists; no contextual "card when user mentions X" pipeline; ContentDisplayManager is unrelated config UI | 🟡 **Carousel ≠ card system** |
| Trivia from your own LaunchBox collection | `/trivia/collection-questions` returns empty with `note: "coming soon"` ([dewey.py:406-425](backend/routers/dewey.py:406)) | 🔴 **Stub** |
| Knowledge base lookups | `rag_slicer` reads per-persona markdown sections from `state/knowledge_base/`; clean and deterministic | 🟢 **Works** |
| Dewey is polished/customer-ready | 14+ useState in main panel + heavy prop drilling + 6 TODO stubs + hardcoded voice ID with verification TODO + broken F9 | 🟡 **Pre-V1** |

---

## Issues Found (Ranked by Severity)

### 🔴 High

1. **[HotkeyOverlay.jsx:14-19](frontend/src/components/HotkeyOverlay.jsx:14) — F9 entry point is quarantined.**
   Comment: `AA_HANDOFF_QUARANTINED — 2026-04-13. HotkeyOverlay is NOT mounted in App.jsx or any active component.` The backend (`/api/hotkey/ws`, `/api/hotkey/bootstrap-overlay` at [hotkey.py](backend/routers/hotkey.py)) is alive and waiting. The frontend `hotkeyClient` is wired to consume `/ws/hotkey` — but nothing subscribes. **This breaks the headline promise of the panel.** Decision needed: re-mount, replace, or formally deprecate.

2. **Card system does not exist.**
   The audit prompt directed me to [ContentDisplayManager.jsx](frontend/src/panels/launchbox/ContentDisplayManager.jsx) (42 KB). That file is 950 lines of LaunchBox path / RetroFE collection / marquee config UI — no "card" abstraction, no image trigger logic, no integration with Dewey. The closest thing in Dewey is `DeweyGalleryCarousel`, which auto-rotates curated items, not contextual demos. Either build the contextual card pipeline or stop promising it.

3. **Comprehensive user-behavior tracking with no opt-out.**
   [tendency_service.py](backend/services/tendency_service.py) tracks every game launch (title, platform, genre, played_at, duration_minutes, score), aggregates stats (total_play_time, peak_play_time, most_active_day), and writes an AI summary line for LLM prompt injection. `kid_mode` exists but doesn't disable logging. Data stays local (good), but customer-facing software with no opt-out flag is a posture issue if this ever surfaces in a privacy review.

4. **Prompt-injection risk in trivia generation.**
   [trivia_generator.py:114-128, 445-539](backend/services/dewey/trivia_generator.py:114) — raw RSS headlines are concatenated into LLM prompts without sanitization, and the AI-returned JSON is normalized but not fact-checked before being persisted to `state/dewey/generated_trivia.json`. A malicious or malformed headline could inject content into the trivia DB. Compounding this: [DeweyPanel.jsx:331](frontend/src/panels/dewey/DeweyPanel.jsx:331)'s chat call also forwards raw user input to the LLM. Combined attack surface is medium.

5. **`/api/local/dewey/*` endpoints are unauthenticated.**
   All 18 Dewey-prefixed endpoints (profiles, trivia, handoff, chat, search) skip the `require_scope` pattern used by Controller Wizard. Expected for a local assistant on a personal machine, but document this assumption — and revisit if Dewey ever becomes reachable outside the cabinet's local loopback.

### 🟡 Medium

6. **[ttsClient.js:585-588](frontend/src/services/ttsClient.js:585) — Dewey voice ID TODO.**
   Frontend hardcodes `'t0A4EWIngExKpUqW6AWI'` and overrides whatever `DEWEY_VOICE_ID` env var the backend uses. Author flagged: "current value may not match original assigned voice ... Restore original assigned ID before V1 release." Customer's first AI interaction shouldn't have a voice-ID question mark.

7. **[dewey.py:406-425](backend/routers/dewey.py:406) — `/trivia/collection-questions` is a labeled stub.**
   Returns empty list with `"note": "LaunchBox integration coming soon"`. Frontend [CategorySelector.jsx](frontend/src/panels/dewey/trivia/CategorySelector.jsx) shows a "collection" category. If a customer picks it, they get nothing. Either hide the category until the endpoint works, or finish the integration.

8. **No tests for chip-routing or trivia generation.**
   The load-bearing classifier in [dewey_chat.py:1780+](backend/routers/dewey_chat.py:1780) and the AI prompt pipeline in [trivia_generator.py](backend/services/dewey/trivia_generator.py) have zero coverage. Existing test files: `test_rag_slicer.py`, `test_dewey_historian_prompt.py`, `test_dewey_media_intent.py` — none cover the routing decision or the trivia generation correctness.

9. **[trivia_generator.py:412-414](backend/services/dewey/trivia_generator.py:412) — hardcoded decoy answers.**
   `["Elden Ring", "Zelda", "Final Fantasy XVI", "Cyberpunk 2077", ...]`. Pattern-based fallback questions will recycle the same wrong-answer list across many questions. Quality issue, not a bug.

10. **`DeweyPanel.jsx` is 1,845 lines / 74 KB.**
    Holds chat, gallery carousel, trivia entry, news entry, tech briefing entry, 14+ useState hooks, the chip click handler, and the WS handoff listener. Carousel + handoff are good extraction candidates.

11. **`dewey_chat.py` is 1,927 lines.**
    Routing classifier, search, interpret, trivia-collection, chat all in one router. Worth extracting `_build_news_context`, `_build_interpretation_messages`, etc. into a `dewey_classifier_service.py`.

12. **6 unimplemented TODO stubs in [deweyClient.js](frontend/src/services/deweyClient.js:119).**
    Screenshot mode, sound mode, versus mode, badges, daily challenges, leaderboard — all return `{ status: 'not_implemented' }`. Marked "Session 2." Either delete or implement.

13. **Doc specialist is missing from the chip map.**
    PANEL_TARGET_MAP covers chuck, wiz, gunner, blinky, lora, voice. The audit prompt says system problems should route to Doc — Doc isn't in the map. Either add it or document why Doc is reachable only via a different path.

### 🟢 Low

14. **[apiHelpers/apiHelpers parity]** — like Controller Wizard's `apiHelpers.js`, Dewey's frontend silently falls back to localhost in some service calls. Footgun under Electron `file://`.

15. **TTS duplicate suppression of 7 seconds** ([ttsClient.js:11, 128-135](frontend/src/services/ttsClient.js:11)) — if Dewey repeats a clarifying question within 7 s the user won't hear it again. Probably intentional; worth confirming.

16. **News sources hardcoded** ([gaming_news.py:19-48](backend/routers/gaming_news.py:19)) — 7 RSS feeds baked into source. Move to a config file so customers can add their own without a code change.

17. **trivia_scheduler interval hardcoded fallback of 24 h** ([trivia_scheduler.py](backend/services/dewey/trivia_scheduler.py)) is fine; env-var override exists. No issue, noting for completeness.

---

## Monolith Alert

| File | Size | Why | Recommended Split |
|------|-----:|-----|-------------------|
| [DeweyPanel.jsx](frontend/src/panels/dewey/DeweyPanel.jsx) | 1,845 lines / 74 KB | Chat + gallery + trivia entry + news entry + tech briefing + chip dispatch + WS handoff all in one component | Extract `DeweyGalleryCarousel.jsx` (already lives inline), `DeweyChipDispatcher.jsx`, `DeweyHandoffListener.jsx`. Aim for sub-components at <500 lines each. |
| [dewey_chat.py](backend/routers/dewey_chat.py) | 1,927 lines | Chat + classifier + search + interpret + trivia collection in one router | Extract `dewey_classifier_service.py` (target_gem logic), `dewey_search_service.py` (search/interpret), keep router as thin HTTP layer |
| [content_manager.py](backend/routers/content_manager.py) | 1,236 lines | LaunchBox paths + RetroFE collections + marquee config in one router (not really "Dewey" code despite the audit prompt's framing) | Split into `paths_router.py`, `retrofe_router.py`, `marquee_router.py`. Note: this file is shared infrastructure, not Dewey-owned — flag for the master audit |
| [ttsClient.js](frontend/src/services/ttsClient.js) | 625 lines | ElevenLabs + browser fallback + per-persona profiles + speaking-mode signal + filler trimming + duplicate suppression | Extract `voiceProfiles.js`, keep transport in `ttsClient.js` |

---

## Dead Code Inventory

| File | What | Recommendation |
|------|------|----------------|
| [HotkeyOverlay.jsx](frontend/src/components/HotkeyOverlay.jsx) | Quarantined component, no mount sites | Either re-mount (and own the consequences) or delete + remove `hotkeyClient.js` |
| `frontend/src/hooks/useGunnerChat.js` | **Does not exist** — audit prompt referenced phantom file | Update prompt/docs to remove |
| `frontend/src/services/controllerAI.js` | **Does not exist** — same | Update prompt/docs |
| [deweyClient.js:119-170](frontend/src/services/deweyClient.js:119) | 6 unimplemented TODO stubs ("Session 2") | Delete or implement |
| [dewey.py:406-425](backend/routers/dewey.py:406) | `/trivia/collection-questions` returns empty stub | Finish LaunchBox integration or remove the endpoint + frontend "collection" category |
| [gateway/routes/deweySearch.js](gateway/routes/deweySearch.js) | Author comment: "Legacy compatibility route. The live Dewey panel now uses FastAPI" | Confirm no consumer; archive |
| [services/player_tendencies.py](backend/services/player_tendencies.py) | Legacy V1 alongside V2 [tendency_service.py](backend/services/tendency_service.py) — 956 LoC of overlap | Pick V2, migrate any callers off V1, delete V1 |

---

## Quick Wins (< 30 min each)

1. **Decide on HotkeyOverlay.** If keeping: mount it. If killing: delete the file + `hotkeyClient.js`. The current limbo is the most expensive line item.

2. **Hide the "Collection" trivia category** until `/trivia/collection-questions` works ([dewey.py:406](backend/routers/dewey.py:406)). Single conditional in [CategorySelector.jsx](frontend/src/panels/dewey/trivia/CategorySelector.jsx).

3. **Verify and pin the Dewey voice ID.** Resolve the [ttsClient.js:585-588](frontend/src/services/ttsClient.js:585) TODO before V1 — Dewey's voice is the customer's first impression.

4. **Add `doc` to PANEL_TARGET_MAP.** System-problem chip is missing. One-line addition.

5. **Delete the 6 unimplemented TODOs in [deweyClient.js](frontend/src/services/deweyClient.js)** or convert to issues. Shipping stub methods to customers reads poorly.

6. **Replace audit-prompt phantom file refs** (`useGunnerChat.js`, `controllerAI.js`) in internal docs so future audits don't chase ghosts.

7. **Add a `track_consent: bool` field to ProfileData** in [services/dewey/service.py](backend/services/dewey/service.py). Default `true` is fine, but the flag's existence is the posture fix.

8. **Update gateway whitelist comment in [deweySearch.js:11](gateway/routes/deweySearch.js:11)** with a removal date. If "legacy compatibility" lasts forever it isn't legacy.

---

## Hardcoded Values

| File | Line | Value | Should Be |
|------|------|-------|-----------|
| [ttsClient.js](frontend/src/services/ttsClient.js) | 584-591 | `voice_id: 't0A4EWIngExKpUqW6AWI'` for Dewey | Match backend `DEWEY_VOICE_ID` env or remove frontend override |
| [ttsClient.js](frontend/src/services/ttsClient.js) | 568 | `voice_id: 'EXAVITQu4vr4xnSDxMaL'` for LoRa | Acceptable (comment explains it's a regression guard); move to a `voiceProfiles.js` constants file |
| [useNewsChat.js](frontend/src/panels/dewey/news/useNewsChat.js) | 88 | Same Dewey voice ID re-pasted | Import from `ttsClient.js` constants instead of duplicating |
| [gaming_news.py](backend/routers/gaming_news.py) | 19-48 | 7 RSS feed URLs | `data/news_sources.json` so they're editable without code change |
| [model_router.py](backend/services/model_router.py) | 52, 60, 68 | `claude-3-5-haiku-20241022` etc. model IDs | OK (already overridable via `panel_config`); ensure env override path is documented |
| [trivia_generator.py](backend/services/dewey/trivia_generator.py) | 412-414 | Decoy answers `["Elden Ring", "Zelda", ...]` | Move to `data/trivia_decoys.json` for non-code edits |
| [trivia_generator.py](backend/services/dewey/trivia_generator.py) | 33, 36 | `TRIVIA_EXPIRY_DAYS=30`, `MAX_GENERATED_QUESTIONS=100` | Acceptable constants but document in README |
| [drive_a_ai_client.py](backend/services/drive_a_ai_client.py) | 454, 457 | ElevenLabs `voice_id="EXAVITQu4vr4xnSDxMaL"`, `model_id="eleven_monolingual_v1"` defaults | Move to shared constants; acceptable as defaults |

**Critically: no `A:\` paths, no `C:\Users` paths, no IP addresses, no MAC addresses, no API keys or secrets in any of the Dewey shipping code.** Path roots are all derived from `AA_DRIVE_ROOT`. Dewey passes the duplication-viability bar.

---

## Endpoint Summary

| Router | Path | Method | Notes |
|--------|------|--------|-------|
| dewey_chat | `/api/local/dewey/chat` | POST | **Main routing endpoint** — returns `target_gem` for chip dispatch |
| dewey_chat | `/api/local/dewey/search` | POST | Lore/Wikipedia search |
| dewey_chat | `/api/local/dewey/interpret` | POST | Intent classification helper |
| dewey_chat | `/api/local/dewey/trivia/collection` | POST | Game-collection trivia (works) |
| dewey | `/api/local/dewey/profiles/{user_id}` | GET/PUT | Profile CRUD |
| dewey | `/api/local/dewey/profiles` | POST | Create (rate-limited 5/60s) |
| dewey | `/api/local/dewey/trivia/questions` | GET | Static DB |
| dewey | `/api/local/dewey/trivia/collection-questions` | GET | **Stub** ([line 406](backend/routers/dewey.py:406)) |
| dewey | `/api/local/dewey/trivia/save-stats` | POST | Session save |
| dewey | `/api/local/dewey/trivia/generate{,-ai}` | POST | Headline-driven generation |
| dewey | `/api/local/dewey/trivia/scheduler/{status,run,configure,start,stop}` | GET/POST | Background scheduler control |
| dewey | `/api/local/dewey/handoff{,/{target}}` | POST/GET | Specialist routing context |
| gaming_news | `/headlines, /sources, /trending, /refresh, /stats` | GET/POST | 7 RSS feeds, 12 h cache |
| hotkey | `/api/hotkey/ws` | WS | F9 event broadcast (waiting for a consumer) |
| hotkey | `/api/hotkey/{health,trigger,bootstrap-overlay}` | GET/POST | Diagnostic + overlay launch (Windows only) |
| tendencies | `/api/local/tendencies/profile/{profile_id}/{...}` | GET/PUT/POST/DELETE | Profile preferences + game-launch tracking |
| content_manager | `/api/content/paths, /api/content/retrofe/{...}, /api/content/marquee/{...}` | various | Not Dewey-specific despite the audit prompt's framing |

---

## Verdict

The chip-routing core is the most polished customer-facing feature in the whole codebase audited so far — it works, it's traceable, and `target_gem` → chip → WebSocket handoff is a reusable pattern other AI panels could copy. But the headline customer-facing promise ("press F9 from anywhere in LaunchBox to summon Dewey") is currently a quarantined component, the "card system" doesn't exist, behavior tracking has no opt-out, and the trivia "from your own collection" path is a stub. **6.0/10**: strong skeleton, real customer-facing gaps. Until F9 works end-to-end, Dewey is a great in-app chat panel — not a front door.

Recommended next sprint: resolve the HotkeyOverlay quarantine (mount or delete), pin and verify Dewey's voice ID, hide the "Collection" trivia category until the LaunchBox integration ships, add `doc` to the chip map, add a `track_consent` flag to ProfileData, and write at least one test for the `target_gem` classifier in `dewey_chat.py`.
