# CODEBASE_HUMAN_INDEXING_STANDARD.md

## 1. Purpose

This standard exists so Arcade Assistant remains human-readable, human-indexable, and maintainable after AI-assisted coding.

Arcade Assistant is a local-first cabinet system with a React/Vite frontend, Node/Express gateway, FastAPI backend, gateway-mediated APIs, deterministic root/path rules, panel-specific personas, hardware-facing workflows, and safety gates for persistent writes. Future code must be understandable to a human developer who did not participate in the AI build process.

The goal is not excessive commenting. The goal is traceability. A human should be able to quickly identify:

- Which panel, persona, service, or subsystem owns a file.
- Which routes a feature calls or exposes.
- Whether behavior is read-only, write-capable, AI-backed, hardware-facing, launch-capable, diagnostic-only, or legacy compatibility.
- Which local, cloud, disk, hardware, and event-bus dependencies are involved.
- What change risk exists before editing the file.

## 2. Who Must Follow This

Every AI agent and human developer must follow this standard when creating or modifying non-trivial Arcade Assistant code.

This includes:

- Codex.
- Claude Code.
- Anti-Gravity.
- Jules / Google coding agents.
- Future AI coding assistants.
- Future human maintainers.

Small edits may not require a full header, but every non-trivial behavioral change must preserve human traceability.

## 3. Core Rule

If a file owns behavior, routes, writes, hardware access, AI calls, panel state, or cross-panel communication, it must explain what it owns, what it does not own, and how a human can trace it.

## 4. Documentation Levels

### A. Tiny Helper / Obvious Utility

Examples: pure formatting helpers, small constants, narrow type definitions, trivial selectors.

Requirements:

- Clear, domain-specific naming.
- No large header required when ownership and behavior are obvious.
- Must not hide writes, routes, AI calls, process launches, hardware actions, or panel state changes behind a generic name.

### B. Important Support File

Examples: frontend service clients, shared hooks, backend helper modules, gateway helpers, path utilities, state adapters.

Requirements:

- Concise purpose comment or module header.
- Ownership and caller/callee relationship.
- Route, path, state, cloud, or event-bus dependencies where applicable.
- Safety class if the file reads, writes, launches, calls AI, or touches hardware.

### C. Critical System File

Examples:

- Panel files.
- Backend routers.
- Gateway route files.
- AI/persona services.
- Hardware services.
- Config writers.
- Supabase access layers.
- Event bus modules.
- Profile, session, and tendency writers.
- Launch code.

Requirements:

- Full human-indexing header.
- Route status vocabulary where routes are involved.
- Safety class vocabulary.
- Ownership boundaries.
- Related files.
- Write, backup, log, sanctioned path, cloud, hardware, launch, or AI behavior where applicable.

## 5. Required File Header Template

Use the shortest complete form that answers the fields relevant to the file. Keep headers factual and searchable.

### A. Frontend Panel/Component File

```text
/*
Arcade Assistant Human Index
Domain/Panel: <panel or domain name>
Purpose: <what this file renders or coordinates>
Owns: <state, UI workflow, panel surface, local interaction>
Does not own: <backend writes, hardware actions, AI transport, other panel state>
Primary routes called: <gateway paths, usually /api/local/...>
Primary child components/hooks/services: <local dependencies>
Safety notes: <READ_ONLY, STATE_WRITE, CONFIG_WRITE, AI_CALL, etc.; note preview/apply gates>
Related files: <frontend, gateway, backend, prompt, docs, tests>
*/
```

### B. Frontend Service/Client File

```text
/*
Arcade Assistant Human Index
Purpose: <client responsibility>
Routes called: <gateway paths only unless explicitly approved otherwise>
Called by: <panels/components/hooks>
Gateway mediation: <gateway-only / temporary direct backend / legacy compatibility>
Safety notes: <read/write/AI/cloud behavior>
Legacy/deprecated status: <LIVE, LEGACY_COMPAT, DEPRECATED_REMOVE_AFTER, etc.>
Related files: <gateway route, backend router/service, tests>
*/
```

### C. Gateway Route File

