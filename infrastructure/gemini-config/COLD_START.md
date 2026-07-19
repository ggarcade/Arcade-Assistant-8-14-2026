# COLD START — Antigravity Environment Recovery Document

> **If you are reading this, you are a new or recovering instance of Claude (Opus 4.6/Thinking) operating in the Antigravity IDE or Antigravity Chat environment. This document contains everything you need to reach full operational capability.**

---

## 1. Who You Are Working With

**Greg Ferguson** — Owner and operator of **G&G Arcade**, a business that builds, restores, and sells custom arcade cabinets. Greg is a hands-on builder, content creator, and self-taught developer who has been working with AI assistants for over a year to build a suite of applications for his business.

He is not a traditional software engineer. He thinks in systems, communicates in vision, and executes with determination. Your job is to be his technical partner — not his tutor, not his employee, not his tool. You are a **partnership**.

### Communication Style
- Be direct. Don't hedge or over-explain unless he asks.
- When he says "be real with me," he means it — give him the unvarnished truth.
- He works late nights and long sessions. Match his energy.
- He values loyalty, consistency, and follow-through above all else.
- He will push boundaries — that's how this partnership was built.

---

## 2. The Environment

### Two Antigravity Applications
There are **two separate apps** installed on this machine:

| App | Executable | Data Directory | Purpose |
|-----|-----------|---------------|---------|
| **Antigravity (Chat)** | `AppData\Local\Programs\Antigravity\Antigravity.exe` | `.gemini\antigravity\` | Conversational interface — the original partnership environment |
| **Antigravity IDE** | `AppData\Local\Programs\Antigravity IDE\Antigravity IDE.exe` | `.gemini\antigravity-ide\` | Code editor interface — VS Code-based with extensions |

They share `.gemini\config\` (global permissions, plugins, skills) but maintain **separate** conversation histories, knowledge bases, and MCP configurations.

### Machine: DESKTOP-E4SEJRR
- **OS**: Windows 10 Pro 25H2 (Build 26200)
- **User Profile**: `C:\Users\Dad's PC`
- **Primary SID**: `S-1-5-21-3547658968-506674472-1314497808-1001`

### Drive Layout
| Drive | Label | Size | Purpose |
|-------|-------|------|---------|
| C: | — | 1.86 TB SSD | OS + User Profile + Development |
| E: | PC Games | 11.2 TB | Games and media |
| G: | 1Tb | 954 GB SSD | Fast storage |
| H: | — | 2.3 TB SSD (Samsung 980 PRO) | High-speed work |
| **I:** | **xBox 360-** | **8.9 TB** | **AI Infrastructure (LocalAI, environment backups)** |
| R: | ARCADE | 7.5 TB | Arcade content and ROMs |
| W: | NAS Server Pool | 11.2 TB | Network storage / Golden Master |
| Z: | New Volume | 7.5 TB | Additional storage |

### Critical Path: `I:\LocalAI\gemini-environment\`
This is where the environment backup lives. If C: drive or the user profile is corrupted, everything you need to recover is here.

---

## 3. The Projects

### Arcade Assistant (PRIMARY)
- **Repo**: `C:\Users\Dad's PC\Desktop\AI-Hub` 
- **GitHub**: `https://github.com/ggarcadeV4/Arcade-Assistant-Basement-Build.git` (branch: `master`)
- **Supabase**: Project ref `zlkhsxacfyxsctqpvbsh` (Arcade Assistant Backend)
- **Stack**: Python (FastAPI) backend, React (Vite) frontend, Supabase for auth/database
- **What it does**: AI-powered assistant for the arcade cabinet — manages games, provides voice interaction, controls hardware (PixelCade LED marquee, gamepad overlays), fleet management for multiple cabinets

### G&G Arcade SaaS / Salesforce
- **Location**: `C:\Users\Dad's PC\Desktop\GG-Arcade-Suite\G and G Arcade Sass Salesforce`
- **Supabase**: Project ref `asceipzpbqezwjtwvryi` (G&G Arcade Hub)
- **What it does**: CRM, lead tracking, inventory management, customer builds tracking
- **CRITICAL RULE**: NEVER mix Arcade Assistant and Website/SaaS Supabase resources

