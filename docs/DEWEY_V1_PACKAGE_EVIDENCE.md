# Dewey V1 Package Evidence

Date: 2026-05-28
Package: Dewey V1 - arcade historian / concierge panel

Traced against `codex/2026-04-23-baseline` after DEWEY-1..DEWEY-6. Legend: ✅ present / verified · ❌ missing · — not applicable.

## onCapabilityAction proof

DEWEY-1 was scoped to "find the EngineeringBaySidebar mount and wire `onCapabilityAction`." Investigation found that **Dewey does not use `EngineeringBaySidebar` at all** — unlike Chuck, Console Wizard, Blinky, and Vicky, the Dewey panel ships a bespoke chat UI (`sendMessage`, `/api/local/dewey/handoff`, `searchArcadeLore`, `TriviaExperience`). There is no sidebar mount to attach the prop to.

| Check | Result | Evidence |
|-------|--------|----------|
| `EngineeringBaySidebar` imported in DeweyPanel.jsx | ❌ none | `grep -c "EngineeringBaySidebar" frontend/src/panels/dewey/DeweyPanel.jsx` → 0 |
| Any Dewey wrapper mounting the sidebar | ❌ none | grep across `frontend/src` finds no Dewey + EB pairing |
| Dewey chat surface | bespoke | `sendMessage` ([DeweyPanel.jsx](frontend/src/panels/dewey/DeweyPanel.jsx)), `POST /api/local/dewey/chat`, `POST /api/local/dewey/handoff` |

**Decision (user-confirmed): mark N/A and document.** No capability-action handler was added, because there is no consumer for it — adding an unconsumed `handleDeweyCapabilityAction` would be dead code, contrary to the no-dead-code stance applied across the Blinky/Console Wizard/Vicky packages. Dewey already routes to specialists through its semantic-chip path (`PANEL_TARGET_MAP` + `buildSemanticChips`) and the `/handoff` endpoint; that is Dewey's equivalent of the capability bridge and it is already wired.

The four endpoints the plan named all exist and remain reachable from Dewey's existing UI: `/api/local/dewey/chat`, Dewey search (via `deweySearchClient`), trivia (`/api/local/dewey/trivia/*`), and `/api/local/dewey/handoff`. None required new wiring for V1.

## Doc chip routing proof

DEWEY-2 added Doc (system health) to the semantic-chip routing map so a system-health route tag renders a chip that opens the Doc panel. The chip's `id` is `doc`, which `Assistants.jsx` already recognizes (`agent === 'doc'`).

| Item | Added | Location |
|------|-------|----------|
| `doc` → `{ id: 'doc', label: 'Doc (System Health)' }` | ✅ | [DeweyPanel.jsx:83](frontend/src/panels/dewey/DeweyPanel.jsx:83) |
| `system_health` alias → `doc` | ✅ | [DeweyPanel.jsx:84](frontend/src/panels/dewey/DeweyPanel.jsx:84) |
| `system-health` alias → `doc` | ✅ | [DeweyPanel.jsx:85](frontend/src/panels/dewey/DeweyPanel.jsx:85) |
| `doc` in `ASSISTANTS_AGENT_ALLOWLIST` | ✅ | [DeweyPanel.jsx:96](frontend/src/panels/dewey/DeweyPanel.jsx:96) |
| `Assistants.jsx` accepts agent `doc` | ✅ (pre-existing) | `agent === 'doc'` at [Assistants.jsx:293](frontend/src/components/Assistants.jsx:293) |

Three keys were added (`doc`, `system_health`, `system-health`) because the backend emits the specialist id from a free-form `[ROUTE: specialist_id]` tag; covering the underscore and hyphen spellings makes the normalizer robust to whichever form the prompt emits.

**Known dependency (documented, not changed):** the Dewey prompt currently suppresses Doc routing in V1 — `prompts/dewey.prompt:79` reads "Never route to Scorekeeper Sam, Doc, system-health, diagnostics, or Wiz in V1." DEWEY-2's scope is the frontend `PANEL_TARGET_MAP` only, and the conservative plan rules do not authorize a prompt change. The chip path is therefore wired and ready, but a chip will not actually appear until a later step lifts that prompt gate and the backend emits `[ROUTE: doc]` (or `system_health`). This is intentional: the frontend is prepared without overriding a deliberate V1 product decision baked into the prompt.

