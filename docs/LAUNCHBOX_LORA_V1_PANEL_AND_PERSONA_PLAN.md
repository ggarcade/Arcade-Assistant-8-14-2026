# LaunchBox LoRa V1 Panel And Persona Plan

Date: 2026-05-27

## Bottom Line

LaunchBox LoRa is already one of the most functional panels in Arcade Assistant. It is not a placeholder. The panel can browse the library, filter games, resolve spoken launch requests, launch games, receive Dewey handoff context, send game-selected and game-launch events to Blinky, pass active profile headers toward Scorekeeper Sam, and use a gateway-side `aa-lora` gem with a real tool loop and session store.

The V1 problem is not "build LoRa from scratch." The V1 problem is to harden LoRa so the promise of the GUI is predictable:

- LoRa should be the game discovery and launch surface.
- LaunchBox metadata and platform XML should be readable and diagnosable, but not directly edited by LoRa in V1.
- Voice should stay useful for launching games, but only through deterministic resolve and confirmation rules.
- Chat should be the richer action surface for shader/config previews and confirmed writes.
- LoRa needs a deterministic persona constitution like Wiz, Chuck, and the other planned Gems.
- LoRa needs explicit handoff chips and payloads because she sits in the middle of Dewey, Sam, Blinky, Gunner, Chuck, Wiz, Vicky, and Doc.

## V1 Scope Decision

LoRa owns LaunchBox library discovery, platform routing diagnosis, and safe game launch orchestration.

In scope for LoRa V1:

- Browse, search, filter, sort, and inspect the LaunchBox game library.
- Read LaunchBox platform metadata through backend parser/cache routes.
- Resolve typed or spoken game requests to LaunchBox game IDs.
- Launch games by backend-sourced game ID.
- Use deterministic disambiguation for multi-match titles.
- Use voice for safe exact launches and explicit pending confirmations.
- Show plugin/direct-launch/cache health in a customer-safe way.
- Receive Dewey handoff context and skip repeated intake.
- Send nonfatal game-selected and game-launch events to Blinky.
- Pass Vicky active actor/profile identity to Scorekeeper Sam for launch/session attribution.
- Preview and apply per-game shader overlays through sanctioned config paths, with a visual confirmation step.
- Route adjacent domains to the correct Gem.

Out of scope for LoRa V1:

- Writing LaunchBox XML files directly.
- Importing missing games into LaunchBox from customer chat/voice.
- Editing emulator configs. That belongs to Wiz or Chuck depending on controller domain.
- Editing LED lighting files. That belongs to Blinky.
- Light-gun calibration or Gun Build config. That belongs to Gunner.
- Score rules, tournaments, leaderboards, and record adjudication. That belongs to Sam.
- Voice identity registration and microphone/TTS configuration. That belongs to Vicky.
- Cross-cabinet system health and service recovery. That belongs to Doc.
- Per-person game library mutations or per-profile LaunchBox XML forks.

The A: drive policy is clear: `A:\LaunchBox`, ROMs, BIOS, emulator installs, and Gun Build are read-only for AI agents. LoRa may read LaunchBox metadata and request launches through the backend/plugin path, but V1 should not claim she can edit LaunchBox itself.

## Current GUI Audit

Canonical frontend:

- `frontend/src/panels/launchbox/LaunchBoxPanel.jsx`
- `frontend/src/panels/launchbox/hooks/useVoiceRecording.js`
- `frontend/src/panels/launchbox/hooks/usePluginHealth.js`
- `frontend/src/panels/launchbox/hooks/useLaunchLock.js`
- `frontend/src/panels/launchbox/hooks/useShaderPreview.js`
- `frontend/src/panels/launchbox/ContentDisplayManager.jsx`
- `frontend/src/panels/launchbox/LoRa_Redesign_Preservation_Contract.md`
- `frontend/src/panels/launchbox/launchbox.css`

The panel currently promises:

- Cinematic LaunchBox library browsing.
- Game cards with images, metadata, and launch actions.
- Server-side filtering, sorting, paging, and search.
- Platform/genre/stats/cache health surfaces.
- Plugin/direct-launch readiness indicators.
- Voice input through Web Speech first, then `/ws/audio` fallback.
- Typed chat and voice transcript routing.
- Launch intent interception before AI chat.
- Exact-match, fuzzy, platform, and Pac-Man-family disambiguation.
- Game launch through `POST /api/launchbox/launch/{game_id}`.
- Nonblocking TTS launch announcements.
- Blinky game-selected and game-launch side effects.
- Shader preview/apply modal with visual diff.
- Dewey URL and JSON handoff intake.
- A profile dropdown inside the chat drawer.

This is a real operational panel.

## Built Backend And Gateway Surface

Important backend routes and services already exist:

- `backend/routers/launchbox.py`
  - `GET /api/launchbox/games`
  - `GET /api/launchbox/game/{game_id}`
  - `GET /api/launchbox/image/{game_id}`
  - `GET /api/launchbox/platforms`
  - `GET /api/launchbox/platform-aliases`
  - `GET /api/launchbox/genres`
  - `GET /api/launchbox/random`
  - `GET|POST /api/launchbox/resolve`
  - `POST /api/launchbox/launch/{game_id}`
  - `POST /api/launchbox/launch-by-title`
  - `GET /api/launchbox/plugin-status`
  - `GET /api/launchbox/diagnostics/dry-run`
  - `GET /api/launchbox/diagnostics/adapters`
  - `GET /api/launchbox/diagnostics/claim`
  - `GET /api/launchbox/diagnostics/resolve`
  - shader preview/apply/revert/delete routes
- `backend/routers/launchbox_cache.py`
  - cache status, revalidate, reload, rebuild
- `backend/routers/launchbox_import.py`
  - plugin import missing/apply routes
- `backend/routers/launchbox_ps2.py`
  - PS2 resolve report, apply overrides, reload overrides
- `backend/routers/lora.py`
  - `POST /api/local/lora/chat`
- `backend/services/launcher.py`
  - Launch fallback and adapter orchestration
- `backend/services/launchbox_parser.py`
  - LaunchBox XML parsing
- `backend/services/launchbox_json_cache.py`
  - JSON cache layer
- `backend/services/launchbox_plugin_client.py`
  - LaunchBox HTTP plugin client

Important gateway pieces already exist:

- `gateway/routes/launchboxAI.js`
- `gateway/tools/launchbox.js`
- `gateway/gems/aa-lora/index.js`
- `gateway/gems/aa-lora/tool_loop.js`
- `gateway/gems/aa-lora/system_prompt.js`
- `gateway/gems/aa-lora/fast_path.js`
- `gateway/gems/aa-lora/conversation_engine.js`
- `gateway/gems/aa-lora/session_store.js`
- `gateway/gems/aa-lora/shader_handler.js`

The gateway-side LoRa gem is meaningful. It already has:

- a model tool-calling loop
- fast-path regex parsing for common launch commands
- session persistence with a 10-minute session TTL
- pending selection state with a 3-minute TTL
- candidate envelopes that reject invented game IDs
- launch-tool gating for general library questions
- tests that can withhold `launch_game` from voice-origin AI turns
- profile-aware context injection

## Built Versus Needed

What is already solid:

- Library read routes are broad and useful.
- Frontend launch buttons use backend-sourced game IDs.
- Launch route rejects unknown panels and has throttle/in-flight protection.
- Scorekeeper launch/session context is already recorded from `x-user-profile`, `x-user-name`, and `x-session-owner`.
- Blinky launch and hover side effects are intentionally nonfatal.
- The gateway has a proper tool loop rather than the old one-shot tool execution bug.
- The panel already sends `x-input-source: voice` and `input_source: voice` for voice chat turns.
- Launch tool exposure is already narrowed for non-launch questions.
- Candidate envelopes prevent "yes" from launching stale or browse-only results.

