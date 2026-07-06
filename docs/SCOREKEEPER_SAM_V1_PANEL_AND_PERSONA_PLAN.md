# ScoreKeeper Sam V1 Panel And Persona Plan

Date: 2026-05-27

## Bottom Line

ScoreKeeper Sam is not a blank slate. Sam already has a real panel, local score persistence, tournament files, a review queue, MAME score capture pieces, WebSocket score broadcasts, a gateway `aa-sam` gem, profile-aware score submission, and meaningful backend tests.

The V1 problem is not "make Sam exist." The V1 problem is to make Sam trustworthy:

- Sam should be the local score integrity authority.
- Vicky owns the active actor/profile; Sam reads that identity for attribution.
- LoRa owns game launch and passes current-game context toward Sam.
- Sam can log manual scores, run basic brackets, read local leaderboards, and review score attempts.
- Sam must not claim universal live scoring or automatic capture unless the backend has fresh evidence.
- Voice can diagnose and prepare, but score/tournament/restore writes must stay in chat or visible panel workflows.
- Old reset/restore/enhanced routes need scope and capability enforcement before they are customer-safe.

## V1 Scope Decision

Sam V1 owns cabinet-local scores, basic local tournaments, and score integrity explanations.

In scope for Sam V1:

- Read cabinet high scores and per-game leaderboards from local ScoreKeeper truth.
- Show current-game points to beat when LoRa/LaunchBox runtime state is fresh.
- Preview and apply manual score submissions through `scores.jsonl`.
- Warn clearly when a score will save as Guest.
- Use Vicky's active profile context for player attribution when present.
- Run local 4, 8, 16, and 32 player single-elimination brackets.
- Preview and apply tournament creation and match result reports.
- Archive completed local tournaments.
- Show score tracking coverage and pending review items.
- Approve, edit, reject, or mark unsupported score attempts through explicit review actions.
- Read MAME hiscore/live status only from proven backend evidence.
- Broadcast score updates to the Sam panel and Big Board over the gateway WebSocket.
- Route out-of-lane requests to the responsible Gem.

Out of scope for Sam V1:

- Universal automatic scoring for every emulator.
- Universal live MAME score capture.
- OCR or vision scoring as a customer promise.
- TeknoParrot, Daphne, Hypseus, Cemu, PC, or pinball automatic score capture unless a specific proven strategy exists.
- Editing LaunchBox metadata or platform XML. That belongs to LoRa.
- Launching games. That belongs to LoRa.
- Editing controller, light-gun, LED, emulator, or system configuration.
- Per-person LED behavior.
- Complex household tenancy beyond reading the active actor/profile and saving score identity fields.
- Advanced Supabase tournament service features in the disabled route block.

## Current GUI Audit

Canonical frontend:

- `frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx`
- `frontend/src/panels/scorekeeper/CabinetHighScoresPanel.jsx`
- `frontend/src/panels/scorekeeper/LiveScoreWidget.jsx`
- `frontend/src/panels/scorekeeper/samActionSafety.js`
- `frontend/src/panels/scorekeeper/scoreSubmitSafety.js`
- `frontend/src/panels/scorekeeper/liveScoreState.js`
- `frontend/src/panels/scorekeeper/scorekeeper.css`
- `frontend/src/services/scorekeeperClient.js`
- `frontend/src/services/scorekeeperEvents.js`

The mounted Sam panel currently promises:

- High-score dashboard.
- Big Board style cabinet high-score display.
- Current top score and current-game points to beat.
- Manual score entry with preview, apply, undo, and Guest confirmation.
- Profile-aware score entry via `ProfileContext`.
- Score coverage summary.
- Score review queue with approve and unsupported actions.
- MAME capture status label.
- Basic tournament setup for 4, 8, 16, and 32 players.
- Bracket generation, saved tournament resume, archived tournament load, and completed tournament archive.
- Click-to-advance tournament results with backend persistence.
- Chat drawer for Sam.
- Web Speech voice capture that auto-sends transcripts to Sam.
- Sam TTS response playback.
- Frontend safety gate for chat/voice/AI action intents.

This is a real operational panel. It is also carrying several responsibilities that must be carefully separated in V1.

## Built Backend And Gateway Surface

Main mounted backend routes:

