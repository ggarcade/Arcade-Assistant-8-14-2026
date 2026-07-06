# Dewey V1 Panel And Persona Plan

Date: 2026-05-27

## Bottom Line

Dewey is already the closest thing Arcade Assistant has to a fleet concierge. The panel exists, the chat path streams responses, media resolution works through a deterministic LaunchBox/Dewey artwork resolver, trivia mode exists, gaming news exists, Vicky can forward transcripts, and Dewey already creates handoff chips that open specialist panels with context.

The V1 problem is not "build Dewey." The V1 problem is to tighten Dewey's lane:

- Dewey should be the arcade historian, recommendation guide, trivia host, news guide, and handoff concierge.
- Dewey should not become the hidden owner of every other Gem's action surface.
- Dewey should route technical work deterministically to the right specialist.
- Dewey should package handoff context cleanly.
- Dewey should read the active Arcade Assistant profile, but Vicky should remain the identity source of truth.
- Dewey should not launch games, edit configs, write scores, repair systems, calibrate hardware, or claim live cabinet facts unless the supplied context proves them.

## V1 Scope Decision

Dewey V1 owns conversation-level game knowledge and routing.

In scope for Dewey V1:

- Arcade and gaming history answers.
- Cabinet, hardware-family, variant, and media-aware explanations.
- Game recommendations and "what should I play?" suggestions.
- Local artwork/media lookup for games and arcade hardware when the customer asks to see something.
- Gaming news view and news-aware answers when RSS context is available.
- Trivia mode, including static trivia and collection-based trivia.
- Profile-aware personalization as read context.
- Handoff chips to the correct specialist Gem.
- Lightweight handoff JSON and URL context so the receiving Gem does not restart intake.
- Overlay mode via the backslash/Electron sidecar path.

Out of scope for Dewey V1:

- Launching games directly.
- Editing LaunchBox XML or library metadata.
- Editing emulator, controller, LED, light-gun, score, profile, or system config files.
- Applying fixes in another Gem's lane.
- Writing active profile identity except through a clearly owned Vicky/profile path.
- Claiming a game exists in the library unless LaunchBox/Dewey resolver context confirms it.
- Claiming current game, score, service health, controller state, LED state, or microphone state without supplied live context.
- Multi-agent orchestration that actually executes actions across multiple panels in one Dewey turn.

## Current GUI Audit

Canonical frontend:

- `frontend/src/panels/dewey/DeweyPanel.jsx`
- `frontend/src/panels/dewey/DeweyPanel.css`
- `frontend/src/panels/dewey/deweyMediaUtils.js`
- `frontend/src/panels/dewey/trivia/TriviaExperience.jsx`
- `frontend/src/panels/dewey/trivia/CategorySelector.jsx`
- `frontend/src/panels/dewey/trivia/DifficultySelector.jsx`
- `frontend/src/panels/dewey/trivia/QuestionScreen.jsx`
- `frontend/src/panels/dewey/trivia/ResultsScreen.jsx`
- `frontend/src/panels/dewey/trivia/triviaDatabase.json`
- `frontend/src/panels/dewey/news/GamingNews.jsx`
- `frontend/src/panels/dewey/news/NewsChatSidebar.jsx`
- `frontend/src/services/deweyClient.js`
- `frontend/src/services/deweySearchClient.js`
- `frontend/src/services/deweyResolveClient.js`

The mounted panel currently promises:

- Dewey historian chat.
- Voice input through shared Gem speech handling.
- Dewey TTS with stop control.
- Active identity selector.
- Vicky transcript and session briefing intake over `/ws/session`.
- Streaming AI chat through `/api/local/dewey/chat`.
- Deterministic local media resolution through `/api/dewey/resolve`.
- Parallel lore search for richer arcade cards.
- A gallery carousel with local artwork and archive cards.
- Quick actions for Gaming News, Recommended, G&G Arcade, and Trivia.
- Trivia mode with category, difficulty, questions, and results.
- Collection trivia through LaunchBox sample generation.
- Gaming news mode with headlines, filters, trending, and Dewey news chat.
- Handoff chips when the backend emits `target_gem`.
- Overlay mode handoff expansion.

