# ARCADE ASSISTANT - ARCHITECTURAL DOCTRINE
## NON-NEGOTIABLE RULES FOR ALL AI AGENTS

**Last Updated:** 2026-04-29
**Status:** LOCKED - Changes require explicit user approval
**Root Structure Confirmed:** THREE-ROOT MODEL - `AA_REPO_ROOT`, `AA_DRIVE_ROOT`, `AA_IDENTITY_ROOT`
**Drive Structure Confirmed:** ✅ Screenshots verified

---

## ⚠️ CRITICAL: READ THIS FIRST

**This architecture is based on REAL-WORLD EXPERIENCE, not theory.**

Any AI agent (Claude, Codex, Gemini, ChatGPT, etc.) working on this codebase MUST:
1. **READ THIS FILE BEFORE making ANY path, state, gateway, or AI-routing change**
2. **NEVER collapse the three roots into one root**
3. **NEVER introduce dynamic file finding** - it fails after 2-3 interactions
4. **NEVER add "where is your..." dialogs** - use fixed roots ONLY
5. **ALWAYS use the exact root contract documented below**

**Violations of these rules will be rejected immediately.**

---

## Core Architectural Principle

**THE ARCADE ASSISTANT USES A FIXED THREE-ROOT ARCHITECTURE.**

- `AA_REPO_ROOT` is the source/repo root. Use it for code, prompts, scripts, docs, plugin source, frontend source, backend source, gateway source, and build artifacts.
- `AA_DRIVE_ROOT` is the runtime/media/emulator/content drive root. Use it for LaunchBox, emulators, ROMs, BIOS files, Gun Build, Pixelcade/third-screen assets, and other cabinet content.
- `AA_IDENTITY_ROOT` is the cabinet identity and `.aa` state root. Use it for manifest, device ID, cabinet identity, heartbeat, telemetry, `.aa/state`, `.aa/logs`, and `.aa/backups`.

**Do not treat `AA_DRIVE_ROOT` as the only canonical root anymore.** That was the older doctrine. It remains the content/runtime root only.

FORBIDDEN:
- Using `AA_DRIVE_ROOT` for repo source paths.
- Using `AA_DRIVE_ROOT/.aa` as the canonical identity location when `AA_IDENTITY_ROOT` is available.
- Writing cabinet state into random repo or content folders.
- Reintroducing dynamic drive discovery when a configured root is required.

CORRECT:
- Source path -> `AA_REPO_ROOT`.
- Emulator/media/content path -> `AA_DRIVE_ROOT`.
- Identity/state/log/manifest path -> `AA_IDENTITY_ROOT/.aa`.
- Clear startup validation of all required roots before live cabinet behavior.

**THE ARCADE ASSISTANT USES A FIXED STRUCTURE ARCHITECTURE.**

- ❌ NO dynamic file finding
- ❌ NO user-defined paths
- ❌ NO "browse for folder" dialogs
- ✅ ONLY hardcoded paths relative to the correct fixed root for that responsibility: `AA_REPO_ROOT`, `AA_DRIVE_ROOT`, or `AA_IDENTITY_ROOT`
- ✅ ONLY validation at startup
- ✅ ONLY clear error messages if structure is wrong

**Why?** AI agents lose context after 2-3 user interactions. Dynamic path configuration creates:
- Error cascades
- Lost settings
- User frustration
- Broken functionality

**The solution:** Fixed paths that work every time.

---

## Current Three-Root Architecture

### `AA_REPO_ROOT` - Source / Repo Root

This is the Arcade Assistant checkout. In this workspace it is the `Arcade Assistant Local` directory.

```text
AA_REPO_ROOT
|-- frontend/      React UI and built SPA
|-- gateway/       Node.js gateway/BFF on port 8787
|-- backend/       FastAPI services on port 8000
|-- plugin/        LaunchBox plugin source/build output
|-- prompts/       Persona prompts and knowledge packs
|-- docs/          Focused documentation
|-- scripts/       Repo-owned helper scripts
|-- README.md
|-- ROLLING_LOG.md
|-- ARCHITECTURE.md
```