- `backend/routers/scorekeeper.py`, mounted at `/api/local/scorekeeper`
- `backend/routers/sam.py`, mounted at `/api/local/sam`
- `backend/routers/score_router.py`, mounted at `/api/scores`
- `backend/routers/tournament_router.py`, mounted at `/api/tournament`

Important local ScoreKeeper routes:

- `GET /api/local/scorekeeper/highscores/cabinet`
- `GET /api/local/scorekeeper/highscores/game`
- `GET /api/local/scorekeeper/by-game`
- `GET /api/local/scorekeeper/leaderboard`
- `GET /api/local/scorekeeper/top-score`
- `GET /api/local/scorekeeper/current-game/context`
- `POST /api/local/scorekeeper/submit/preview`
- `POST /api/local/scorekeeper/submit/apply`
- `POST /api/local/scorekeeper/undo`
- `POST /api/local/scorekeeper/restore`
- `POST /api/local/scorekeeper/tournaments/create/preview`
- `POST /api/local/scorekeeper/tournaments/create/apply`
- `GET /api/local/scorekeeper/tournaments`
- `GET /api/local/scorekeeper/tournaments/{tournament_id}`
- `POST /api/local/scorekeeper/tournaments/report/preview`
- `POST /api/local/scorekeeper/tournaments/report/apply`
- `POST /api/local/scorekeeper/tournaments/{tournament_id}/archive`
- `GET /api/local/scorekeeper/coverage`
- `GET /api/local/scorekeeper/attempts/review-queue`
- `POST /api/local/scorekeeper/attempts/{attempt_id}/review`
- `POST /api/local/scorekeeper/events/launch-start`
- `POST /api/local/scorekeeper/events/launch-end`
- `POST /api/local/scorekeeper/session/start`
- `POST /api/local/scorekeeper/session/end`
- `GET /api/local/scorekeeper/session/current`
- `GET /api/local/scorekeeper/mame/status`
- `POST /api/local/scorekeeper/mame/sync`

Gateway pieces:

- `gateway/routes/launchboxScores.js`
- `gateway/routes/scorekeeperBroadcast.js`
- `gateway/ws/scorekeeper.js`
- `gateway/gems/aa-sam/index.js`
- `gateway/gems/aa-sam/identity.js`
- `gateway/gems/aa-sam/dedup.js`
- `gateway/middleware/scoringMiddleware.js`

Built service pieces:

- `backend/services/scorekeeper/score_write_contract.py`
- `backend/services/score_tracking.py`
- `backend/services/score_service.py`
- `backend/services/score_announcer.py`
- `backend/services/leaderboard.py`
- `backend/services/mame_hiscore_parser.py`
- `backend/services/scorekeeper/sam_enhanced.py`
- `backend/mame/plugins/arcade_assistant_scores/init.lua`

The strongest backend piece is `score_write_contract.py`. It gives Sam a real local-first write contract for `scores.jsonl`: sanctioned path checks, snapshots, file backups, changelog entries, source normalization, deduplication, append, rewrite, and restore helpers.

## Built Versus Needed Summary

| Panel promise | Built today | Needed for V1 |
| --- | --- | --- |
| Local high scores | Cabinet, game, leaderboard, top-score, Big Board, and WebSocket update paths exist. | Clarify local source of truth and stale/fallback state in Sam's responses. |
| Manual score entry | Preview/apply, profile fields, Guest warning, backup, dedup, and undo exist. | Add mode/audience capability enforcement and stale preview TTL semantics. |
| Active actor/profile | `ProfileContext`, Vicky session endpoints, gateway identity hydration, and score player fields exist. | Declare Vicky as source of truth and remove ambiguity between profile display, guest, initials, and score attribution. |
| Current game context | LoRa launch events feed score tracking and runtime state. | Make Sam skip intake when LoRa has just launched or selected a game; show when context is stale. |
| MAME capture | Hiscore watcher, live score file, status matrix, and tests exist. | Keep capture proof-gated; never promise universal MAME memory hook behavior. |
| Review queue | Score attempts, coverage summary, queue, and approval-to-score write exist. | Add explicit chat/voice templates and confirmation rules for review actions. |
| Tournaments | Local JSON brackets, preview/apply, result report, resume, archive, and tests exist. | Keep advanced Supabase tournament routes disabled and out of customer claims. |
| Sam chat/voice | Chat endpoint, prompt, knowledge file, browser voice input, TTS playback, and action safety module exist. | Add deterministic constitution, mode metadata, audience variants, and no-play-by-play rules. |
| Score reset/restore | MAME `.hi` reset, backup list, restore, sync, scorekeeper snapshot restore exist. | Lock reset-all and raw restore behind scope/capability checks and master-prep-only templates. |
| Enhanced Sam state | Initials mappings, hidden scores, and households exist in `sam_state.json`. | Treat as master-prep/experimental until scoped, previewed, and protected by handler enforcement. |