```text
/*
Arcade Assistant Human Index
Purpose: <gateway/BFF responsibility>
Public routes: <browser-facing paths>
Backend targets: <FastAPI paths or local services>
Required headers/scopes: <identity, tenant, panel, diagnostic, auth, if any>
Caller panels: <frontend owners>
Safety class: <READ_ONLY, STATE_WRITE, CONFIG_WRITE, PROCESS_LAUNCH, AI_CALL, etc.>
Route status: <LIVE, LEGACY_COMPAT, QUARANTINED, EXPERIMENTAL, etc.>
Legacy/compatibility status: <compat gate and removal expectations>
Related files: <frontend callers, backend routers/services, tests/docs>
*/
```

### D. Backend Router File

```text
"""
Arcade Assistant Human Index
Purpose: <FastAPI router responsibility>
Routes exposed: <backend paths>
Service layer used: <service modules/classes/functions>
Write behavior: <none / preview-only / apply-capable / state/config/cloud/hardware>
Preview/apply/backup/log status: <how persistent writes are gated and recorded>
Sanctioned path behavior: <manifest/root helper/path allowlist behavior>
Caller/gateway path: <gateway route and frontend caller>
Safety class: <READ_ONLY, STATE_WRITE, CONFIG_WRITE, HARDWARE_ACTION, etc.>
Route status: <LIVE, LEGACY_COMPAT, QUARANTINED, EXPERIMENTAL, etc.>
Related files: <services, frontend callers, docs, tests>
"""
```

### E. Backend Service File

```text
"""
Arcade Assistant Human Index
Purpose: <service responsibility>
Called by: <routers, jobs, launchers, diagnostics>
Owns: <domain state, path operation, hardware operation, AI operation>
Does not own: <caller UI, unrelated panels, gateway routing, unrelated writes>
Disk/cloud/hardware access: <roots, Supabase, executable, device, mock mode>
Error/logging behavior: <exceptions returned, log paths, audit events>
Safety class: <READ_ONLY, STATE_WRITE, CONFIG_WRITE, HARDWARE_ACTION, etc.>
Related files: <routers, path helpers, tests, docs>
"""
```

### F. AI/Persona Service File

```text
"""
Arcade Assistant Human Index
Persona/Panel: <persona and panel id>
Prompt source: <prompt file, database/config source, or builder>
AI transport path: <SecureAIClient/panel_config/gateway/backend path>
SecureAIClient/panel_config usage: <how model/provider/config is resolved>
Tools/actions available: <read-only tools, writes, launch actions, hardware actions, if any>
Must not do: <cross-persona routing, hidden provider fallback, unsafe writes, etc.>
Related frontend drawer/panel: <frontend files>
Related backend/gateway files: <routers/services>
Logging/cost path: <telemetry/logging if applicable>
"""
```

## 6. Route Indexing Rules

Every new or modified route must be traceable from frontend to gateway to backend, or must clearly state why it is a local-only or compatibility-only exception.

For any route added or changed, nearby code or the file header must answer:

- What frontend file calls this?
- Does it go through the gateway?
- What backend route receives it?
- What panel/persona owns it?
- Is it live, legacy, compatibility-only, experimental, or quarantined?
- Does it read only, write state, write config, launch a process, touch hardware, or call AI?

Standard route status vocabulary:

- `LIVE`: Current production/local-cabinet route.
- `LEGACY_COMPAT`: Compatibility surface for old callers; do not expand without explicit approval.
- `QUARANTINED`: Intentionally disabled, gated, or isolated due to safety or architectural concerns.
- `EXPERIMENTAL`: Allowed for active development only; must not be presented as production behavior.
- `DEPRECATED_REMOVE_AFTER`: Deprecated with an explicit removal condition or date.
- `TEST_ONLY`: Test harness route or fixture only.

Route indexing should use stable search terms such as `Gateway path: /api/local/...`, `Backend route: backend/routers/...`, and `Route status: LIVE`.

## 7. Safety Class Vocabulary

Use the following safety classes in headers, route comments, docs, and closeouts:

- `READ_ONLY`: Reads local, cloud, process, route, or hardware state without mutating it.
- `STATE_WRITE`: Writes local runtime state, profile state, session state, score state, tendency state, or event state.
- `CONFIG_WRITE`: Writes persistent configuration, emulator configuration, cabinet configuration, panel configuration, or user settings.
- `HARDWARE_ACTION`: Activates, configures, calibrates, tests, or otherwise touches physical hardware.
- `PROCESS_LAUNCH`: Starts, stops, restarts, kills, or supervises a process, emulator, helper executable, or launcher.
- `CLOUD_WRITE`: Writes Supabase or other cloud-hosted state.
- `AI_CALL`: Calls an AI model, provider proxy, local model, or AI transport.
- `DIAGNOSTIC_ONLY`: Intended only for diagnosis and must not bypass normal safety gates.
- `LEGACY_COMPAT`: Exists to keep old callers working; must not become the preferred path.