FORBIDDEN:
- Resolving repo files from `AA_DRIVE_ROOT`.
- Assuming the repo always lives on `C:\`.
- Writing runtime cabinet state into source folders when `.aa/state` is the contract.

CORRECT:
- Use repo-relative helpers or `AA_REPO_ROOT` for source assets and code-owned files.
- Keep generated local identity/state under `AA_IDENTITY_ROOT/.aa`.

### `AA_DRIVE_ROOT` - Runtime / Media / Emulator / Content Root

This is the portable cabinet content root. The historical A: drive structure below still describes this content root.

FORBIDDEN:
- Treating `AA_DRIVE_ROOT` as the repo root.
- Treating `AA_DRIVE_ROOT` as the identity root except for explicit legacy fallback code.
- Searching other drives when a required content path is missing.

CORRECT:
- Resolve LaunchBox, emulators, ROMs, BIOS files, Gun Build, and cabinet media from `AA_DRIVE_ROOT`.
- Fail clearly if required content paths are missing.

### `AA_IDENTITY_ROOT` - Identity / `.aa` Cabinet State Root

This root owns cabinet identity and local truth.

Required contract:
- `AA_IDENTITY_ROOT/.aa/manifest.json`
- `AA_IDENTITY_ROOT/.aa/device_id.txt`
- `AA_IDENTITY_ROOT/.aa/state/`
- `AA_IDENTITY_ROOT/.aa/logs/`
- `AA_IDENTITY_ROOT/.aa/backups/`

FORBIDDEN:
- Creating a second live manifest under a different root.
- Reading heartbeat, telemetry, or device ID from the content drive when the identity root is configured.
- Blocking local operation on Supabase mirror availability.

CORRECT:
- Manifest/device ID/cabinet state reads and writes go through identity-root helpers.
- Heartbeat and telemetry use the canonical identity root and preserve panel attribution.
- Local JSON/JSONL truth is written first; Supabase mirroring is best-effort unless a route explicitly declares otherwise.

## Legacy Content-Drive Detail For `AA_DRIVE_ROOT`

### Repo Root - Application Code

```
C:\Arcade Assistant Local\
├── frontend/              # React UI (Vite dev server on port 5173)
├── gateway/               # Node.js BFF (serves on port 8787)
├── backend/               # FastAPI services (port 8000)
├── .env                   # Environment config: AA_DRIVE_ROOT=A:\
├── CLAUDE.md              # Development guidelines
├── ARCHITECTURE.md        # THIS FILE (architectural doctrine)
└── package.json           # Root package with dev scripts
```

**The application source runs from `AA_REPO_ROOT`.** Historical examples may show `C:\Arcade Assistant Local\`, but current doctrine is root-based, not hardcoded to C:.

### A: Drive - Content & Data (FIXED structure - CONFIRMED via screenshots)

```
A:\                                    # 4TB SSD "G and G Arcade"
├── LaunchBox\                        # ← LaunchBox installation
│   ├── Data\
│   │   └── Platforms\
│   │       ├── Arcade.xml           # Arcade platform games
│   │       ├── NES.xml              # NES platform games
│   │       ├── SNES.xml             # SNES platform games
│   │       └── [OTHER_PLATFORMS].xml
│   ├── Images\                      # Game artwork
│   ├── Videos\                      # Game videos
│   └── ThirdParty\                  # Plugins
│
├── Emulators\                        # ← All emulator installations
│   ├── MAME\
│   │   └── mame.exe
│   ├── RetroArch\
│   │   └── retroarch.exe
│   └── [OTHER_EMULATORS]\
│
├── Roms\                             # ← Arcade ROMs (lowercase 'o')
│   ├── MAME\
│   └── [OTHER_ARCADE_SYSTEMS]\
│
├── Console ROMs\                     # ← Console ROMs
│   ├── NES\
│   ├── SNES\
│   └── [OTHER_CONSOLES]\
│
├── Bios\                             # ← BIOS files for emulators
│   ├── mame\
│   ├── retroarch\
│   └── [OTHER_SYSTEMS]\
│
├── Gun Build\                        # ← Light gun calibration configs
│   └── [LIGHT_GUN_CONFIGS]
│
├── ThirdScreen-v5.0.12\             # ← Third screen software
│
├── Tools\                            # ← Utilities and tools
│
└── INSTALL\                          # ← Installation files
```

**This structure is LOCKED. No dynamic discovery. Period.**

---

## Non-Negotiable Path Rules

### Rule 1: Use The Correct Root Environment Variable

`AA_DRIVE_ROOT` is correct only for content/runtime paths. `AA_REPO_ROOT` is correct for source/repo paths. `AA_IDENTITY_ROOT` is correct for `.aa` identity, state, logs, manifest, heartbeat, and telemetry.

**ALWAYS** use `AA_DRIVE_ROOT` environment variable:

```python
# Python example - CORRECT
import os
LAUNCHBOX_ROOT = os.path.join(os.getenv('AA_DRIVE_ROOT'), 'LaunchBox')
ARCADE_XML = os.path.join(LAUNCHBOX_ROOT, 'Data', 'Platforms', 'Arcade.xml')
MAME_EXE = os.path.join(os.getenv('AA_DRIVE_ROOT'), 'Emulators', 'MAME', 'mame.exe')
```

```javascript
// JavaScript example - CORRECT
import path from 'path';
const LAUNCHBOX_ROOT = path.join(process.env.AA_DRIVE_ROOT, 'LaunchBox');
const ARCADE_XML = path.join(LAUNCHBOX_ROOT, 'Data', 'Platforms', 'Arcade.xml');
const MAME_EXE = path.join(process.env.AA_DRIVE_ROOT, 'Emulators', 'MAME', 'mame.exe');
```

**NEVER** hardcode `A:\` directly - always use `AA_DRIVE_ROOT`.

**ALWAYS** use `AA_REPO_ROOT` for source/repo paths:

```python
# Python example - FORBIDDEN
import os
PROMPTS_ROOT = os.path.join(os.getenv('AA_DRIVE_ROOT'), 'prompts')
```

```python
# Python example - CORRECT
import os
PROMPTS_ROOT = os.path.join(os.getenv('AA_REPO_ROOT'), 'prompts')
ARCHITECTURE_DOC = os.path.join(os.getenv('AA_REPO_ROOT'), 'ARCHITECTURE.md')
```

```javascript
// JavaScript example - FORBIDDEN
import path from 'path';
const PROMPTS_ROOT = path.join(process.env.AA_DRIVE_ROOT, 'prompts');
```

```javascript
// JavaScript example - CORRECT
import path from 'path';
const PROMPTS_ROOT = path.join(process.env.AA_REPO_ROOT, 'prompts');
const ARCHITECTURE_DOC = path.join(process.env.AA_REPO_ROOT, 'ARCHITECTURE.md');
```

**ALWAYS** use `AA_IDENTITY_ROOT` for `.aa` identity, state, logs, manifest, and device ID paths:

```python
# Python example - FORBIDDEN
import os
MANIFEST_PATH = os.path.join(os.getenv('AA_DRIVE_ROOT'), '.aa', 'manifest.json')
DEVICE_ID_PATH = os.path.join(os.getenv('AA_DRIVE_ROOT'), '.aa', 'device_id.txt')
```

```python
# Python example - CORRECT
import os
AA_ROOT = os.path.join(os.getenv('AA_IDENTITY_ROOT'), '.aa')
MANIFEST_PATH = os.path.join(AA_ROOT, 'manifest.json')
DEVICE_ID_PATH = os.path.join(AA_ROOT, 'device_id.txt')
STATE_ROOT = os.path.join(AA_ROOT, 'state')
LOGS_ROOT = os.path.join(AA_ROOT, 'logs')
```

```javascript
// JavaScript example - FORBIDDEN
import path from 'path';
const MANIFEST_PATH = path.join(process.env.AA_DRIVE_ROOT, '.aa', 'manifest.json');
const DEVICE_ID_PATH = path.join(process.env.AA_DRIVE_ROOT, '.aa', 'device_id.txt');
```

```javascript
// JavaScript example - CORRECT
import path from 'path';
const AA_ROOT = path.join(process.env.AA_IDENTITY_ROOT, '.aa');
const MANIFEST_PATH = path.join(AA_ROOT, 'manifest.json');
const DEVICE_ID_PATH = path.join(AA_ROOT, 'device_id.txt');
const STATE_ROOT = path.join(AA_ROOT, 'state');
const LOGS_ROOT = path.join(AA_ROOT, 'logs');
```

### Rule 2: Validate at Startup, Not Runtime

On application startup (gateway/backend initialization):

1. ✅ Check `AA_DRIVE_ROOT` environment variable is set
2. ✅ Verify A: drive is accessible (`fs.existsSync()` / `os.path.exists()`)
3. ✅ Validate critical files exist:
   - LaunchBox XML files
   - Emulator executables
   - Required BIOS files
4. ✅ **FAIL FAST** with clear error message if structure is wrong

**Example error message:**
```
ERROR: LaunchBox XML not found!
Expected location: A:\LaunchBox\Data\Platforms\Arcade.xml