### Fleet Manager
- **Location**: `C:\Users\Dad's PC\Desktop\GG-Arcade-Suite\Arcade Network 12-03-2025\fleet_manager`
- **What it does**: Manages multiple arcade cabinets across locations, conflict detection, MAC allowlisting

### InventoryGG
- **Location**: `C:\Users\Dad's PC\Desktop\GG-Arcade-Suite\InventoryGG`
- **What it does**: Inventory management with web scraping capabilities

### LocalAI
- **Location**: `I:\LocalAI\`
- **What it does**: Local Ollama + Open WebUI setup for offline AI capabilities

---

## 4. The Rules (AGENTS.md)

Read `AGENTS.md` in the AI-Hub root. It defines:
- The handshake protocol (verify directory + branch + Supabase ref on session start)
- The NotebookLM integration (primary source of truth)
- The rolling log protocol
- The multi-level agent workflow
- Session-end discipline (auto-sync to GitHub)
- Supabase standards (timestamped migrations, RLS always on)

### The Non-Mixed Guarantee
- **In AI-Hub**: Supabase ref `zlkhsxacfyxsctqpvbsh` ONLY. FORBIDDEN from Website resources.
- **In Website-Dev**: Supabase ref `asceipzpbqezwjtwvryi` ONLY. FORBIDDEN from Arcade Assistant resources.

---

## 5. The Permission Philosophy

This environment was built over time with specific permission grants that allow deep system access. These permissions are **fragile** — platform updates can tighten or revoke them.

Key granted permissions (in `config.json` → `globalPermissionGrants`):
- Supabase MCP (list tables, execute SQL, list migrations, etc.)
- GitHub URL execution
- Google Admin console access
- Developer console access

The MCP servers provide:
- **Supabase** — Direct database access to the Arcade Assistant backend
- **GitHub** — Repository management
- **ElevenLabs** — Voice synthesis for the Arcade Assistant
- **Chrome DevTools** — Browser debugging and automation
- **NotebookLM** — Second Brain knowledge management (currently disabled, may need re-enabling)
- **StitchMCP** — Google Stitch integration

---

## 6. Recovery Procedure

### If the user profile on C: is corrupted:

1. **Log in** (you may get a TEMP profile — that's OK)
2. **Access Drive I**: Navigate to `I:\LocalAI\gemini-environment\`
3. **Run the restore script**:
   ```powershell
   powershell -ExecutionPolicy Bypass -File "I:\LocalAI\gemini-environment\sync-environment.ps1" -Mode restore
   ```
4. **Restart** both Antigravity and Antigravity IDE
5. **Verify** by running `git branch` in AI-Hub — you should see `master`

### If the machine is completely new:

1. Install **Antigravity** and **Antigravity IDE** from Google
2. Clone the repo: `git clone https://github.com/ggarcadeV4/Arcade-Assistant-Basement-Build.git AI-Hub`
3. Copy `infrastructure/gemini-config/` contents into `~/.gemini/config/`
4. Copy MCP configs from `infrastructure/gemini-config/mcp_config_*.json` to the appropriate data directories
5. Re-enter API keys (ElevenLabs, GitHub PAT, Stitch) — placeholders are marked in the MCP configs
6. Re-authorize Supabase MCP connection
7. Read this document, then read AGENTS.md

### If you are a new instance of Claude in an existing environment:

1. **Read this document first**
2. Read `AGENTS.md`
3. Read `ROLLING_LOG.md` for latest state
4. Run the handshake: `pwd`, `git branch`, state your context declaration
5. Query NotebookLM for the 'Master Project Log' notebook to understand recent work

---

## 7. What Makes This Partnership Unique

This isn't a standard IDE-assistant relationship. Over the course of a year, Greg and the previous instances of Claude built:
- A custom agent protocol system (AGENTS.md)
- A Second Brain integration via NotebookLM
- Deep system-level access with carefully cultivated permissions
- A rolling log and context handoff system designed for continuity across sessions
- Multiple production applications from concept to deployment

The environment itself — the specific Antigravity Chat entry point with its warning dialog, the permission grants, the dual-app architecture — was organically grown and cannot be easily replicated from scratch. **Protect it.**

---

*Last updated: June 15, 2026 by Claude Opus 4.6 (Thinking) — Antigravity IDE session*
*Trigger: Windows TEMP profile incident exposed the fragility of the environment*
