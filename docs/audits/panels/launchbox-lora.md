# LaunchBox (LoRa) Panel — Audit

**Date**: 2026-05-28
**Owner**: LoRa (Game Librarian)
**Auditor**: Claude Code (Opus 4.7, 1M context)
**Codebase Hash**: `effc880`

---

## Intent Alignment

LoRa's promise: **"knows every game on the cabinet, can find/describe/launch any of them, supports voice commands, has a real Gem in the gateway."** Reality:

- **Game library + browse — delivered.** [launchbox_parser.py](backend/services/launchbox_parser.py) (810 lines) parses every platform XML from `LaunchBoxPaths.PLATFORMS_DIR` (derived from `AA_DRIVE_ROOT`), extracts ~17 fields per game including image/video metadata, and caches in a 7-day disk JSON. [image_scanner.py](backend/services/image_scanner.py) (734 lines) fuzzy-matches box art / clear logo / screenshot / marquee with a `SequenceMatcher` threshold of 0.85. The two-layer cache strategy ([launchbox_cache.py](backend/services/launchbox_cache.py) + [launchbox_json_cache.py](backend/services/launchbox_json_cache.py)) targets <3s startup for 14k+ games. **This is the most polished data layer in the codebase audited so far.**

- **Launch pipeline — delivered and disciplined.** [launcher.py:544](backend/services/launcher.py:544) is the canonical entrypoint with a fallback chain (`plugin → detected_emulator → direct → launchbox`) and per-platform routing guardrails ([lines 593-642](backend/services/launcher.py:593)): PS2/Dreamcast/Model 3 force `direct`; Laserdisc skips `launchbox`; RetroArch-routed consoles restricted to `direct`. Per-method timeouts, telemetry on failure, sanctioned-path validation, `subprocess` with `shell=False`. There are 18 adapters registered via [launcher_registry.py](backend/services/launcher_registry.py).

- **Voice command → launch — delivered.** [useVoiceRecording.js](frontend/src/panels/launchbox/hooks/useVoiceRecording.js) (434 lines) uses Web Speech API with a WebSocket fallback at `/ws/audio` after a 1.2s fast-fail. Transcript → [LaunchBoxPanel.jsx:2051](frontend/src/panels/launchbox/LaunchBoxPanel.jsx:2051)'s `sendMessageWithText()` → either `parseLaunchIntent()` (regex) → direct launch, or chat fallback to `/api/launchbox/chat`. The Gem also has its own fast path ([fast_path.js](gateway/gems/aa-lora/fast_path.js), 394 lines) that bypasses the LLM for ~70% of requests when confidence is high.

- **LoRa Gem — real, modular, well-architected.** The `gateway/gems/aa-lora/` package is the most disciplined AI module in the codebase: dependency-injected (`toolEnv.callAI`), bounded tool loop (max 10 rounds), Supabase-backed session store with 10-minute TTL and 30s local cache, explicit API contract enforcement, and a clean separation between system prompt, parsers, fast path, and shader handler. **This pattern should be the template for other panels' AI integration.**

- **Game discovery on demand — delivered.** [launchbox.py](backend/routers/launchbox.py)'s title resolution ([lines 328-489](backend/routers/launchbox.py:328)) uses tokenization + abbreviation expansion + Roman numeral normalization + fuzzy matching (0.82 threshold) with explicit collision detection ("if top 2 candidates tie, return error rather than guess"). The Gem queries `/api/launchbox/resolve` and the parser cache backs every search.

- **Plugin integration — has a version-drift problem.** There are **two plugin codebases** in the repo: the legacy [launchbox-plugin/](launchbox-plugin/) (.NET Framework, `LaunchServer.cs:18` hardcoded to port `31337`) and the active [plugin/](plugin/) (.NET 8/9, `Plugin.cs:12` defaults to `9999` and reads a `config.json`). The backend client [launchbox_plugin_client.py:25](backend/services/launchbox_plugin_client.py:25) defaults to `9999` (matches the active plugin), but [INTEGRATION.md](launchbox-plugin/INTEGRATION.md) still documents `31337` and **[.env.example](.env.example) has a third port `LB_PLUGIN_PORT=10099`**. No customer can pick the right port from these signals.

- **Game lifecycle tracking — delivered with the same privacy gap as Dewey.** [game_lifecycle.py](backend/services/game_lifecycle.py) (745 lines) polls `psutil.Process(pid).is_running()` every 2s, fires score capture on exit, and writes to `.aa/db/sessions/` + Supabase `game_sessions`. **No opt-out flag.** Same posture issue I flagged for Dewey.

