# LORA-12 R0 Evidence: LoRa Voice, TTS, And Dewey Handoff

Order: LORA-12 R0, read-only evidence commit
Executor: Codex
Date: 2026-06-13
Repo: `W:\Arcade Assistant Master Build\Arcade Assistant Local`
Branch: `chore/golden-prep-2026-06`
Starting HEAD: `1ceb9fe`
Supabase ref: `zlkhsxacfyxsctqpvbsh`
Advisor pre-audit: `C:\Users\Dad's PC\.gemini\antigravity-ide\brain\6af34522-7642-401b-bb48-cd3124a1ce9f\lora-12-pre-audit.md`

## Ground Rules Observed

- Read `CODE_STANDARD.md`, `ROLLING_LOG.md`, the attached LORA-12 work order, and the advisor pre-audit before writing this evidence.
- The attached work order governs LORA-12. The local golden-drive plan doc has an older unrelated LORA-12 menu-behavior stub and was not used as the order text for this audit.
- `%TEMP%/` is an accepted pre-existing scratch artifact from an advisor esbuild syntax check. It was not cleaned, staged, or treated as project code.
- No product code, config, runtime state, services, emulators, `frontend/dist`, or LaunchBox plugin artifacts were modified.
- Secret values are not printed. Environment evidence below records presence, length, and code-derived booleans only.

## Starting State

Command:

```text
Get-Location; git branch --show-current; git rev-parse --short HEAD; git status --short
```

Output:

```text
Path
----
W:\Arcade Assistant Master Build\Arcade Assistant Local

chore/golden-prep-2026-06
1ceb9fe
 M ROLLING_LOG.md
 M docs/golden-drive-execution-plan-2026-06-09.md
?? %TEMP%/
```

Accepted dirty accounting:

- `ROLLING_LOG.md`: pre-existing advisor doc dirt.
- `docs/golden-drive-execution-plan-2026-06-09.md`: pre-existing advisor doc dirt.
- `%TEMP%/`: accepted pre-existing scratch artifact; ignored for R0 status evaluation by Greg/advisor resume authorization.

## Required Check 1: Web Speech API In Electron

Source anchors:

- `frontend/package.json:23` pins `electron` to `^40.4.1`.
- `frontend/electron/main.cjs:137-159` creates the overlay `BrowserWindow`; `webPreferences` set `nodeIntegration: false`, `contextIsolation: true`, and `backgroundThrottling: false`.
- `frontend/electron/main.cjs:492-501` grants media-related permissions only: `media`, `microphone`, `audioCapture`, and `speaker`.
- `frontend/src/panels/launchbox/hooks/useVoiceRecording.js:126-128` selects `window.SpeechRecognition || window.webkitSpeechRecognition` unless forced into MediaRecorder.
- `frontend/src/panels/launchbox/hooks/useVoiceRecording.js:143-214` is the Web Speech path.
- `frontend/src/panels/launchbox/hooks/useVoiceRecording.js:217-330` is the MediaRecorder fallback path, and line 330 emits the exact user-visible `Listening...` message Greg saw.

Command:

```text
node -e "const p=require('./frontend/node_modules/electron/package.json'); console.log('electron package version:', p.version);"
```

Output:

```text
electron package version: 40.4.1
```

External compatibility note used only to classify Electron behavior:

- MDN marks `SpeechRecognition` as limited availability and notes that some browsers route recognition through a server-based engine rather than a local implementation: https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition
- Electron issue `electron/electron#46143` is labeled `status/confirmed` for Web Speech API recognition failing with `network` errors in Electron: https://github.com/electron/electron/issues/46143

Verdict: `V1 CONFIRMED, NARROWED`.

Reasoning: Greg saw `Listening...`, and the live source only emits that assistant message from the MediaRecorder fallback after the Web Speech path is absent, forced off, or fails quickly. The audit did not launch overlay DevTools, so it does not distinguish constructor-undefined from fast `network` / `service-not-allowed` / `audio-capture` failure in the field run. It does confirm that production behavior fell through to the fallback and that Electron/Web Speech is not a dependable primary STT path.

## Required Check 2: STT Provider Configuration

Gateway startup anchor:

- `gateway/server.js:1-9` loads repo-root `.env` before other imports.

STT code anchors:

- `gateway/lib/sttAdapter.js:20-23` treats empty string and `placeholder-boot-only` as unconfigured values.
- `gateway/lib/sttAdapter.js:33-40` uses `WHISPER_API_KEY` or `OPENAI_API_KEY` for direct OpenAI only if the value is configured.
- `gateway/lib/sttAdapter.js:65-94` builds the STT config.
- `gateway/lib/sttAdapter.js:97-100` returns configured if provider is `openai` and either Supabase proxy or direct API key is usable.
- `gateway/ws/audio.js:338-341` sends `{ type: 'transcription', status: 501, code: 'NOT_CONFIGURED' }` only when `hasConfiguredSttProvider()` is false.

