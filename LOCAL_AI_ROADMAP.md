# Local AI Optimization Roadmap
**Created:** 2026-06-13 | **Author:** Antigravity + Greg | **Context:** AI-Hub Session

> **How to use this file:** Open a new session and say:
> *"On June 13th we created a Local AI optimization roadmap. Let's pick up where we left off."*
> The agent will read this file and know exactly what's done and what's next.

---

## Completed (June 13, 2026)

### Infrastructure
- [x] Ollama installed with 14 models (82.7 GB) on `I:\LocalAI\`
- [x] Open WebUI v0.9.6 deployed via Docker (port 3000)
- [x] 10 custom personas configured in Open WebUI
- [x] Continue.dev v1.2.22 configured in VS Code
- [x] Self-running batch scripts (`I:\LocalAI\START-LOCAL-AI.bat`)
- [x] NotebookLM pipeline: NLM queries → curated docs → Open WebUI KBs
- [x] 14 knowledge bases deployed (6 NLM-curated + 7 raw code + 1 pre-existing)

### Knowledge Bases (14 total, 524 KB)
**NLM-Curated (Tier 1):**
- Architecture (15.1 KB) — system blueprint, design decisions
- Bugs & Lessons (9.6 KB) — anti-patterns, what NOT to do
- Security & RLS (10.5 KB) — auth patterns, 8 immutable rules
- Hardware Integration (7.8 KB) — LED, controllers, light guns
- Operational Runbook (12.3 KB) — startup, updates, error handling
- Local AI Agent Patterns (9.6 KB) — from "Building Local AI" notebook

**Raw Code Reference (Tier 2):**
- Persona Profiles (226 KB), Database Schema (38 KB), Backend API (46 KB)
- Frontend Patterns (27 KB), Gateway Routing (52 KB), Dev History (65 KB)
- Architecture Standards (5 KB)

---

## Sprint 1: Quick Wins (June 13 — DO NOW)

### 1. Pre-wire Personas to Knowledge Bases ✅ DONE
- [x] Map each Open WebUI persona to its relevant KBs
- [x] Greg's Coder (5 KBs) → Architecture + Bugs + Backend API + Frontend + Runbook
- [x] Greg's Heavy Coder (6 KBs) → Architecture + Bugs + Security + Backend + Frontend + Gateway
- [x] Greg's Quick Coder (3 KBs) → Architecture + Bugs + Backend
- [x] Greg's Architect (5 KBs) → Architecture + Bugs + Security + Schema + Gateway
- [x] Greg's Researcher (3 KBs) → Architecture + Local AI Agents + Dev History
- [x] Greg's Chat (3 KBs) → Architecture + Runbook + Personas
- [x] Greg's Safety Judge (2 KBs) → Security + Bugs
- [x] Greg's Eyes (3 KBs) → Architecture + Frontend + Hardware
- [x] Greg's STEM Lab (3 KBs) → Architecture + Local AI + Schema
- [x] Greg's Quick Look (1 KB) → Architecture

### 2. Ollama Environment Tuning ✅ DONE
- [x] Set OLLAMA_FLASH_ATTENTION=1 (faster inference)
- [x] Override default context window (2000 → 8192 tokens)
- [x] Set OLLAMA_NUM_PARALLEL=2 for concurrent requests
- [x] Set OLLAMA_MAX_LOADED_MODELS=2 (keep 2 models warm)
- [x] Updated START-LOCAL-AI.bat with all environment variables
- [ ] Test inference speed before/after (next restart)

---

## Sprint 2: Automation & Quality (June 13) — COMPLETED

### 3. Auto-Refresh Knowledge Packs Script ✅ DONE
- [x] PowerShell script: re-queries NLM for all 6 domains
- [x] Parses JSON responses, cleans citations and non-ASCII
- [x] Writes to I:\LocalAI\knowledge-packs\ with automatic backups
- [x] Uploads to Open WebUI via API (replaces existing files in KBs)
- [x] Saved to `I:\LocalAI\scripts\refresh-knowledge-packs.ps1`
- [ ] Optional: schedule weekly via Windows Task Scheduler

### 4. Granite Guardian Quality Gate ✅ DONE
- [x] Created as Open WebUI Filter Function (`guardian_quality_gate`)
- [x] Activated and set to active state
- [x] Assigned to coding personas: Greg's Coder, Heavy Coder, Quick Coder, Architect
- [x] Routes responses through Guardian for hallucination check
- [x] Appends warning banner if issues detected
- [ ] Test with known-bad outputs to verify detection (requires Ollama running)

---

## Sprint 3: Search & Routing

### 5. SearXNG Private Search Engine ✅ DONE (June 13)
- [x] Deployed SearXNG via Docker (port 8888)
- [x] Custom config with Google, DuckDuckGo, Bing, GitHub, StackOverflow, npm, PyPI
- [x] Configured as Open WebUI web search provider (JSON API)
- [x] Added to START-LOCAL-AI.bat startup sequence
- [x] Config stored at `I:\LocalAI\searxng\settings.yml`
- [ ] Wire into Continue.dev if possible

### 6. Task Router / Dispatcher ✅ DONE (June 13)
- [x] **Architecture decided:** Hybrid tiered routing (keyword rules → SmolLM2 → fallback)
- [x] **Evaluated & rejected:** NexusRaven (overkill), Functionary (wrong tool), full LLM classifier (too slow)
- [x] Implemented as Open WebUI Filter Function (`arcade_task_router`)
- [x] Tier 1: Regex/keyword classification — handles ~70% of requests in <1ms
- [x] 10 task categories: snippet, coding, heavy_coding, reasoning, general, chat, vision, fast_vision, math, safety
- [x] User override syntax: `@coder`, `@architect`, `@math`, `@heavy`, `@safety`, etc.
- [x] Image detection auto-routes to vision models (gemma4/moondream)
- [x] Configurable via Valves (editable in Open WebUI admin UI)
- [x] Assigned to all 11 personas as global filter
- [x] Created "Smart Router (Auto)" persona — single entry point for all tasks
- [x] Bumped OLLAMA_MAX_LOADED_MODELS to 3 for Phase 2 SmolLM2
- [x] Source saved at `I:\LocalAI\scripts\arcade_task_router.py`
- [ ] Phase 2: Add SmolLM2-135M as Tier 2 classifier for ambiguous cases
- [ ] Phase 2: Add sticky session context (last 3 messages)

---

## Sprint 4: Plan B — AI Continuity Hardening (June 13 Evening)

### 7. NotebookLM Full Export ✅ DONE (June 13)
- [x] Built `export-notebooklm.ps1` — bulk exports all notebooks + sources to local markdown
- [x] Exports to `I:\LocalAI\knowledge-backup\` with master MANIFEST.md
- [x] Supports incremental mode (`-SkipExisting`), notebook filtering, rate limiting
- [x] Handles Windows filename sanitization and Unicode content
- [x] Saved to `I:\LocalAI\scripts\export-notebooklm.ps1`

### 8. Tool Installations ✅ DONE (June 13)
- [x] LM Studio v0.4.16 — backup inference engine with GUI (winget)
- [x] Zeal v0.8.1 — offline API documentation (winget)
- [x] faster-whisper v1.2.1 — local speech-to-text (pip)
- [x] Piper TTS — local text-to-speech with 2 English voices (GitHub release)
- [ ] Download Zeal docsets (Python, JavaScript, TypeScript, React, etc.)

### 9. Tier 2 Model Downloads (June 13 — Downloading)
- [x] Mistral 7B (~4 GB) — function calling, tool use
- [x] DeepSeek-R1 32B (~20 GB) — heavy reasoning
- [x] Gemma 3 27B (~16 GB) — stronger general + multimodal

### 10. Documentation ✅ DONE (June 13)
- [x] Created comprehensive `I:\LocalAI\README.md` — hardware, models, tools, personas, offline workflow, troubleshooting
- [x] Updated `PLAN-B-AI-CONTINGENCY.md` checklist with all completed items
- [x] Created `pull-tier2-models.bat` convenience script
- [x] Created `setup-piper-tts.ps1` setup script

---

## Sprint 5: File Automation & Security Hardening (June 14)

### 11. File Watcher Automation ✅ DONE (June 14)
- [x] Built `I:\LocalAI\scripts\file-watcher.py` — polling-based file router (340 lines, stdlib only)
- [x] Created `I:\LocalAI\config\file-watcher-rules.json` — 13 routing rules
- [x] Created `I:\LocalAI\scripts\prompts\file-classifier.md` — Ollama fallback classifier
- [x] Created `I:\LocalAI\START-FILE-WATCHER.bat` — one-click launcher
- [x] Created 5 missing directories (handoffs, architecture, config, reports, logs)
- [x] First live run: 55 files auto-routed (49 zips, 3 security reports, 1 handoff, 1 walkthrough)
- [x] Conflict handling verified (timestamp suffix on duplicates)
- [x] Auto-start on login via Windows Startup folder shortcut
- [ ] Phase 2: Enable Ollama AI fallback for ambiguous files (needs Ollama running)

### 12. Security Hardening ✅ DONE (June 14)
- [x] Fixed CRITICAL: hardcoded Supabase API key in `register_cabinet.py` → env var
- [x] Fixed HIGH: hardcoded Open WebUI JWT in `refresh-knowledge-packs.ps1` → env var
- [x] Fixed MEDIUM: Ollama CORS wildcard (`*`) → locked to localhost ports only
- [x] Saved OPEN_WEBUI_TOKEN to persistent user environment variable
- [ ] Key rotation: Supabase anon key (old key in git history)
- [ ] Key rotation: Open WebUI JWT (old token in git history)

### 13. Knowledge Backup ✅ DONE (June 14)
- [x] Generated NLM backup MANIFEST.md (161 notebooks, 200.5 MB)
- [x] Created `I:\LocalAI\REFRESH-KNOWLEDGE.bat` — weekly refresh launcher
- [ ] Re-run NLM export for remaining 36 notebooks (161/197 complete)
- [ ] Schedule weekly refresh via Task Scheduler (needs admin)

---

## Future Ideas (Backlog)

- [ ] **Greg's Command Center Web App** — React/Vite dashboard bridging local/cloud AI
- [ ] **Voice Interface** — Whisper STT + local TTS = talk to local AI (tools now installed!)
- [ ] **Continue.dev RAG** — Wire knowledge packs into IDE @codebase context
- [ ] **Cross-model collaboration** — Chain models (draft -> review -> refine)
- [ ] **Monitoring/Observability** — Langfuse for tracking model performance
- [ ] **Knowledge pack versioning** — Git-track packs, diff between refreshes
- [ ] **Cloud-Local Bridge** — Courier model relaying between website and desktop
- [ ] **Kiwix Archives** — Offline Wikipedia/StackOverflow/MDN (50-100 GB)
- [ ] **Full Offline Test** — Disable internet adapter, verify entire local stack works end-to-end

---

## Reference

| Resource | Location |
|----------|----------|
| Models | `I:\LocalAI\ollama-models\` |
| Knowledge Packs | `I:\LocalAI\knowledge-packs\` |
| Knowledge Backup | `I:\LocalAI\knowledge-backup\` |
| Batch Scripts | `I:\LocalAI\scripts\` |
| Open WebUI | `http://localhost:3000` |
| Ollama API | `http://localhost:11434` |
| SearXNG | `http://localhost:8888` |
| LM Studio | Desktop app (winget installed) |
| Zeal | Desktop app (winget installed) |
| Piper TTS | `I:\LocalAI\tools\piper\` |
| NotebookLM Archive | Notebook `6310fbfb-fbf2-4cc4-80af-bec510d0d3bd` |
| Plan B Notebook | Notebook `fb2c8eb0-6040-457c-8b92-bf8b807a6bf2` |
| README | `I:\LocalAI\README.md` |
| This Roadmap | `AI-Hub/LOCAL_AI_ROADMAP.md` |