This is a full product surface, not just a chat box.

## Built Backend And Gateway Surface

Main backend routes:

- `backend/routers/dewey.py`, mounted at `/api/local/dewey`
- `backend/routers/dewey_chat.py`, mounted at `/api/local/dewey`
- `backend/routers/gaming_news.py`, mounted at `/api/local/news`

Important Dewey backend endpoints:

- `GET /api/local/dewey/profiles/{user_id}`
- `POST /api/local/dewey/profiles`
- `PUT /api/local/dewey/profiles/{user_id}`
- `GET /api/local/dewey/trivia/questions`
- `GET /api/local/dewey/trivia/collection-questions`
- `POST /api/local/dewey/trivia/collection`
- `GET /api/local/dewey/trivia/stats/{profile_id}`
- `POST /api/local/dewey/trivia/save-stats`
- `GET /api/local/dewey/trivia/fresh`
- `POST /api/local/dewey/trivia/generate`
- `POST /api/local/dewey/trivia/generate-ai`
- `GET /api/local/dewey/trivia/generation-stats`
- `GET /api/local/dewey/trivia/scheduler/status`
- `POST /api/local/dewey/trivia/scheduler/run`
- `POST /api/local/dewey/trivia/scheduler/configure`
- `POST /api/local/dewey/trivia/scheduler/start`
- `POST /api/local/dewey/trivia/scheduler/stop`
- `POST /api/local/dewey/handoff`
- `GET /api/local/dewey/handoff/{target}`
- `POST /api/local/dewey/interpret`
- `POST /api/local/dewey/search`
- `POST /api/local/dewey/chat`

Gateway pieces:

- `gateway/routes/deweyResolve.js`
- `gateway/routes/deweySearch.js`
- `gateway/services/launchboxIndex.js`
- `gateway/services/deweyWebImageFallback.js`

Prompt and knowledge:

- `prompts/dewey.prompt`
- `prompts/dewey_knowledge.md`

Tests found:

- `backend/tests/test_dewey_media_intent.py`
- `backend/tests/test_dewey_historian_prompt.py`

The strongest current architecture is the deterministic media resolver. Dewey does not have to rely on the model to invent image paths. The frontend calls the resolver in parallel with chat, and the resolver extracts a subject from LaunchBox/Dewey indexes before returning local media.

## Built Versus Needed Summary

| Panel promise | Built today | Needed for V1 |
| --- | --- | --- |
| Arcade historian chat | Prompt, knowledge file, streaming chat, active subject, variant context, hardware context, and grounding fallback exist. | Add deterministic mode/audience templates and keep hard word limits regression-tested. |
| Media lookup | Local image index, LaunchBox index resolver, hardware entity matching, controlled web fallback, and gallery UI exist. | Make "local vs web fallback vs not found" explicit and never promise a specific visual before resolution. |
| Handoff chips | Backend emits route tag, SSE returns `target_gem`, frontend builds chips, writes handoff JSON, opens target panel. | Expand routing to full current roster, validate targets in backend, and standardize payload shape. |
| Trivia | Static trivia, collection trivia, stats save, generated trivia, scheduler, and UI flow exist. | Protect write/generation endpoints with scope/audience rules and clean up older profile path. |
| Gaming news | News panel, RSS routes, cache, trending, and news context injection exist. | Keep news answers tied to fetched headlines; do not answer "latest" from stale model memory. |
| Profile awareness | `ProfileContext`, identity selector, primary profile write, and preference summary exist. | Vicky should own active actor; Dewey should read profile and route identity changes to Vicky unless explicitly confirmed. |
| Overlay mode | `?mode=overlay`, backslash sidecar notes, and expand-to-full-panel handoff exist. | Add acceptance tests for overlay handoff and transcript forwarding. |
| AI routing | Prompt can emit `[ROUTE: specialist_id]`; frontend allowlist creates one chip. | Replace prompt-only routing with deterministic trigger table and response templates. |