## Critical Architecture Findings

### 1. Sam Is More Mature Than The GUI Suggests

The code already has the core V1 workflow: local score truth, preview/apply score writes, tournament files, score attempts, review approval, MAME status, and WebSocket broadcasts. The immediate work is mostly governance, not invention.

### 2. Sam Has Several Write Surfaces, Not One

Safe modern write routes already exist under `/api/local/scorekeeper`, especially score submit and local tournament preview/apply.

Sharp or legacy write surfaces need attention:

- `DELETE /api/scores/reset-all` does not take `Request` and does not call `require_scope`.
- `POST /api/scores/restore` does not take `Request` and does not call `require_scope`.
- `/api/local/scorekeeper/sam/initials`, `/sam/hidden-scores`, and `/sam/households` write `sam_state.json` without the same preview/apply constitution.
- `POST /api/local/scorekeeper/submit` is a compatibility alias to apply. It still requires state scope through `apply_score_submit`, but AI should use the explicit preview/apply pair.

V1 should make the capability handler the authority. The prompt can describe rules, but the backend must reject out-of-mode or out-of-lane writes.

### 3. Voice Must Not Write Scores Or Brackets

Sam voice is useful for hands-free diagnosis:

- "Who has the top score?"
- "Is this score live?"
- "What needs review?"
- "Can I log this score?"
- "Who won the bracket?"

Voice should not commit score submits, review approvals, bracket creation, bracket advancement, restore, or reset. Voice can prepare the visible chat/panel flow:

```text
Switch to chat and I will stage the score preview there for confirmation.
```

### 4. Profile Identity Should Stay Vicky-Owned

The active Arcade Assistant actor should come from Vicky/ProfileContext/session state. Sam reads it; Sam does not own it.

Recommended V1 rule:

- If Vicky active actor exists, Sam uses `player_userId`, `player_source`, and display name for score attribution.
- If no actor exists, Sam may save as Guest only after the existing Guest confirmation path.
- If a MAME score only has initials, Sam can explain the initials mapping separately. It must not silently merge initials into a profile unless that mapping is explicit.

### 5. Live Score Claims Must Stay Proof-Gated

`prompts/sam_knowledge.md` is already honest: MAME live/Lua support is per-ROM proof only, and manual scoring is the universal fallback.

That rule needs to be repeated in any Sam persona constitution and checked in cross-Gem prompts. I found an overclaim in `gateway/gems/aa-lora/system_prompt.js` saying Sam is connected to a MAME memory hook and "sees everything." That statement conflicts with Sam's current proof-gated posture and should be removed or rewritten before customer mode.

### 6. The Old Analysis Doc Is Stale

`docs/scorekeeper_sam.md` says `/api/local/scorekeeper/by-game` was missing. The current backend now implements it. Treat that document as historical context, not current truth.

### 7. Advanced Tournament Routes Are Correctly Disabled

The router contains a large advanced tournament service block, but those routes return a disabled response for V1. That is the right safety posture. Sam's customer-facing V1 promise should stay with local JSON 4/8/16/32 brackets.

## Persona Constitution

Sam needs the same deterministic constitution style as Wiz, Chuck, Blinky, Gunner, Doc, and LoRa.

Recommended module:

```text
backend/services/sam_constitution.py
```

or, if Sam chat action routing moves to the gateway later:

```text
gateway/gems/aa-sam/constitution.js
```

Because the Sam AI chat endpoint currently lives in FastAPI, start with the backend Python module and expose a small prompt/context payload to the frontend.

The constitution should own:

- mode normalization: `chat` or `voice`
- session audience normalization: `master_prep` or `customer`
- template resolver keyed by `{situation}.{mode}.{sessionAudience}`
- route trigger detection
- capability registry lookup
- read/write enforcement helpers
- stale preview TTL handling
- handoff payload builder
- voice response length checker
- no-play-by-play phrase regression helper

## Mode Architecture

Chat mode is Sam's action surface.