What still needs work:

- LoRa has two chat surfaces: `/api/launchbox/chat` through the gateway and `/api/local/lora/chat` through the backend. The panel uses `/api/launchbox/chat`, while the file header still says `/api/local/lora/chat`.
- `backend/routers/launchbox.py` contains a `/api/launchbox/chat` compatibility proxy that calls the gateway `/api/launchbox/chat`, which can be confusing if routing ever loops or is deployed differently.
- `prompts/lora.prompt` is much thinner than the gateway `aa-lora` prompt, and neither is a deterministic constitution with template lookup.
- The prompt still uses broad "be helpful" language and playful wording. That is fine for chat flavor, but not enough for voice/customer safety.
- Voice launch behavior exists across frontend fast paths and gateway tool gating, but the rule is not documented as an explicit mode architecture.
- Shader apply/revert/delete are real writes and need stronger preview hash/TTL semantics.
- Shader apply has a best-effort MAME `mame.ini` patch block that writes under `drive_root / emulators / mame`, which conflicts with the general A: drive read-only posture unless `drive_root` is a sanctioned local overlay root.
- `diagnostics/autofix/retroarch`, `launchbox_import.apply`, and `launchbox_ps2.resolve-apply` are sharp write surfaces and should not be reachable from customer LoRa AI in V1.
- `LoraChatDrawer.jsx` appears to be a legacy drawer component unless proven mounted.
- Profile handling is split: the chat dropdown can select a local profile, while score attribution uses Vicky's shared profile. That distinction should be explicit so customers do not think a local chat dropdown necessarily changes Sam's scoreboard actor.

## Critical Architecture Findings

### 1. LoRa Needs A Constitution Module

Recommended module:

```text
gateway/gems/aa-lora/constitution.js
```

or, if the shared Gem constitution pattern is centralized in backend Python later:

```text
backend/services/lora_constitution.py
```

Because LoRa's operational AI path currently lives in the gateway, the first V1 constitution should probably live beside the gateway gem and export deterministic helpers:

- normalize mode: `chat` or `voice`
- normalize session audience: `master_prep` or `customer`
- route trigger detection
- template resolver
- capability registry lookup
- mode/action enforcement helpers
- handoff payload builder
- voice response length checker
- no-play-by-play template regression helper

The model prompt should reference registry categories and template keys. It should not carry the whole registry inline as prose.

### 2. LoRa's Mode Architecture Is Different From Wiz

Wiz voice is diagnostic-only. LoRa voice cannot be diagnostic-only because launching games by voice is a core product promise.

Recommended LoRa mode rules:

- Chat mode can browse, search, resolve, launch, preview shaders, confirm shader apply, and inspect diagnostics.
- Voice mode can browse, search, resolve, and launch only when the launch is deterministic:
  - exact backend-sourced match
  - explicit pending numeric selection
  - explicit affirmative confirmation against a fresh candidate envelope
- Voice mode cannot expose `launch_game` to the model directly.
- Voice mode cannot commit shader/config/cache/import/write actions.
- Voice mode can prepare a chat preview for shader/config actions.
- Any config write action arriving with voice mode should be rejected by the handler.

This keeps LoRa useful hands-free without letting Gemini improvise unsafe launches or file writes.

### 3. Launch Is An Action, Not A Config Write

Launching a game is allowed in voice when the game ID is backend-sourced and the candidate state is fresh. That is not the same thing as letting voice write files.

Recommended launch confirmation policy:

- Exact title plus exact platform: may launch immediately.
- Exact backend resolver source with high confidence: may launch immediately.
- Multiple titles/platforms: ask one short disambiguation question.
- A broad recommendation or browse answer: never treat "yes" as launch unless the candidate envelope is in `AWAITING_CONFIRMATION`.
- Voice pending selection TTL stays 3 minutes.
- If TTL expires, LoRa should re-resolve silently and ask again if ambiguity remains.

### 4. Profile Identity Needs One Source Of Truth