## Critical Architecture Findings

### 1. Dewey Already Has The Handoff Chip System

Dewey's current chip flow:

1. Prompt emits `[ROUTE: specialist_id]`.
2. `backend/routers/dewey_chat.py` strips the route tag and sends `target_gem` in the SSE done payload.
3. `DeweyPanel.jsx` maps `target_gem` through `PANEL_TARGET_MAP`.
4. The panel displays one chip.
5. Clicking the chip writes `/api/local/dewey/handoff`.
6. The panel opens `/assistants?agent={target}&context={summary}`.
7. Overlay mode expands to the full target panel.

That is the right V1 pattern. It should be hardened rather than replaced.

### 2. Dewey's Routing Roster Is Stale

Current prompt and knowledge deliberately do not route to ScoreKeeper Sam or Doc. They also use confusing language around "Control-a-Wizard" versus "Wiz."

The current fleet plan needs Dewey to route to:

- Vicky
- LoRa
- Chuck
- Wiz / Console Wizard
- Blinky
- Gunner
- Sam
- Doc

Dewey can still keep one-chip routing. The change is that the allowed target set should match the current nine-panel architecture.

### 3. Handoff Writes Need Backend Validation

`POST /api/local/dewey/handoff` writes:

```text
drive_root/handoff/{target}/handoff.json
```

The frontend only sends known targets, but the backend currently accepts `target` as an unconstrained string. V1 should add:

- `require_scope(request, "state")`
- target allowlist
- path traversal rejection
- normalized target IDs
- structured handoff payload schema
- recent-turn cap

This is a small write, but it is still a filesystem write.

### 4. Trivia Writes Need Scope And Profile Cleanup

Trivia stats save to:

```text
drive_root / "Arcade Assistant" / "profiles" / profile_id / "tendencies.json"
```

That is older than the newer `.aa/state/profile` and `ProfileContext` model. For V1, either:

- keep trivia stats in this path but sanitize `profile_id`, require state scope, and document it as Dewey trivia stats only, or
- migrate trivia stats under `.aa/state/profile` or `.aa/state/dewey`.

Do not let Dewey's trivia profile file become a second active-actor system.

### 5. Dewey Has Potentially Expensive Write/Generation Endpoints

The following should not be casual customer voice/chat actions:

- `POST /api/local/dewey/trivia/generate`
- `POST /api/local/dewey/trivia/generate-ai`
- `POST /api/local/dewey/trivia/scheduler/run`
- `POST /api/local/dewey/trivia/scheduler/configure`
- `POST /api/local/dewey/trivia/scheduler/start`
- `POST /api/local/dewey/trivia/scheduler/stop`
- Dewey profile create/update routes

These are master-prep/admin surfaces unless the UI is explicitly a trivia maintenance panel.

### 6. Dewey Is A Router, Not A Repair Bot

Dewey should not diagnose and fix controllers, LEDs, guns, scores, LaunchBox, voice, or system health directly. He can identify the likely owner and package context.

That matters because customers will naturally start with Dewey. The model must not try to be useful by giving config-edit instructions or promising another Gem's action.

## Persona Constitution

Recommended module:

```text
backend/services/dewey_constitution.py
```

Because live Dewey chat currently lives in FastAPI, start with a backend Python constitution and keep `DeweyPanel.jsx` as a consumer of the emitted structured fields.

The constitution should own:

- mode normalization: `chat`, `voice`, `overlay`
- session audience normalization: `master_prep`, `customer`
- route trigger table
- template resolver keyed by `{situation}.{mode}.{sessionAudience}`
- capability registry lookup
- handoff payload builder
- backend target allowlist
- response length checks
- media intent safety checks
- news freshness rule
- no-play-by-play phrase regression helper

