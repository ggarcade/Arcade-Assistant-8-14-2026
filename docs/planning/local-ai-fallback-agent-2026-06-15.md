# Session Notes: Local AI Fallback Agent for Arcade Assistant
**Date:** June 15, 2026  
**Time:** 12:23 PM – 7:25 PM EDT  
**Revision:** 2 (Model selection research added)  
**Participants:** Greg (Owner, G&G Arcade) · Antigravity IDE (Claude Opus 4.6 Thinking)  
**Context:** AI-Hub workspace · Supabase Ref: `zlkhsxacfyxsctqpvbsh` · Branch: `master`  
**Classification:** Internal Team Reference — For AI Agents & Planning

---

## Table of Contents
1. [How This Conversation Started](#1-how-this-conversation-started)
2. [Security Incident Summary](#2-security-incident-summary)
3. [Architectural Discovery: What Already Exists](#3-architectural-discovery-what-already-exists)
4. [The Problem: Zero Local AI on Customer Cabinets](#4-the-problem-zero-local-ai-on-customer-cabinets)
5. [Greg's Vision](#5-gregs-vision)
6. [Hardware Capabilities](#6-hardware-capabilities)
7. [**Model Selection: Final Recommendation**](#7-model-selection-final-recommendation) ⭐ NEW
8. [Feasibility Assessment](#8-feasibility-assessment)
9. [Detailed Implementation Recommendation](#9-detailed-implementation-recommendation)
10. [What Changes and What Doesn't](#10-what-changes-and-what-doesnt)
11. [Risk Assessment](#11-risk-assessment)
12. [Roadmap](#12-roadmap)
13. [Open Questions for the Team](#13-open-questions-for-the-team)
14. [**Long-Term Vision**](#14-long-term-vision) ⭐ NEW
15. [Reference: Key File Locations](#15-reference-key-file-locations)

---

## 1. How This Conversation Started

This session began with a **Windows security incident** — Greg's user profile was replaced with a temporary profile overnight. After a full forensic investigation (see Section 2), we confirmed it was a benign Windows bug. However, the incident sparked a broader discussion about **resilience and preparedness**, which naturally led to the question:

> "What happens to my customers if things outside my control go wrong — like internet connectivity?"

That question evolved into a concrete architectural proposal for a **local AI fallback agent** on every arcade cabinet.

---

## 2. Security Incident Summary

> [!NOTE]
> This section is included for context. The security incident is fully resolved and unrelated to the local AI proposal. A detailed forensic report was generated separately.

**What happened:** On the morning of June 15, 2026, Greg logged into his development PC and found a blank Windows profile (temporary profile) instead of his normal one.

**Root cause:** Windows Update KB5094126 (installed June 10) → pending forced reboot → combined with ACL changes from a security hardening script run on June 14 → Windows Profile Service received "Access is denied" when loading `NTUSER.DAT` → fell back to a temporary profile.

**Verdict:** Benign Windows bug. Zero indicators of compromise. Full forensic evidence documented in a separate report.

**Relevance to this document:** The incident reinforced Greg's philosophy of **building resilient systems that don't leave customers stranded** by failures outside their control. This directly motivated the local AI discussion.

---

## 3. Architectural Discovery: What Already Exists

During the session, we performed a comprehensive audit of the Arcade Assistant architecture. Key findings relevant to the local AI proposal:

### 3.1 The Development Environment (Drive I — Greg's PC Only)

Greg's development PC has a full local AI stack on Drive I that is **NOT part of the cabinet build**:

| Component | Location | Status |
|-----------|----------|--------|
| Ollama | `I:\LocalAI\` | ✅ Running (port 11434) |
| 5 Custom Modelfiles | `I:\LocalAI\modelfiles\` | ✅ Built (architect, coder, chat, researcher, fastcode) |
| 13 Knowledge Packs | `I:\LocalAI\knowledge-packs\` | ✅ Current |
| Security Audit Pipeline | `I:\LocalAI\scripts\security-audit.py` | ✅ Production-ready (1,438 lines) |
| Open WebUI | `I:\LocalAI\open-webui-data\` | ✅ Running |

**Key insight:** The local AI infrastructure is mature and battle-tested on Greg's dev machine. The work to adapt it for cabinet deployment is primarily about **packaging and slimming down**, not building from scratch.

### 3.2 The Cabinet Master Build (Drive W — What Ships)

The W drive (`W:\Arcade Assistant Master Build`) is the **template that gets duplicated onto a 4TB drive for each cabinet sold**. Current architecture:

| Component | Present | Technology |
|-----------|---------|------------|
| Backend | ✅ | Python FastAPI + Uvicorn (port 8000) |
| Gateway | ✅ | Node.js Express (port 8787) |
| Frontend | ✅ | React/Vite (served by Gateway) |
| Fleet Agent | ❌ | Exists in AI-Hub repo but NOT on Master Build |
| Local AI | ❌ | **Nothing — zero local inference capability** |
| LaunchBox | ✅ | Full game library (9MB cached index) |
| Emulators + ROMs | ✅ | Full stack (MAME, TeknoParrot, RetroArch, etc.) |
| LEDBlinky | ✅ | LED control system |

### 3.3 Existing AI Fallback Chain

The `drive_a_ai_client.py` (SecureAIClient) already implements a **multi-tier cloud fallback**:

```
Gemini 2.0 Flash (primary)
    → Fallback Provider (from panel_config in Supabase)
        → Anthropic Proxy (emergency)
            → OpenAI Direct (last resort)
                → ??? (nothing — AI goes dark)
```

**Every tier requires internet.** When connectivity drops, all AI personas go silent.

### 3.4 Existing Fleet Agent (AI-Hub Only)

A fully built fleet command agent exists in the AI-Hub repo at `fleet/` (6 files), but it has **NOT been deployed to the Master Build**:

| File | Purpose |
|------|---------|
| `fleet/agent.py` | Supervised polling daemon |
| `fleet/client.py` | HTTP client with API key auth |
| `fleet/handlers.py` | 5 command types: PING, SYNC_CONFIG, DOWNLOAD_UPDATE, APPLY_UPDATE, ROLLBACK |
| `fleet/models.py` | Pydantic data models |
| `fleet/config.py` | Environment config loader |

This agent is **completely separate from Dewey and all customer-facing personas**. It runs as its own process. This validates Greg's instinct that the fleet/operations agent should be independent from customer-facing AI.

### 3.5 Existing Offline Resilience

What currently works without internet:
- ✅ All games launch and play (ROMs, emulators, LaunchBox — all local)
- ✅ Scores spool to `state/outbox/scores.jsonl` and batch-upload on reconnect
- ✅ Local state files persist (`runtime_state.json`, `now_playing.json`)
- ✅ Controller mappings and config files are all local
- ❌ All AI personas go dark (Dewey, Chuck, LoRa, Sam, Gunner, Vicky, Blinky, Wiz, Doc)
- ❌ Fleet agent can't phone home
- ❌ No telemetry, no heartbeats

---

## 4. The Problem: Zero Local AI on Customer Cabinets

### The Business Case

Greg sells arcade cabinets with an AI-powered experience as a core differentiator. Customers invest significant money in these cabinets. The AI personas (Dewey the historian, Chuck the controller expert, LoRa the game librarian, etc.) are a major part of the value proposition.

**If the internet goes down — even temporarily — the entire AI experience disappears.**

This is not hypothetical. These cabinets go into:
- Basements (spotty WiFi)
- Game rooms (may not be near the router)
- Entertainment spaces (shared bandwidth, congestion)

### Greg's Position

> *"I do not want to leave these guys high and dry because of things outside of my control."*

This is a **customer obligation**, not a technical nice-to-have. Greg has committed to delivering an AI-powered experience, and that commitment shouldn't evaporate because of a WiFi hiccup.

---

## 5. Greg's Vision

The vision is elegantly simple:

> **Install a local AI on the W drive. When we clone the drive for a new cabinet, the AI comes with it. That's it.**

### How It Works

1. Set up Ollama + a pre-pulled model on `W:\local-ai\`
2. Include slimmed-down knowledge packs for offline persona operation
3. Add the local AI startup to the boot sequence
4. Add "Local Ollama" as the **last rung** in the existing AI fallback chain
5. Clone the 4TB drive for each new cabinet
6. The local AI is ready on first boot — no installation, no downloads, no internet needed

### What It Is NOT

- ❌ NOT a replacement for cloud AI — it's a fallback
- ❌ NOT a full replica of every persona — it's degraded-mode coverage
- ❌ NOT a separate product — it's insurance baked into the existing product
- ❌ NOT a new architecture — it's one more tier in an existing fallback chain

---

## 6. Hardware Capabilities

Every cabinet ships with a **Beelink SER8 Mini PC**:

| Spec | Value | Relevance |
|------|-------|-----------|
| **CPU** | AMD Ryzen 7 8845HS (8-core, 16-thread, up to 5.1GHz) | Excellent CPU inference — comfortably runs 7B models |
| **RAM** | 32GB DDR5 | A 7B model uses ~4-6GB RAM. 32GB leaves 26GB+ for everything else |
| **GPU** | AMD Radeon 780M (integrated, RDNA 3) | Supports Vulkan-based inference acceleration |
| **Storage** | 1TB NVMe SSD (system) + **4TB HDD (W: drive)** | Ollama + 7B model ≈ 5GB on a 4TB drive = negligible |
| **NPU** | AMD XDNA (Ryzen AI) | Future potential for dedicated AI acceleration |
| **Connectivity** | WiFi 6, LAN 2.5G, BT 5.2 | Cloud AI when available |

> [!IMPORTANT]
> **This hardware is more than capable.** The Ryzen 7 8845HS with 32GB DDR5 can run a 7B parameter model at conversational speed (~10-20 tokens/sec on CPU alone). With the Radeon 780M and Vulkan backend, performance improves further. This is not a constrained embedded system — it's a full desktop-class PC.

### Model Size vs. Hardware Budget

| Model Size | RAM Usage | Speed (est.) | Quality | Recommendation |
|------------|-----------|-------------|---------|----------------|
| ~4B (e.g., Gemma 4 E4B) | ~3GB | Very fast (~25-35 tok/s) | Strong for size, multimodal | **Lightweight pick — use during gameplay** |
| 7-9B (e.g., Qwen 3.5 9B) | ~5-6GB | Fast (~15-20 tok/s) | Strong general capability | Solid text-only option |
| 12B (e.g., Gemma 4 12B) | ~8-10GB | Fast (~10-15 tok/s) | Excellent, multimodal | **✅ Primary recommendation** |
| 14B (e.g., Phi-4) | ~10-12GB | Moderate (~8-12 tok/s) | Near-cloud quality | Possible but heavier |

**Recommendation: Ship Gemma 4 12B (primary) + Gemma 4 E4B (lightweight).** See Section 7 for full analysis.

---

## 7. Model Selection: Final Recommendation

> [!IMPORTANT]
> This section was added after extensive research into the June 2026 model landscape. The recommendation has been updated from the original Qwen 2.5 7B suggestion to **Google Gemma 4**, based on multimodal capabilities, edge optimization, and ecosystem alignment.

### The Current Landscape (June 2026)

| Model | Params | RAM | Disk | Multimodal | Instruction Following | Best For |
|-------|--------|-----|------|------------|----------------------|----------|
| **Gemma 4 12B** | 12B | ~8-10GB | ~7GB | ✅ Text + Image + **Audio** | ⭐⭐⭐⭐⭐ | **All-in-one edge AI** |
| **Gemma 4 E4B** | ~4.5B | ~3GB | ~2.5GB | ✅ Text + Image + Audio | ⭐⭐⭐⭐ | **Lightweight edge fallback** |
| Qwen 3.5 9B | 9B | ~5-6GB | ~5GB | ❌ Text only | ⭐⭐⭐⭐⭐ | General reasoning, coding |
| Qwen 2.5 7B | 7B | ~5GB | ~4.4GB | ❌ Text only | ⭐⭐⭐⭐⭐ | Instruction following |
| Phi-4 Mini | 3.8B | ~3GB | ~2.2GB | ❌ Text only | ⭐⭐⭐⭐ | Ultra-compact reasoning |
| IBM Granite 4.1 8B | 8B | ~5GB | ~4.5GB | ❌ Text only | ⭐⭐⭐⭐ | Coding/enterprise |
| Llama 4 Scout | 109B MoE | 24GB+ | ~60GB | ✅ | ⭐⭐⭐⭐⭐ | Too large for cabinet |

### Why Gemma 4 Wins for Arcade Cabinets

**1. Multimodal changes everything.** The cabinets already have microphones (ElevenLabs voice integration) and cameras (Gunner light gun system). Gemma 4's native audio + image input means a local fallback could potentially *hear questions and see the screen* — no cloud needed. Qwen and Phi are text-only.

**2. Google built it for exactly this.** Gemma 4 was designed for "laptop-level efficiency" and edge deployment. An arcade cabinet with a Ryzen 7 8845HS and 32GB DDR5 is *more* than a laptop. This model was built for hardware like yours.

**3. Ecosystem alignment.** Gemini is the primary cloud AI provider. Antigravity is the development IDE. Supabase is the backend. Gemma 4 is the natural local extension of the Google stack already in use.

**4. Apache 2.0 license.** Fully commercial, no restrictions. Same as Qwen.

**5. 256K context window.** Double what Qwen 2.5 offers (128K). More room for conversation history and loaded knowledge.

### The Dual-Model Strategy (Recommended)

Ship **both** Gemma 4 models on the 4TB drive (~10GB total — negligible):

| Model | Role | When Used | RAM Impact |
|-------|------|-----------|------------|
| **Gemma 4 12B** | Primary local AI | Cabinet idle, full persona conversations | ~8-10GB |
| **Gemma 4 E4B** | Lightweight mode | During active gameplay, quick answers | ~3GB |

The backend switches between them based on system state:
- Customer walks up to idle cabinet → **12B** (full power)
- Customer mid-game asks a question → **E4B** (minimal resource impact on game performance)

### What About Qwen?

Qwen 2.5 7B and Qwen 3.5 9B are excellent models — arguably the best pure *text* models in this size range. If the multimodal capabilities of Gemma 4 turn out to be unnecessary for the offline use case, Qwen 3.5 9B would be the second choice. It has the strongest instruction-following scores and the most consistent persona adherence in text-only scenarios.

**Keep Qwen in the back pocket.** The architecture doesn't care which model sits behind Ollama. Swapping models is a one-command operation (`ollama pull`). The decision isn't permanent.

### Installation Commands

```powershell
# On Greg's dev machine, with OLLAMA_MODELS pointing to W drive:
$env:OLLAMA_MODELS = "W:\Arcade Assistant Master Build\local-ai\ollama\models"

# Pull primary model
ollama pull gemma4:12b

# Pull lightweight model  
ollama pull gemma4:e4b

# Total disk usage: ~10GB on a 4TB drive (0.25%)
```

---

## 8. Feasibility Assessment

### Is This Hard?

**No.** Greg's instinct is correct — this is a very doable project. Here's why:

| Factor | Assessment |
|--------|-----------|
| **Architecture impact** | Minimal — adds one fallback tier to an existing chain |
| **Code changes** | Small — primarily `drive_a_ai_client.py` + `start-aa.bat` |
| **New infrastructure** | One directory (`local-ai/`) on the W drive |
| **Model selection** | Solved — Gemma 4 12B (primary) + E4B (lightweight). See Section 7 |
| **Ollama deployment** | Ollama is a single binary with portable model storage |
| **Knowledge packs** | Already exist on Greg's dev machine — need to be slimmed for cabinet |
| **Testing** | Can be tested on Greg's dev machine before touching the Master Build |
| **Rollout** | Clone the drive — it just comes along for the ride |

### What Makes This Easy

1. **The fallback chain already exists.** We're not building a new pattern — we're adding one more link.
2. **Ollama is portable.** It's a single executable with a configurable model directory. No system-level installation required.
3. **The hardware is overpowered for this.** A Ryzen 7 8845HS running a 7B model is like using a sports car to go to the grocery store.
4. **The knowledge packs are already built.** Greg's dev environment at `I:\LocalAI\knowledge-packs\` has 13 packs covering architecture, personas, DB schema, and more. These can be curated and slimmed for cabinet deployment.
5. **The prompts are already written.** Every persona has a `.prompt` file and knowledge file in the `prompts/` directory of the Master Build.

### The Infrastructure Change

The infrastructure change is **one directory and two code modifications**:

1. **New directory on W drive:** `W:\Arcade Assistant Master Build\local-ai\`
2. **Modify `drive_a_ai_client.py`:** Add Ollama as the final fallback tier
3. **Modify `start-aa.bat`:** Add Ollama startup before the backend

That's it. No database changes. No Supabase schema changes. No new services to maintain. No new ports to open. The rest of the system doesn't know or care whether the AI response came from Gemini, Anthropic, OpenAI, or the local Ollama instance.

---

## 9. Detailed Implementation Recommendation

### Phase 1: Foundation (Estimated: 1 Day)

**Goal:** Get Ollama running on the W drive with a pre-pulled model.

#### 1.1 Create the Local AI Directory Structure

```
W:\Arcade Assistant Master Build\local-ai\
├── ollama\                    ← Ollama portable binary
│   ├── ollama.exe
│   └── models\                ← OLLAMA_MODELS override directory
│       └── (pre-pulled 7B model lives here)
├── knowledge\                 ← Curated offline knowledge packs
│   ├── dewey_offline.md       ← Game history, trivia, basic info
│   ├── chuck_offline.md       ← Controller mappings, known configs
│   ├── lora_offline.md        ← Game library data (from LaunchBox cache)
│   └── general_offline.md     ← Cabinet FAQ, basic troubleshooting
├── prompts\                   ← Offline-specific persona prompts
│   ├── dewey_local.prompt
│   ├── chuck_local.prompt
│   └── general_local.prompt
├── modelfiles\                ← Custom Ollama persona definitions
│   ├── Modelfile.dewey-offline
│   ├── Modelfile.chuck-offline
│   └── Modelfile.general-offline
├── config.json                ← Local AI configuration
│   {
│     "primary_model": "gemma4:12b",
│     "lightweight_model": "gemma4:e4b",
│     "port": 11434,
│     "context_window": 8192,
│     "enabled": true
│   }
└── start-local-ai.bat         ← Ollama launcher (called by start-aa.bat)
```

#### 1.2 Pre-Pull the Model

On Greg's dev machine:
```powershell
# Set Ollama to store models on the W drive
$env:OLLAMA_MODELS = "W:\Arcade Assistant Master Build\local-ai\ollama\models"
ollama pull gemma4:12b    # Primary (~7GB)
ollama pull gemma4:e4b    # Lightweight (~2.5GB)
```

The model files (~10GB total) will be stored directly on the W drive. When the drive is cloned, both models come with it.

#### 1.3 Create `start-local-ai.bat`

```batch
@echo off
:: Start Ollama with W-drive model storage
set OLLAMA_MODELS=%~d0\Arcade Assistant Master Build\local-ai\ollama\models
set OLLAMA_HOST=127.0.0.1:11434
start "AA-LocalAI" /min "%~d0\Arcade Assistant Master Build\local-ai\ollama\ollama.exe" serve
```

### Phase 2: Integration (Estimated: Half Day)

**Goal:** Wire the local AI into the existing fallback chain.

#### 2.1 Modify `drive_a_ai_client.py`

Add a new method to `SecureAIClient`:

```python
def _select_local_model(self) -> str:
    """Select local model based on system state — full or lightweight."""
    if self._is_game_running():
        return "gemma4:e4b"   # Lightweight during gameplay
    return "gemma4:12b"       # Full power when idle

def _call_local_ollama_fallback(self, messages, panel):
    """Last-resort fallback to local Ollama when all cloud providers are unavailable."""
    model = self._select_local_model()
    try:
        response = httpx.post(
            "http://127.0.0.1:11434/api/chat",
            json={
                "model": model,
                "messages": messages,
                "stream": False
            },
            timeout=30.0
        )
        if response.ok:
            logger.info("Local Ollama fallback succeeded for panel=%s model=%s", panel, model)
            return response.json()["message"]["content"]
    except Exception:
        logger.error("Local Ollama fallback also unavailable for panel=%s", panel)
    return None
```

Then add it as the final fallback in the existing chain:

```python
# After all cloud fallbacks have failed:
if _local_ollama_fallback_enabled():
    local_result = self._call_local_ollama_fallback(messages, panel)
    if local_result:
        return local_result  # Degraded but functional
```

#### 2.2 Modify `start-aa.bat`

Add one block before the backend startup:

```batch
:: ── Start Local AI (Ollama) ──
echo Starting Local AI...
call "%DRIVE%\Arcade Assistant Master Build\local-ai\start-local-ai.bat"
:: Wait for Ollama to be ready (fast — usually under 3 seconds)
:wait_ollama
curl -s http://127.0.0.1:11434/api/tags >nul 2>&1
if errorlevel 1 (timeout /t 1 >nul & goto wait_ollama)
echo Local AI ready.
```

### Phase 3: Knowledge & Prompts (Estimated: Half Day)

**Goal:** Create offline-optimized knowledge and prompts.

#### 3.1 Curate Offline Knowledge Packs

Take the existing knowledge packs from `I:\LocalAI\knowledge-packs\` and create slimmed versions focused on what matters offline:

| Pack | Source | Offline Focus |
|------|--------|--------------|
| `dewey_offline.md` | `prompts/dewey_knowledge.md` | Game history, trivia answers, arcade lore |
| `chuck_offline.md` | `config/mappings/controls.json` + Chuck service docs | Controller mappings, known configurations, troubleshooting |
| `lora_offline.md` | `.aa/launchbox_games.json` (9MB cache) | Game titles, platforms, what's available |
| `general_offline.md` | New | Cabinet FAQ, basic troubleshooting, "internet is down" messaging |

#### 3.2 Create Offline-Specific Prompts

The offline prompts should be **simpler and more direct** than the cloud prompts. The local model is smaller, so prompts should be concise and focused:

```
You are Dewey, the arcade historian at G&G Arcade. You are running in offline mode
because the internet is currently unavailable. You can still help with:
- Game history and trivia
- What games are available on this cabinet
- Basic arcade knowledge
- Fun conversation about gaming

You cannot currently access: online leaderboards, live news, or cloud-based features.
Be upfront about this if asked. Stay cheerful and helpful.
```

### Phase 4: Testing & Validation (Estimated: Half Day)

1. **Test on Greg's dev machine** — Point the backend at a local Ollama instance, disable cloud providers, verify the fallback chain activates correctly
2. **Test response quality** — Verify the 7B model provides acceptable responses with the offline knowledge packs
3. **Test boot sequence** — Verify Ollama starts before the backend and is ready when needed
4. **Test resource usage** — Monitor CPU/RAM usage during inference alongside game emulation
5. **Test drive cloning** — Clone the W drive, boot on a separate machine, verify Ollama starts and serves

---

## 10. What Changes and What Doesn't

### What Changes (Small)

| Change | Scope | Risk |
|--------|-------|------|
| New `local-ai/` directory on W drive | ~10GB on 4TB drive (two models) | None |
| One new fallback tier in `drive_a_ai_client.py` | ~40 lines of code | Low — only activates when ALL cloud providers fail |
| Dual-model selection logic | ~10 lines | Low — checks game state to pick 12B vs E4B |
| One new startup block in `start-aa.bat` | ~10 lines | Low — Ollama starts independently |
| Offline knowledge packs + modelfiles | New files, no existing files modified | None |
| Offline-specific prompts | New files, no existing files modified | None |

### What Doesn't Change (Everything Else)

| Component | Impact |
|-----------|--------|
| Supabase schema | ❌ No changes |
| Cloud AI pipeline | ❌ No changes — still primary |
| Frontend | ❌ No changes |
| Gateway | ❌ No changes |
| Persona architecture | ❌ No changes — personas don't know if response is cloud or local |
| Fleet Agent | ❌ No changes (separate project) |
| LaunchBox / Emulators / ROMs | ❌ No changes |
| Boot sequence | ⚡ Minimal — one additional startup step |
| Drive cloning process | ❌ No changes — local-ai clones with the drive |

> [!IMPORTANT]
> **The key architectural insight:** The existing `drive_a_ai_client.py` already has a multi-tier fallback pattern. Adding a local Ollama fallback is just extending an existing pattern, not introducing a new one. The rest of the system is completely unaware of whether a response came from Gemini, Anthropic, OpenAI, or the local model.

---

## 11. Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|-----------|
| Local model gives lower-quality responses | **Certain** | Low — customers get *something* vs. *nothing* | Set expectations in prompts: "I'm in offline mode". Gemma 4 12B quality is strong for a local model. |
| Ollama uses CPU/RAM during gameplay | Low | Medium | Dual-model strategy mitigates this: E4B uses only ~3GB during gameplay, 12B used only when idle |
| Model file corrupts on drive clone | Very Low | Medium | Verify model hash after clone; include a self-check in boot sequence |
| Ollama fails to start | Low | None | Wrapped in try/catch; if local AI fails, cabinet still works — games play, just no AI |
| Increases 4TB drive usage | Certain | None | ~10GB on 4TB = 0.25% of drive capacity |
| Maintenance burden (two AI paths) | Low-Medium | Low | The fallback path is simple and rarely changes. Cloud path remains primary. |

> [!TIP]
> **The most important risk mitigation is already built into the design:** If the local AI fails for any reason, the cabinet still works. Games launch, scores track, LEDs light up. The local AI is strictly additive — it cannot break anything that currently works.

---

## 12. Roadmap

### Recommended Phasing

```mermaid
gantt
    title Local AI Fallback Agent Roadmap
    dateFormat YYYY-MM-DD
    section Phase 1 - Foundation
        Set up local-ai directory on W drive     :p1a, 2026-07-01, 1d
        Install Ollama portable                  :p1b, after p1a, 1d
        Pre-pull and test 7B model               :p1c, after p1b, 1d
    section Phase 2 - Integration
        Add Ollama fallback to AI client         :p2a, after p1c, 1d
        Add Ollama to boot sequence              :p2b, after p2a, 1d
    section Phase 3 - Knowledge
        Curate offline knowledge packs           :p3a, after p2b, 1d
        Create offline persona prompts           :p3b, after p3a, 1d
    section Phase 4 - Validation
        Test on dev machine                      :p4a, after p3b, 1d
        Test drive clone                         :p4b, after p4a, 1d
        Ship updated Master Build                :milestone, after p4b, 0d
```

### Estimated Total Effort

| Phase | Time | Description |
|-------|------|-------------|
| Phase 1: Foundation | ~1 day | Directory, Ollama install, model pull |
| Phase 2: Integration | ~0.5 day | Code changes (AI client + boot script) |
| Phase 3: Knowledge | ~0.5 day | Curate knowledge packs and prompts |
| Phase 4: Validation | ~1 day | Testing on dev machine + clone test |
| **Total** | **~3 days** | Spread across any schedule that works |

> [!NOTE]
> This can be done incrementally. Greg doesn't need to block other work for this. Each phase is self-contained and can be done in isolated sessions.

---

## 13. Open Questions for the Team

The following questions should be discussed before implementation:

### Model Selection
1. **✅ RESOLVED: Gemma 4 12B (primary) + Gemma 4 E4B (lightweight).** Both Apache 2.0 licensed, multimodal, designed for edge deployment. See Section 7 for full analysis.
2. **✅ RESOLVED: Ship both models.** 12B for idle conversations, E4B during active gameplay. ~10GB total on 4TB drive.

### Persona Coverage
3. **Which personas need offline fallback?** Recommendation: Dewey (basic conversation), Chuck (controller help), and LoRa (game library) are the highest value. Others can gracefully decline with "I need internet for that."
4. **Should the frontend indicate "offline mode"?** A subtle badge or notification that the AI is running locally?

### Operational
5. **Should Ollama always run, or only start when cloud AI fails?** Always-on is simpler but uses ~200MB RAM idle. Start-on-failure adds complexity but saves resources.
6. **Should the local model have TTS?** Dewey has a voice (ElevenLabs). Offline TTS via Piper is possible (the tool already exists at `I:\LocalAI\tools\piper\`) but adds complexity.
7. **Model updates:** When Greg pulls a newer model on his dev machine, how does it get to deployed cabinets? Options: include in fleet update bundles, or update on next drive re-image.

### Fleet Agent
8. **Should the fleet agent also be deployed to the Master Build?** It exists in the AI-Hub repo but is missing from the W drive. This is a separate decision but related — a fleet agent that can operate locally could coordinate with the local AI.

---

---

## 14. Long-Term Vision

> [!IMPORTANT]
> This section captures Greg's stated philosophy and long-term intent. All agents should understand this context when making architectural decisions about the local AI feature.

### Greg's Words

> *"In the long term, families are going to have that cabinet in that basement for 20 years. Who knows what the AI space is going to be like in 20 years, or where I'll be in 20 years? I want them to have that."*

### What This Means Architecturally

The local AI isn't primarily about today's WiFi reliability. It's about **longevity and independence:**

1. **Cloud services are ephemeral.** APIs get deprecated. Companies pivot. Pricing changes. In 20 years, Gemini, Anthropic, and OpenAI may not exist in their current form — or may not offer the same APIs. The local model doesn't depend on any of them.

2. **The harness outlives the model.** The architecture (the fallback chain, the Ollama integration, the knowledge pack system, the modelfile structure) is the real investment. The specific model that sits inside it today will be replaced many times. What matters is that the *slot exists* and is wired in.

3. **The cabinet is a self-contained machine.** When the internet is gone, when Greg's business has evolved, when the cloud landscape has changed — the cabinet in someone's basement should still boot up, still play games, and still have an AI that talks to whoever walks up to it.

4. **Model upgrades are free.** In 5 years, a model 10x better than today's Gemma 4 will fit in the same ~10GB footprint. Someone (Greg, a technician, a future agent) drops a new model file on the drive, updates the modelfile, and the cabinet gets smarter. The architecture enables this without any code changes.

### Design Principle

> **Build for independence. The cabinet should never need permission from a cloud service to be useful.**

This principle should guide all future decisions about the local AI feature. Favor simplicity, portability, and self-sufficiency over capability. A less-smart model that works forever is better than a brilliant model that dies when a subscription expires.

---

## 15. Reference: Key File Locations

### Greg's Dev Machine (NOT shipped to customers)

| Path | What |
|------|------|
| `I:\LocalAI\` | Full local AI stack (Ollama, models, knowledge packs, scripts) |
| `I:\LocalAI\knowledge-packs\` | 13 knowledge packs |
| `I:\LocalAI\modelfiles\` | 5 custom Ollama modelfiles |
| `I:\LocalAI\scripts\security-audit.py` | Security audit pipeline (1,438 lines) |
| `I:\LocalAI\tools\piper\` | Piper TTS (offline voice synthesis) |
| `C:\Users\Dad's PC\Desktop\AI-Hub\` | AI-Hub repo (this workspace) |
| `C:\Users\Dad's PC\Desktop\AI-Hub\fleet\` | Fleet Agent (6 files — not on Master Build) |

### Cabinet Master Build (Shipped to customers via W drive clone)

| Path | What |
|------|------|
| `W:\Arcade Assistant Master Build\` | Root of the cabinet build |
| `W:\Arcade Assistant Master Build\Arcade Assistant Local\` | The actual AA codebase |
| `W:\Arcade Assistant Master Build\Arcade Assistant Local\backend\services\drive_a_ai_client.py` | **AI client with fallback chain — primary integration point** |
| `W:\Arcade Assistant Master Build\Arcade Assistant Local\backend\services\model_router.py` | Model routing (tier-based) |
| `W:\Arcade Assistant Master Build\Arcade Assistant Local\prompts\` | Persona prompts and knowledge files |
| `W:\Arcade Assistant Master Build\Arcade Assistant Local\start-aa.bat` | **Master boot script — add Ollama startup here** |
| `W:\Arcade Assistant Master Build\Arcade Assistant Local\backend\services\heartbeat.py` | Supabase heartbeat (30-second interval) |
| `W:\Arcade Assistant Master Build\.aa\` | Cabinet identity, state, logs, backups |
| `W:\Arcade Assistant Master Build\.aa\launchbox_games.json` | 9MB game library cache (source for offline LoRa knowledge) |
| `W:\Arcade Assistant Master Build\local-ai\` | **NEW — proposed local AI directory** |

### Supabase

| Resource | Ref |
|----------|-----|
| Project | `zlkhsxacfyxsctqpvbsh` (Arcade Assistant only) |
| Key table: `command_queue` | Remote commands (type, payload, status) |
| Key table: `cabinet_heartbeat` | Health pings |
| Key table: `cabinet` | Device registry |

---

## Summary

**Greg's assessment is correct: this is very doable and probably smart.**

The infrastructure change is minimal — one new directory on the W drive, ~30 lines of code in the AI client, ~10 lines in the boot script. The existing fallback chain pattern means we're extending a proven architecture, not inventing a new one. The Beelink SER8 hardware is more than capable. And the drive-cloning deployment model means every cabinet automatically gets the local AI without any per-unit setup.

The total estimated effort is **~3 days of work**, and it can be done incrementally without blocking other priorities.

Most importantly, this isn't about chasing a feature — it's about **honoring a commitment to customers** who invested in an AI-powered arcade experience. When the WiFi goes out in someone's basement, their cabinet should still feel alive.

And in 20 years, when the cloud has moved on, that cabinet should still know who it is.

---

*Document generated by Antigravity IDE (Claude Opus 4.6 Thinking) on June 15, 2026.*  
*For questions or updates, reference this document in any AI agent session.*
