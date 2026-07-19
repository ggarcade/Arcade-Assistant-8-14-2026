# Antigravity Voice Bridge — Stream Deck Setup Guide

## What This Does

One button on your Stream Deck toggles Brian's voice ON and OFF.

- **ON** → I speak my responses through your speakers (credits used)
- **OFF** → Text only, zero credits burned

---

## Setup (30 seconds)

### Step 1: Open Stream Deck App
- It should already be running in your system tray

### Step 2: Create the Button
1. In the right-side action list, expand **"System"**
2. Drag **"Open"** onto an empty button slot on your Stream Deck

### Step 3: Configure the Button
1. Click the button you just placed
2. In the bottom panel, set:
   - **Title**: `Voice`
   - **App / File**: Browse to:
     ```
     C:\Users\Dad's PC\Desktop\AI-Hub\tools\voice-bridge\voice-toggle-silent.bat
     ```
     *(Use `voice-toggle.bat` instead if you want a popup confirmation)*

### Step 4: Set the Icon
1. Click the button icon (top of the config panel)
2. Choose **"Set from File"**
3. Browse to:
   ```
   C:\Users\Dad's PC\Desktop\AI-Hub\tools\voice-bridge\icon-voice-on.png
   ```

### Done!
Press the button → hear two beeps:
- **Low → High** (ascending) = Voice mode **ON**
- **High → Low** (descending) = Voice mode **OFF**

---

## Two Toggle Versions

| Script | Behavior | Best For |
|--------|----------|----------|
| `voice-toggle-silent.bat` | Two quick beeps only | During filming (nothing appears on screen) |
| `voice-toggle.bat` | Popup dialog with status | Testing / when not recording |

---

## How It Works Under the Hood

The toggle creates or deletes a flag file:
```
tools/voice-bridge/.voice-active
```

- File **exists** → voice mode is ON → `speak.cjs` calls ElevenLabs API
- File **missing** → voice mode is OFF → `speak.cjs` silently exits, zero API calls

---

## Quick Commands (Terminal)

```powershell
# Check status
node tools/voice-bridge/speak.cjs --status

# Manual on/off
node tools/voice-bridge/speak.cjs --on
node tools/voice-bridge/speak.cjs --off

# Force-speak (ignores toggle, for testing)
node tools/voice-bridge/speak.cjs --force "Testing, one two three"
```

---

## Files

```
tools/voice-bridge/
├── .env                      # API key + voice config (GITIGNORED)
├── .voice-active             # Flag file - exists = ON (GITIGNORED)
├── speak.cjs                 # Main TTS script
├── voice-toggle.bat          # Stream Deck toggle (with popup)
├── voice-toggle-silent.bat   # Stream Deck toggle (beeps only)
├── icon-voice-on.png         # Stream Deck button icon (green mic)
├── icon-voice-off.png        # Stream Deck button icon (red mic)
├── audio/                    # Generated audio cache (GITIGNORED)
└── samples/                  # Voice audition samples (GITIGNORED)
```
