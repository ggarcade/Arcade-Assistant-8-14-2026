# Grok Handoff Briefing — 2026-06-18

> **From:** Antigravity (Gemini)
> **To:** Grok CLI (`grok-build`)
> **Workspace:** `W:\Arcade Assistant Master Build\Arcade Assistant Local\`
> **Supabase Ref:** `zlkhsxacfyxsctqpvbsh` (Arcade Assistant Backend)
> **Branch:** `master`

---

## Your Mission

You are picking up execution-level work on the **Arcade Assistant**. Greg (the owner) wants you to tackle the **Dewey** and **LaunchBox LoRa Herc quirks**. After those, **ScoreKeeper Sam** is next.

---

## Workspace Orientation

- **Working directory:** `W:\Arcade Assistant Master Build\Arcade Assistant Local\`
- **Dev repo (read-only reference):** `C:\Users\Dad's PC\Desktop\AI-Hub\`
- **ROLLING_LOG.md:** Read this FIRST — it's at the repo root. Contains full history of every session.
- **GROK.md:** Your agent rules are at the repo root. Read and follow them.
- **CODE_STANDARD.md:** Non-negotiable code quality rules. Read before touching any file.

---

## Current State of the Union (as of June 18, 2026)

### What's DONE
- ✅ Local AI agent installation (Ollama + 2 Gemma 4 models on W: drive)
- ✅ Fleet update pipeline (code-complete on both cabinet and console sides)
- ✅ LoRa platform-resolution SSOT convergence (Steps 1–4 complete)
- ✅ Controller Wizard V1 scope + identity dropdowns
- ✅ LEDBlinky software-ready state
- ✅ Production launcher startup repair
- ✅ LoRa count determinism (Atari, football, etc.)
- ✅ LoRa launch truth (MAME 88 Games fix)

### What's BROKEN / Outstanding

| Item | Priority | Notes |
|------|----------|-------|
| **Dewey console registration** | 🔴 CRITICAL | Dewey needs to be wired into the LaunchBox data on the W: drive so he can find box art, screenshots, and other media from the repository. Console registration = knowing what consoles/platforms exist and where their assets live. |
| **LoRa voice/TTS** | 🔴 HIGH | LoRa's voice is "a little off" — all other panels (including Dewey) have working voice. Investigate what's different about LoRa's TTS path. |
| **LoRa "Herc" quirks** | 🟡 HIGH | Greg flagged these — no "hercules" references exist in the codebase yet. Ask Greg to describe the specific quirks when you start. |
| **ScoreKeeper Sam** | 🟡 NEXT | Tournament switching (8→16 players) and button audit. After Dewey + LoRa. |
| **Dewey subject lifecycle** | 🟡 UNSTAGED | You (Grok) wrote this previously — 81 lines in `dewey_chat.py`, 85 lines in `dewey_intent_classifier.py`. Unreviewed. |

---

## ⚠️ CRITICAL SAFETY RULES (from your last session)

### The 66-File Incident
On June 17, you were asked to change 3 files and touched 66. You deleted `ClickableCabinetDisplay.jsx`, `ControllerWizardPanel.jsx`, `LEDBlinkyPanel.css`, and the entire `frontend/dist/`. ALL were reverted. Only your backend changes to `dewey_chat.py` and `dewey_intent_classifier.py` were kept.

### Rules to Follow This Time
1. **≤3 files per pass.** If you need to modify more than 3 files, STOP and get Greg's approval.
2. **Revert ALL unstaged changes BEFORE building.** Only stage specific intended files.
3. **Do NOT touch voice/audio/TTS files** unless explicitly asked. The voice system is fragile.
4. **Do NOT delete files.** Ever. Unless Greg explicitly says to.
5. **Do NOT modify `.gitignore`, `frontend/dist/`, or `ROLLING_LOG.md`** without explicit permission.
6. **Verify against LIVE code.** Don't trust plans or summaries at face value.

---

## Dewey Console Registration — The Real Task

Dewey's voice is **WORKING**. The actual task is **console registration**: wiring Dewey into the LaunchBox data repository on the W: drive so he can:

1. **Find box art** — locate and serve cover art for any game in the library
2. **Find screenshots** — locate gameplay screenshots, title screens, etc.
3. **Access metadata** — platform info, release dates, developers, genres
4. **Know what consoles exist** — understand the full platform inventory on this cabinet

### Key Data Locations on W: Drive

| Data | Path |
|------|------|
| LaunchBox game data (XML) | `W:\Arcade Assistant Master Build\LaunchBox\Data\Platforms\*.xml` |
| Box art / images | `W:\Arcade Assistant Master Build\LaunchBox\Images\` |
| LaunchBox metadata | `W:\Arcade Assistant Master Build\LaunchBox\Data\` |
| Cached game index | `W:\Arcade Assistant Master Build\.aa\launchbox_games.json` |

### Investigation Points
- How does `dewey_chat.py` currently resolve media/images?
- Does Dewey know about the LaunchBox image directory structure?
- What console/platform registration mechanism exists (or needs to be built)?
- Check `backend/services/launchbox_search.py` and `gateway/services/launchboxIndex.js` for existing indexing

---

## LoRa Voice — Investigation Pointers

LoRa's voice is "a little off" — all other panels including Dewey have working TTS. Investigate:

1. **Compare LoRa's TTS path** vs a working panel (e.g., Chuck or Dewey)
2. **Check `lora_service.py`** — the legacy/voice path (`/api/local/lora/chat`)
3. **Voice profile:** Is LoRa using the correct voice profile? Check `voice_profile` parameter.
4. **Response format:** Is LoRa's response being properly formatted for TTS consumption?

---

## File Reference (Key Files)

| File | Purpose |
|------|---------|
| `backend/routers/dewey_chat.py` | Dewey's main chat router |
| `backend/services/dewey_intent_classifier.py` | Intent classification for Dewey |
| `frontend/src/panels/dewey/DeweyPanel.jsx` | Dewey's frontend panel |
| `gateway/services/localProxy.js` | Gateway proxy (SSE buffering suspect) |
| `gateway/routes/ai.js` | AI routing with Ollama fallback |
| `prompts/dewey.prompt` | Dewey's system prompt |

---

## Carry-Forward Lessons (Apply to Every Panel)

1. **A symptom is often one face of a systemic disease.** Look for the systemic version before patching.
2. **Protect the magic.** When a path already works, write a regression test BEFORE changing anything near it.
3. **Sequence for the owner's visible win.** Fix the thing Greg can SEE first.
4. **Fail loud / Don't lie / Leave the why.** The Human-Auditable Code Standard is non-negotiable.

---

## How to Start

```bash
cd "W:\Arcade Assistant Master Build\Arcade Assistant Local"
cat ROLLING_LOG.md | head -90     # Read the latest session state
git status                        # Check for unstaged changes from your last session
git branch                        # Confirm you're on master
```

Then ask Greg: **"What are the specific LoRa Herc quirks you want fixed?"**

Good luck. You're fast — just stay disciplined this time.