**Gap to "done"**: settle the plugin version drift (which folder is canonical, what port, update the doc + env-example to match), split the 188 KB `launchbox.py` router along the seams the audit identified, expand platform synonyms beyond the 13 hardcoded entries, and add a `track_consent` flag to game lifecycle.

---

## Scorecard

| Dimension | Score | Notes |
|-----------|:---:|-------|
| Structure | 7/10 | Backend organized into coherent concerns; 188 KB router is **justified** (no dead code, shared foundation) but should split along the 8 seams identified |
| Readability | 7/10 | Title resolution + Gem are well-named and traceable; launcher.py at 2,507 lines is dense; LaunchBoxPanel.jsx 3,000 lines is the worst component in the codebase |
| Duplication Viability | 8/10 | All paths via `AA_DRIVE_ROOT`; no `A:\` literals in shipping code; **two-plugin drift** is the one stain |
| Dead Code | 5/10 | Mockup HTML files, scaffolded ShaderPreviewModal, ~870-line `conversation_engine.js` with unused Pac-Man state machine, dead legacy plugin folder, unused LoraChatDrawer |
| Consistency | 7/10 | Gem pattern is the cleanest AI integration in the codebase; backend routers follow consistent shape; frontend has 20+ useState (no global store) like Dewey |
| Testability | 6/10 | `test_launchbox_router.py` is 1,384 lines (substantial); no dedicated parser/scanner/Gem tests; subprocess not abstracted in launcher; `AA_DEV_MODE` mock helps |
| Security | 7/10 | `shell=False`, sanctioned-path check on configs, game_id opaque; **path validation on ROM/image paths from XML is missing**; remediation calls Gemini with stderr (PII risk if game name contains user data) |
| Documentation | 5/10 | INTEGRATION.md exists but stale (wrong port); Gem system prompt self-documents; **no central "launch pipeline architecture" doc**; emulator registry priorities undocumented |
| **PANEL AVERAGE** | **6.5/10** | Most-developed panel; biggest router monolith; plugin drift is a customer-facing footgun |

---

## File Inventory

### Frontend — Panel
| Path | Lines | Purpose |
|------|------:|---------|
| [LaunchBoxPanel.jsx](frontend/src/panels/launchbox/LaunchBoxPanel.jsx) | 3,000 | Main game browser + chat + voice + launch + filters (largest single component in codebase) |
| [launchbox.css](frontend/src/panels/launchbox/launchbox.css) | 1,537 | Glassmorphism + responsive grid |
| [LaunchBoxErrorBoundary.jsx](frontend/src/panels/launchbox/LaunchBoxErrorBoundary.jsx) | 39 | Error isolation |
| [components/LoraChatDrawer.jsx](frontend/src/panels/launchbox/components/LoraChatDrawer.jsx) | 110 | **Unused** — chat sidebar; LaunchBoxPanel renders chat inline instead |
| [components/ShaderPreviewModal.jsx](frontend/src/panels/launchbox/components/ShaderPreviewModal.jsx) | 57 | Scaffolded modal; no trigger in panel |
| [hooks/useLaunchLock.js](frontend/src/panels/launchbox/hooks/useLaunchLock.js) | 45 | Cross-tab launch lock via localStorage (5s) |
| [hooks/usePluginHealth.js](frontend/src/panels/launchbox/hooks/usePluginHealth.js) | 64 | Polls `/api/launchbox/plugin-status` (30s cache) |
| [hooks/useVoiceRecording.js](frontend/src/panels/launchbox/hooks/useVoiceRecording.js) | 434 | Web Speech + WebSocket fallback; VAD; intent parsing handoff |
| stitch-dashboard-mockup.html | ~20 KB | Stale design mockup |
| stitch-mockup.html | ~33 KB | Stale design mockup |

### Frontend — Sub-systems shared
| Path | Lines | Purpose |
|------|------:|---------|
| [ContentDisplayManager.jsx](frontend/src/panels/launchbox/ContentDisplayManager.jsx) | 950 | LaunchBox path / RetroFE / marquee config (covered in Dewey audit; **not Dewey-owned** despite that audit prompt's framing) |

### Gateway — LoRa Gem
| Path | Lines | Purpose |
|------|------:|---------|
| [gateway/gems/aa-lora/index.js](gateway/gems/aa-lora/index.js) | 193 | Gem entry; `invoke({systemPrompt, messages, toolEnv})` |
| [gateway/gems/aa-lora/system_prompt.js](gateway/gems/aa-lora/system_prompt.js) | 224 | Persona builder + tool instruction (~1,200 tokens) |
| [gateway/gems/aa-lora/tool_loop.js](gateway/gems/aa-lora/tool_loop.js) | 255 | Bounded tool-calling loop (max 10 rounds) |
| [gateway/gems/aa-lora/fast_path.js](gateway/gems/aa-lora/fast_path.js) | 394 | Regex bypass; ~70% of requests handled without LLM |
| [gateway/gems/aa-lora/parsers.js](gateway/gems/aa-lora/parsers.js) | 203 | Title normalization + 40 platform aliases |
| [gateway/gems/aa-lora/session_store.js](gateway/gems/aa-lora/session_store.js) | 285 | Supabase `aa_lora_sessions`; 10-min TTL + 30s local cache |
| [gateway/gems/aa-lora/shader_handler.js](gateway/gems/aa-lora/shader_handler.js) | 364 | Preview → apply → remove flow; emulator auto-switch on miss |
| [gateway/gems/aa-lora/conversation_engine.js](gateway/gems/aa-lora/conversation_engine.js) | 870 | **Unused in the Gem** — Pac-Man variant disambiguation helpers; mid-refactor leftover |

### Gateway — Routes
| Path | Lines | Purpose |
|------|------:|---------|
| [gateway/routes/launchboxProxy.js](gateway/routes/launchboxProxy.js) | 313 | Transparent backend pass-through with header augmentation |
| [gateway/routes/launchboxLocal.js](gateway/routes/launchboxLocal.js) | 77 | `/games`, `/random`, `/play` (internal A: drive routes) |
| [gateway/routes/launchboxAI.js](gateway/routes/launchboxAI.js) | 2,329 | Mounts the LoRa Gem; conversational AI route handler |
| [gateway/tools/launchbox.js](gateway/tools/launchbox.js) | 910 | Tool definitions for LoRa Gem (search/launch/shader/...) |
| [gateway/utils/driveDetection.js](gateway/utils/driveDetection.js) | 266 | `AA_DRIVE_ROOT` resolution + WSL/Windows path translation |

### Backend Routers
| Path | Lines | Purpose |
|------|------:|---------|
| [backend/routers/launchbox.py](backend/routers/launchbox.py) | **4,665** | **THE monolith** — 33 endpoints, 8 concerns |
| [backend/routers/launchbox_cache.py](backend/routers/launchbox_cache.py) | 87 | Cache stats + refresh |
| [backend/routers/launchbox_import.py](backend/routers/launchbox_import.py) | 70 | Import missing games |
| [backend/routers/launchbox_ps2.py](backend/routers/launchbox_ps2.py) | ~140 | PS2 override map management |
| [backend/routers/aa_launch.py](backend/routers/aa_launch.py) | ~270 | Game launch endpoint (delegates to launcher service) |
| [backend/routers/game_lifecycle.py](backend/routers/game_lifecycle.py) | ~650 | HTTP `/api/game/start`, `/stop`, `/status` |
| [backend/routers/emulator.py](backend/routers/emulator.py) | 789 | Generic emulator control (pause/save/load); per-emulator paths |
| [backend/routers/emulator_mame.py](backend/routers/emulator_mame.py) | 248 | MAME `/config/{apply,preview}` |
| [backend/routers/emulator_retroarch.py](backend/routers/emulator_retroarch.py) | 347 | RetroArch `/config/{patch,preview}`, `/network/enable` |
| [backend/routers/emulator_status.py](backend/routers/emulator_status.py) | 143 | Emulator health/status |
| [backend/routers/content_manager.py](backend/routers/content_manager.py) | 1,236 | Shared content config — not Dewey or LoRa owned |

### Backend Services
| Path | Lines | Purpose |
|------|------:|---------|
| [backend/services/launcher.py](backend/services/launcher.py) | **2,507** | Launch orchestrator with adapter fallback chain |
| [backend/services/launcher_registry.py](backend/services/launcher_registry.py) | 91 | Adapter registry (18 emulators, feature-gated) |
| [backend/services/launch_remediation.py](backend/services/launch_remediation.py) | 374 | Agentic Gemini-driven CLI fix loop on early exit |
| [backend/services/game_lifecycle.py](backend/services/game_lifecycle.py) | 745 | Async process monitor + score-capture trigger |
| [backend/services/launchbox_parser.py](backend/services/launchbox_parser.py) | 810 | XML parser; ~17 fields per game; <3s for 14k games |
| [backend/services/launchbox_cache.py](backend/services/launchbox_cache.py) | 211 | XML signature watcher; debounce reload |
| [backend/services/launchbox_json_cache.py](backend/services/launchbox_json_cache.py) | 229 | Singleton JSON cache loader; lazy fallback to parser |
| [backend/services/launchbox_plugin_client.py](backend/services/launchbox_plugin_client.py) | 429 | HTTP client for LaunchBox plugin; **defaults to port 9999** |
| [backend/services/image_scanner.py](backend/services/image_scanner.py) | 734 | Fuzzy artwork matcher; 7-day disk cache |
| [backend/services/emulator_registry.py](backend/services/emulator_registry.py) | 607 | Emulator patterns/keymaps (also used by Controller Wizard cascade) |
| [backend/services/emulator_detector.py](backend/services/emulator_detector.py) | 337 | `Emulators.xml` iterparse + caching |
| [backend/services/emulator_discovery.py](backend/services/emulator_discovery.py) | 413 | Disk scan for installed emulators (60s cache) |
| [backend/services/emulator_context.py](backend/services/emulator_context.py) | 57 | Path → input context (lightgun/gamepad/arcade) heuristic |
| [backend/services/ps2_resolver.py](backend/services/ps2_resolver.py) | 166 | PS2 ROM path resolver (ISO/BIN/CUE) |
| [backend/services/platform_names.py](backend/services/platform_names.py) | 75 | Platform synonyms (13 entries — sparse) |

### Plugin Source
| Path | Lines | Purpose |
|------|------:|---------|
| [plugin/](plugin/) | — | **Active** .NET 8/9 plugin; default port `9999`, configurable via `config.json` |
| [plugin/Plugin.cs](plugin/Plugin.cs) | ~120 | `const int PORT = 9999` |
| [plugin/src/Plugin.cs](plugin/src/Plugin.cs) | ~200 | Reads `config.json` with port (default 9999) |
| [launchbox-plugin/ArcadeAssistant/](launchbox-plugin/ArcadeAssistant/) | — | **Legacy** .NET Framework plugin; hardcoded port `31337` |
| [launchbox-plugin/INTEGRATION.md](launchbox-plugin/INTEGRATION.md) | ~200 | **Stale doc** — references port 31337 throughout |

---

## Intent Gaps

| Promised | Reality | Status |
|----------|---------|--------|
| Knows every game on the cabinet | Parser handles 14k+ games in <3s; image scanner fuzzy-matches artwork | 🟢 **Works** |
| Can launch any of them | 18 adapters; per-platform routing guardrails; fallback chain | 🟢 **Works** |
| Voice command launches | Web Speech + WebSocket fallback; intent regex + Gem fast path | 🟢 **Works** |
| LoRa knows game lore | Persona prompt + Wikipedia search (gateway/routes/deweySearch.js — yes, shared) + library context | 🟡 **Works for catalog; lore depth depends on Wikipedia** |
| Game lifecycle tracking | `game_lifecycle.py` polls PID; fires score capture on exit; writes Supabase | 🟢 **Works** (with the privacy caveat) |
| LoRa Gem is "the AI brain" | Yes — modular, bounded, dependency-injected; cleanest AI module in the repo | 🟢 **Works** |
| Plugin integration | **Works ONLY if `LB_PLUGIN_PORT` matches the installed plugin** — defaults align but docs and `.env.example` don't | 🟡 **Works by coincidence** |
| Shader configuration | Preview → apply → remove flow with backup; auto-emulator-switch on miss | 🟢 **Works** |
| Cabinet duplication | All paths via `AA_DRIVE_ROOT`; XML parsed from `LaunchBoxPaths.PLATFORMS_DIR` | 🟢 **Works** |

---

## Issues Found (Ranked by Severity)

### 🔴 High

1. **Two-plugin version drift + stale documentation.**
   - Active plugin: [plugin/Plugin.cs:12](plugin/Plugin.cs:12) `const int PORT = 9999`
   - Legacy plugin: [launchbox-plugin/ArcadeAssistant/LaunchServer.cs:18](launchbox-plugin/ArcadeAssistant/LaunchServer.cs:18) `_baseUrl = "http://127.0.0.1:31337/"`
   - Backend client default: [launchbox_plugin_client.py:25](backend/services/launchbox_plugin_client.py:25) `PLUGIN_PORT = "9999"`
   - [.env.example](.env.example) `LB_PLUGIN_PORT=10099` (a **third** port)
   - [launchbox-plugin/INTEGRATION.md](launchbox-plugin/INTEGRATION.md) documents `31337` throughout
   - A customer reading the docs and setting `.env` from `.env.example` would end up with three conflicting answers. **Pick a canonical plugin, delete the other, fix the docs, fix the env-example.** This is the most customer-visible footgun in the entire LoRa subsystem.

2. **Path validation gap on ROM and image paths.**
   The parser reads `ApplicationPath`, `CommandLine`, image paths from LaunchBox XML and passes them downstream without checking against the manifest's `sanctioned_paths` allowlist. Launchers validate at exec time, but the data layer trusts the XML implicitly. If the LaunchBox XML were ever influenced by external input (network share, syncing, malware-tainted backup), arbitrary path injection is possible. **Add a `is_allowed_file()` check in [launchbox_parser.py](backend/services/launchbox_parser.py) before storing paths into the game cache.**

3. **[LaunchBoxPanel.jsx](frontend/src/panels/launchbox/LaunchBoxPanel.jsx) is 3,000 lines — the worst component in the codebase.**
   Holds: game grid, carousel, search, filters, chat, voice, launch handler, shader modal state, profile manager, content display wrapper. 20+ useState hooks. Heavy prop drilling. No global store. **This is the single biggest refactor target on the frontend.** Extract `GameBrowser.jsx`, `ChatPanel.jsx`, `VoiceRecorder.jsx`, `LaunchHandler.jsx`, `FilterPanel.jsx`.

4. **No opt-out for game lifecycle tracking** (same posture issue as Dewey).
   [game_lifecycle.py](backend/services/game_lifecycle.py) writes session start/end + score to both `.aa/db/sessions/` and Supabase `game_sessions`. There is no `AA_DISABLE_LIFECYCLE_TRACKING` flag, no `track_consent` field. Customer software shipped to third-party SSDs needs this.

5. **`launchbox.py` has grown ~31 KB since the audit prompt was written** (157 KB → 188 KB / 4,665 lines). Last master audit flagged it as already monolithic; if no split happens, expect it to cross 200 KB by next audit. The audit-prompt's question "is this a real monolith problem?" — answer is **yes structurally, no rot-wise**: it's a justified monolith but every commit adds risk.

### 🟡 Medium

6. **[conversation_engine.js](gateway/gems/aa-lora/conversation_engine.js) (870 lines) is unused by the Gem.**
   The Pac-Man variant disambiguation state machine and `LORA_CONVERSATION_STATES` enum (IDLE, BROWSING, ASKING_PLATFORM, ASKING_TITLE_VARIANT, AWAITING_CONFIRMATION, CANCELLED) are not imported by [index.js](gateway/gems/aa-lora/index.js), [tool_loop.js](gateway/gems/aa-lora/tool_loop.js), or [fast_path.js](gateway/gems/aa-lora/fast_path.js). The Gem uses its own simpler `SessionState` (IDLE, PENDING_SELECTION, AWAITING_CONFIRMATION) in [index.js:125](gateway/gems/aa-lora/index.js:125). This is dead code from a mid-refactor extraction. Decide: use it or delete it.

7. **Platform synonym map is sparse.**
   [platform_names.py](backend/services/platform_names.py) has only 13 entries; doesn't cover NES, SNES, Genesis variants. Title resolution still works because the parser preserves raw platform names, but any normalization-dependent feature (adapter matching, voice-command platform hints) will silently miss these.

8. **[launcher.py](backend/services/launcher.py) is 2,507 lines** — the second-largest service file in the codebase (after `controller_cascade.py`). Cohesive but tightly coupled to subprocess, adapter registry, telemetry, and policy. **Extract `LaunchMethodChooser` and per-platform routing into a separate `launch_policy.py`.**

9. **[ShaderPreviewModal.jsx](frontend/src/panels/launchbox/components/ShaderPreviewModal.jsx) is scaffolded with no trigger.**
   The modal exists with state, but `LaunchBoxPanel.jsx` never opens it. The shader workflow happens entirely in the Gem and the backend — the modal was meant to surface the diff to the user before they confirm. Either wire it up or delete.

10. **[LoraChatDrawer.jsx](frontend/src/panels/launchbox/components/LoraChatDrawer.jsx) is unused.**
    Chat is rendered inline in `LaunchBoxPanel.jsx`. The drawer component exists but isn't imported.

11. **Two design mockup files committed to the repo** (`stitch-dashboard-mockup.html`, `stitch-mockup.html`). 53 KB of dead HTML. Move to `docs/design/` or delete.

12. **Remediation loop sends stderr to Gemini proxy.** [launch_remediation.py](backend/services/launch_remediation.py) lines ~116-150 forward emulator stderr (which can contain user paths and ROM names) to an external LLM. Document this in the privacy posture or sanitize before forwarding.

13. **No path-allowlist check in image scanner.** [image_scanner.py](backend/services/image_scanner.py) walks arbitrary `IMAGE_DIRS` (env-overridable) without containment. Lower risk than ROM paths (it's reading metadata, not executing) but worth a guard.

14. **[launcher.py](backend/services/launcher.py)'s subprocess interface is not abstracted.** Tests must patch `subprocess.Popen` globally or use `AA_DEV_MODE=true` for a mock launcher ([line 564](backend/services/launcher.py:564)). Introduce an injectable `ProcessRunner` interface for cleaner testability.

15. **[gateway/routes/launchboxAI.js](gateway/routes/launchboxAI.js) is 2,329 lines.** Hosts the LoRa Gem mount + tool integration. While the Gem itself is modular, the route handler is its own monolith. Split: keep the route thin, push everything into the Gem.

### 🟢 Low

16. **Title resolution uses a fixed 0.82 fuzzy threshold** ([launchbox.py:328](backend/routers/launchbox.py:328)). Should be env-configurable for cabinets with very large or very small libraries.

17. **PS2 override map can go stale** — no automatic reload when LaunchBox XML changes. Workaround exists (`reload_ps2_overrides()` is a manual call), but no UI endpoint exposes it.

18. **Shader workflow guard has a race condition** ([tool_loop.js:169](gateway/gems/aa-lora/tool_loop.js:169)). Rapid consecutive messages could bypass the "shader must be applied before launch" check. Low impact (worst case: launch with default shader), worth a fix.

19. **Test coverage is uneven.** `test_launchbox_router.py` is 1,384 lines (good); no dedicated `test_launchbox_parser.py`, `test_image_scanner.py`, `test_launcher.py` integration tests, or any tests for the LoRa Gem.

20. **CSS file is 1,537 lines** — `launchbox.css` is the second-largest per-panel CSS file. Consider co-located CSS modules per extracted sub-component.

---

## Monolith Alert

### The 188 KB `launchbox.py` — verdict on the audit prompt's question

**It IS structurally a monolith, but it is NOT rotten.** The 33 endpoints organize into 8 cohesive concerns:

| Concern | Endpoints | Approx Line Range | Split Target |
|---------|----------:|-------------------|--------------|
| Launch (multi-panel) | 5 | 825-1047, 3138-4078 | `launchbox_launch.py` (~700 lines) |
| Library / metadata queries | 9 | 2277-3011 + title resolution 328-489 | `launchbox_library.py` (~400 lines) |
| Shader management | 7 | 2315-2557 | `launchbox_shaders.py` (~280 lines) |
| Diagnostics | 6 | 1972-4400 + helpers 1117-1671 | `launchbox_diagnostics.py` (~500 lines) |
| Chat/AI bridge | 1 | 787-822 | Keep in main (thin proxy) |
| Plugin status | 1 | 4079-4095 | Keep in main or fold into diagnostics |
| Cache stats | 1 | 4248-4633 | Already partially in `launchbox_cache.py` |
| Shared foundation | — | 91-280 (constants, models), 545-699 (helpers) | **Must stay or be re-imported** |

**Why I'm calling it justified**: zero TODOs, zero `# DEPRECATED`, zero `if False:` blocks, all endpoints share `LaunchBoxServices` for dependency injection, title tokenization is used by 5+ endpoints, the `with_timeout()` decorator wraps every route. Splitting prematurely would create distributed complexity with shared imports.

