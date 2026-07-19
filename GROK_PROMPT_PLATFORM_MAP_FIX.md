# GROK WORK ORDER: Fix PLATFORM_MAP Alias Mismatches in Dewey Resolver

**Date:** 2026-06-19
**Priority:** HIGH
**Estimated Time:** 15 minutes
**Scope:** 1 file, 1 object, ~15 lines changed
**Branch:** `master` (commit on top of `22dcaf3`)

---

## CONTEXT: What Is This Project?

You are working in the **Arcade Assistant** codebase — a kiosk application that runs in an arcade basement. One of its features is **Dewey, the Arcade Historian**: a chat-based AI assistant that answers questions about retro video game consoles, games, and arcade history.

When a kid walks up and asks Dewey "What does an Atari 2600 look like?" or "Show me the N64 controller," Dewey pulls images from a local **artwork archive** stored on the `W:` drive and serves them instantly — no internet needed.

### Repository Location
```
c:\Users\Dad's PC\Desktop\AI-Hub\
```

### The File You Are Editing
```
c:\Users\Dad's PC\Desktop\AI-Hub\gateway\routes\deweySearch.js
```

This is Dewey's **resolver** — the backend logic that takes a user's natural language question, figures out what they're asking about (which console? what type of image?), looks it up in a pre-built art index, and returns the correct image.

### The Artwork Archive (W: Drive)

The artwork lives on a network drive at:
```
W:\Arcade Assistant Master Build\Dewey Images Artwork for Arcade Assistant General Questions\
```

Each console has its own folder, and inside each console folder are subfolders for different media types:
```
W:\...\Dewey Images\
├── Sega Dreamcast\
│   ├── Console Photo\      ← photos of the physical console
│   ├── Controller\          ← photos of controllers
│   ├── Accessories\         ← VMU, light guns, memory cards, etc.
│   └── Console Packaging\   ← retail box photos
├── Mattel Intellivision\    ← NOTE: folder name includes "Mattel"
│   ├── Console Photo\
│   ├── Controller\
│   └── ...
├── NEC TurboGrafx-16\       ← NOTE: folder name includes "NEC"
├── SNK Neo Geo AES\         ← NOTE: folder name includes "SNK" and "AES"
├── Panasonic 3DO\           ← NOTE: folder name includes "Panasonic"
├── Sega 32X\
├── Sega CD\
├── Nintendo Virtual Boy\
└── ... (30 consoles total)
```

### The Art Index

A pre-built JSON index at `gateway/data/dewey_art_index.json` maps every image in the archive to searchable keys. The index uses composite keys in the format:

```
title.toLowerCase()|platform.toLowerCase()
```

For example:
- `sega dreamcast console|sega dreamcast` → has `console_photo` images
- `mattel intellivision console|mattel intellivision` → has `console_photo` images
- `nec turbografx-16 controller|nec turbografx-16` → has `controller_photo` images

**The platform portion of these keys exactly matches the folder names on the W: drive.**

---

## THE BUG: PLATFORM_MAP Returns Wrong Folder Names

### What Is PLATFORM_MAP?

In `deweySearch.js` (starting at approximately line 234), there is a constant called `PLATFORM_MAP`. This object maps **keywords that a user might say** (like "intellivision", "turbografx", "neo geo", "3do") to the **exact folder name** on the W: drive where that console's artwork lives.

The resolver uses this map in a function called `extractPlatformFromQuery()` (line ~332). When a kid says "Show me the Intellivision," the resolver calls `extractPlatformFromQuery("Show me the Intellivision")`, which looks up the keyword `"intellivision"` in `PLATFORM_MAP` and returns the folder name.

That folder name is then used to build index keys like `${platformFolder.toLowerCase()} console|${platformFolder.toLowerCase()}` to look up images in the art index.

### The Problem

**Seven entries in PLATFORM_MAP return folder names that don't exist.** The folder names in the map don't match the actual folder names on the W: drive (or in the art index).

When the resolver gets a wrong folder name, it builds the wrong index key, the lookup fails silently, and the kid either sees nothing, a generic logo, or a Wikipedia fallback image instead of the actual console photo sitting right there on the W: drive.

### The Mismatches

Here are the 4 entries that return WRONG values:

| Keyword in map | What PLATFORM_MAP currently returns | What the actual W: drive folder is named | Why it fails |
|---|---|---|---|
| `'intellivision'` | `'Intellivision'` | `'Mattel Intellivision'` | Index key becomes `intellivision console|intellivision` but the real key is `mattel intellivision console|mattel intellivision` — no match |
| `'turbografx'` | `'TurboGrafx-16'` | `'NEC TurboGrafx-16'` | Index key becomes `turbografx-16 console|turbografx-16` but real key is `nec turbografx-16 console|nec turbografx-16` — no match |
| `'neo geo'` | `'SNK Neo Geo'` | `'SNK Neo Geo AES'` | Missing "AES" suffix — the home console is the AES model specifically |
| `'3do'` | `'3DO'` | `'Panasonic 3DO'` | Index key becomes `3do console|3do` but real key is `panasonic 3do console|panasonic 3do` — no match |

Here are the 3 consoles with **NO entry at all** — kids who ask about these get nothing:

| Console folder on W: drive | What a kid might say | Current behavior |
|---|---|---|
| `'Sega 32X'` | "Show me the 32X" or "Sega 32X" | `extractPlatformFromQuery` returns `null` — not recognized as a console |
| `'Sega CD'` | "Show me the Sega CD" | `extractPlatformFromQuery` returns `null` — not recognized |
| `'Nintendo Virtual Boy'` | "Show me the Virtual Boy" | `extractPlatformFromQuery` returns `null` — not recognized |

---

## THE FIX: Exact Changes Required

### Step 1: Read the file from disk FIRST

Before making any changes, read the current content of:
```
gateway/routes/deweySearch.js
```

Find the `PLATFORM_MAP` constant object (starts at approximately line 234 with `const PLATFORM_MAP = {`).

### Step 2: Correct the 4 wrong values

Find these 4 lines inside `PLATFORM_MAP` and change their values:

**Line with `'turbografx'`:**
```javascript
// BEFORE (wrong — folder is actually "NEC TurboGrafx-16"):
  'turbografx': 'TurboGrafx-16',

// AFTER (correct — matches the actual folder name on W: drive):
  'turbografx': 'NEC TurboGrafx-16',
```

**Line with `'pc engine'`:**
```javascript
// BEFORE (wrong — same issue, TurboGrafx-16 was the US name for PC Engine):
  'pc engine': 'TurboGrafx-16',

// AFTER:
  'pc engine': 'NEC TurboGrafx-16',
```

**Line with `'neo geo'`:**
```javascript
// BEFORE (wrong — missing "AES" suffix, the home console model):
  'neo geo': 'SNK Neo Geo',

// AFTER (correct — the AES is the home console in our archive):
  'neo geo': 'SNK Neo Geo AES',
```

**Line with `'intellivision'`:**
```javascript
// BEFORE (wrong — folder includes manufacturer "Mattel"):
  'intellivision': 'Intellivision',

// AFTER (correct — matches the actual folder name):
  'intellivision': 'Mattel Intellivision',
```

**Line with `'3do'`:**
```javascript
// BEFORE (wrong — folder includes manufacturer "Panasonic"):
  '3do': '3DO',

// AFTER (correct — matches the actual folder name):
  '3do': 'Panasonic 3DO',
```

### Step 3: Add 5 new keyword entries

Add these new entries inside the `PLATFORM_MAP` object. Place them in a logical group near the end of the object, BEFORE the closing `};`, with a comment block explaining why they exist.

```javascript
  // ── Missing console aliases — Dewey KB Expansion 2026-06-19 ──
  // WHY: These 3 consoles have photos in the W: drive archive but had no
  // keyword entries in PLATFORM_MAP. Kids asking "show me the Sega CD" or
  // "Virtual Boy" got no results because extractPlatformFromQuery() returned
  // null — it didn't recognize these as valid console platforms.
  'sega cd': 'Sega CD',
  'sega 32x': 'Sega 32X',
  '32x': 'Sega 32X',
  'virtual boy': 'Nintendo Virtual Boy',
  'neo geo aes': 'SNK Neo Geo AES',
```

### Step 4: Add a WHY comment to the corrected entries

Find the 4 corrected lines from Step 2 and add inline comments explaining the correction. This is for future maintainers who might wonder why the map says "Mattel Intellivision" instead of just "Intellivision."