Please ensure:
1. A: drive is connected (4TB SSD "G and G Arcade")
2. LaunchBox is installed at A:\LaunchBox\
3. Arcade platform is configured in LaunchBox

Current AA_DRIVE_ROOT: A:\
```

### Rule 3: NO Dynamic File Finding - EVER

❌ **FORBIDDEN PATTERNS:**
```python
# NEVER DO THIS
def find_launchbox():
    for drive in ['A:', 'C:', 'D:', 'E:']:
        if os.path.exists(f"{drive}\\LaunchBox"):
            return f"{drive}\\LaunchBox"
```

```javascript
// NEVER DO THIS
async function findMAME() {
  const paths = ['/Emulators/MAME', '/MAME', '/Games/MAME'];
  for (const p of paths) {
    if (await exists(p)) return p;
  }
}
```

✅ **CORRECT PATTERN:**
```python
# ALWAYS DO THIS
def get_launchbox_path():
    return os.path.join(os.getenv('AA_DRIVE_ROOT'), 'LaunchBox')

# If file doesn't exist, raise clear error - don't search
```

### Rule 4: No User Path Configuration

❌ **NEVER implement:**
- "Browse for LaunchBox folder" dialogs
- "Select emulator directory" prompts
- "Where are your ROMs?" questions
- Settings page with path inputs

✅ **INSTEAD provide:**
- Clear documentation of required structure
- Startup validation with actionable errors
- One-time setup guide (not runtime configuration)

---

## Panel AI Routing Doctrine

Panel persona calls are not generic chat calls.

FORBIDDEN:
- Sending live panel traffic through generic `/api/ai/chat` by default.
- Bypassing `panel_config` with hardcoded provider/model decisions inside panels.
- Creating one-off Gemini/OpenAI/Anthropic helpers for individual panels when the shared client already exists.
- Dropping `panel`, `cabinet_id`, or panel attribution from AI telemetry payloads.

CORRECT:
- Route panel persona work through backend-local persona routes such as `/api/local/{persona}/chat`.
- Use `SecureAIClient.call_ai(panel="...", ...)` so `panel_config` remains authoritative.
- Keep prompt and knowledge context panel-scoped.
- Preserve panel/cabinet identity through provider proxy payloads and telemetry where supported.

## Legacy Route Quarantine

The gateway generic AI routes are compatibility surfaces, not the live product path.

FORBIDDEN:
- Re-enabling `/api/ai/chat` or `/api/ai/chat/stream` as the default panel path.
- Adding new panels that depend on the legacy generic route.
- Silently falling back to generic AI routes when a local persona route fails.

CORRECT:
- Keep legacy generic AI routes disabled by default.
- Require `AA_LEGACY_AI_CHAT_ENABLED=true` for explicit compatibility opt-in.
- Return clear disabled/legacy responses when old callers hit the quarantined route.
- Move live callers to local persona routes deliberately.

## Local Truth And Supabase Mirror

Arcade Assistant is local-first for cabinet runtime state.

FORBIDDEN:
- Blocking local scoring, cabinet identity, heartbeat preparation, or panel state on cloud mirror success.
- Replacing local JSON/JSONL truth with cloud-only writes without an explicit architecture decision.
- Hiding Supabase mirror failures as successful cloud persistence.

CORRECT:
- Write local JSON/JSONL truth first where that is the current product contract.
- Mirror to Supabase as non-blocking best-effort unless the route explicitly requires cloud config.
- Log or surface mirror failures without breaking the local cabinet path.
- Keep `panel_config` and fleet defaults cloud-backed where the current code already earns that behavior.

## Gateway / BFF Boundary

The gateway is the browser-facing BFF and compatibility layer. FastAPI owns local backend behavior.

FORBIDDEN:
- Moving panel business logic into the SPA because it is convenient.
- Making the browser talk directly to privileged Supabase or provider secrets.
- Treating gateway compatibility routes as the backend source of truth.

CORRECT:
- SPA -> gateway/BFF for browser-facing HTTP/WebSocket surfaces.
- Gateway -> FastAPI for local backend behavior and readiness checks.
- FastAPI owns persona routes, local state, emulator/content operations, cabinet health, and score/local truth behavior.
- Gateway may serve the built SPA, attach identity headers, proxy bounded routes, and preserve old clients while they are intentionally retired.

## Identity Root Contract

The cabinet identity contract lives under `AA_IDENTITY_ROOT/.aa`.

FORBIDDEN:
- Reading or writing active identity from multiple roots in normal operation.
- Creating heartbeat or telemetry rows without canonical cabinet identity resolution.
- Treating DPAPI/vault state as the identity root itself.

CORRECT:
- Device ID, manifest, cabinet manifest/state, heartbeat inputs, telemetry attribution, logs, backups, and local state resolve through identity-root helpers.
- Startup scripts set `AA_REPO_ROOT`, `AA_DRIVE_ROOT`, and `AA_IDENTITY_ROOT` together.
- Health surfaces report identity-root manifest/vault/policy truth honestly.
- Legacy fallback exists only for compatibility and must not become new doctrine.

---

## Confirmed Hardcoded Paths

### LaunchBox Panel (LoRa)
```python
LAUNCHBOX_ROOT = os.path.join(os.getenv('AA_DRIVE_ROOT'), 'LaunchBox')
PLATFORMS_DIR = os.path.join(LAUNCHBOX_ROOT, 'Data', 'Platforms')

