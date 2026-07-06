# LaunchBox LoRa — V1 Production Evidence

**Panel:** LaunchBox LoRa (the voice-enabled game library + launcher)
**Status:** V1 production-ready
**Date:** 2026-05-29
**Branch:** `codex/2026-04-23-baseline`

This is LoRa's "birth certificate" — proof that the panel meets the same standard
as the other seven cabinet personas (Chuck, Wiz, Sam, Blinky, Doc, Gunner, Vicky).
Every claim below was verified against the live code on the W: golden drive.

---

## Capability Matrix

LoRa owns 16 capabilities across three access tiers, plus 8 cross-persona
handoff lanes she recognizes but never writes. The tiers are defined in
`backend/services/lora_constitution.py` (`LORA_CAPABILITY_REGISTRY`).

| Capability | Tier | Voice Allowed | Endpoint(s) | Write Guard |
|------------|------|:---:|-------------|-------------|
| `lora.library_browse` | readable | ✅ | `GET /api/launchbox/games`, `/game/{id}`, `/random` | — |
| `lora.resolve` | readable | ✅ | `GET /api/launchbox/resolve`, `/diagnostics/resolve` | — |
| `lora.platforms` | readable | ✅ | `GET /api/launchbox/platforms`, `/platform-aliases`, `/genres` | — |
| `lora.stats` | readable | ✅ | `GET /api/launchbox/stats`, `/images/stats` | — |
| `lora.plugin_status` | readable | ✅ | `GET /api/launchbox/plugin-status` | — |
| `lora.diagnostics_read` | readable | ✅ | `GET /api/launchbox/diagnostics/dry-run`, `/adapters`, `/claim`, `/resolve` | — |
| `lora.shaders_read` | readable | ✅ | `GET /api/launchbox/shaders/available`, `/shaders/game/{id}`, `/shaders/preview` | — |
| `lora.launch` | ephemeral | ✅ | `POST /api/launchbox/launch/{game_id}`, `/launch-by-title` | — |
| `lora.frontend_launch` | ephemeral | ✅ | `POST /api/launchbox/retrofe/launch`, `/pegasus/launch`, `/frontend/launchbox/launch` | — |
| `lora.local_play` | ephemeral | ✅ | `POST /api/local/launchbox/play` | — |
| `lora.shader_apply` | writable | ❌ | `POST /api/launchbox/shaders/apply` | `reject_voice_write(request, "launchbox.shader.apply")` |
| `lora.shader_revert` | writable | ❌ | `POST /api/launchbox/shaders/revert` | `reject_voice_write(request, "launchbox.shader.revert")` |
| `lora.shader_delete` | writable | ❌ | `DELETE /api/launchbox/shaders/game/{game_id}` | `reject_voice_write(request, "launchbox.shader.delete")` |
| `lora.diagnostics_autofix` | writable | ❌ | `POST /api/launchbox/diagnostics/autofix/retroarch` | `reject_voice_write(request, "launchbox.diagnostics.autofix")` |
| `lora.emulators_redetect` | writable | ❌ | `POST /api/launchbox/diagnostics/emulators/redetect` | `reject_voice_write(request, "launchbox.diagnostics.redetect")` |
| `lora.images_refresh` | writable | ❌ | `POST /api/launchbox/images/refresh` | `reject_voice_write(request, "launchbox.images.refresh")` |

**Tier rationale**