LoRa currently has:

- `activeProfile` local dropdown for chat display and AI greeting.
- `sharedProfile` from `useProfileContext()` for score attribution.
- launch headers that send Vicky's shared profile to backend/Sam.

That is the right direction, but the UI wording should not imply the local LoRa dropdown is the Arcade Assistant actor profile unless it actually updates the shared Vicky profile.

Recommended V1 decision:

- Vicky owns the active actor.
- LoRa reads the active actor for greeting and score/session attribution.
- The LoRa dropdown should either:
  - become read-only/current-actor display plus "Change in Vicky", or
  - explicitly be labeled as "Chat profile" and not scoreboard identity.
- Sam should only use Vicky's active actor/session owner for records.

### 5. LoRa Is A Hub And Needs Handoff Chips

LoRa receives Dewey handoffs now. She also needs to hand off out of lane:

- controller config to Chuck or Wiz
- light guns to Gunner
- LEDs to Blinky
- scoring to Sam
- voice/profile to Vicky
- diagnostics to Doc
- game history/lore to Dewey

Dewey already has handoff chips. LoRa should implement the same visible chip pattern rather than only saying "go to X."

V1 can use URL context summaries:

```text
/assistants?agent={panelId}&context={summary}
```

The structured payload shape should still be locked now so future Gems do not need a redesign.

### 6. Chat Endpoint Ownership Should Be Cleaned Up

Current state:

- Frontend uses `CHAT_ENDPOINT = '/api/launchbox/chat'`.
- The LaunchBox panel file header says `/api/local/lora/chat`.
- `backend/routers/lora.py` exposes `/api/local/lora/chat`.
- `backend/routers/launchbox.py` exposes `/api/launchbox/chat` as a proxy back to the gateway.
- The gateway's real LoRa path is `/api/launchbox/chat`.

Recommended V1 decision:

- Canonical customer LoRa chat endpoint: gateway `/api/launchbox/chat`.
- Backend `/api/local/lora/chat`: mark legacy/simple fallback or remove from mounted panel usage.
- Backend `/api/launchbox/chat` proxy: keep temporarily for compatibility, but document it as a proxy and add a loop-prevention test.
- Update frontend file header to match actual route.

### 7. Sharp Write Routes Must Be Master-Prep Only Or Removed From LoRa AI

These routes should not be customer AI-write surfaces in V1:

- `POST /api/launchbox/diagnostics/autofix/retroarch`
- `POST /api/launchbox/import/apply`
- `POST /api/launchbox/ps2/resolve-apply`
- `POST /api/launchbox/cache/rebuild`
- any LaunchBox XML import/edit behavior

They can remain backend utilities, but LoRa's capability registry should mark them as:

- `master_prep_only`, or
- `route_only` to Doc/operator, or
- not exposed to LoRa AI tools at all.

## Capability Registry Plan

Naming convention:

```text
launchbox.{domain}_{operation}_{target}
```

Recommended initial registry:

| Capability ID | Access | Notes |
| --- | --- | --- |
| `launchbox.library_read_games` | readable | Browse, search, filter, inspect metadata. |
| `launchbox.library_read_platforms` | readable | Platform/genre/stats reads. |
| `launchbox.game_resolve_title` | readable | Resolve title/platform/year to backend-sourced candidate IDs. |
| `launchbox.game_launch_by_id` | action | Allowed in chat and deterministic voice. Not exposed to model in voice. |
| `launchbox.shader_preview_game` | readable | Produces diff; no write. |
| `launchbox.shader_apply_game` | writable | Chat-only, confirmation-gated, 5-minute preview TTL. |
| `launchbox.shader_restore_game` | writable | Chat-only, backup reference required. |
| `launchbox.cache_revalidate` | state_write | Button/master-prep only unless customer explicitly refreshes library. |
| `launchbox.cache_rebuild` | master_prep_only | Not customer AI. |
| `launchbox.platform_xml_read` | readable | Diagnose platform XML/routing. |
| `launchbox.platform_xml_write` | forbidden | Out of V1. Requires future RFC. |
| `launchbox.import_missing_games` | master_prep_only | Do not expose to customer AI. |
| `launchbox.ps2_overrides_apply` | master_prep_only | Should remain maintenance utility. |
| `launchbox.retroarch_autofix` | master_prep_only | Needs preview/backup/scope before wider use. |
| `blinky.game_selected` | route_event | Nonfatal side effect to Blinky. |
| `blinky.game_launch` | route_event | Nonfatal side effect to Blinky. |
| `scorekeeper.launch_session` | route_event | Sam receives launch/session attribution. |
| `profiles.active_actor` | readable | Vicky-owned source of actor identity. |
| `controllers.arcade_mapping` | route_only | Chuck. |
| `controllers.handheld_emulator_mapping` | route_only | Wiz. |
| `lightguns.calibration` | route_only | Gunner. |
| `system.health` | route_only | Doc. |
| `game.history_lore` | route_only | Dewey unless LoRa only gives brief game flavor. |

Access markings:

- `readable`: LoRa may inspect and discuss.
- `action`: LoRa may trigger non-file action under policy.
- `writable`: LoRa may write only through preview, confirmation, validation, backup, and restore.
- `route_event`: LoRa may send event payloads to the owning Gem/service, and failure is nonfatal.
- `master_prep_only`: Greg/operator only.
- `route_only`: LoRa must hand off.
- `forbidden`: not exposed to LoRa.

## Mode And Audience Rules

Session audience remains fixed at session start:

- `master_prep`: Greg on the W: drive build.
- `customer`: cloned cabinet user.

Mode is per turn:

- `chat`
- `voice`

Master-prep behavior:

- Can include diagnostic detail.
- Can mention cache, plugin, direct launch, adapter, XML, and route details.
- Can offer exploratory checks.
- Can surface maintenance-only routes as operator tools, but still with safety gates.

Customer behavior:

- Shorter and safer.
- No raw route names unless needed.
- No unsolicited maintenance actions.
- No LaunchBox XML write claims.
- No shader/config writes without visible preview and confirmation.

Voice behavior:

- Target 1-2 sentences.
- Hard cap 3 sentences.
- No emojis or symbolic decorations that TTS may read awkwardly.
- If detail is needed: "There's more detail here. Switch to chat and I'll show it."

No play-by-play:

- Do not say "Let me check" or "I'm going to call..."
- Perform the read/action and report the result.
- Exception for slow reads: "One moment - reading the LaunchBox library."

## Template Library

The template resolver should be keyed by:

```text
{situation}.{mode}.{sessionAudience}
```

Required V1 situations:

### Capability Discovery

Master-prep chat:

```text
I handle LaunchBox library discovery, game resolve, safe launch by game ID, plugin/cache diagnostics, Dewey handoffs, Sam launch attribution, Blinky launch events, and shader preview/apply overlays. I can inspect the current LaunchBox state now.
```

Customer chat:

```text
I can help you find and launch games from LaunchBox. I can also show safe previews for visual shader changes before anything is written.
```

Customer voice:

```text
I can help you find and launch games by voice. For config changes, switch to chat so I can show the preview first.
```

### Exact Launch

Master-prep chat:

```text
Resolved to {title} on {platform} with LaunchBox ID {gameId}. Launching through the backend launch policy.
```

Customer chat:

```text
Launching {title} on {platform}.
```

Customer voice:

```text
Launching {title}.
```

### Multiple Matches

Master-prep chat:

```text
I found multiple LaunchBox matches for "{request}". Choose the platform, year, or exact title before I launch anything.
```

Customer chat:

```text
I found a few matches. Which one do you want?
```

Customer voice:

```text
I found a few matches. Say the platform or exact title.
```

### No Match

Master-prep chat:

```text
I could not resolve "{request}" in the current LaunchBox cache. I can search nearby titles or inspect cache freshness.
```

