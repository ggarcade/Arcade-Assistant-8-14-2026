# Arcade Assistant

**Last Updated:** 2026-06-18
**Current state:** Golden Drive/local cabinet hardening is active. Today's work focused on Dewey grounding/media truth and LoRa voice recovery. The served frontend has been rebuilt from current source, gateway/FastAPI health was verified during the session, and no commit or push was performed.

Arcade Assistant is a local-first arcade cabinet control surface. It combines a React SPA, a Node gateway/BFF, and a FastAPI backend to operate LaunchBox, emulator launching, panel-specific assistants, score tracking, voice, lighting, health, and cabinet identity state from one cabinet UI.

This README is orientation only. Dated session history belongs in [ROLLING_LOG.md](ROLLING_LOG.md). Architecture and doctrine live in [ARCHITECTURE.md](ARCHITECTURE.md).

## Current Handoff - 2026-06-18

Workspace context for tomorrow:

- Active workspace: `W:\Arcade Assistant Master Build\Arcade Assistant Local`.
- Active branch observed during the session: `chore/golden-prep-2026-06`.
- Arcade Supabase project ref for this workspace: `zlkhsxacfyxsctqpvbsh`.
- Intended sync target remains `origin master`, but this session did not commit, push, or stage files.
- The worktree is dirty from several focused implementation passes and generated frontend build output. Review `git status --short` before starting new edits.

What changed today:

- Dewey streaming chat/TTS recovery was handled first. The immediate failure was an unsafe standard `logger.info(...)` call in `backend/routers/dewey_chat.py` using structlog-style keyword fields, which caused HTTP 500 before the SSE stream could start. The gateway local proxy was also adjusted so `text/event-stream` responses are piped instead of buffered.
- Dewey displayed-media truth was added as the grounding direction. The user-facing bug was that the UI could show a valid local archive card while the model said the item was not in the library. The implementation direction is that the displayed media resolver result must be treated as first-class prompt evidence so Dewey, the archive card, and the model answer refer to the same resolved title/platform/year/media source.
- Dewey follow-up media behavior was tightened. The newest assistant media offer should outrank a stale archive card when the user replies with an affirmation like "yes" or "show that." The resolver should avoid reusing an older card when an offered subject cannot be resolved cleanly.
- Dewey artwork archive work began around `W:\Arcade Assistant Master Build\Dewey Images Artwork for Arcade Assistant General Questions`. The intended direction is to use the generated Dewey image index as first-class artwork truth for console/home media requests, while preserving existing arcade cabinet behavior.
- LoRa microphone recovery was completed in two passes. First, the MediaRecorder fallback was made one-press: it now auto-finalizes on missed VAD, post-speech noise, or max recording time instead of requiring a second mic press.
- LoRa then exposed a second issue after rebuild: it could send audio to STT before the final MediaRecorder chunk had fully flushed. `frontend/src/panels/launchbox/hooks/useVoiceRecording.js` now converts fallback chunks to sequenced base64 JSON, tracks pending chunk promises, waits for them in `recorder.onstop`, and only then sends `stop_recording` to `/ws/audio`.
- `frontend/dist` was rebuilt with the latest LoRa hook. The live gateway was verified serving the new LaunchBox bundle `LaunchBoxPanel-383fa333.js`, and that asset contains the chunk-flush path instead of the old direct `ws.send(event.data)` path.

Verification already run:

- `node --check frontend/src/panels/launchbox/hooks/useVoiceRecording.js`
- `npm test -- tests/frontend/loraVoiceTtsHonestFeedback.test.js`
- `npm run build:frontend`
- Live `/ws/audio` smoke test through `127.0.0.1:8787` returned the transcript: `Can you hear what I am saying?`
- Fetched live gateway assets confirmed the rebuilt frontend index and LaunchBox bundle are being served.
- `git diff --check` completed with line-ending warnings only.

Manual checks still useful tomorrow:

- Reload or restart the LoRa Electron window so it definitely uses the current built bundle.
- Press LoRa's mic once, speak a short command, and wait without pressing the mic a second time. Expected result: transcript appears in chat and LoRa responds.
- Repeat with a quiet phrase. Expected result: LoRa finalizes automatically and either transcribes or fails loudly without hanging open.
- Smoke Dewey media prompts that previously regressed: local archive cards should not be described as missing when the UI has displayed them.

## Start

Production/local cabinet boot:

```powershell
.\start-aa.bat
```

The launcher provisions identity, verifies the built frontend, starts FastAPI on `8000`, starts the gateway on `8787`, and opens the cabinet UI at:

```text
http://127.0.0.1:8787/
```

Development shortcut:

```powershell
.\start-aa-dev.bat
```

Manual service ports:

| Service | Path | Port | Purpose |
| --- | --- | --- | --- |
| Gateway/BFF | `gateway/` | `8787` | Serves the SPA, WebSockets, proxy/BFF routes, and legacy compatibility surfaces. |
| Backend | `backend/` | `8000` | FastAPI local services for panels, state, launching, health, scorekeeping, and persona routes. |
| Frontend dev server | `frontend/` | `5173` | Vite/React development server when running frontend development directly. |

## Architecture Summary

Arcade Assistant currently uses a three-root model:

| Root | Meaning | Typical contents |
| --- | --- | --- |
| `AA_REPO_ROOT` | Source/repo root. | `frontend/`, `backend/`, `gateway/`, `plugin/`, `prompts/`, docs, scripts. |
| `AA_DRIVE_ROOT` | Runtime/media/emulator/content drive root. | `LaunchBox/`, `Emulators/`, `Roms/`, `Console ROMs/`, `Bios/`, `Gun Build/`, tools. |
| `AA_IDENTITY_ROOT` | Cabinet identity and `.aa` state root. | `.aa/manifest.json`, `.aa/device_id.txt`, `.aa/state/`, `.aa/logs/`, `.aa/backups/`. |

The SPA should talk to the gateway/BFF for browser-facing surfaces. The backend owns local panel behavior, emulator/content state, persona routes, and local truth. Generic gateway AI chat is legacy compatibility only and is disabled by default unless `AA_LEGACY_AI_CHAT_ENABLED=true`.

Panel persona traffic is routed through backend-local persona routes and `SecureAIClient.call_ai(panel="...")` so `panel_config` remains authoritative. Local JSON/JSONL files are the source of truth where the product currently depends on cabinet-local state; Supabase is a mirror or configuration source unless a specific route says otherwise.

## Panel Inventory

- **Dewey** - Arcade historian, overlay, handoff, lore search, trivia, and collection-aware assistant. Current live chat/search paths use local Dewey FastAPI routes instead of the generic gateway AI route.
- **LaunchBox LoRa** - Game library browser and launch assistant. It resolves LaunchBox metadata, artwork, platform support, launch requests, and panel chat around the live cabinet game library.
- **ScoreKeeper Sam** - Score tracking, tournaments, live score widgets, review/leaderboard flows, and local score truth. Local JSONL writes happen before non-blocking Supabase mirror attempts.
- **Controller Chuck** - Arcade/control-panel diagnosis and mapping for cabinet controls, arcade encoders, and controller-cabinet boundaries.
- **Console Wizard** - Gamepad/handheld/emulator configuration workflow for non-arcade controller targets, including preview/apply gates and emulator health/config checks.
- **LED Blinky** - Lighting diagnosis, LED ownership visibility, commercial LEDBlinky lifecycle awareness, and LED-Wiz/control-status surfaces.
- **Gunner** - Light-gun platform routing and gun hardware visibility/calibration context, including Gun Build-specific paths.
- **Vicky Voice** - Voice/profile/consent surface, TTS-adjacent workflows, and voice-triggered cabinet interactions.
- **Doc / System Health** - Cabinet diagnostics, manifests, health checks, process/system status, and diagnostic chat context.
- **Marquee** - Third-screen/marquee support. V1 duplication keeps internal Arcade Assistant marquee auto-launch disabled while Pixelcade through LaunchBox/BigBox remains the external V1 path.