- **readable** — read-only queries; no state changes, so voice is always allowed.
- **ephemeral** — launching a game starts a process the user can exit at any time.
  It writes no config, so launching by voice (LoRa's core feature) is allowed.
- **writable** — permanent changes to emulator/image config files on disk. Voice
  is rejected; these must be confirmed in the chat panel.

**Special case — `POST /api/launchbox/chat`:** intentionally **not** guarded in
`launchbox.py`. It proxies to the Node.js gateway, whose system prompt already
carries LoRa's voice-safety rules. The gateway owns that turn.

**Cross-persona handoffs (route_only, 8):** `controls.cabinet_mapping` (Chuck),
`handheld_gamepad.wiz` (Wiz), `lightguns.gunner` (Gunner), `led_lighting.blinky`
(Blinky), `voice_identity.vicky` (Vicky), `system_health.doc` (Doc), `score.sam`
(Sam), `general_arcade.dewey` (Dewey). LoRa recognizes these so she can route
out instead of guessing; she never owns or writes them.

---

## Model Configuration

Verified in `gateway/services/panel_config_resolver.js`.

- **Primary:** `gemini-3.1-pro` — set remotely in the Supabase `panel_config`
  row (`panel = 'lora'`); no code change needed to switch models.
- **Fallback:** `gemini-2.5-flash` — the `.env` fallback (`process.env.GEMINI_MODEL
  || 'gemini-2.5-flash'`), used when the Supabase row is missing or the query
  fails. A per-row `fallback_model` column is also honored when present.
- **Config source:** Supabase table `panel_config`, `panel = 'lora'`, columns
  `provider, model, enabled, fallback_provider, fallback_model, cabinet_id`.
- **Cache TTL:** `CACHE_TTL_MS = 60_000` (60s, normal) / `FALLBACK_TTL_MS =
  15_000` (15s, when serving the `.env` fallback so a fixed row is picked up
  sooner).
- **Supabase project ref:** `zlkhsxacfyxsctqpvbsh` (RLS enabled).

---

## Infrastructure Checklist

| Component | Status | Notes |
|-----------|:---:|-------|
| Constitution | ✅ | `backend/services/lora_constitution.py` — 3 owned tiers, 24 registry entries (16 owned + 8 handoffs) |
| Voice-write guards | ✅ | 6 WRITE endpoints in `backend/routers/launchbox.py` call `reject_voice_write(request, ...)` |
| TTS circuit breaker | ✅ | `frontend/src/services/ttsClient.js` — CLOSED → OPEN → HALF_OPEN, 3-failure threshold, 60s→5min backoff |
| System prompt | ✅ | `gateway/gems/aa-lora/system_prompt.js` — voice-safety rules, error handling, model secrecy (Anthropic/Claude/Gemini/Google) |
| Persona config | ✅ | `LORA_PERSONA` in `LaunchBoxPanel.jsx` — single source of truth for name (accent `#ea88ff`, voice profile `lora`) |
| Dead code cleaned | ✅ | 3 unused functions removed from `launchbox.py`; dead `LoraChatDrawer.jsx` deleted |
| audit_log fixed | ✅ | `from backend.services.audit_log import append as audit_log_append` — 6 latent `NameError` call sites resolved |
| Capability action hook | ✅ | `handleLoraCapabilityAction` in `LaunchBoxPanel.jsx` gates voice-mode shader writes in the inline chat |
| Test coverage | ✅ | `backend/tests/test_lora_constitution.py` — 28 tests, all passing |

---

## V2 Stubs (`TODO(lora-v2)`)

Incremental work intentionally deferred, tagged in code so it is discoverable:

- **`frontend/src/panels/launchbox/LaunchBoxPanel.jsx`** (voice-path shader gate):
  extend the client-side capability gate to the diagnostics autofix/redetect and
  image-refresh capabilities once the gateway tags tool calls with a capability
  id. Today only `manage_shader` surfaces as a client-visible tool call, so the
  client gate covers shader writes only; the **backend** `reject_voice_write`
  guards remain the authoritative boundary for every writable endpoint.

---

## How to Re-verify

```bash
# From the project root: W:\Arcade Assistant Master Build\Arcade Assistant Local
python -m pytest backend/tests/test_lora_constitution.py -v
python -c "import py_compile; py_compile.compile(r'backend/services/lora_constitution.py', doraise=True)"
python -c "import py_compile; py_compile.compile(r'backend/routers/launchbox.py', doraise=True)"
node --check gateway/gems/aa-lora/system_prompt.js
node --check gateway/routes/launchboxAI.js
node frontend/node_modules/.bin/esbuild frontend/src/panels/launchbox/LaunchBoxPanel.jsx > NUL
```