The prompt should stop carrying all routing behavior as soft prose. Gemini can follow the hard prompt most of the time, but routing needs deterministic pre/post-processing.

## Mode Architecture

Chat mode:

- answer historian questions
- show media when requested
- recommend games
- open news and trivia modes
- create handoff chips
- save lightweight handoff context after chip click
- save trivia stats after a completed trivia game

Voice mode:

- answer short historian questions
- route to a specialist with one short line
- create a handoff chip in the panel
- never commit another Gem's write
- never start long trivia generation or scheduler actions

Overlay mode:

- same as voice/chat response safety, but shorter
- optimize for quick "what is this?" and "who should handle this?" questions
- chip handoff expands to full panel

Recommended voice cap:

- target one or two sentences
- hard cap three sentences
- routing voice response is one sentence

## Session Audience

`sessionAudience` is fixed at session start:

- `master_prep`
- `customer`

Master-prep Dewey can mention route IDs, backend state, missing tests, and implementation gaps.

Customer Dewey should:

- keep answers short
- avoid backend route names
- avoid "future feature" language unless asked
- avoid exposing internals of other Gems
- route cleanly when the customer needs action

## Capability Registry

Recommended capability ID convention:

```text
dewey.{domain}.{operation}
```

Suggested registry:

| Capability ID | Access | Mode | Notes |
| --- | --- | --- | --- |
| `dewey.history.answer` | readable | chat, voice, overlay | Historian answers from prompt/model context. |
| `dewey.media.resolve` | readable | chat, voice, overlay | Deterministic local media resolver. |
| `dewey.lore.search` | readable | chat | AI lore search; no file write. |
| `dewey.news.read` | readable | chat, voice | RSS-backed headlines only. |
| `dewey.trivia.static.read` | readable | chat | Static trivia questions. |
| `dewey.trivia.collection.generate_ephemeral` | readable | chat | Collection questions from LaunchBox sample; no persisted write. |
| `dewey.trivia.stats.write` | writable | chat | Requires sanitized profile ID and state scope. |
| `dewey.trivia.generated.write` | writable | master_prep | Generates/persists news trivia. |
| `dewey.trivia.scheduler.write` | writable | master_prep | Scheduler run/config/start/stop. |
| `dewey.handoff.prepare` | writable | chat, voice, overlay | Writes small handoff package; target allowlist required. |
| `dewey.profile.read` | readable | chat | Read active profile/preferences. |
| `dewey.profile.write` | route_only | none | Vicky owns active actor/profile writes in customer mode. |
| `launchbox.launch.route` | route_only | none | Route to LoRa. |
| `scorekeeper.score.route` | route_only | none | Route to Sam. |
| `controller.arcade.route` | route_only | none | Route to Chuck. |
| `controller.handheld.route` | route_only | none | Route to Wiz. |
| `led.config.route` | route_only | none | Route to Blinky. |
| `lightgun.config.route` | route_only | none | Route to Gunner. |
| `system.health.route` | route_only | none | Route to Doc. |
| `voice.identity.route` | route_only | none | Route to Vicky. |

Registry rule:

- Dewey may prepare a handoff for `route_only` targets.
- Dewey may not execute the target capability.
- Writes are backend-gated, not prompt-gated.

## Routing Table