## Key Environment Variables

| Variable | Purpose |
| --- | --- |
| `AA_REPO_ROOT` | Explicit source/repo root for source-relative paths. |
| `AA_DRIVE_ROOT` | Fixed runtime/content drive root for LaunchBox, emulators, ROMs, BIOS, Gun Build, and media. |
| `AA_IDENTITY_ROOT` | Canonical root for `.aa` identity, manifest, state, logs, and cabinet-local truth. |
| `AA_DEVICE_ID` | Cabinet/device identity value, normally provisioned from `.aa/device_id.txt`. |
| `TENANT_ID` | Fleet/tenant identifier, defaulting to `gg_arcade` in current backend AI client code. |
| `SUPABASE_URL` | Supabase project URL for panel config, proxy calls, telemetry, and mirrors. |
| `SUPABASE_ANON_KEY` | Supabase anon key used where anon access is expected. |
| `SUPABASE_SERVICE_ROLE_KEY` / `SUPABASE_SERVICE_KEY` | Service-role credential for privileged backend mirror/config operations. |
| `AA_LEGACY_AI_CHAT_ENABLED` | Explicit opt-in for legacy generic gateway `/api/ai/chat` routes. Default is disabled. |
| `AA_MARQUEE_ENABLED` | Internal marquee auto-launch gate; currently kept `0` for Golden Drive duplication. |
| `AA_UPDATES_ENABLED` | Remote/update pipeline gate; currently disabled in the production launcher. |
| `AA_BACKEND_AGENT_AUTOSTART` | Backend agent autostart gate; disabled in current production launcher. |

Do not add new path roots without updating [ARCHITECTURE.md](ARCHITECTURE.md).

## Logs And State

- `.aa/logs/` under `AA_IDENTITY_ROOT` contains cabinet-local runtime logs such as startup/change/update logs.
- `.aa/state/` under `AA_IDENTITY_ROOT` contains local panel state, including local-first JSON/JSONL truth used by panels such as ScoreKeeper.
- `.aa/manifest.json` and `.aa/device_id.txt` under `AA_IDENTITY_ROOT` are the cabinet identity contract.
- `.aa/backups/` under `AA_IDENTITY_ROOT` is for cabinet-local backup artifacts.
- `logs/` at the repo root is used for repo/session/task logs and generated reports.
- `frontend/dist/` is the built SPA served by the gateway in production/local cabinet mode.

## Documentation Map

- [ROLLING_LOG.md](ROLLING_LOG.md) - Canonical reverse-chronological project/session history.
- [ARCHITECTURE.md](ARCHITECTURE.md) - Architectural doctrine, root model, path rules, panel contracts, and agent guardrails.
- [CODEBASE_HUMAN_INDEXING_STANDARD.md](CODEBASE_HUMAN_INDEXING_STANDARD.md) - Human-readability and AI-agent indexing standard for future code changes.
- [CLAUDE.md](CLAUDE.md) - Claude execution-agent guardrails. This file exists but currently appears stale relative to the three-root model and current AI routing doctrine.
- [A_DRIVE_MENTAL_MODEL.md](A_DRIVE_MENTAL_MODEL.md) - Additional drive/root mental model context.
- `docs/` - Focused subsystem notes and archived architecture material.

## Operational Guardrails

- README does not maintain dated session history.
- Preserve all history in `ROLLING_LOG.md`.
- Treat `AA_DRIVE_ROOT` as the content/runtime root, not as the repo or identity root.
- Treat `AA_IDENTITY_ROOT/.aa` as the canonical cabinet identity/state location.
- Keep legacy generic AI routes quarantined unless compatibility work explicitly opts in.
- Do not turn local-first JSON/JSONL truth into blocking cloud-first behavior without an explicit architecture change.