Customer chat:

```text
I could not find that game. Try the exact title or platform.
```

Customer voice:

```text
I could not find that game. Try the exact title.
```

### Plugin Offline

Master-prep chat:

```text
The LaunchBox plugin is offline. I can still try supported backend direct-launch paths, but native LaunchBox launch behavior may be unavailable.
```

Customer chat:

```text
The LaunchBox plugin is offline. I can still try a supported fallback launch.
```

Customer voice:

```text
The LaunchBox plugin is offline. I can try a supported fallback.
```

### Launch Unconfirmed

Master-prep chat:

```text
The launch command was issued, but process confirmation timed out. If the game opened, treat this as a soft success; otherwise I can inspect the launch route.
```

Customer chat:

```text
The launch started, but I could not confirm the game process. If the game opened, you can ignore this.
```

Customer voice:

```text
The launch started, but I could not confirm it.
```

### Launch Failed

Master-prep chat:

```text
Launch failed: {reason}. I can inspect the adapter claim, plugin status, and direct-launch diagnostics.
```

Customer chat:

```text
That launch failed: {reason}.
```

Customer voice:

```text
That launch failed.
```

### Shader Preview Ready

Master-prep chat:

```text
Shader preview is ready for {title}. Review the diff; this preview is valid for 5 minutes before I refresh it.
```

Customer chat:

```text
The shader preview is ready. Review it first, then confirm if you want me to apply it.
```

Customer voice:

```text
Switch to chat and I will show the shader preview.
```

### Shader Apply Success

Master-prep chat:

```text
Applied. The shader overlay was written under the sanctioned config path, and the backup reference is available if we need to restore.
```

Customer chat:

```text
Applied. The shader change is saved, and a backup is available.
```

Customer voice:

```text
Shader changes have to be confirmed in chat.
```

### Voice Config Write Request

Master-prep voice:

```text
Switch to chat and I will stage the LaunchBox preview there.
```

Customer voice:

```text
Switch to chat and I will show the preview before anything is written.
```

### Backend Rejected Voice Write

Master-prep chat:

```text
That write was rejected because it came from voice mode. I refreshed the chat preview path for confirmation.
```

Customer chat:

```text
That cannot be written from voice. Switch to chat and I will show the preview.
```

### Cache Stale

Master-prep chat:

```text
The LaunchBox cache is stale. I can revalidate the cache, then rerun the library query.
```

Customer chat:

```text
The game library cache looks stale. I can refresh it before searching again.
```

Customer voice:

```text
The game library cache looks stale. Switch to chat and I can refresh it.
```

### Handoff From Dewey

Master-prep chat:

```text
Dewey handed me this context: "{summary}". I will use it as the current game-discovery context instead of restarting intake.
```

Customer chat:

```text
Dewey handed me the context. What would you like to play?
```

### Active Profile

Master-prep chat:

```text
The active actor for score attribution is {profileName}. LoRa can read that identity, but Vicky owns profile changes.
```

Customer chat:

```text
You are playing as {profileName}.
```

Customer voice:

```text
You are playing as {profileName}.
```

## Routing Rules

Deterministic route triggers:

| Trigger | Target |
| --- | --- |
| controller mapping, cabinet buttons, arcade control panel, encoder, input learn | Chuck |
| handheld controller, gamepad emulator config, PCSX2 controller config, Dolphin controls, Cemu controls, RetroArch controller override | Wiz |
| light gun, Sinden, AimTrak, crosshair, calibration, GunCon, gun game setup | Gunner |
| LED, lighting, button lights, LEDBlinky, lighting effect, verbal lighting effect | Blinky |
| tournament, score, leaderboard, record, high score, winner, Sam | Scorekeeper Sam |
| voice identity, actor profile, Vicky, microphone setup, TTS voice setup | Vicky |
| crash, service down, startup health, everything broken, diagnostics, disk/service/cabinet health | Doc |
| game history, trivia, lore, documentary context, why a game matters | Dewey |