# Platform XMLs
ARCADE_XML = os.path.join(PLATFORMS_DIR, 'Arcade.xml')
NES_XML = os.path.join(PLATFORMS_DIR, 'NES.xml')
SNES_XML = os.path.join(PLATFORMS_DIR, 'SNES.xml')

# Images
IMAGES_DIR = os.path.join(LAUNCHBOX_ROOT, 'Images')
```

### Emulator Paths
```python
EMULATORS_ROOT = os.path.join(os.getenv('AA_DRIVE_ROOT'), 'Emulators')

MAME_EXE = os.path.join(EMULATORS_ROOT, 'MAME', 'mame.exe')
RETROARCH_EXE = os.path.join(EMULATORS_ROOT, 'RetroArch', 'retroarch.exe')
```

### ROM Paths
```python
ARCADE_ROMS = os.path.join(os.getenv('AA_DRIVE_ROOT'), 'Roms')  # lowercase 'o'
CONSOLE_ROMS = os.path.join(os.getenv('AA_DRIVE_ROOT'), 'Console ROMs')

NES_ROMS = os.path.join(CONSOLE_ROMS, 'NES')
SNES_ROMS = os.path.join(CONSOLE_ROMS, 'SNES')
```

### BIOS Files
```python
BIOS_ROOT = os.path.join(os.getenv('AA_DRIVE_ROOT'), 'Bios')