## Voice-write guard proof

DEWEY-3 added `controller_shared.reject_voice_write(request, "<action>")` to Dewey's persistent write endpoints. Read-only endpoints (chat, search, trivia questions, headlines/news) are intentionally left unguarded.

| Route | Method | Path | Guard line | Category |
|-------|--------|------|-----------:|----------|
| Create profile | POST | `/api/local/dewey/profiles` | [dewey.py:76](backend/routers/dewey.py:76) | profile write |
| Update profile | PUT | `/api/local/dewey/profiles/{user_id}` | [dewey.py:88](backend/routers/dewey.py:88) | profile write |
| Save trivia stats | POST | `/api/local/dewey/trivia/save-stats` | [dewey.py:485](backend/routers/dewey.py:485) | trivia save + tendency write |

Import: `from backend.services.controller_shared import reject_voice_write` at [dewey.py:28](backend/routers/dewey.py:28).

Implementation note: `save_trivia_stats` already binds `request` to its Pydantic body, so the FastAPI `Request` is named `http_request` there. The guard reads `x-turn-mode`; a `voice` turn returns 403, anything else passes.

### Endpoints intentionally NOT guarded (voice may call / out of scope)

- Read-only: `GET /profiles/{user_id}`, `GET /trivia/questions`, `GET /trivia/collection-questions`, `GET /trivia/stats/{profile_id}`, `GET /trivia/fresh`, chat (`/api/local/dewey/chat`), search, and the news/headlines feed — none persist user config.
- `POST /handoff` — navigation/context-forward action, not a persistent config write; guarding it would break voice-initiated handoffs (which are the intended UX).
- `POST /trivia/generate`, `/trivia/generate-ai`, and `/trivia/scheduler/*` — operator/admin generation and scheduler controls, not the user-data writes named in DEWEY-3's candidate list ("profile write, trivia save, tendency writes"). They are not reachable from a normal voice turn. Flagged here as a possible V2 hardening item, not guarded in V1 to avoid over-scoping.

The three guarded routes match DEWEY-3's explicit candidates exactly: profile write (x2) and the trivia-save which is also the tendency write.

## V2 deferrals

DEWEY-4 placed `TODO(dewey-v2)` markers without implementing anything (per the "DO NOT build the card system / finish trivia / mount HotkeyOverlay" rules).

| Item | Marker location | Decision deferred |
|------|-----------------|-------------------|
| HotkeyOverlay quarantine | [HotkeyOverlay.jsx:1](frontend/src/components/HotkeyOverlay.jsx:1) | Mount or delete the quarantined component (NOT mounted in V1 per rule) |
| Collection trivia | [dewey.py:416](backend/routers/dewey.py:416) | Finish LaunchBox integration or hide the Collection category (NOT finished per rule) |
| deweyClient stubs | [deweyClient.js:113](frontend/src/services/deweyClient.js:113) | Implement or delete screenshot/sound/versus/badges/challenges/leaderboard (the "card system" — NOT built per rule) |
| DeweyPanel monolith | [DeweyPanel.jsx:1](frontend/src/panels/dewey/DeweyPanel.jsx:1) | Extract DeweyGalleryCarousel, DeweyChipDispatcher, DeweyHandoffListener (monolith NOT split per rule) |
| player_tendencies.py V1 file | [player_tendencies.py:6](backend/services/player_tendencies.py:6) | Migrate callers to tendency_service.py (V2) and delete this V1 file |
| Dewey voice ID | [ttsClient.js:585](frontend/src/services/ttsClient.js:585) | Verify and pin Dewey voice ID to match backend `DEWEY_VOICE_ID` |

## Verification commands

- `grep -c "EngineeringBaySidebar" frontend/src/panels/dewey/DeweyPanel.jsx` → 0 (confirms DEWEY-1 N/A)
- `grep -n "doc:\|system_health:\|'system-health':\|'doc'" frontend/src/panels/dewey/DeweyPanel.jsx` → map keys + allowlist entry
- `grep -n "reject_voice_write" backend/routers/dewey.py` → import + 3 guards
- `python -c "from backend.routers import dewey; print('OK')"` → OK
- `grep -rn "TODO(dewey-v2)" frontend/src backend` → 6 markers