Presence-only `.env` command output:

```text
WHISPER_API_KEY: UNSET
OPENAI_API_KEY: SET (21 chars, placeholder=true, jwt_like=false)
SUPABASE_URL: SET (40 chars, placeholder=false, jwt_like=false)
SUPABASE_SERVICE_ROLE_KEY: SET (41 chars, placeholder=false, jwt_like=false)
SUPABASE_SERVICE_KEY: SET (41 chars, placeholder=false, jwt_like=false)
SUPABASE_ANON_KEY: SET (208 chars, placeholder=false, jwt_like=true)
ELEVENLABS_API_KEY: SET (0 chars, placeholder=true, jwt_like=false)
STT_PROVIDER: UNSET
STT_MODEL: UNSET
STT_FORCE_DIRECT: UNSET
STT_PROXY_FUNCTION: UNSET
STT_SUPABASE_FUNCTION: UNSET
TTS_FORCE_DIRECT: UNSET
STT derived: provider=openai, useSupabaseProxy=true, supabaseAuthMode=apikey_with_anon_bearer, hasSupabaseBearer=true, directApiKey=false, hasConfiguredSttProvider=true
TTS derived: hasElevenLabsApiKey=false, hasSupabaseTtsProxy=true, forceDirect=false, routeConfigured=true
```

Sanitized `getSttConfig()` import check:

```text
{
  "provider": "openai",
  "model": "whisper-1",
  "proxyFunction": "whisper-proxy",
  "useSupabaseProxy": true,
  "supabaseAuthMode": "apikey_with_anon_bearer",
  "supabaseUrlSet": true,
  "supabaseServiceKeySet": true,
  "supabaseAnonJwtSet": true,
  "directApiKeySet": false,
  "hasConfiguredSttProvider": true
}
```

Verdict: `V2 REFUTED AS LOCAL CONFIG ABSENCE`.

Reasoning: Direct Whisper/OpenAI is not configured because `WHISPER_API_KEY` is unset and `OPENAI_API_KEY` is the placeholder. However, the live gateway `.env` satisfies the code's Supabase proxy path, so `hasConfiguredSttProvider()` returns true. R0 cannot prove the remote `whisper-proxy` edge function or upstream provider succeeds, but it refutes the pre-audit's local "STT provider not configured" hypothesis.

## Required Check 3: TTS Provider Configuration

TTS code anchors:

- `gateway/routes/tts.js:20-27` treats empty and `placeholder-boot-only` as not configured for `ELEVENLABS_API_KEY`.
- `gateway/routes/tts.js:29-67` accepts Supabase URL, service key, and anon JWT as proxy auth.
- `gateway/routes/tts.js:136-140` returns `501 NOT_CONFIGURED` only if neither direct ElevenLabs nor Supabase proxy auth is configured.
- `gateway/routes/tts.js:179-199` uses `${SUPABASE_URL}/functions/v1/elevenlabs-proxy` when proxy auth is configured and direct mode is not forced.
- `frontend/src/services/ttsClient.js:1089-1105` falls back to browser speech on `501`.
- `frontend/src/services/ttsClient.js:196-205` throws a typed TTS failure if browser speech fallback is missing or fails.
- `frontend/src/panels/launchbox/LaunchBoxPanel.jsx:1307-1315` catches LoRa TTS failure and shows `LoRa voice is unavailable, but launch/chat can continue.`

Verdict: `T2 REFUTED AS ROUTE CONFIG ABSENCE, NARROWED TO PROXY/RUNTIME`.

Reasoning: `ELEVENLABS_API_KEY` is present but empty, so direct ElevenLabs is not configured. The route is still configured on paper because the Supabase proxy auth path is satisfied and `TTS_FORCE_DIRECT` is unset. R0 cannot prove the remote `elevenlabs-proxy` function or upstream ElevenLabs account succeeds. A dead LoRa voice is therefore not explained by local route configuration alone; it is more likely proxy failure, provider failure/quota, playback failure, browser speech fallback failure, or circuit-breaker state.

## Required Check 4: Gateway `/ws/audio` Logs

Command:

```text
rg -n "NOT_CONFIGURED|STT_ERROR|No STT provider configured|Audio WS|TTS_NOT_CONFIGURED|TTS_PROVIDER_ERROR|TTS_QUOTA_EXCEEDED|TTS_CIRCUIT_OPEN|Browser speech synthesis failed|Audio\.play\(\) failed|LoRa voice is unavailable" .aa\logs logs -S 2>$null
```

Output:

```text
NO_MATCHES
```

Verdict: `LOGS INCONCLUSIVE; THEY DO NOT SUPPORT V2`.