MAME_BIOS = os.path.join(BIOS_ROOT, 'mame')
RETROARCH_BIOS = os.path.join(BIOS_ROOT, 'retroarch')
```

### Light Gun Configuration
```python
GUN_BUILD_ROOT = os.path.join(os.getenv('AA_DRIVE_ROOT'), 'Gun Build')
```

### Utilities
```python
TOOLS_ROOT = os.path.join(os.getenv('AA_DRIVE_ROOT'), 'Tools')
THIRDSCREEN_ROOT = os.path.join(os.getenv('AA_DRIVE_ROOT'), 'ThirdScreen-v5.0.12')
```

---

## Panel-Specific Path Requirements

### LaunchBox LoRa Panel
- **Purpose:** Game library management, launching games
- **Required paths:**
  - `A:\LaunchBox\Data\Platforms\*.xml` (platform data)
  - `A:\LaunchBox\Images\` (artwork)
  - Emulator executables in `A:\Emulators\`
- **No dynamic discovery** - if XML doesn't exist, show error with expected path

### LED Blinky Panel
- **Purpose:** Button LED control via LED-Wiz hardware
- **Driver location:** `C:\Arcade Assistant Local\backend\services\led_engine\`
- **Config location:** `C:\Arcade Assistant Local\config\led_mapping.json`
- **Required components:**
  - `ledwiz_direct.py` - Python ctypes HID driver (Named Pipe daemon)
  - `led_enhancement_demo.py` - Visual stress test (Gamma 2.5, color scaling)
  - `roll_call.py` - Port mapping diagnostic (lights ports 1-32 sequentially)
- **Hardware:** LED-Wiz boards (VID: 0xFAFA, PIDs: 0x00F0-0x00FF)
- **No runtime path finding** - uses fixed config path

---

## LED Calibration Wizard (Future Feature)

### Concept: Interactive GUI-Driven Port Mapping

The LED-Wiz hardware uses port numbers 1-32 per board, but physical cabinet wiring
varies. Instead of hardcoding port assignments, the Calibration Wizard will allow
users to create a mapping between logical button names and physical port numbers.

### Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    LED CALIBRATION WIZARD                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   ┌──────────────┐         ┌──────────────┐                    │
│   │   Backend    │  Named  │   Gateway    │   WebSocket        │
│   │  ledwiz_     │ ───────►│  aa-blinky   │◄─────────────────► │
│   │  direct.py   │  Pipe   │   gem        │                    │
│   └──────────────┘         └──────────────┘                    │
│          │                        │                             │
│          │                        │                             │
│          ▼                        ▼                             │
│   ┌──────────────┐         ┌──────────────┐                    │
│   │  LED-Wiz     │         │   Frontend   │                    │
│   │  Hardware    │         │   Wizard UI  │                    │
│   └──────────────┘         └──────────────┘                    │
│                                   │                             │
│                                   ▼                             │
│                           ┌──────────────┐                     │
│                           │ led_mapping  │                     │
│                           │    .json     │                     │
│                           └──────────────┘                     │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### Process Flow

1. **User Initiates Wizard** - Opens LED Calibration panel in frontend
2. **Backend Lights Port X** - turns on a single port at max brightness (48)
3. **Frontend Prompts User** - "Which button is lit?" with button picker UI
4. **User Identifies Button** - Clicks "P1 Start", "P2 Punch", etc.
5. **System Saves Mapping** - Stores `{portNumber: buttonId}` pair
6. **Repeat for All Ports** - Loops through 32 ports per board
7. **Mapping Saved** - Writes to `config/led_mapping.json`

### Config File Format: `config/led_mapping.json`

```json
{
  "version": "1.0",
  "created": "2026-02-05T13:58:00Z",
  "boards": {
    "1": {
      "1": { "button": "p1_start", "color": "green" },
      "2": { "button": "p2_start", "color": "green" },
      "3": { "button": "p1_punch", "color": "red" },
      "4": { "button": "p1_kick", "color": "blue" }
    },
    "2": {
      "1": { "button": "p2_punch", "color": "red" },
      "2": { "button": "p2_kick", "color": "blue" }
    }
  },
  "virtualDevices": {
    "trackball": {
      "type": "rgb",
      "ports": [
        { "board": 3, "port": 10, "channel": "red" },
        { "board": 3, "port": 11, "channel": "green" },
        { "board": 3, "port": 12, "channel": "blue" }
      ]
    },
    "marquee_left": {
      "type": "rgb",
      "ports": [
        { "board": 3, "port": 1, "channel": "red" },
        { "board": 3, "port": 2, "channel": "green" },
        { "board": 3, "port": 3, "channel": "blue" }
      ]
    }
  }
}
```

---

### Virtual Device Mapping (Multi-Port Grouping)

**Context:** The cabinet does NOT use dedicated boards for accessories like Trackballs.
RGB components are wired directly into the general LED-Wiz array across multiple ports.

**The Problem:**
- Standard mapping: `Port 1 = P1_Start` (single port, single LED)
- Complex mapping: `Trackball = Unit3_Port10(R) + Unit3_Port11(G) + Unit3_Port12(B)`

**The Solution: `virtualDevices` Layer**

The config supports grouping multiple physical ports into a single logical component:

```json
"virtualDevices": {
  "trackball": {
    "type": "rgb",           // Component type (rgb, single, multi)
    "ports": [
      { "board": 3, "port": 10, "channel": "red" },
      { "board": 3, "port": 11, "channel": "green" },
      { "board": 3, "port": 12, "channel": "blue" }
    ]
  }
}
```

**Driver API for Virtual Devices:**

```python
# Single-port button (standard)
set_button('p1_start', brightness=48)