For example, after correction the turbografx lines should look like:
```javascript
  'turbografx': 'NEC TurboGrafx-16',   // WHY: W: drive folder is "NEC TurboGrafx-16", not bare "TurboGrafx-16"
  'pc engine': 'NEC TurboGrafx-16',    // WHY: PC Engine is the Japanese name for TurboGrafx-16
```

And the others:
```javascript
  'neo geo': 'SNK Neo Geo AES',        // WHY: "AES" = home console model; W: drive folder includes it
  'intellivision': 'Mattel Intellivision', // WHY: W: drive folder is "Mattel Intellivision"
  '3do': 'Panasonic 3DO',              // WHY: W: drive folder is "Panasonic 3DO"
```

### Step 5: Commit locally

```bash
git add gateway/routes/deweySearch.js
git commit -m "fix(dewey): correct 5 PLATFORM_MAP aliases + add 5 missing console entries

WHY: PLATFORM_MAP values must exactly match the W: drive folder names because
they are used to build composite index keys (e.g. 'mattel intellivision console|
mattel intellivision'). Five entries returned folder names that don't exist on
disk ('Intellivision' instead of 'Mattel Intellivision', etc.), causing silent
lookup failures. Three consoles (Sega CD, Sega 32X, Nintendo Virtual Boy) had
no keyword entry at all.

Fixes:
- 'intellivision' → 'Mattel Intellivision' (was 'Intellivision')
- 'turbografx'/'pc engine' → 'NEC TurboGrafx-16' (was 'TurboGrafx-16')
- 'neo geo' → 'SNK Neo Geo AES' (was 'SNK Neo Geo')
- '3do' → 'Panasonic 3DO' (was '3DO')
- Added: 'sega cd', 'sega 32x', '32x', 'virtual boy', 'neo geo aes'"
```

**DO NOT push to remote.** Just commit locally.

---

## VERIFICATION

After making the changes and committing, run this verification script to confirm every PLATFORM_MAP value matches a real platform in the art index:

```bash
node -e "
const idx = require('./gateway/data/dewey_art_index.json');

// Collect all real platform names from the art index
const realPlatforms = new Set();
for (const g of Object.values(idx.games)) {
  if (g.platform) realPlatforms.add(g.platform);
}

// The corrected PLATFORM_MAP values to check
const checkValues = [
  'Mattel Intellivision',
  'NEC TurboGrafx-16',
  'SNK Neo Geo AES',
  'Panasonic 3DO',
  'Sega CD',
  'Sega 32X',
  'Nintendo Virtual Boy',
  // Also verify the ones that were already correct
  'Nintendo Entertainment System',
  'Sega Dreamcast',
  'Atari 2600',
  'Sony Playstation',
  'Microsoft Xbox 360',
];

checkValues.forEach(v => {
  const found = realPlatforms.has(v);
  console.log(found ? '✅' : '❌', v);
});
"
```

**Expected output: ALL green checkmarks.** If any show ❌, the value doesn't match a real platform and the lookup will fail.

---

## WHAT NOT TO DO

1. **DO NOT** rename folders on the W: drive. The folders are correct; the code map is wrong.
2. **DO NOT** modify `build-dewey-art-index.cjs` or rebuild the index. The index is correct.
3. **DO NOT** change any other function in `deweySearch.js`. Only edit the `PLATFORM_MAP` object.
4. **DO NOT** change `DeweyPanel.jsx`, `main.cjs`, or any CSS file.
5. **DO NOT** push to git. Commit locally only.
6. **DO NOT** refactor or restructure anything. This is a targeted data correction.
7. **DO NOT** remove the `'cd-i'` or `'lynx'` entries — they're for future use even if no photos exist yet.

---

## SUMMARY

| What | Detail |
|---|---|
| **File** | `gateway/routes/deweySearch.js` |
| **Object** | `PLATFORM_MAP` (line ~234) |
| **Corrections** | 5 values changed to match real W: drive folder names |
| **Additions** | 5 new keyword entries for 3 previously unmapped consoles |
| **Root cause** | Map values like `'Intellivision'` didn't match actual folder `'Mattel Intellivision'` |
| **Impact** | Kids asking about Intellivision, TurboGrafx, Neo Geo, 3DO, Sega CD, 32X, or Virtual Boy got no images |
| **After fix** | All 30 consoles in the archive will resolve correctly to their local photos |