Allowed in chat after preview/confirmation where applicable:

- score submit preview
- score submit apply
- tournament create preview
- tournament create apply
- tournament result preview
- tournament result apply
- archive completed tournament
- review attempt action
- undo/restore preview and apply
- MAME sync when explicitly requested and scoped

Voice mode is Sam's diagnostic and preparation surface.

Allowed in voice:

- read leaderboards
- read top score
- read current-game context
- read MAME capture status
- read coverage and review queue summaries
- explain what a score submission or tournament action would do
- prepare the customer to switch to chat/panel for preview

Rejected in voice:

- score apply
- review approval/edit/reject/unsupported action
- tournament create/apply
- tournament match result apply
- archive
- undo
- restore
- reset
- MAME sync/reset
- initials/hidden-score/household writes

Backend-level rule:

```text
If request.turnMode == "voice" and capability.access == "writable", reject before calling the write service.
```

The rejection should use the backend rejected voice-write template, not an improvised model response.

## Session Audience

`sessionAudience` is fixed at session start:

- `master_prep`
- `customer`

Master-prep mode can include diagnostic detail, adjacent risks, backend route names, and exploratory follow-ups.

Customer mode is shorter and more conservative:

- do not mention internals unless required
- do not volunteer writes
- do not advertise experimental capture
- do not explain every backend step
- use safe simple labels like "local score history," "manual score," "review item," and "fresh MAME data"

## Play-By-Play Suppression

Sam should not narrate tool calls:

- no "Let me check"
- no "I am going to"
- no "I will now"
- no step-by-step during read/write calls

Only exception:

```text
One moment - reading the scorekeeper state.
```

Use that only when a call is expected to take more than a few seconds.

Voice responses target one or two sentences and hard-cap at three sentences.

## Capability Registry

Recommended capability ID convention:

```text
scorekeeper.{domain}.{operation}
```

Examples:

| Capability ID | Access | Mode | Notes |
| --- | --- | --- | --- |
| `scorekeeper.leaderboard.read` | readable | chat, voice | Local leaderboard and top-score reads. |
| `scorekeeper.current_game.read` | readable | chat, voice | Runtime state and points-to-beat. |
| `scorekeeper.mame_status.read` | readable | chat, voice | MAME matrix/status only. |
| `scorekeeper.live_score.read` | readable | chat, voice | Fresh positive live score only. |
| `scorekeeper.coverage.read` | readable | chat, voice | Coverage summary and review counts. |
| `scorekeeper.review_queue.read` | readable | chat, voice | Pending review items. |
| `scorekeeper.manual_score.preview` | readable | chat | Produces diff/entry preview. |
| `scorekeeper.manual_score.apply` | writable | chat | Requires current preview and confirmation. |
| `scorekeeper.review_attempt.apply` | writable | chat | Requires explicit visible action. |
| `scorekeeper.tournament_create.preview` | readable | chat | Creates diff only. |
| `scorekeeper.tournament_create.apply` | writable | chat | Requires confirmation. |
| `scorekeeper.tournament_report.preview` | readable | chat | Preview bracket result diff. |
| `scorekeeper.tournament_report.apply` | writable | chat | Requires confirmation. |
| `scorekeeper.tournament_archive.apply` | writable | chat | Completed tournaments only. |
| `scorekeeper.snapshot.restore` | writable | chat | High-risk; preview first. |
| `scorekeeper.mame_sync.apply` | writable | chat | Master-prep or explicit customer refresh only. |
| `scorekeeper.mame_reset_rom.apply` | writable | chat | Master-prep-only by default. |
| `scorekeeper.mame_reset_all.apply` | writable | master_prep | Double confirmation; never voice. |
| `scorekeeper.sam_initials.write` | writable | master_prep | Experimental until scoped. |
| `scorekeeper.sam_hidden_scores.write` | writable | master_prep | Experimental until scoped. |
| `scorekeeper.sam_household.write` | writable | master_prep | Defer if Vicky owns household profiles. |
| `launchbox.launch.route` | route_only | none | Route to LoRa. |
| `profile.actor.write` | route_only | none | Route to Vicky. |
| `controller.arcade.write` | route_only | none | Route to Chuck. |
| `controller.handheld.write` | route_only | none | Route to Wiz. |
| `led.config.write` | route_only | none | Route to Blinky. |
| `lightgun.config.write` | route_only | none | Route to Gunner. |
| `system.health.read` | route_only | none | Route to Doc unless Sam-specific service status. |
| `game.trivia.read` | route_only | none | Route to Dewey. |