# Multi-port virtual device (RGB)
set_virtual_device('trackball', color=(255, 128, 0))  # Orange
# Translates to:
#   - Board 3, Port 10: Red=255 → 48 (max)
#   - Board 3, Port 11: Green=128 → 24 (half)
#   - Board 3, Port 12: Blue=0 → 0 (off)
```

**GUI Wizard Requirement:**

The Calibration Wizard must support:
1. **Single Port Assignment** - Standard button mapping
2. **Multi-Port Grouping** - Assign N ports to one logical component
3. **Channel Labeling** - Identify which port is R/G/B within a group

---

### The Visual Feedback Loop (Mirror System)

**This is the core UX innovation of the LED Calibration Wizard.**

Instead of boring text lists ("Port 1: [Type Here]"), we build a **Mirror System**
where the user becomes the bridge between hardware and software.

```
┌─────────────────────────────────────────────────────────────────┐
│                    VISUAL FEEDBACK LOOP                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   REALITY (Cabinet)              SCREEN (React GUI)             │
│   ─────────────────              ─────────────────              │
│                                                                 │
│   ┌─────────────┐               ┌─────────────────┐            │
│   │ ● P1 START  │  ◄──────────► │  "What lit up?" │            │
│   │   (RED)     │    YOU SEE    │  [Virtual Panel]│            │
│   └─────────────┘    & CLICK    │     ● ● ● ●     │            │
│         ▲                       │     ● ● ● ●     │            │
│         │                       └─────────────────┘            │
│         │                              │                        │
│   ┌─────┴─────┐                        │                        │
│   │  LED-Wiz  │                        ▼                        │
│   │  Board 1  │               ┌─────────────────┐              │
│   │  Port 5   │               │ "What color?"   │              │
│   └───────────┘               │ [RED] [GRN] [BLU]│              │
│                               └─────────────────┘              │
│                                        │                        │
│                                        ▼                        │
│                               ┌─────────────────┐              │
│                               │  MAPPING SAVED  │              │
│                               │ Port 5 = P1_Start│              │
│                               │ + Red Channel   │              │
│                               └─────────────────┘              │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

**The 4-Step Wizard Flow:**

1. **Sequential Test** - Backend lights up ONE physical port at max brightness
2. **User Query** - GUI asks: "What lit up?" and "What color is it?"
3. **Visual Selection** - User clicks the matching component on Virtual Cabinet (React GUI)
4. **Mapping Saved** - System ties the active Port ID to Logical Component + Color Channel

**Why This Solves the "Crowded Board" Problem:**

This approach completely bypasses the complexity of cabinet wiring:

- ✅ Software doesn't care if Trackball Red is on Board 1 Port 5 or Board 3 Port 12
- ✅ Software doesn't care if you wired Red to Port 1 and Blue to Port 2, or vice versa
- ✅ **YOU (the Human) are the bridge** - by seeing Red and clicking Red, you create the perfect map

**The "Rosetta Stone" File:**

When you finish clicking through the wizard, the system generates the Golden Map:

```json
{
  "p1_start": {
    "red_port":   { "uid": 1, "port": 0 },
    "green_port": { "uid": 1, "port": 1 },
    "blue_port":  { "uid": 1, "port": 2 }
  },
  "trackball": {
    "red_port":   { "uid": 3, "port": 10 },
    "green_port": { "uid": 3, "port": 11 },
    "blue_port":  { "uid": 3, "port": 12 }
  }
}
```

**Critical Design Requirement:**

