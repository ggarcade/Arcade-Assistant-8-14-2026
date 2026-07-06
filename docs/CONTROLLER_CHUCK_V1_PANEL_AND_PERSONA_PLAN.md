# Controller Chuck V1 Panel And Persona Plan

Date: 2026-05-27

## Bottom Line

We have referenced Chuck repeatedly as the owner of arcade cabinet/control-panel mappings, but this is the first full built-versus-promised audit in the current roadmap pass.

Chuck is one of the more mature panels. The GUI, backend routes, hardware scan surface, input-learn flow, `controls.json` write path, cascade hooks, and six arcade emulator preview lanes already exist. The problem is not lack of code. The problem is that Chuck's safety and conversation rules are not yet as deterministic as the new Wiz PCSX2 plan.

V1 should not be a broad redesign. V1 should harden Chuck into the cabinet-control source of truth:

- deterministic persona constitution
- mode-aware write enforcement
- fixed action-envelope contract
- safer preview/apply semantics for arcade emulator config writes
- explicit routing boundaries
- tests that prove voice, chat, profile, and handoff behavior

## V1 Scope Decision

Chuck owns cabinet-level arcade controls.

In scope for Chuck V1:

- Live arcade encoder detection and status reconciliation.
- `config/mappings/controls.json` as the canonical cabinet mapping dictionary.
- P1/P2/P3/P4 physical layout under the sacred button law.
- Input learn/capture for cabinet encoder controls.
- Preview/apply/reset/restore for cabinet mappings.
- Controller cascade status and manual cascade trigger.
- Arcade emulator control config lanes for MAME, MAME Gamepad, Model 2, Supermodel, Demul, and Flycast Arcade.
- Route handoff when the customer asks about adjacent domains.

Out of scope for Chuck V1:

- Handheld/gamepad console emulator configuration. That is Wiz.
- Light guns. That is Gunner.
- LEDs and lighting effects. That is Blinky.
- LaunchBox platform routing and platform XML. That is LoRa.
- Cross-cabinet system health. That is Doc.
- Active actor/profile identity. That is Vicky.
- Score identity and leaderboards. That is Scorekeeper Sam.

The cabinet mapping itself should remain a household/cabinet-level setting in V1. Chuck may read the active profile for context, display, and handoff, but he should not create per-person cabinet mappings in V1.

## Current GUI Audit

Canonical frontend:

- `frontend/src/panels/controller/ControllerPanel.jsx`
- `frontend/src/panels/controller/ControllerChuckPanel.jsx`

The controller shell defaults to Chuck and lets the user switch to Console Wizard. That split matches the current domain model: Chuck handles arcade cabinet hardware; Wiz handles console/handheld emulator config.

The Chuck panel currently promises:

- 2P/4P visual cabinet layout.
- Immutable physical button order:
  - P1/P2 top row: `1 2 3 7`
  - P1/P2 bottom row: `4 5 6 8`
  - P3/P4 four-button layout.
- Live scan for encoder boards and USB controller inventory.
- Input Learn mode, where the user clicks a visible control and presses the real cabinet input.
- Pending mapping preview before applying to `controls.json`.
- Apply, restore pending edits, and factory reset actions.
- Cabinet Control Status with connected board, saved mapping, runtime endpoints, cascade/baseline, and warnings.
- Collapsible arcade emulator config preview lanes for six domains:
  - `mame`
  - `mame_gamepad`
  - `model2`
  - `supermodel`
  - `demul`
  - `flycast_arcade`
- Engineering Bay sidebar for Chuck chat/diagnosis mode.
- Dewey URL context intake through `?context=...`.

This is a real panel, not a placeholder.

## Built Backend Surface

Important backend routes and services already exist:

- `backend/routers/controller.py`
  - `GET /api/local/controller/mapping`
  - `POST /api/local/controller/mapping/preview`
  - `POST /api/local/controller/mapping/apply`
  - `POST /api/local/controller/mapping/reset`
  - `POST /api/local/controller/profiles/mapping-override`
  - `GET /api/local/controller/baseline`
  - `GET /api/local/controller/cascade/status`
  - `POST /api/local/controller/cascade/preview`
  - `POST /api/local/controller/cascade/apply`