| Trigger | Target | Chat customer template | Voice customer template |
| --- | --- | --- | --- |
| Launch, find, import, ROM/library browsing, platform wheel, game availability | LoRa | "That belongs with LoRa. I will hand it off." | "That is LoRa's lane." |
| Scores, high scores, leaderboard, tournament, bracket, record dispute | Sam | "That belongs with ScoreKeeper Sam. I will hand it off." | "That is Sam's lane." |
| Arcade buttons, joystick, encoder, wiring, iPAC, cabinet controls, MAME/Neo Geo/Naomi/Atomiswave controls | Chuck | "That belongs with Controller Chuck. I will hand it off." | "That is Chuck's lane." |
| Gamepad, handheld controller, Xbox, PlayStation, 8BitDo, XInput, DInput, RetroArch/Dolphin/Cemu controller config | Wiz | "That belongs with Wiz. I will hand it off." | "That is Wiz's lane." |
| LEDs, lighting, LEDBlinky, button lights, marquee lights, lighting effects | Blinky | "That belongs with LED Blinky. I will hand it off." | "That is Blinky's lane." |
| Light guns, Sinden, Gun4IR, aim, crosshair, calibration | Gunner | "That belongs with Gunner. I will hand it off." | "That is Gunner's lane." |
| Microphone, speech recognition, TTS voice, active profile, registration, consent, "who am I" | Vicky | "That belongs with Vicky. I will hand it off." | "That is Vicky's lane." |
| Health, diagnostics, backend, gateway, service down, disk, process, system status | Doc | "That belongs with Doc. I will hand it off." | "That is Doc's lane." |
| History, trivia, game facts, cabinet lore, general recommendations, gaming news | Dewey | answer directly | answer directly, short |

Master-prep chat variants may add:

```text
I will include the current conversation summary and any detected game/profile context in the handoff.
```

Customer voice variants stay one sentence.

## Handoff Payload Shape

Dewey can keep the current URL context bridge in V1, but the backend payload should move toward the same fleet schema:

```json
{
  "sourceGem": "Dewey",
  "targetGem": "LoRa",
  "reason": "launchbox_game_request",
  "sessionAudience": "customer",
  "conversationMode": "chat",
  "recentTurns": [
    {
      "turnId": "string",
      "mode": "chat",
      "sessionAudience": "customer",
      "timestamp": "ISO-8601",
      "role": "user",
      "content": "string",
      "capabilityActions": []
    }
  ],
  "detectedArtifacts": [
    {
      "type": "game_subject",
      "id": "Robotron: 2084",
      "observedState": {
        "platform": "Arcade",
        "visualIntent": "cabinet"
      },
      "source": "dewey"
    }
  ],
  "blockedActions": [
    {
      "capabilityId": "launchbox.launch.route",
      "reason": "route_only_lora",
      "requestedAt": "ISO-8601"
    }
  ],
  "currentDiagnosis": "short plain-English summary",
  "recommendedNextAction": "short action for receiving Gem"
}
```

`recentTurns` cap: last 10 turns.

Suggested `detectedArtifacts.type` values:

- `game_subject`
- `media_request`
- `news_topic`
- `profile_context`
- `trivia_session`
- `technical_issue`
- `route_trigger`

V1 compatibility fields can remain:

```json
{
  "target": "launchbox",
  "summary": "short text",
  "timestamp": "ISO-8601"
}
```

The structured payload should be saved beside or inside the legacy handoff object so target panels can adopt it gradually.

## Response Templates

### Capability Discovery

Master-prep:

```text
I can answer arcade history questions, resolve local artwork, run trivia, summarize gaming news from RSS context, recommend games, and package handoffs to the specialist Gems. I should not execute their writes from Dewey.
```

Customer:

```text
I can tell you arcade history, show available game artwork, run trivia, catch up on gaming news, recommend games, and send you to the right helper.
```

Voice customer:

```text
I can answer arcade questions and route you to the right helper.
```

### Game Recommendation

Master-prep:

```text
I can recommend from the user's stated preferences and the current library context when available. If they want to play one, I route the launch to LoRa.
```

Customer:

```text
I can recommend a game. If you want to play it, I will hand that part to LoRa.
```

### Launch Request

Master-prep:

```text
Dewey does not launch games. I will package the title/platform request and hand it to LoRa.
```

Customer:

```text
That belongs with LoRa. I will hand it off.
```

Voice customer:

```text
That is LoRa's lane.
```