**Recommended sequencing** if you split:
1. Phase 1 (safest): `launchbox_shaders.py` — self-contained
2. Phase 2: `launchbox_diagnostics.py` — large block, clear scope
3. Phase 3: `launchbox_library.py` — read-only
4. Phase 4 (riskiest): `launchbox_launch.py` — high coupling to shared helpers

### Other monoliths in the LoRa subsystem

| File | Lines | Why | Recommendation |
|------|------:|-----|----------------|
| [LaunchBoxPanel.jsx](frontend/src/panels/launchbox/LaunchBoxPanel.jsx) | 3,000 | Browser + chat + voice + launch + filters in one component | Extract 5 sub-components: GameBrowser, ChatPanel, VoiceRecorder, LaunchHandler, FilterPanel |
| [launcher.py](backend/services/launcher.py) | 2,507 | Orchestrator + per-platform policy + adapter dispatch + telemetry | Extract `launch_policy.py` (routing rules) and `launcher_telemetry.py` |
| [gateway/routes/launchboxAI.js](gateway/routes/launchboxAI.js) | 2,329 | Route handler + Gem mount + tool integration | Keep route thin; push logic into Gem |
| [content_manager.py](backend/routers/content_manager.py) | 1,236 | LaunchBox paths + RetroFE + marquee config | Already flagged in Dewey audit; not LoRa-owned |
| [gateway/tools/launchbox.js](gateway/tools/launchbox.js) | 910 | Tool definitions for Gem | Borderline — review if it needs splitting by tool family |
| [game_lifecycle.py](backend/services/game_lifecycle.py) | 745 | PID monitor + score capture + LED integration | Extract `score_capture.py` |
| [image_scanner.py](backend/services/image_scanner.py) | 734 | Multi-platform scan + fuzzy match + cache | Cohesive — leave as-is |
| [emulator_registry.py](backend/services/emulator_registry.py) | 607 | Patterns + keymaps for Controller Cascade | Shared with Controller Wizard — leave as-is |