- `backend/routers/chuck_hardware.py`
  - board sanity, firmware preview/apply, board mapping preview/apply, devices, input start/stop/latest/diagnostics, status, refresh, health
- `backend/routers/chuck.py`
  - `POST /api/local/chuck/chat`
  - `GET /api/local/chuck/controller-config-preview/{emulator}`
  - `POST /api/local/chuck/controller-config-apply/{emulator}`
  - `POST /api/local/chuck/controller-config-restore/{emulator}`
- `backend/services/controller_chuck_domains.py`
  - Chuck's six arcade emulator domains
- `backend/services/chuck_config_preview.py`
  - read-only preview service
- `backend/services/chuck_config_writer.py`
  - backup/write/restore service for Chuck-owned arcade config files
- `backend/services/controller_cascade.py`
  - cascade orchestration
- `backend/services/controller_baseline.py`
  - controller baseline state

## Built Versus Needed

What is already solid:

- Chuck has a coherent physical truth surface.
- Live board detection is reconciled against saved mapping state.
- Input capture guards against learning from the wrong controller.
- `controls.json` apply has validation, sanctioned path checks, backup, baseline update, and cascade callout.
- Arcade emulator lanes are isolated from Wizard frontend lanes.
- Chuck's domain registry is separate from Wizard's domain registry.
- There are backend and frontend tests around mapping, hardware routes, cascade, AI context, and lane write authority.

What still needs work:

- The prompt is still mostly prose. It does not have a deterministic template resolver like Wiz.
- Voice mode is not enforced as read/diagnose-only at the Chuck write-route level.
- Chuck's prompt action block does not match the shared `EngineeringBaySidebar` execution contract.
- The config lane "Apply Patch" UI is raw key/value editing, which is fine for master-prep but too sharp for customer mode.
- The arcade config write path lacks preview hashes and a stale-preview TTL.
- MAME has a format ambiguity: the knowledge base correctly describes `default.cfg` as XML, while the generic Chuck writer treats config files as INI/CFG key-value text. That needs a specific MAME decision before customer-facing write claims.
- All six arcade domains are marked write-enabled. That may be correct, but each domain needs service-level proof, not just registry intent.
- The old `frontend/src/components/ControllerChuckPanel.jsx` still exists alongside the canonical panel and should be treated as legacy unless proven mounted.

## Critical Architecture Findings

### 1. Chuck Needs A Constitution Module

Wiz now has `backend/services/wiz_constitution.py`. Chuck should get the same pattern:

```text
backend/services/chuck_constitution.py
```

It should own:

- mode normalization: `chat` or `voice`
- session audience normalization: `master_prep` or `customer`
- deterministic routing triggers
- response template library
- capability registry
- backend write enforcement
- handoff payload shaping
- direct-template detection for high-frequency requests

The prompt should reference the constitution/registry by lookup instead of carrying all rules as prose.

### 2. Voice Cannot Be A Write Surface

Right now the shared sidebar tags diagnosis turns as `mode=voice`, but Chuck's backend write routes do not reject writes based on mode. Chuck's prompt also says diagnosis mode has READ + WRITE capability.

V1 rule should match Wiz:

- Chat mode can preview, confirm, apply, restore, and reset.
- Voice mode can diagnose, read state, and prepare a chat preview.
- Voice mode cannot commit writes.
- Backend write routes reject voice-origin write attempts even if an action block gets through.

This must live in route/service enforcement, not only in the prompt.

Recommended enforcement:

- Add `x-turn-mode` or equivalent action metadata to ExecutionCard writes.
- Treat absent mode from visible panel button clicks as `chat`.
- Treat action blocks produced during diagnosis as `voice`.
- Reject voice writes in:
  - `/api/local/controller/mapping/apply`
  - `/api/local/controller/mapping/reset`
  - `/api/local/controller/profiles/mapping-override` when `confirmed_by != "pending"`
  - `/api/local/controller/cascade/apply`
  - `/api/local/chuck/controller-config-apply/{emulator}`
  - `/api/local/chuck/controller-config-restore/{emulator}`
  - hardware firmware and board mapping apply routes

### 3. ExecutionCard Contract Needs Repair

Chuck's diagnosis prompt currently asks the model to emit:

```json
{
  "action": "mapping_override",
  "display": "Remap [BUTTON] -> Pin [NUMBER]",
  "payload": { "control_key": "[key]", "pin": 1, "source": "chuck_ai" }
}
```

The shared `EngineeringBaySidebar` does not execute that shape. It executes either:

- `wizard_capability_action` through `onCapabilityAction`, or
- a generic action that contains an allowlisted `endpoint`.

The current Chuck action block is therefore likely to queue an ExecutionCard that blocks on execute because no endpoint is present.

V1 should replace this with a Chuck-specific capability action:

```json
{
  "type": "chuck_capability_action",
  "capabilityId": "controls.cabinet_mapping",
  "action": "preview",
  "display": "Preview cabinet mapping change",
  "payload": {
    "control_key": "p1.button1",
    "pin": 8,
    "source": "chuck_ai"
  }
}
```

or a generic allowlisted endpoint action:

```json
{
  "endpoint": "/api/local/controller/profiles/mapping-override",
  "display": "Preview cabinet mapping change",
  "description": "Preview p1.button1 -> pin 8",
  "payload": {
    "control_key": "p1.button1",
    "pin": 8,
    "source": "chuck_ai",
    "confirmed_by": "pending"
  }
}
```

The first option is cleaner because it mirrors Wiz and keeps capability enforcement centralized.

### 4. Config Lanes Need Safer Confirmation Semantics

The current arcade config lanes can show raw key/value patch inputs when `write_support` is true. The parent then posts the patch directly to the apply route.

That is acceptable for Greg/master-prep, but not ideal for customer mode. V1 should move these toward:

1. read current config
2. produce structured preview/diff
3. store preview fingerprints for 5 minutes
4. render diff
5. require explicit confirmation
6. apply only if hashes still match
7. validate and show backup reference
8. restore from known backup if needed

Use the same 5-minute TTL pattern as Wiz. The conversation can remember the issue longer, but the write eligibility should expire quickly.

### 5. MAME Needs A Format-Specific Decision

Chuck's knowledge base says MAME `cfg/default.cfg` is XML. The config writer applies INI-style key/value patches. The MAME generator writes XML from `controls.json`.

V1 should not rely on generic INI patching for MAME `default.cfg` unless the target is proven to be an INI-like file such as `mame.ini`. Recommended split:

- `mame.arcade_controls_default_cfg`: XML renderer/generator route, driven by `controls.json`.
- `mame.arcade_runtime_ini`: INI route only for genuine `mame.ini` settings.

If V1 does not implement MAME XML patching, hide customer-mode raw MAME Apply Patch controls and keep MAME customer writes through `controls.json` plus generator/cascade.

## Capability Registry Plan

Naming convention:

```text
{domain}.{surface}_{input_scope}_{target}
```

Examples:

- `controls.cabinet_mapping_global`
- `mame.arcade_controls_default_cfg`
- `mame_gamepad.arcade_controls_default_cfg`
- `model2.arcade_controls_emulator_ini`
- `supermodel.arcade_controls_supermodel_ini`
- `demul.arcade_controls_paddemul_ini`
- `flycast_arcade.arcade_controls_emu_cfg`
- `led.channels_control_panel` as `route_only` to Blinky
- `launchbox.platform_xml` as `route_only` to LoRa
- `lightguns.calibration_profile` as `route_only` to Gunner
- `profiles.active_actor` as `readable` or `route_only` to Vicky

Access markings:

- `writable`: Chuck may write only through backend-owned preview/apply/restore policy.
- `readable`: Chuck may inspect or mention diagnostically, but not mutate.
- `route_only`: Chuck must hand off to the owning Gem.

Initial writable V1 set:

- `controls.cabinet_mapping_global`
- one proven arcade emulator config lane at a time, starting with the safest non-XML target

The code may currently mark all six arcade emulator domains live-write. The roadmap recommendation is to keep the UI visibility, but require per-domain backend tests before calling each one customer-ready.

## Routing Rules

Chuck should route deterministically when the customer leaves his lane.

Suggested triggers:

| Trigger | Target |
| --- | --- |
| handheld controller, gamepad emulator, PCSX2, Dolphin, Cemu, RetroArch handheld profile | Wiz |
| light gun, Sinden, AimTrak, crosshair, calibration gun | Gunner |
| LED, lighting, LEDBlinky, button lights, verbal lighting effect | Blinky |
| LaunchBox platform, platform XML, launch routing, wrong emulator opens | LoRa |
| system health, everything broken, startup/service health, cross-cabinet diagnosis | Doc |
| score, leaderboard, tournament, record, high score | Sam |
| active profile, voice identity, TTS, microphone, Vicky registration | Vicky |

Chat routing template:

```text
That's [Gem]'s lane for [domain]. I'll package the context so [Gem] can pick up from here.
```

Customer chat routing template:

```text
That belongs with [Gem]. I'll hand it off.
```

Voice routing template:

```text
That's [Gem]'s lane.
```

## Handoff Plan

Dewey already has handoff chips and uses URLs like:

```text
/assistants?agent={panelId}&context={summary}
```

Chuck already consumes `?context=...` and opens the chat drawer with a Dewey handoff message. That is a good V1 bridge.

Future structured payload shape should match the Wiz handoff schema:

```json
{
  "sourceGem": "Chuck",
  "targetGem": "Blinky",
  "reason": "led_lighting",
  "sessionAudience": "customer",
  "conversationMode": "chat",
  "recentTurns": [],
  "detectedArtifacts": [],
  "blockedActions": [],
  "currentDiagnosis": "short summary",
  "recommendedNextAction": "short action"
}
```

V1 can keep the URL summary handoff. The schema should still be documented and tested so Chuck does not paint the fleet into a corner.

## Persona Plan

Chuck should stay practical and distinct, but the Brooklyn mechanic voice needs guardrails. The V1 prompt should be less theatrical and more deterministic.

Core style:

- Direct, plain-spoken cabinet-control mechanic.
- Short in voice mode.
- More diagnostic in master-prep.
- Conservative in customer mode.
- No play-by-play narration before normal tool calls.
- Never pretend he can edit another Gem's files.

Mode rules:

- Chat: action surface.
- Voice: diagnosis/preparation surface.
- Voice responses target 1-2 sentences and hard-cap at 3.
- If the answer needs detail in voice: "There's more detail here. Switch to chat and I'll show it."

Audience rules:

- `master_prep`: Greg on the W: drive build. More detail, adjacent observations, exploratory suggestions allowed.
- `customer`: cloned cabinet user. Shorter, safer, no unsolicited writes, no raw internals unless needed.

## Required Template Library

Chuck should get audience variants for at least these situations:

- Capability discovery.
- "Just fix it."
- Preview ready.
- Stale preview re-preview.
- Apply success.
- Apply validation flag.
- Backend rejected voice write.
- Voice-mode write request.
- No encoder board detected.
- Saved mapping and live board do not match.
- Captured input came from another controller.
- Config lane is preview-only or not proven writable.
- Cascade queued.
- Cascade partially failed.
- Factory reset confirmation needed.
- Out-of-lane routing for Wiz, Gunner, Blinky, LoRa, Doc, Sam, and Vicky.

Example capability discovery:

Master-prep:

```text
I handle cabinet controls: encoder detection, input learn, controls.json preview/apply, cascade status, and proven arcade emulator control config lanes. I can inspect the current cabinet mapping now.
```

Customer:

```text
I can fix arcade cabinet controls safely. I show the mapping preview first, and nothing is written until you confirm.
```

Example voice write request:

```text
Switch to chat and I'll stage the cabinet mapping preview there.
```

Example captured wrong controller:

```text
That input came from another controller, not the cabinet encoder. Press the cabinet control again while Input Learn is active.
```

## V1 Implementation Plan

1. Add `backend/services/chuck_constitution.py`.
   - Clone the proven Wiz structure.
   - Add Chuck capability registry, template resolver, route detection, direct-template detection, handoff builder, and enforcement helpers.

2. Update `backend/services/chuck_service.py`.
   - Accept `turn_mode` and `session_audience`.
   - Preserve mode-tagged history for the model.
   - Run deterministic routing and direct-template checks before calling the model.
   - Inject compact registry/template context into the prompt.