### Media Found

Master-prep:

```text
I found local media for the resolved subject and attached the available archive card.
```

Customer:

```text
I found this in the archive.
```

### Media Not Found

Master-prep:

```text
I matched the subject, but no matching local media was available for that visual type. The customer can try cabinet, marquee, control panel, flyer, screenshot, logo, or box art.
```

Customer:

```text
I found the subject, but not that exact artwork type in the local archive.
```

### News Request

Master-prep:

```text
I will answer from the fetched RSS headlines only. If no headline context is available, I will say that instead of using stale model memory.
```

Customer:

```text
I can use the Gaming News feed for that. If it is not loaded, I will open the news panel.
```

### Trivia Stats Saved

Master-prep:

```text
Trivia results saved to Dewey's profile stats store. The active actor still belongs to Vicky/ProfileContext.
```

Customer:

```text
Trivia results saved.
```

### Handoff Created

Master-prep:

```text
Handoff prepared for {targetGem} with the current summary and detected context.
```

Customer:

```text
I have the handoff ready.
```

### Backend Rejected Unsafe Target

Master-prep:

```text
That handoff target is not in Dewey's allowlist, so I did not write the handoff file.
```

Customer:

```text
I cannot hand that off from Dewey.
```

### Out-Of-Lane Technical Request

Master-prep:

```text
That is {targetGem}'s lane. I will package the current context and route it there.
```

Customer:

```text
That belongs with {targetGem}. I will hand it off.
```

Voice customer:

```text
That is {targetGem}'s lane.
```

## V1 Implementation Plan

### Phase 1: Update Dewey's Routing Roster

Goal: Dewey can route to every current Gem without becoming their executor.

Work:

- Update `prompts/dewey.prompt` and `prompts/dewey_knowledge.md` to include Sam and Doc.
- Resolve the naming conflict around Control-a-Wizard/Wiz.
- Expand `PANEL_TARGET_MAP` and `ASSISTANTS_AGENT_ALLOWLIST` in `DeweyPanel.jsx`.
- Add deterministic route detection before/after the model.
- Keep one best chip for V1.

Acceptance:

- "What are my high scores?" produces a Sam chip.
- "Is the system healthy?" produces a Doc chip.
- "My 8BitDo buttons are backwards" produces a Wiz chip.
- "My arcade joystick is stuck" produces a Chuck chip.

### Phase 2: Harden Handoff Writes

Goal: Handoff is safe and structured.

Work:

- Add `require_scope(request, "state")` to `POST /api/local/dewey/handoff`.
- Validate `target` against the assistant allowlist.
- Reject path traversal and unknown target IDs.
- Save legacy `target/summary/timestamp` plus structured fleet payload.
- Cap recent turns at 10.
- Add schema tests.

Acceptance:

- `target=../x` is rejected.
- Unknown target is rejected.
- Valid target writes under `drive_root/handoff/{target}/handoff.json`.
- LoRa/Chuck/Wiz/Gunner/Blinky/Vicky/Sam/Doc handoffs all produce the same payload shape.

### Phase 3: Clarify Profile Ownership

Goal: Dewey personalizes without becoming Vicky.

Work:

- Treat Vicky/ProfileContext as active actor truth.
- Change Dewey's identity selector to either read-only active actor display or a clearly labeled "Dewey preference profile" selector.
- If Dewey still changes primary profile, route through the same Vicky/profile contract and state it clearly.
- Sanitize `profile_id` in trivia stats routes.
- Decide whether `Arcade Assistant/profiles/{profile_id}/tendencies.json` stays or migrates under `.aa/state`.

Acceptance:

- Dewey cannot silently create a competing active actor.
- Trivia stats save under a sanitized profile ID.
- Customer can tell whether changing identity affects all Arcade Assistant panels.

### Phase 4: Gate Trivia Generation And Scheduler

Goal: trivia play stays customer-friendly; generation/admin stays controlled.