Registry enforcement:

- `readable`: safe reads only.
- `writable`: requires chat mode, state scope, handler validation, backup where applicable, and confirmation for user-meaningful changes.
- `route_only`: Sam must not call write handlers; build a handoff payload instead.

## Routing Table

| Trigger | Target Gem | Chat customer template | Voice customer template |
| --- | --- | --- | --- |
| Launch game, find game to play, LaunchBox library, platform XML | LoRa | "That belongs with LoRa. I will hand it off." | "That is LoRa's lane." |
| Game trivia, facts, history, recommendations as trivia | Dewey | "That belongs with Dewey. I will hand it off." | "That is Dewey's lane." |
| Active profile, who is playing, voice identity, household registration, microphone consent | Vicky | "That belongs with Vicky. I will hand it off." | "That is Vicky's lane." |
| Arcade cabinet controls, MAME/Neo Geo/Naomi/Atomiswave controls | Chuck | "That belongs with Chuck. I will hand it off." | "That is Chuck's lane." |
| Handheld/gamepad emulator config, RetroArch/Dolphin/Cemu/PCSX2 controller files | Wiz | "That belongs with Wiz. I will hand it off." | "That is Wiz's lane." |
| LEDs, lighting effects, LEDBlinky profiles | Blinky | "That belongs with Blinky. I will hand it off." | "That is Blinky's lane." |
| Light guns, Sinden/Gun4IR/aim calibration | Gunner | "That belongs with Gunner. I will hand it off." | "That is Gunner's lane." |
| Cabinet health, services, backend/gateway down, disk/process problems | Doc | "That belongs with Doc. I will hand it off." | "That is Doc's lane." |

Master-prep variants may add one sentence:

```text
I will package the current score/game/profile context so they do not restart intake.
```

Customer voice variants should stay one sentence.

## Cross-Gem Handoff Payload

Sam should use the same locked payload family planned for the other Gems:

```json
{
  "sourceGem": "Sam",
  "targetGem": "LoRa",
  "reason": "game_launch_request",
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
      "type": "score_file",
      "id": ".aa/state/scorekeeper/scores.jsonl",
      "observedState": {},
      "source": "sam"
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

- `score_file`
- `tournament_file`
- `running_game_context`
- `profile_context`
- `mame_capture_status`
- `review_attempt`
- `gateway_event`

Implementation can defer actual chip navigation, but the payload shape should be locked now.

## Response Templates

Use deterministic templates. The prompt should reference the resolver, not improvise high-frequency cases.

### Capability Discovery

Master-prep:

```text
I can inspect local score history, preview and apply manual score writes, manage basic local brackets, review pending score attempts, and report proven MAME capture status. Experimental identity and moderation routes exist, but I would keep those out of customer mode until they are capability-gated.
```

Customer:

```text
I can track local scores, help log a score safely, show leaderboards, and run basic brackets. I will preview score changes before anything is written.
```

Voice customer:

```text
I can check scores, leaderboards, and brackets. Switch to chat when you want to log or change something.
```

### Manual Score Request

Master-prep:

```text
I will preview the score entry first and show the exact local `scores.jsonl` change before any write.
```

Customer:

```text
I will show the score preview first. Nothing is written until you confirm.
```

Voice customer:

```text
Switch to chat and I will stage the score preview there for confirmation.
```

### Guest Score Warning

Master-prep:

```text
This score is not tied to an active profile, so it will save as Guest unless you select a profile or confirm Guest.
```

Customer:

```text
This will save as Guest. Confirm Guest if that is what you want.
```

### Apply Success

Master-prep:

```text
Applied. The local score file validated, the backup reference is available, and cloud mirror status is non-authoritative.
```

Customer:

```text
Applied. The score was saved locally, and a backup is available.
```

### Local Saved, Cloud Mirror Failed

Master-prep:

```text
The local score write succeeded. The cloud mirror failed or was unavailable, so local score truth is still intact and cloud sync can retry later.
```

Customer:

```text
The score was saved locally. Cloud sync did not finish, but the cabinet record is safe.
```

### Duplicate Score Ignored

Master-prep:

```text
That score matched a recent identical local submission, so Sam ignored it as a retry instead of writing a duplicate.
```

Customer:

```text
That score was already logged recently, so I did not duplicate it.
```

### No Live Score

Master-prep:

```text
There is no fresh positive MAME live score right now. I can still use submitted scores and local high-score history.
```

Customer:

```text
I do not see a fresh live score right now. I can still use the saved score history.
```

Voice customer:

```text
No fresh live score is available. I can use saved scores instead.
```

### Capture Unsupported Or Pending Review

Master-prep:

```text
This game is not proven for automatic capture in the current matrix, so the safe V1 path is manual score entry or review.
```

Customer:

```text
Automatic capture is not proven for this game. Use manual score entry for this one.
```

### Tournament Create Request

Master-prep:

```text
I can create a local 4, 8, 16, or 32 player bracket. I will preview the tournament file before saving it.
```

Customer:

```text
I can make a basic 4, 8, 16, or 32 player bracket. I will show it before saving.
```

Voice customer:

```text
Switch to chat and I will set up the bracket preview there.
```

### Tournament Result Request

Master-prep:

```text
I will preview the bracket result against the saved tournament file, then apply it only after confirmation.
```

Customer:

```text
I will show the bracket update before saving the result.
```

Voice customer:

```text
Switch to chat and I will stage that result for confirmation.
```

### Review Queue Action

Master-prep:

```text
Review actions can write to the local score log, so I need the visible confirmation path before applying this decision.
```

Customer:

```text
Use the review buttons to confirm that decision before I write it.
```

### Restore Or Undo Request

Master-prep:

```text
Restore is a state write. I will preview the snapshot diff first, then restore only after confirmation.
```

Customer:

```text
I will show what the restore changes before applying it.
```

Voice customer:

```text
Restore cannot be done from voice. Switch to chat and I will show the preview.
```

### Backend Rejected Voice Write

Master-prep:

```text
That cannot be written from voice. Switch to chat and I will refresh the preview for confirmation.
```

Customer:

```text
That cannot be written from voice. Switch to chat and I will have the preview ready.
```

### Backend Rejected Unsafe Tool

Master-prep:

```text
That tool is not writable in Sam's current registry. I can route the request or use the approved ScoreKeeper preview path.
```

Customer:

```text
I cannot write that from Sam. I will route it to the right assistant.
```

## V1 Implementation Plan

### Phase 1: Lock Sam's Constitution

Goal: Sam speaks and routes deterministically.

Work:

- Add `sam_constitution` module with mode, audience, routes, templates, and capability registry.
- Add per-turn metadata to `/api/local/sam/chat`: `turnMode`, `sessionAudience`, `conversationId`, and optional recent mode-tagged history.
- Update `sam_service.py` so the model sees concise registry categories and template rules, not only broad prose.
- Add no-play-by-play and voice sentence cap checks.
- Add route trigger detection for LoRa, Dewey, Vicky, Chuck, Wiz, Blinky, Gunner, and Doc.

Acceptance:

- "What can you do?" returns the customer capability template.
- Voice "log this score" routes to chat preview language.
- "Launch Galaga" routes to LoRa.
- "My mic cut me off" routes to Vicky.
- "LEDs are wrong" routes to Blinky.

### Phase 2: Enforce Mode And Registry At The Handler

Goal: prompt mistakes cannot write files.

Work:

- Add a handler-level guard for Sam capability actions.
- Reject writable actions from voice.
- Reject writes to `readable` or `route_only` registry entries.
- Require `x-scope: state` for all state writes.
- Add missing scope checks to `/api/scores/reset-all` and `/api/scores/restore`, or remove them from customer routing.
- Gate `/api/local/scorekeeper/sam/*` enhanced writes as master-prep/experimental until preview/apply exists.

Acceptance:

- Voice apply attempt is rejected before service call.
- `reset-all` cannot execute without state scope and a master-prep/double-confirm path.
- Hidden-score, initials, and household writes cannot be reached by normal customer chat.

### Phase 3: Tighten Score And Tournament Preview State

Goal: confirmation applies exactly what the customer previewed.

Work:

- Add a 5-minute preview TTL for score submit, tournament create, tournament report, and restore previews.
- Add preview hash or preview reference to apply requests where missing.
- Re-preview silently when stale.
- Keep Guest confirmation tied to the preview hash/key.
- Keep score identity fields stable between preview and apply.

Acceptance:

- A stale score preview re-previews before apply.
- A changed current-game context cannot silently apply an old preview.
- Guest confirmation does not carry across a different score/player/game.

### Phase 4: Profile And Tenancy Contract

Goal: Sam follows the active actor without owning tenancy.

Work:

- Declare Vicky/ProfileContext as the active actor source.
- Show the active actor clearly in Sam's score form and tournament Add Myself flow.
- Keep Guest explicit.
- Make initials mapping read-only/customer-hidden until scoped.
- Do not build per-profile LED or per-person score rules in Sam V1.

Acceptance:

- Dad's active profile pre-fills manual score player.
- Guest score path requires confirmation.
- Score rows preserve `player_userId`, `player_source`, `publicLeaderboardEligible`, and local source.

### Phase 5: MAME Capture Honesty

Goal: Sam never overclaims score capture.

Work:

- Keep `configs/scorekeeper/mame_supported_games.json` as the authority for proven MAME capture.
- Surface MAME status in the panel using "Manual scoring available" unless proof exists.
- Remove or rewrite the LoRa prompt overclaim that Sam sees everything through a MAME memory hook.
- Add customer templates for unsupported, stale, waiting, and fresh live score states.

Acceptance:

- Unknown ROM says manual-only or unproven.
- Live score only reports when fresh, positive, and timestamp-valid.
- Sam never says he can automatically score all MAME games.

### Phase 6: Sam Panel Polish

Goal: fulfill the GUI promise without widening scope.

Work:

- Label score source clearly: manual, review-approved, hi2txt, lua-live, cloud mirror.
- Improve current-game context state: fresh, stale, missing, title-only.
- Add visible "Score Review" explanation without claiming automatic proof.
- Keep Big Board read-only.
- Keep advanced household/moderation features hidden until V1 governance exists.

Acceptance:

- Customer can tell whether they are seeing live score, saved score, manual score, or review item.
- Sam chat and visible panel controls agree on what is possible.

## Test Plan

Keep existing tests for:

- score tracking launch and review queue behavior
- manual score apply identity and Supabase mirror behavior
- score write contract snapshot, backup, changelog, dedup
- review approval idempotency
- preview/apply identity consistency
- current-game context matching
- local tournament create/report/archive behavior
- advanced tournament routes disabled
- MAME status matrix authority
- MAME live score freshness/staleness
- hiscore watcher metadata and restore
- Sam chat history cap and text-only response safety

Add backend tests:

- voice-mode writable action rejection before service call
- `sessionAudience` selects the correct Sam template variant
- route triggers produce the correct target Gem and template
- write attempts to `readable` and `route_only` registry entries are rejected
- `/api/scores/reset-all` requires state scope and approved mode
- `/api/scores/restore` requires state scope and sanctioned backup path
- `/api/local/scorekeeper/sam/*` write routes are gated or explicitly marked master-prep experimental
- stale preview re-preview behavior for score submit
- stale preview re-preview behavior for tournament report
- handoff payload schema validates and caps `recentTurns` at 10

Add frontend tests:

- `samActionSafety` rejects instructional/hypothetical prompts
- voice score submit request produces preview-required/chat handoff state
- Guest score confirmation key changes when game, player, or score changes
- review queue actions require visible confirmation
- voice responses from templates fit the 3-sentence cap
- capability discovery does not enumerate the whole registry

Add prompt regression tests:

- both `master_prep` and `customer` variants exist for every required situation
- templates avoid play-by-play phrases
- Sam knowledge keeps matrix authority language
- Sam does not claim universal live scoring
- routing templates stay one sentence in voice mode

Manual acceptance:

- Ask "what can you do?" in customer chat.
- Ask "can you log this score?" in voice.
- Ask "launch Galaga" from Sam and verify LoRa routing.
- Log a Dad-profile score and a Guest score.
- Approve one review item and verify local score write.
- Create a 4-player bracket and report a winner.
- Confirm Big Board updates through WebSocket after a score write.
- Kill/fake live MAME data and verify Sam says no fresh live score.

## Recommended Next Session

Start with Phase 1 and Phase 2 together. Sam already has enough backend capability that persona without handler enforcement would be misleading. The first implementation session should create the constitution module, wire mode/audience metadata into `/api/local/sam/chat`, and add backend guard tests before touching the visual panel.

After that, Sam is a good candidate for a short UI polish pass because the core workflows already exist.