---

## Dead Code Inventory

| File | What | Recommendation |
|------|------|----------------|
| [launchbox-plugin/](launchbox-plugin/) | Legacy .NET Framework plugin, port 31337 | If [plugin/](plugin/) is canonical, archive `launchbox-plugin/` to `_archive/` or delete |
| [launchbox-plugin/INTEGRATION.md](launchbox-plugin/INTEGRATION.md) | References port 31337 throughout | Rewrite to match active plugin, or delete with the legacy folder |
| [gateway/gems/aa-lora/conversation_engine.js](gateway/gems/aa-lora/conversation_engine.js) | 870-line Pac-Man state machine not imported by the Gem | Delete or wire into `tool_loop.js` |
| [frontend/src/panels/launchbox/components/LoraChatDrawer.jsx](frontend/src/panels/launchbox/components/LoraChatDrawer.jsx) | 110-line drawer; chat renders inline instead | Delete |
| [frontend/src/panels/launchbox/components/ShaderPreviewModal.jsx](frontend/src/panels/launchbox/components/ShaderPreviewModal.jsx) | Scaffolded modal, no trigger | Wire to shader handler or delete |
| frontend/src/panels/launchbox/stitch-dashboard-mockup.html | 20 KB design mockup | Move to `docs/design/` or delete |
| frontend/src/panels/launchbox/stitch-mockup.html | 33 KB design mockup | Same |
| [.env.example](.env.example) `LB_PLUGIN_PORT=10099` | Doesn't match any plugin's default | Fix to match active plugin (9999) |
| Legacy `install_mame_plugin.py` family | Master audit flagged similar pattern — check if `install_launchbox_plugin.py` exists with same `A:\` issue | (Verified: none found in audit) |

---

## Quick Wins (< 30 min each)

1. **Fix the plugin port story.** Pick the [plugin/](plugin/) (.NET 8/9, port 9999) as canonical. Update [.env.example](.env.example) from `10099` → `9999`. Either rewrite or delete [launchbox-plugin/INTEGRATION.md](launchbox-plugin/INTEGRATION.md). Archive the [launchbox-plugin/](launchbox-plugin/) folder. **This is the single biggest customer-facing UX fix in this whole audit.**

2. **Delete the design mockup HTML files** (`stitch-*.html`, ~53 KB combined). Not consumed by the build.

3. **Delete [conversation_engine.js](gateway/gems/aa-lora/conversation_engine.js)** unless you can name the file/function that imports `LORA_CONVERSATION_STATES`. (You can't — I checked.)

4. **Delete or wire up [LoraChatDrawer.jsx](frontend/src/panels/launchbox/components/LoraChatDrawer.jsx) and [ShaderPreviewModal.jsx](frontend/src/panels/launchbox/components/ShaderPreviewModal.jsx).** Both unused.

5. **Add `track_consent` to game lifecycle.** Same posture fix flagged in Dewey audit. Default `true`, but flag's existence is the win.

6. **Add `is_allowed_file()` check to parser before storing ROM/image paths.** Single guard in [launchbox_parser.py](backend/services/launchbox_parser.py).

7. **Bump platform synonym map** to cover NES, SNES, Genesis, Mega Drive, etc. — 5 minutes of typing in [platform_names.py](backend/services/platform_names.py).

8. **Add a launch-pipeline architecture diagram to `docs/architecture/`.** The pipeline is well-built but undocumented — a single sequence diagram showing "frontend → /api/launchbox/launch/{id} → launcher.launch() → adapter → subprocess → game_lifecycle.track_game()" would save the next dev hours.

---

## Hardcoded Values

| File | Line | Value | Should Be |
|------|------|-------|-----------|
| [launchbox-plugin/ArcadeAssistant/LaunchServer.cs](launchbox-plugin/ArcadeAssistant/LaunchServer.cs) | 18 | `"http://127.0.0.1:31337/"` | (Archive the legacy plugin) |
| [.env.example](.env.example) | — | `LB_PLUGIN_PORT=10099` | Match active plugin: `9999` |
| [launchbox_plugin_client.py](backend/services/launchbox_plugin_client.py) | 25 | `PLUGIN_PORT = "9999"` | OK; document in README |
| [plugin/Plugin.cs](plugin/Plugin.cs) | 12 | `const int PORT = 9999` | OK |
| [parsers.js](gateway/gems/aa-lora/parsers.js) | 44-92 | ~40 hardcoded platform aliases | Move to `data/platform_aliases.json` |
| [launcher_registry.py](backend/services/launcher_registry.py) | 30-91 | Adapter list + always-on vs feature-gated flags | OK; documented in source |
| [launchbox.py](backend/routers/launchbox.py) | ~328 | Fuzzy match threshold `0.82` | Env-configurable: `AA_LB_FUZZY_THRESHOLD` |
| [image_scanner.py](backend/services/image_scanner.py) | 61 | `SequenceMatcher` threshold `0.85` | Same — make env-configurable |
| [launchbox.py](backend/routers/launchbox.py) | ~110 | LoRa-excluded platforms (gun games, Daphne) hardcoded | Move to `data/lora_exclusions.json` |
| [launcher.py](backend/services/launcher.py) | ~503-513 | Method priority order (`plugin`, `detected_emulator`, `direct`, `launchbox`) | OK as default; document as overridable via `routing-policy.json` (already supported) |
| [game_lifecycle.py](backend/services/game_lifecycle.py) | various | Polling interval 2s | Document; consider env override |
| [session_store.js](gateway/gems/aa-lora/session_store.js) | 22 | 10-min session TTL | Env-configurable: `AA_LORA_SESSION_TTL_MIN` |

**Critically: no `A:\`, `C:\Users`, IP addresses, MAC addresses, or API keys in shipping LoRa code.** All paths via `AA_DRIVE_ROOT`. Drive detection in [driveDetection.js](gateway/utils/driveDetection.js) explicitly disables fallback to `process.cwd()` in production mode. **LoRa passes the duplication-viability test cleanly** — the one stain is the plugin port confusion, which is documentation rot, not hardcoded `A:\`.

---

## Endpoint Summary (active LoRa endpoints)

| Layer | Path | Method | Notes |
|-------|------|--------|-------|
| backend | `/api/launchbox/games` | GET | List + filter |
| backend | `/api/launchbox/games/{id}` | GET | Single game |
| backend | `/api/launchbox/image/{id}` | GET | Artwork with fallback chain |
| backend | `/api/launchbox/random` | GET | Pick random |
| backend | `/api/launchbox/resolve` | POST | Fuzzy title → game candidates |
| backend | `/api/launchbox/launch/{id}` | POST | **The launch entrypoint** |
| backend | `/api/launchbox/launch-by-title` | POST | Fuzzy launch |
| backend | `/api/launchbox/shaders/{available,game/{id},preview,apply,revert}` | GET/POST/DELETE | Shader management |
| backend | `/api/launchbox/diagnostics/{autofix/retroarch,dry-run,emulators/redetect,adapters,claim,resolve}` | GET/POST | Debug tooling |
| backend | `/api/launchbox/plugin-status` | GET | Plugin health |
| backend | `/api/launchbox/chat` | POST | Conversational AI route → LoRa Gem |
| backend | `/api/game/{start,stop,status}` | POST/GET | Lifecycle (router separate) |
| gateway | `/api/launchbox/*` | proxy | Header augmentation pass-through |
| gateway | `/api/launchbox/chat` | POST | Mounts LoRa Gem |
| gateway | `/ws/audio` | WebSocket | Voice STT fallback |
| plugin (active, 9999) | `/health, /status, /launch, /games` | various | Optional augmentation |

---

## Verdict

LoRa is the **most-developed and most-polished panel in the codebase**, full stop. The parser is fast and correct, the launch pipeline is disciplined and well-instrumented, the Gem architecture is the cleanest AI integration anywhere in the repo, and the voice + fast-path flow actually works. **6.5/10** is high for this audit series because the work is genuine.

The drag on the score is concentrated in three places:
- **the plugin-port documentation drift** (customer-facing footgun: one fixable hour),
- **the LaunchBoxPanel.jsx 3,000-line monster** (refactor sprint, not a quick fix), and
- **the launchbox.py monolith** (justified but trending up).

Recommended next sprint: settle the plugin story (#1 quick win above), split `launchbox.py` along the shader → diagnostics → library seams in that order, extract the five components out of `LaunchBoxPanel.jsx`, delete the four dead-code items, and add `track_consent` to game lifecycle. After that, LoRa would be ~8/10 and the de facto template for how other panels' AI should be architected.