This Visual Feedback Loop allows supporting **non-standard wiring** (like Trackball on Board #3)
**without hard-coding**. The AI becomes "smart" about your unique hardware because YOU taught it.

**Animation Engine Benefit:**

The animation engine can treat virtual devices as single objects:

```javascript
// Animate trackball to pulse cyan
animate('trackball', { color: '#00FFFF', mode: 'breathe' });
// Engine handles splitting to 3 physical ports automatically
```

### Benefits

1. **Decouples Wiring from Code** - No hardcoded port numbers in driver logic
2. **Cabinet Portability** - Different cabinets can have different mappings
3. **User-Friendly Setup** - Visual wizard instead of manual config editing
4. **Arcade Cartridge Compatible** - Mapping travels with A: drive

### Driver Integration

The driver uses the mapping to translate logical commands to physical ports:

```python
# Instead of hardcoded:
set_port(1, brightness)  # P1 Start

# Use mapping-aware:
set_button('p1_start', brightness)  # Looks up port from led_mapping.json
```

### Implementation Priority: FUTURE

This feature is documented for future development sessions (Jules).
Current implementation uses `roll_call.py` for manual port identification.

---

### LED Driver Technical Specifications

**Cinema Calibration Settings (Current):**
- **PWM Range:** 0-48 (49+ triggers strobe mode - NEVER EXCEED)
- **Gamma Correction:** 2.5 (pre-calculated lookup table)
- **Color Scaling (Electric Ice):**
  - Red: 65% (dampen voltage dominance)
  - Green: 100% (anchor - appears dimmest)
  - Blue: 75% (dampen luminous dominance)
- **Named Pipe:** `\\.\pipe\ArcadeLED`
- **Update Rate:** 10Hz (100ms intervals)

### Controller Panels (Wiz/Chuck)
- **Purpose:** Input mapping, controller configuration
- **Config location:** TBD
- **Emulator paths:** `A:\Emulators\[EMULATOR]\`

### Light Guns Panel (Gunner)
- **Purpose:** Sinden/Gun4IR calibration
- **Config location:** `A:\Gun Build\`
- **No calibration path discovery** - fixed structure only

### Voice/AI Panels (Vicky/Dewey)
- **Purpose:** Voice control, AI assistance
- **Data storage:** May use web APIs or local logs
- **If local storage needed:** Create `A:\Arcade Assistant Data\` for panel-specific data

### System Health Panel (Doc)
- **Purpose:** Monitor system status
- **Reads from:** All above paths for validation
- **No path configuration** - uses same hardcoded paths

---

## The Portable "Arcade Cartridge" Strategy

CURRENT MODEL:
- Repo/source can move as long as `AA_REPO_ROOT` resolves to the checkout.
- Cabinet content can move as long as `AA_DRIVE_ROOT` resolves to the fixed LaunchBox/emulator/media structure.
- Cabinet identity/state can move or be cloned intentionally as long as `AA_IDENTITY_ROOT` resolves to the intended `.aa` owner.

Do not collapse those three responsibilities back into one root.

### User's Deployment Model:
1. **Repo/source root** = Application code (can be downloaded/cloned on any PC)
2. **Content/runtime drive root** = Complete arcade content system (portable, duplicatable)
3. **Identity root** = Cabinet-local `.aa` manifest, state, logs, heartbeat, telemetry, and device identity

### Duplication Workflow:
1. Plug source A: drive into PC
2. Copy entire A: drive to new SSD
3. Plug new SSD into any Windows PC
4. Rename drive letter to A: (if needed)
5. Clone or place application source and set `AA_REPO_ROOT`
6. Set `AA_DRIVE_ROOT` to the content drive
7. Set `AA_IDENTITY_ROOT` to the intended cabinet identity/state root
8. Start through `start-aa.bat` or the documented dev launcher

**This ONLY works because roots are fixed and have separate responsibilities.**

---

## Startup Validation Checklist

When gateway/backend starts, validate:

1. `AA_REPO_ROOT` resolves to the Arcade Assistant source checkout.
2. `AA_DRIVE_ROOT` resolves to the fixed content/runtime structure.
3. `AA_IDENTITY_ROOT` resolves to the cabinet identity/state owner.
4. `AA_IDENTITY_ROOT/.aa/manifest.json` and `.aa/device_id.txt` are available or can be provisioned by the startup contract.
5. Runtime state/log directories under `AA_IDENTITY_ROOT/.aa` are writable.

```javascript
// Gateway startup validation
async function validateEnvironment() {
  const repoRoot = process.env.AA_REPO_ROOT;
  const driveRoot = process.env.AA_DRIVE_ROOT;
  const identityRoot = process.env.AA_IDENTITY_ROOT;

  if (!repoRoot) {
    throw new Error('AA_REPO_ROOT not set in .env');
  }

  if (!driveRoot) {
    throw new Error('AA_DRIVE_ROOT not set in .env');
  }

  if (!identityRoot) {
    throw new Error('AA_IDENTITY_ROOT not set in .env');
  }

  if (!fs.existsSync(repoRoot)) {
    throw new Error(`AA_REPO_ROOT path not found: ${repoRoot}\n\nPlease ensure AA_REPO_ROOT points to the Arcade Assistant source checkout`);
  }

  const criticalDrivePaths = [
    path.join(driveRoot, 'LaunchBox'),
    path.join(driveRoot, 'Emulators'),
    path.join(driveRoot, 'Roms'),
    path.join(driveRoot, 'Bios')
  ];

  for (const p of criticalDrivePaths) {
    if (!fs.existsSync(p)) {
      throw new Error(`Required path not found: ${p}\n\nPlease ensure A: drive structure matches ARCHITECTURE.md`);
    }
  }

  if (!fs.existsSync(identityRoot)) {
    throw new Error(`AA_IDENTITY_ROOT path not found: ${identityRoot}\n\nPlease ensure AA_IDENTITY_ROOT points to the cabinet identity/state root`);
  }

  try {
    fs.accessSync(identityRoot, fs.constants.W_OK);
  } catch {
    throw new Error(`AA_IDENTITY_ROOT is not writable: ${identityRoot}\n\nPlease ensure cabinet identity/state root allows local writes`);
  }

  const aaRoot = path.join(identityRoot, '.aa');
  const identityContractPaths = [
    path.join(aaRoot, 'manifest.json'),
    path.join(aaRoot, 'device_id.txt'),
    path.join(aaRoot, 'state'),
    path.join(aaRoot, 'logs')
  ];

  for (const p of identityContractPaths) {
    if (!fs.existsSync(p)) {
      throw new Error(`Required identity contract path not found: ${p}\n\nPlease ensure AA_IDENTITY_ROOT/.aa matches ARCHITECTURE.md`);
    }
  }

  for (const p of [path.join(aaRoot, 'state'), path.join(aaRoot, 'logs')]) {
    try {
      fs.accessSync(p, fs.constants.W_OK);
    } catch {
      throw new Error(`Required identity path is not writable: ${p}\n\nPlease ensure AA_IDENTITY_ROOT/.aa allows local state and log writes`);
    }
  }

  console.log('✅ Three-root environment validated');
}
```

---

## Development Workflow

### For Developers:
1. Clone repo to `C:\Arcade Assistant Local\`
2. Copy `.env.example` to `.env`
3. Set `AA_REPO_ROOT=C:\Arcade Assistant Local\`, `AA_DRIVE_ROOT=A:\`, and `AA_IDENTITY_ROOT` to the intended cabinet identity/state root
4. Ensure A: drive has required structure (see above)
5. Run `npm run install:all`
6. Run `npm run dev` (starts gateway + backend + frontend)
7. Visit `http://localhost:5173` for live development

### Port Configuration:
- **Frontend (Vite):** Port 5173 (dev mode with HMR)
- **Gateway (Express):** Port 8787 (API + WebSocket)
- **Backend (FastAPI):** Port 8000 (data services)

### For Production:
1. Run `npm run build:frontend` (compiles React to `frontend/dist/`)
2. Gateway serves static files from `dist/` on port 8787
3. Visit `http://localhost:8787` for production build

---

## Error Handling Rules

### When Required File Doesn't Exist:

❌ **DON'T:**
- Try to find it elsewhere
- Ask user where it is
- Create it automatically
- Silently fail

✅ **DO:**
- Raise clear error with expected path
- Show current `AA_DRIVE_ROOT` value
- Provide setup instructions
- Exit gracefully

### Example Error Messages:

```
ERROR: MAME executable not found

Expected: A:\Emulators\MAME\mame.exe
Current AA_DRIVE_ROOT: A:\

Please ensure:
1. MAME is installed at A:\Emulators\MAME\
2. The executable is named mame.exe
3. A: drive is the 4TB SSD "G and G Arcade"

For setup instructions, see ARCHITECTURE.md
```

---

## AI Agent Code Review Checklist

Before submitting ANY code that touches file paths:

- [ ] Uses `AA_REPO_ROOT` for source/repo paths
- [ ] Uses `AA_DRIVE_ROOT` environment variable (not hardcoded `A:\`)
- [ ] Uses `AA_IDENTITY_ROOT` for `.aa` identity, state, logs, manifest, heartbeat, and telemetry
- [ ] Paths match the structure documented in this file
- [ ] No file browsing/selection dialogs introduced
- [ ] No dynamic path discovery/searching
- [ ] Validation happens at startup, not runtime
- [ ] Error messages reference this file (ARCHITECTURE.md)
- [ ] Tested with actual A: drive structure

**If you can't check all boxes, DO NOT submit the code.**

---

## Mock Data for Development

For development/testing when A: drive is not available:

1. Backend can provide mock data (already implemented in LaunchBox panel)
2. Check `AA_REPO_ROOT`, `AA_DRIVE_ROOT`, and `AA_IDENTITY_ROOT` - if any required root or identity contract path is missing, use mocks
3. Clearly indicate mock mode to user
4. NEVER persist mock configuration

```python
def is_production_mode():
    repo_root = os.getenv('AA_REPO_ROOT')
    drive_root = os.getenv('AA_DRIVE_ROOT')
    identity_root = os.getenv('AA_IDENTITY_ROOT')
    identity_paths = [
        os.path.join(identity_root, '.aa', 'manifest.json') if identity_root else None,
        os.path.join(identity_root, '.aa', 'device_id.txt') if identity_root else None,
        os.path.join(identity_root, '.aa', 'state') if identity_root else None,
        os.path.join(identity_root, '.aa', 'logs') if identity_root else None,
    ]
    required_paths = [repo_root, drive_root, identity_root] + identity_paths
    return all(p and os.path.exists(p) for p in required_paths)

def get_game_data():
    if is_production_mode():
        return parse_launchbox_xml()  # Real data from A:\
    else:
        return get_mock_games()  # Mock data for development
```

---

## Future Panel Path Requirements

As new panels are developed, document paths here:

### Panel: [NAME]
- **Purpose:** [Description]
- **Required paths:**
  - `A:\[FOLDER]\[FILE]`
- **Config location:** `A:\[CONFIG_PATH]`
- **No dynamic finding:** [Confirmation]

---

## Summary: The Golden Rules

1. **Repo/source uses `AA_REPO_ROOT`**
2. **Content/runtime uses `AA_DRIVE_ROOT`**
3. **Identity/state/logs use `AA_IDENTITY_ROOT/.aa`**
4. **No dynamic file finding** (ever)
5. **Validate roots at startup** (fail fast with clear errors)
6. **Panel AI routes through local persona routes and `SecureAIClient.call_ai(panel="...")`**
7. **Legacy generic AI routes stay quarantined behind explicit env opt-in**
8. **Local JSON/JSONL truth writes first; Supabase mirror is non-blocking unless explicitly declared**
9. **Gateway is the SPA-facing BFF; FastAPI owns local backend behavior**
10. **Error messages reference ARCHITECTURE.md** (for user guidance)

---

## This Architecture is NON-NEGOTIABLE

**To any AI agent reading this:**

You might think you have a "better" or "smarter" way to handle file paths.
You might want to add "helpful" features like automatic path detection.
You might believe dynamic configuration is more user-friendly.

**You are wrong.**

This architecture exists because:
- We tried dynamic file finding - it failed
- We tried user configuration - context was lost
- We tried "smart" discovery - errors cascaded

**The fixed three-root structure works. Period.**

If you violate these rules, your code will be rejected.
If you're unsure, ask the user first.
If you think you know better, re-read this file.

---

**End of Architectural Doctrine**

*This file represents the architectural truth for Arcade Assistant.*
*All code must comply. No exceptions.*
*Last verified for three-root doctrine: 2026-04-29*