Work:

- Keep normal trivia play and stats save customer-facing.
- Mark `generate`, `generate-ai`, scheduler run/config/start/stop as master-prep/admin capabilities.
- Add `require_scope` to write/generation endpoints.
- Add templates for "fresh trivia unavailable" and "collection unavailable."

Acceptance:

- Customer can play trivia and save results.
- Customer voice cannot start scheduler writes.
- Master-prep can run generation intentionally.

### Phase 5: Make Media And News Truth Explicit

Goal: Dewey never overpromises visuals or current news.

Work:

- Keep deterministic media resolver as the primary visual path.
- Preserve local-first media lookup.
- Label web fallback as fallback, not cabinet-owned media.
- Keep news answers grounded in fetched RSS context.
- Add tests that recommendations do not trigger media tools unless visual language exists.

Acceptance:

- "Tell me about Robotron" answers history without media.
- "Show me the Robotron cabinet" resolves media.
- "What's new in gaming?" uses RSS context or says the feed is unavailable.

### Phase 6: Overlay And Voice Acceptance

Goal: Dewey works as the lightweight front door.

Work:

- Test backslash overlay open.
- Test Vicky transcript forwarding into Dewey.
- Test overlay chip handoff expands to the full panel.
- Enforce short voice responses and no long technical detail in overlay.

Acceptance:

- Vicky can forward "my controller is broken" to Dewey and Dewey produces a Chuck/Wiz chip.
- Overlay chip handoff opens the full target panel with context.

## Test Plan

Keep existing tests for:

- media intent detection
- active subject recovery from history
- hardware entity handling for PlayChoice-10, Nintendo VS. System, and Vs. Duck Hunt
- Duck Hunt arcade denial correction
- local image resolution
- media reply quality
- SSE gallery image payload
- historian prompt style and hard anchors
- explicit media-tagging contract

Add backend tests:

- route trigger detection for LoRa, Sam, Doc, Chuck, Wiz, Blinky, Gunner, and Vicky
- prompt includes every allowed V1 target and does not block Sam/Doc
- `POST /handoff` rejects unknown target
- `POST /handoff` rejects path traversal target
- `POST /handoff` requires state scope
- handoff payload schema validates
- `recentTurns` caps at 10
- trivia stats rejects unsafe `profile_id`
- trivia stats requires state scope
- trivia generation/scheduler write endpoints require state scope and master-prep/admin capability
- news answers require RSS context for latest/current claims

Add frontend tests:

- `PANEL_TARGET_MAP` includes all current Gem targets
- backend `target_gem=sam` renders a Sam chip
- backend `target_gem=doc` renders a Doc chip
- chip click writes handoff then navigates with encoded context
- overlay chip click emits expand command
- voice transcript draft becomes a Dewey user turn
- media intent calls resolver in parallel
- non-media recommendations do not show random image cards unless resolver/search returns appropriate context

Manual acceptance:

- Ask Dewey "What can you do?"
- Ask "What was Robotron?"
- Ask "Show me the Robotron cabinet."
- Ask "Launch Galaga" and verify LoRa chip.
- Ask "What are my high scores?" and verify Sam chip.
- Ask "Is the backend healthy?" and verify Doc chip.
- Ask "My 8BitDo A and B are swapped" and verify Wiz chip.
- Ask "My joystick is stuck" and verify Chuck chip.
- Use Vicky to forward a transcript to Dewey.
- Open Dewey in overlay mode and click a chip.

## Recommended Next Session

Dewey should be the first place to finish the handoff chip architecture because he already has the working pattern. The next implementation session should:

1. Expand the route allowlist to the full current roster.
2. Add backend handoff target validation and structured payload schema.
3. Update prompt/knowledge tests so Sam and Doc are valid V1 routes.
4. Then return to specialist panels and make them consume Dewey's structured payload gradually.

That gives Arcade Assistant a real front door without making Dewey responsible for every repair.