Reasoning: Available log files did not contain the targeted STT/TTS errors. This neither proves success nor failure because the relevant gateway console may not have been captured to these files during Greg's field run. It does contradict treating `NOT_CONFIGURED` as observed evidence.

## Required Check 5: Handoff URL Params And Context Flow

Dewey source anchors:

- `frontend/src/panels/dewey/DeweyPanel.jsx:1733-1749` builds a handoff payload with `source`, `target`, `topic`, `summary`, `title`, `platform`, and `active_subject`.
- `frontend/src/panels/dewey/DeweyPanel.jsx:1752-1769` persists that payload to `/api/local/dewey/handoff`.
- `frontend/src/panels/dewey/DeweyPanel.jsx:1784-1789` sets `agent`, `context`, `title`, `platform`, and JSON `handoff` URL params when present.
- `frontend/src/panels/dewey/DeweyPanel.jsx:1791-1798` wraps the target URL in `__overlay_cmd=expand&target=...` for compact overlay handoff.
- `frontend/electron/main.cjs:335-347` handles `__overlay_cmd=expand`, resolves the `target`, loads it, focuses the window, and logs the expanded handoff URL.

LoRa source anchors:

- `frontend/src/panels/launchbox/LaunchBoxPanel.jsx:3118-3124` parses JSON `handoff`, `context`, `title`, and `platform`.
- `frontend/src/panels/launchbox/LaunchBoxPanel.jsx:3167-3177` stores `handoffContextRef.current`, adds the greeting, opens chat, and calls TTS for the greeting.
- `frontend/src/panels/launchbox/LaunchBoxPanel.jsx:2885-2901` includes `handoff: handoffContextRef.current` in typed chat `extraContext`.
- `frontend/src/panels/launchbox/LaunchBoxPanel.jsx:3014-3030` includes `handoff: handoffContextRef.current` in voice chat `extraContext`.

Gateway/backend source anchors:

- `gateway/routes/launchboxAI.js:177-190` normalizes `body.extraContext.handoff` into LoRa chat context.
- `gateway/routes/launchboxAI.js:1051-1085` hydrates handoff context with a LaunchBox library lookup when a title is present.
- `gateway/gems/aa-lora/system_prompt.js:21-48` declares LoRa can receive Dewey handoff context and must not invent it when absent.
- `gateway/gems/aa-lora/system_prompt.js:211-227` injects `DEWEY HANDOFF CONTEXT` into the prompt when handoff fields are present.

Verdict: `H3 REFUTED; H1 REFUTED ON PAPER; H2 CONFIRMED AS BEST FIT`.

Reasoning: The URL/handoff path is present in Dewey, preserved by Electron's expand command, parsed by LoRa, stored in `handoffContextRef`, included in both typed and voice chat payloads, normalized by the gateway, optionally hydrated, and injected into the LoRa prompt. Greg's field report that the handoff greeting rendered proves the LoRa effect reached the storage/greeting stage. If voice never produced text, the next chat POST never happened, so handoff context could not be delivered to the AI turn.

## Required Check 6: 13-Hypothesis Matrix