Chat routing, master-prep:

```text
That's {Gem}'s lane for {domain}. I'll package the context so {Gem} can pick up from here.
```

Chat routing, customer:

```text
That belongs with {Gem}. I'll hand it off.
```

Voice routing:

```text
That's {Gem}'s lane.
```

## Handoff Payload Shape

Implementation can start with Dewey-style URL context chips, but the structured shape should be locked now:

```json
{
  "sourceGem": "LoRa",
  "targetGem": "Blinky",
  "reason": "lighting_request",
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
      "type": "game",
      "id": "launchbox-game-id",
      "observedState": {
        "title": "Galaga",
        "platform": "Arcade MAME"
      },
      "source": "lora"
    }
  ],
  "blockedActions": [
    {
      "capabilityId": "launchbox.shader_apply_game",
      "reason": "voice_mode_write_rejected",
      "requestedAt": "ISO-8601"
    }
  ],
  "currentDiagnosis": "short plain-English summary",
  "recommendedNextAction": "short action for receiving Gem"
}
```

Rules:

- `recentTurns` is capped at 10.
- `detectedArtifacts.type` examples: `game`, `config_file`, `platform_xml`, `running_process`, `active_profile`.
- Receiving Gems decide what to do with artifacts based on their own lane.
- Handoff chips should be visible actions, not only text.

## V1 Implementation Plan

1. Add a LoRa constitution module in the gateway gem.
   - Template resolver.
   - Capability registry.
   - Mode/audience normalizers.
   - Routing trigger table.
   - Handoff payload builder.
   - Voice length and no-play-by-play tests.

2. Clean up chat endpoint ownership.
   - Make gateway `/api/launchbox/chat` the canonical LoRa AI route.
   - Update frontend header comments.
   - Mark `/api/local/lora/chat` as legacy/simple fallback unless intentionally used.
   - Keep backend `/api/launchbox/chat` proxy only with a loop-prevention test.

3. Codify voice launch policy.
   - Keep deterministic voice launch through frontend/backend resolve path.
   - Keep `launch_game` hidden from model-driven voice turns.
   - Require fresh candidate envelope for voice "yes" confirmations.
   - Ensure no shader/config writes can be committed from voice.

4. Harden shader writes.
   - Add preview hash and 5-minute preview TTL.
   - Store preview state server-side or in a signed preview envelope.
   - Apply only if hash still matches.
   - Restore only from known backup reference.
   - Review the MAME `mame.ini` best-effort write path and either move it under sanctioned overlay config or make it master-prep only.

5. Lock LaunchBox XML as read-only for V1.
   - Add explicit `launchbox.platform_xml_write = forbidden`.
   - Add tests that LoRa cannot write platform XML.
   - If platform XML is malformed, LoRa diagnoses and routes to operator/Doc rather than editing it.

6. Gate sharp maintenance routes.
   - `autofix/retroarch`: master-prep only until preview/apply semantics exist.
   - `import/apply`: master-prep only and not exposed to LoRa AI tools.
   - `ps2/resolve-apply`: master-prep only and not customer chat/voice.
   - cache rebuild: master-prep only; customer gets safe revalidate/refresh at most.

7. Fix profile semantics in the panel.
   - Use Vicky shared profile as the active actor truth.
   - Either remove the local profile selector or relabel it as chat-only.
   - Make Sam attribution visibly tied to the active actor.

8. Add LoRa handoff chips.
   - Reuse Dewey-style chip navigation.
   - Add deterministic chip targets for Chuck, Wiz, Gunner, Blinky, Sam, Vicky, Doc, and Dewey.
   - Include a structured payload builder even if first implementation only passes URL context.

9. Retire or prove legacy UI pieces.
   - Verify whether `LoraChatDrawer.jsx` is mounted.
   - If unused, mark legacy or remove in a separate cleanup.

## Test Plan

Keep existing tests for:

- launch policy
- LaunchBox panel launch authorization
- launch throttling and in-flight protection
- direct launch routing for console systems
- PS2 direct PCSX2 routing
- launch context updates for Sam
- candidate envelopes
- launch-tool gating for library questions
- voice-origin `launch_game` withholding
- pending selection expiration

Add backend/gateway tests:

- Template resolver selects `master_prep` vs `customer`.
- Every required template has chat and voice variants where applicable.
- Voice templates are at or below 3 sentences.
- Templates avoid "let me check" and "I'm going to" preambles.
- Routing trigger for controller mapping produces Chuck handoff.
- Routing trigger for PCSX2/Dolphin/Cemu controller config produces Wiz handoff.
- Routing trigger for light guns produces Gunner handoff.
- Routing trigger for LED requests produces Blinky handoff.
- Routing trigger for score/leaderboard requests produces Sam handoff.
- Routing trigger for voice/profile requests produces Vicky handoff.
- Routing trigger for system health produces Doc handoff.
- Routing trigger for game history/lore produces Dewey handoff.
- Handoff payload validates shaped arrays and caps `recentTurns` at 10.
- `/api/launchbox/chat` proxy cannot recurse into itself.
- `/api/local/lora/chat` is either tested as legacy fallback or removed from customer panel expectations.
- Voice-origin AI turns do not expose `launch_game`.
- Voice exact-launch fast path still launches only backend-resolved game IDs.
- Voice "yes" launches only when a fresh candidate envelope is `AWAITING_CONFIRMATION`.
- Expired voice selection re-resolves instead of launching stale state.
- Shader apply rejects voice mode at handler level.
- Shader apply rejects missing/stale preview hash.
- Shader apply creates/records backup and validates sanctioned path.
- LaunchBox platform XML write attempts are rejected.
- `autofix/retroarch`, `import/apply`, `ps2/resolve-apply`, and cache rebuild are not exposed to customer LoRa AI.
- Cache revalidate remains available only through intended UI/scope.
- Active Vicky profile headers are passed to launch and Sam tracking.
- Local LoRa chat profile does not override Sam attribution unless explicitly wired to Vicky.
- Blinky side-effect failures do not block launch.

Add frontend/manual acceptance:

- Open LoRa and confirm library browsing, filters, and artwork still work.
- Ask "what can you do?" in customer mode; answer stays short and does not enumerate every registry item.
- Ask "what can you do?" in master-prep; answer includes diagnostic scope.
- Voice "launch Pac-Man arcade" resolves and launches only the intended backend ID.
- Voice ambiguous launch asks one short disambiguation question.
- Voice shader/config request routes to chat preview.
- Shader preview shows diff before apply.
- Shader apply reports backup.
- Plugin offline state gives fallback language without panic.
- Dewey handoff chip opens LoRa with context and does not restart intake.
- LoRa routing chip opens the correct target Gem with context.
- Vicky active actor appears consistently in LoRa and Sam launch attribution.

## Deferred To V2

- Direct LaunchBox XML edits.
- Full LaunchBox import management from customer UI.
- Profile-specific game library preferences.
- Profile-specific shader presets.
- Profile-specific LED behavior.
- Fleet-wide structured handoff ingestion by every Gem.
- Voice-driven shader apply.
- Customer-facing emulator maintenance utilities.
- Supabase-backed favorites/recent-play personalization beyond current session state.
- Advanced recommendation engine.

## Recommended Next Move

LoRa is worth hardening after Wiz/Chuck because she is the front door to actually playing games.

Recommended V1 order:

1. Add the LoRa constitution and deterministic templates.
2. Clean up chat route ownership.
3. Codify voice launch rules and tests.
4. Harden shader preview/apply with hash and 5-minute TTL.
5. Add handoff chips using Dewey's pattern.
6. Clarify Vicky/Sam profile identity in the LoRa panel.

That gives LoRa a clear V1 identity: she is the librarian and launch conductor, not a LaunchBox XML editor and not a general maintenance agent.