Persistent config writes require `Preview -> Apply -> Backup -> Log` unless an approved fast-path exception is explicitly documented near the write path.

## 8. Panel / Persona Ownership Rules

Arcade Assistant has nine primary panels/personas:

- LaunchBox LoRa / `lora`
- Dewey / `dewey`
- ScoreKeeper Sam / `sam`
- Controller Chuck / `chuck`
- Controller Wizard / `wiz`
- LED Blinky / `blinky`
- Gunner / `gunner`
- Vicky Voice / `vicky`
- Doc / `doc`

Each panel/persona must stay in its lane.

Rules:

- Do not silently route one persona through another persona's AI service.
- Do not create shared AI paths that hide which persona owns a response.
- Do not let one panel directly mutate another panel's state.
- Cross-panel communication should use the approved event bus or an explicit gateway/backend contract.
- Shared utilities are allowed only when they do not erase ownership boundaries.
- Shared UI primitives must not imply shared domain ownership.
- Shared backend helpers must document the caller panels they support when they affect panel state, writes, AI calls, launch behavior, or hardware behavior.

## 9. AI Call Indexing Rules

All AI calls must be traceable by:

- Panel/persona.
- Provider path.
- Prompt source.
- Model/config source.
- Frontend caller.
- Backend service.
- Logging/cost path.

New AI calls should use the approved per-panel configuration flow, including `SecureAIClient` and `panel_config` where applicable. Do not add direct API keys, direct provider calls, hidden fallback providers, or generic AI helpers that obscure panel ownership.

Legacy AI shims must be labeled clearly with `LEGACY_COMPAT`, `QUARANTINED`, or `DEPRECATED_REMOVE_AFTER` status and must not be expanded unless a task explicitly approves compatibility work.

## 10. Disk / Path / Config Write Rules

Any file that reads or writes disk must document:

- Root resolver used.
- `AA_DRIVE_ROOT` dependency.
- `AA_REPO_ROOT` or `AA_IDENTITY_ROOT` dependency, if applicable.
- Manifest or sanctioned path behavior.
- Backup behavior.
- Restore behavior, if any.
- Log file written, if any.
- Whether the operation is preview-only or apply-capable.

Rules:

- Do not hardcode `A:\`, `W:\`, `C:\`, or user-specific paths in new code.
- Use established root/path helpers.
- Use manifest and sanctioned path enforcement for cabinet content, emulator, config, and identity operations.
- Any unavoidable external executable path must be documented with why it is unavoidable and how failure is surfaced.
- Supabase is a cloud relay/config layer unless a specific contract says otherwise; it is not a replacement for local cabinet truth.

## 11. Hardware Action Indexing Rules

Hardware-facing code must document:

- Hardware family.
- Board/device type.
- Mock vs real mode.
- Office approximation vs basement truth, if relevant.
- Whether an action is read-only, test-only, or writes/activates hardware.
- Failure modes surfaced to the UI.

This applies to:

- Controller Chuck.
- Controller Wizard.
- LED Blinky.
- Gunner.
- Launch processes where hardware, emulator, controller, light-gun, display, audio, or LED state is affected.

Hardware code must not present simulated, mock, office-only, or estimated behavior as real cabinet truth.

## 12. Diagnostic Mode Rules

Diagnostic Mode does not bypass safety.

Even in Diagnostic Mode:

- Gateway mediation still applies.
- Sanctioned paths still apply.
- `Preview -> Apply -> Backup -> Log` still applies for persistent config writes.
- Identity headers still apply.
- Panel ownership still applies.
- Hardware actions must still identify mock vs real mode.
- AI calls must still identify the panel/persona and approved model/config path.

Diagnostic Mode may expose additional detail, but it must not become a hidden privileged execution path.

Wiz-specific note, 2026-05-27: Controller Wizard intentionally inverts the older troubleshooting assumption. Regular Wiz chat is the only configuration-action surface for preview, apply, restore, rollback, and executable action cards. Wiz Diagnostic Mode/voice is hands-free brainstorming and triage only; it preserves the same drawer/session/history, but must not queue or execute config actions.

## 13. Human Search Keywords

Important files must include stable searchable terms when relevant.

Examples:

- `Owner: ScoreKeeper Sam`
- `Panel: sam`
- `Safety: CONFIG_WRITE`
- `Route status: LIVE`
- `Gateway path: /api/local/...`
- `Backend router: backend/routers/...`
- `Frontend caller: frontend/src/...`
- `Prompt source: prompts/...`
- `AA_DRIVE_ROOT`
- `Preview -> Apply -> Backup -> Log`
- `LEGACY_COMPAT`

The goal is to let a human use grep/search and quickly find the owner and data path.

## 14. Change Discipline

Future AI agents and human developers must apply this discipline for non-trivial changes.

Before coding:

- Identify files expected to change.
- Identify panel/domain ownership.
- Identify whether the change is read-only, write-capable, AI-call, hardware, launch, cloud-write, or config-related.
- Identify route flow: frontend -> gateway -> backend where applicable.
- Identify whether `frontend/dist` must be rebuilt because frontend source changed.

During coding:

- Keep changes surgical.
- Do not create duplicate routes or helpers if an existing owner exists.
- Do not hide behavior in generic shared files without documenting ownership.
- Do not change panel ownership boundaries casually.
- Do not expand legacy compatibility surfaces without explicit task scope.

After coding:

- Update `README.md` if the change affects repo orientation, startup behavior, architecture summary, or operational guardrails.
- Update `ROLLING_LOG.md` with what changed, why, and verification.
- Update any relevant preservation contract, panel contract, or subsystem doc if functionality changes.
- Ensure source and `frontend/dist` are synchronized when frontend source changes, per project policy.
- Report route changes, safety class, tests/checks, and known limitations in the closeout.

## 15. What Not To Do

Avoid these anti-patterns:

- Do not add mystery helpers with vague names like `utils.js` if the behavior is domain-specific.
- Do not create direct frontend-to-backend `:8000` calls unless explicitly approved and documented as temporary/quarantined.
- Do not create direct Supabase calls in frontend panel code unless the architecture explicitly allows it.
- Do not add hidden fallback providers or direct API-key calls.
- Do not leave commented-out old implementations in live files.
- Do not make visual UI changes that imply backend capability that does not exist.
- Do not add buttons that call missing routes.
- Do not mark a feature "done" because the UI exists.
- Do not use `README.md` as a dumping ground for long session history.
- Do not bury critical ownership info only in chat transcripts.
- Do not use Diagnostic Mode as a reason to skip route, path, identity, write, AI, or hardware safety rules.
- Do not treat Supabase as the source of cabinet truth unless a specific architecture contract says so.
- Do not modify `frontend/dist` unless frontend source changed or documentation tooling unexpectedly requires it.

## 16. Required Closeout Format for Future Coding Agents

Future coding agents should close each task with this format:

```text
Files changed:
- <path>: <what changed>

Behavior changed:
- <none / concise behavior summary>

Routes added/changed:
- <none / route, status, frontend caller, gateway path, backend route>

Safety class:
- <READ_ONLY / STATE_WRITE / CONFIG_WRITE / HARDWARE_ACTION / PROCESS_LAUNCH / CLOUD_WRITE / AI_CALL / DIAGNOSTIC_ONLY / LEGACY_COMPAT>

Human indexing added/updated:
- <headers, route comments, docs, searchable keywords>

Tests/checks run:
- <commands and results>

README/ROLLING_LOG updates:
- <what was updated or why not needed>

Known limitations:
- <none / specific limitation>

Follow-up needed:
- <none / specific follow-up>
```

## 17. Acceptance Checklist

Future reviewers should ask:

- Can I identify the owner panel/persona?
- Can I trace frontend -> gateway -> backend?
- Can I tell whether this file reads, writes, launches, touches hardware, or calls AI?
- Can I identify whether the route is live or legacy?
- Can I find safety behavior?
- Can I find related files?
- Can I search by stable keywords?
- Would a new developer understand this without reading chat history?

If the answer is no for a non-trivial behavioral file, the indexing work is incomplete.

## 18. Final Authority Statement

This standard is part of the Arcade Assistant finish-line discipline. Future AI-generated code that does not satisfy this standard should be treated as incomplete, even if it appears to work.