| ID | Hypothesis | Verdict | Evidence |
| --- | --- | --- | --- |
| V1 | Web Speech API unavailable or quickly failing in Electron | CONFIRMED, narrowed | `Listening...` only appears in the MediaRecorder fallback (`useVoiceRecording.js:217-330`). Electron 40.4.1 is the local runtime, and Web Speech recognition is not dependable in Electron. Exact field subcase still needs renderer console to distinguish undefined constructor from fast `network` / permission-style failure. |
| V2 | STT provider not configured | REFUTED as local config absence | `.env` plus imported `getSttConfig()` show `useSupabaseProxy=true` and `hasConfiguredSttProvider=true`; logs contain no `No STT provider configured` or `NOT_CONFIGURED` evidence. Remote proxy/provider health remains unproven. |
| V3 | `/ws/audio` never connects | REFUTED | `startVoiceRecording()` waits up to 1500ms for an open socket before microphone capture and before `Listening...` is emitted (`useVoiceRecording.js:230-235`, `327-330`). Greg saw `Listening...`, so the fallback socket was open at that point. |
| V4 | VAD never triggers auto-stop | INCONCLUSIVE, leading suspect | The VAD must detect speech above 8 percent and then silence below 6 percent for 700ms before sending `stop_recording` (`useVoiceRecording.js:257-286`). Seeing repeated `Listening...` with no transcript fits a stuck VAD/no-finalize path, but no field console logs prove whether speech or auto-stop fired. |
| T1 | TTS circuit breaker open | INCONCLUSIVE | The breaker opens after 3 provider failures and bypasses to browser speech (`ttsClient.js:61-150`, `1045-1061`). No captured diagnostics or logs show `TTS_CIRCUIT_OPEN`. |
| T2 | ElevenLabs TTS not configured | REFUTED as route config absence, narrowed | Direct `ELEVENLABS_API_KEY` is empty, but Supabase TTS proxy auth is configured and selected when `TTS_FORCE_DIRECT` is unset (`gateway/routes/tts.js:136-199`). Remote proxy/provider success remains unproven. |
| T3 | Browser speech synthesis unavailable in Electron overlay | INCONCLUSIVE | The fallback requires `window.speechSynthesis` and `window.SpeechSynthesisUtterance` (`ttsClient.js:1365-1368`). R0 did not launch renderer DevTools, so availability in the field overlay is not proven. |
| T4 | Autoplay blocks `Audio.play()` for handoff TTS | INCONCLUSIVE | Provider audio playback uses `audio.play()`, retries once at full volume, then falls back to browser speech on failure (`ttsClient.js:1311-1329`). No captured logs show `Audio.play() failed`. |
| H1 | Backend AI does not use handoff context | REFUTED on paper | LoRa normalizes `extraContext.handoff`, hydrates it, and system prompt appends `DEWEY HANDOFF CONTEXT` when present (`launchboxAI.js:177-190`, `1051-1085`; `system_prompt.js:211-227`). |
| H2 | Voice input never reached chat | CONFIRMED as best fit | Voice chat only posts after a final transcript reaches `processVoiceCommand()` (`useVoiceRecording.js:340-383`; `LaunchBoxPanel.jsx:2951-3036`). Greg saw no transcription, so no voice chat POST would have carried the handoff. |
| H3 | Handoff URL params malformed or missing | REFUTED, with field-title caveat | Dewey writes `context`, `title`, `platform`, and JSON `handoff` when present, then Electron loads the expanded target. LoRa parses all of them and the greeting rendered. Exact `title=Pac-Man` in Greg's run cannot be reconstructed from logs, but malformed/missing handoff is not supported by source or symptom. |
| S1 | Dual local API-key gap is the most likely root problem | REFUTED, narrowed | Direct local keys are absent/placeholder, but both STT and TTS routes are configured for Supabase proxy use. The credible remaining failure is remote proxy/provider/runtime, not local route absence. |
| S2 | Both voice/TTS failures are silent by design | REFUTED, narrowed | Finalized STT errors produce assistant messages/toasts (`useVoiceRecording.js:350-372`). TTS terminal failures throw typed errors and LaunchBox catches them with a visible toast (`ttsClient.js:196-205`; `LaunchBoxPanel.jsx:1307-1315`). The observed silence is upstream of finalized STT or in missing runtime diagnostics, not a fully silent finalized-error path. |

## Defect Summary

Confirmed or narrowed:

- Web Speech is not a dependable primary recognition path in Electron; production already falls back to MediaRecorder for Greg's observed flow.
- The handoff pipeline is intact on paper. Context is stored, carried into typed and voice chat payloads, normalized by the gateway, and inserted into LoRa's prompt. The "handoff not carried" symptom is best explained by no voice transcript ever becoming a chat message.
- Local STT/TTS route configuration is not the defect. Both lanes use Supabase proxy configuration on paper. Direct local provider keys are absent/placeholder, but the code is designed to use proxies.
- The leading unresolved Lane 1 suspect is now upstream of `handleVoiceTranscript`: VAD not finalizing, `stop_recording` not sent, no audio chunks, audio capture too quiet/noisy, or remote STT proxy/provider failure after finalization.
- The leading unresolved Lane 2 suspect is now runtime/proxy/playback: Supabase `elevenlabs-proxy` failure, provider quota/auth failure, circuit breaker open, autoplay/playback failure, or unavailable/failing browser speech fallback.

R1 fix must address only confirmed defects:

- Add or strengthen visible user feedback for MediaRecorder fallback lifecycle states that can strand before a finalized transcript: waiting-for-speech timeout, recording-too-long/manual-stop hint, no-audio finalization, and finalization timeout/no-response.
- Add user-visible TTS diagnostics for terminal fallback failure if the existing toast is not specific enough for operators, but do not add keys or bypass the configured Supabase proxy route in code.
- Do not change handoff code unless live evidence later proves a missing field in the actual Dewey payload.

## Verification Commands

Pre-commit verification was run after writing this evidence file. `%TEMP%/` remains accepted dirty state and is intentionally unstaged.

Command:

```text
git status --short
```

Output:

```text
 M ROLLING_LOG.md
 M docs/golden-drive-execution-plan-2026-06-09.md
?? %TEMP%/
?? docs/audits/lora-voice-tts-2026-06-12/
```

Command:

```text
git diff --check
```

Output:

```text
warning: in the working copy of 'ROLLING_LOG.md', LF will be replaced by CRLF the next time Git touches it
warning: in the working copy of 'docs/golden-drive-execution-plan-2026-06-09.md', LF will be replaced by CRLF the next time Git touches it
```