3. Update `backend/routers/chuck.py`.
   - Extend `ChuckChatRequest` with `turnMode` and `sessionAudience`.
   - Enforce write mode in apply/restore routes.
   - Add explicit backend fault responses that map to template keys.

4. Update `backend/routers/controller.py` and `backend/routers/chuck_hardware.py`.
   - Enforce chat-only writes for mapping apply, reset, mapping override commit, cascade apply, firmware apply, and board mapping apply.
   - Allow voice only for read/preview routes.

5. Fix the ExecutionCard contract.
   - Prefer a `chuck_capability_action` path with `onCapabilityAction`.
   - Otherwise add a safe endpoint-based action shape and allowlist `/api/local/controller/profiles/mapping-override`.
   - Make preview and commit separate actions.

6. Harden emulator config lanes.
   - Add preview fingerprints and 5-minute TTL.
   - Hide raw key/value patch controls in customer mode unless the route is fully proven and rendered as a clear diff.
   - Split MAME XML from INI if needed.

7. Update `prompts/controller_chuck.prompt`.
   - Remove stale free-form action block instructions.
   - Add mode/audience rules, routing rules, response length caps, and template lookup instructions.
   - Remove "READ + WRITE in diagnosis mode" language.

8. Keep Dewey-style handoff light for V1.
   - Preserve URL context intake.
   - Add structured handoff schema tests, but defer fleet-wide payload ingestion.

## Test Plan

Keep existing tests for:

- mapping validation
- hardware route safety
- cascade behavior
- Chuck AI context
- frontend lane ownership
- lane write prop wiring

Add backend tests:

- Template resolver selects `master_prep` versus `customer`.
- Chat service preserves mode-tagged history.
- Deterministic route trigger sends light-gun terms to Gunner.
- Deterministic route trigger sends LED terms to Blinky.
- Deterministic route trigger sends LaunchBox platform XML to LoRa.
- Deterministic route trigger sends PCSX2/Dolphin/Cemu/RetroArch handheld terms to Wiz.
- Voice write attempts are rejected for mapping apply/reset.
- Voice write attempts are rejected for mapping override commit but not for pending preview.
- Voice write attempts are rejected for Chuck config apply/restore.
- Readable and route-only registry entries reject writes at the handler.
- Handoff payload validates shaped arrays and caps recent turns at 10.
- Stale preview TTL causes re-preview before apply.
- MAME XML target cannot be modified through generic INI patching.
- All live-write arcade emulator domains have per-domain backup/write/restore validation tests.

Add frontend/prompt tests:

- Chuck prompt contains both audience variants for each required template.
- Voice templates stay at or below 3 sentences.
- Templates avoid "let me check" and other play-by-play phrasing.
- Chuck action blocks use the accepted capability/action schema.
- Customer mode does not expose raw patch controls unless the lane is approved for customer write.
- Dewey URL context opens Chuck chat with the handoff message.

Manual acceptance:

- Open Chuck from the controller shell and confirm it defaults correctly.
- Scan board and verify connected-board/saved-mapping distinction.
- Input Learn captures cabinet input and blocks wrong-controller captures.
- Preview/apply to `controls.json` creates backup and updates status.
- Voice "just fix it" routes to chat preview instead of writing.
- Customer "what can you do?" stays short.
- Master-prep "what can you do?" includes diagnostic depth.
- Dewey handoff chip opens Chuck with context.

## Deferred To V2

- Per-person cabinet mapping profiles.
- Profile-specific LED behavior.
- Full structured cross-Gem handoff ingestion.
- Per-game customer-facing arcade control remaps.
- Advanced analog devices such as spinner/trackball/ServoStik automation beyond diagnostics.
- Raw config editors for customers.
- Fleet-wide shared capability registry.

## Recommended Next Move

Before moving to LoRa or Sam implementation, do one Chuck hardening pass:

1. Build `chuck_constitution.py`.
2. Fix Chuck's action-envelope mismatch.
3. Add backend voice-write rejection.
4. Add hash/TTL semantics to at least the cabinet mapping action path.
5. Decide the MAME XML versus INI split.

That gives the whole Arcade Assistant a stronger physical-control foundation. Chuck is the source of cabinet button truth; if his contract is loose, every downstream panel inherits uncertainty.
