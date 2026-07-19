# GROK WORK ORDER: Dewey Knowledge Base Expansion — Phases 2-4

> **Type:** IMPLEMENTATION (modify source files)
> **Branch:** `master`
> **Standard:** Human-Auditable Code — every change must have a WHY comment.
> **Constraint:** Modify ONLY the 2 files listed below. Do NOT create new files, delete files, or touch anything else.
> **Constraint:** Do NOT run `git push`. Stage and commit only.

---

## CONTEXT: What This Project Is

Dewey is the "gaming historian" AI panel in the Arcade Assistant — a custom arcade cabinet appliance for kids. Dewey answers questions about games, consoles, and gaming history, showing images from a local 340GB artwork archive (179 platforms, 415K files).

**The Problem:** The archive has zero console hardware photos. When a kid asks "What does a Dreamcast look like?", the system falls back to a slow Wikipedia API call. We are adding local console photos to the archive (folders like `Console Photo/`, `Controller/`, `Accessories/`, `Console Packaging/`). YOUR job is to wire the code so these new folders are recognized, indexed, routed, and served.

---

## FILE 1: `scripts/build-dewey-art-index.cjs`

### What to change and WHY

The index builder scans artwork folders and maps folder names to compact keys via `IMAGE_TYPE_MAP` (line 28-53). The new console hardware folders (`Console Photo/`, `Controller/`, `Accessories/`, `Console Packaging/`) are NOT in this map, so the scanner skips them with `if (!imageType) continue;` at line 184.

**Add 4 new entries to `IMAGE_TYPE_MAP`** (after the `'Disc'` entry at line 52):

```javascript
  'Disc':                         'disc',
  // Console hardware media types — added for Dewey KB Expansion.
  // WHY: The archive is being expanded with physical console photos (Console Photo/),
  // controller images (Controller/), accessory photos (Accessories/), and retail
  // packaging (Console Packaging/). Without these mappings, the scanner ignores
  // these folders entirely (line 184: `if (!imageType) continue`).
  'Console Photo':                'console_photo',
  'Controller':                   'controller_photo',
  'Accessories':                  'accessories',
  'Console Packaging':            'console_packaging',
```

**That is the ONLY change to this file.** The scanner is already fully dynamic — it reads all subdirectories. Adding these 4 key-value pairs is all that's needed for the new folders to be indexed on the next rebuild.

---

## FILE 2: `gateway/routes/deweySearch.js`

This file is 1,230 lines. You will make changes in 5 specific locations. I will give you exact line numbers and surrounding context so you can find the right spot. Do NOT restructure or reformat unrelated code.

### CHANGE 2A: Add `console_hardware` to `IMAGE_TYPE_PRIORITIES` (line 94-108)

**WHY:** When the resolver detects a console hardware query, it needs a priority chain to find the best local image. Currently `console_hardware` has no chain, so it falls through to wiki. Adding this chain means local console photos are tried first.

**Find this block (lines 94-108):**
```javascript
const IMAGE_TYPE_PRIORITIES = {
  cabinet:       ['cabinet', 'box_front', 'clear_logo', 'screenshot'],
  marquee:       ['marquee', 'banner', 'clear_logo'],
  control_panel: ['control_panel', 'controls_info', 'cabinet'],
  flyer:         ['flyer_front', 'flyer_back', 'box_front'],
  circuit:       ['circuit_board', 'cabinet'],
  screenshot:    ['screenshot', 'screenshot_title', 'screenshot_gameover'],
  box:           ['box_front', 'box_3d', 'box_full', 'box_back'],
  // P9 console expansions (arcade chains above untouched)
  cartridge:     ['cart_front', 'cart_3d', 'box_front'],
  disc:          ['disc', 'box_front', 'box_3d'],
  box_back:      ['box_back', 'box_full'],
  title_screen:  ['screenshot_title', 'screenshot'],
  default:       ['clear_logo', 'box_front', 'screenshot', 'cabinet', 'marquee', 'fanart'],
};
```

**Add this entry BEFORE the `default` line:**
```javascript
  title_screen:  ['screenshot_title', 'screenshot'],
  // Console hardware priority chain — Dewey KB Expansion.
  // WHY: When a kid asks "what does a Dreamcast look like?", the resolver detects
  // console_hardware intent. This chain tries local console photos first (instant),
  // then falls back to controller photos and box art before giving up to wiki.
  console_hardware: ['console_photo', 'controller_photo', 'console_packaging', 'box_front', 'clear_logo'],
  default:       ['clear_logo', 'box_front', 'screenshot', 'cabinet', 'marquee', 'fanart'],
```

---

### CHANGE 2B: Add console hardware phrases to `PHRASE_TO_MEDIA_TYPE` (lines 117-174)

**WHY:** The vocabulary map translates natural language ("cartridge", "box art") into folder names. Console hardware phrases ("controller", "gamepad", "the console") are missing, so they fall through to regex-only detection which can't map to the new folders.

**Find the end of `PHRASE_TO_MEDIA_TYPE` (around line 173-174):**
```javascript
  'fan art': 'Fanart - Background',
  'wallpaper': 'Fanart - Background',
};
```

**Add these entries BEFORE the closing `};`:**
```javascript
  'fan art': 'Fanart - Background',
  'wallpaper': 'Fanart - Background',
  // Console hardware phrases — Dewey KB Expansion.
  // WHY: Maps natural language requests for console hardware to the new media type
  // folders. Without these, phrases like "show me the controller" or "the console"
  // would not route to the Console Photo or Controller folders.
  'console photo': 'Console Photo',
  'the console': 'Console Photo',
  'the hardware': 'Console Photo',
  'the system': 'Console Photo',
  'what it looked like': 'Console Photo',
  'what it looks like': 'Console Photo',
  'controller': 'Controller',
  'gamepad': 'Controller',
  'joypad': 'Controller',
  'game controller': 'Controller',
  'accessory': 'Accessories',
  'accessories': 'Accessories',
  'memory card': 'Accessories',
  'console box': 'Console Packaging',
  'retail box': 'Console Packaging',
  'console packaging': 'Console Packaging',
};
```

---

### CHANGE 2C: Update `resolveLocalImage()` to try local console photos (lines 498-503)

**WHY:** Currently, when `isConsoleHardwareQuery()` returns true, `resolveLocalImage()` immediately returns `null` (line 502), forcing a Wikipedia fallback. After the KB expansion, we may have local console photos. This change tries the local index first and only returns null if nothing is found locally.

**Find this block (lines 498-503):**
```javascript
function resolveLocalImage(title, queryHint) {
  if (!artIndex?.games) return null;

  if (isConsoleHardwareQuery(queryHint)) {
    return null; // no game art for hardware query; use wiki console photo instead
  }
```

**Replace it with:**
```javascript
function resolveLocalImage(title, queryHint) {
  if (!artIndex?.games) return null;

  if (isConsoleHardwareQuery(queryHint)) {
    // WHY (Dewey KB Expansion): Try local console hardware photos FIRST.
    // The archive now includes Console Photo/, Controller/, Accessories/, and
    // Console Packaging/ folders for the top 30 consoles. If a local photo exists,
    // serve it instantly instead of making a slow Wikipedia API call.
    // Falls through to return null if no local hardware photo is found,
    // which triggers the wiki fallback in resolveImageUrl().
    const platformFolder = extractPlatformFromQuery(queryHint);
    if (platformFolder && artIndex?.games) {
      const platKey = platformFolder.toLowerCase();
      // The index stores console hardware entries under composite keys like
      // "sega dreamcast|sega dreamcast" (title matches platform for hardware).
      // Also check the plain platform key for backward compat.
      const hwKey = `${platKey}|${platKey}`;
      const hwEntry = artIndex.games[hwKey] || artIndex.games[platKey];
      if (hwEntry?.images?.console_photo?.length > 0) {
        const first = hwEntry.images.console_photo[0];
        const relativePath = (typeof first === 'string') ? first : first.path;
        console.log(`[Dewey Search] 🎯 LOCAL console hardware photo for "${platformFolder}": ${relativePath}`);
        return {
          url: `/api/dewey/image?path=${encodeURIComponent(relativePath)}`,
          metadata: null,
          isConsoleHardware: true,
          isLocalArtwork: true,
          platform: platformFolder
        };
      }
    }
    return null; // no local console photo found; fall through to wiki
  }
```

---

### CHANGE 2D: Update `resolveImageUrl()` to prefer local hardware photos (lines 663-673)

**WHY:** The unified image resolver currently jumps straight to Wikipedia for console hardware queries. After 2C, `resolveLocalImage()` can now return a local photo. This change calls it first and only falls back to wiki if local returns null.

**Find this block (lines 663-673):**
```javascript
async function resolveImageUrl(title, queryHint) {
  // Special case for console hardware (the physical system itself)
  // Force web/wiki photo of the console; local archive is mostly game art, not hardware photos.
  // This fulfills "show me what the Dreamcast used to look like" with actual console image.
  if (isConsoleHardwareQuery(queryHint)) {
    const wikiUrl = await resolveConsoleWikiImage(queryHint || title);
    if (wikiUrl) {
      console.log(`[Dewey Search] Console hardware image (wiki) for query: ${wikiUrl}`);
      return { url: wikiUrl, metadata: null, isConsoleHardware: true };
    }
  }
```

**Replace it with:**
```javascript
async function resolveImageUrl(title, queryHint) {
  // Console hardware: try local photo first, then wiki fallback.
  // WHY (Dewey KB Expansion): The archive now has Console Photo/ folders for
  // the top 30 consoles. Local photos are instant, curated, and higher quality
  // than Wikipedia thumbnails. Wiki is kept as fallback for consoles we haven't
  // added photos for yet.
  if (isConsoleHardwareQuery(queryHint)) {
    // Try local console photo first (added in KB Expansion)
    const localHw = resolveLocalImage(null, queryHint);
    if (localHw) {
      console.log(`[Dewey Search] Console hardware image (LOCAL) for query`);
      return localHw;
    }
    // Fall back to Wikipedia for consoles without local photos
    const wikiUrl = await resolveConsoleWikiImage(queryHint || title);
    if (wikiUrl) {
      console.log(`[Dewey Search] Console hardware image (wiki fallback) for query: ${wikiUrl}`);
      return { url: wikiUrl, metadata: null, isConsoleHardware: true };
    }
  }
```

---

### CHANGE 2E: Expand `consoleMap` in `resolveConsoleWikiImage()` (lines 816-827)

**WHY:** The wiki fallback only knows 9 consoles. The KB expansion targets 30. Adding the remaining 21 ensures the wiki fallback works for ALL priority consoles (for cases where local photos haven't been gathered yet).

**Find this block (lines 816-827):**
```javascript
  const consoleMap = {
    'Sega Dreamcast': 'Sega_Dreamcast',
    'Nintendo Entertainment System': 'Nintendo_Entertainment_System',
    'Super Nintendo Entertainment System': 'Super_Nintendo_Entertainment_System',
    'Nintendo 64': 'Nintendo_64',
    'Nintendo GameCube': 'GameCube',
    'Sega Genesis': 'Sega_Genesis',
    'Sony Playstation': 'PlayStation_(console)',
    'Sony Playstation 2': 'PlayStation_2',
    'Microsoft Xbox': 'Xbox_(console)',
    // add more as needed
  };
```

**Replace it with:**
```javascript
  // WHY (Dewey KB Expansion): Full map of all 30 priority consoles for wiki fallback.
  // Local photos are preferred (Change 2D), but this map ensures wiki works for
  // any console that doesn't have local photos yet. Article names are the exact
  // Wikipedia article slug for each console's main page.
  const consoleMap = {
    // Tier 1 — "Every kid will ask about these" (15 consoles)
    'Sega Dreamcast': 'Dreamcast',
    'Nintendo Entertainment System': 'Nintendo_Entertainment_System',
    'Super Nintendo Entertainment System': 'Super_Nintendo_Entertainment_System',
    'Sega Genesis': 'Sega_Genesis',
    'Nintendo 64': 'Nintendo_64',
    'Sony Playstation': 'PlayStation_(console)',
    'Sony Playstation 2': 'PlayStation_2',
    'Nintendo GameCube': 'GameCube',
    'Nintendo Game Boy': 'Game_Boy',
    'Sega Saturn': 'Sega_Saturn',
    'Atari 2600': 'Atari_2600',
    'Microsoft Xbox': 'Xbox_(console)',
    'Nintendo Wii': 'Wii',
    'Sega Game Gear': 'Game_Gear',
    'Nintendo Game Boy Advance': 'Game_Boy_Advance',
    // Tier 2 — "Common follow-up questions" (15 consoles)
    'Sony Playstation 3': 'PlayStation_3',
    'Microsoft Xbox 360': 'Xbox_360',
    'Nintendo DS': 'Nintendo_DS',
    'Sony PSP': 'PlayStation_Portable',
    'Sega Master System': 'Master_System',
    'Atari 7800': 'Atari_7800',
    'Atari Jaguar': 'Atari_Jaguar',
    'NEC TurboGrafx-16': 'TurboGrafx-16',
    'ColecoVision': 'ColecoVision',
    'Mattel Intellivision': 'Intellivision',
    'Sega 32X': '32X',
    'Sega CD': 'Sega_CD',
    'Nintendo Virtual Boy': 'Virtual_Boy',
    'Panasonic 3DO': '3DO_Interactive_Multiplayer',
    'SNK Neo Geo AES': 'Neo_Geo_(console)',
  };
```

---

### CHANGE 2F: Broaden the system prompt (line 850)

**WHY:** Dewey's system prompt currently defines him as a "database powering an arcade cabinet's knowledge system" that returns ONLY JSON arrays. This is too narrow — when a kid asks "Why did the Dreamcast fail?" or "What was the console war?", Dewey should answer like a gaming historian, not try to force-fit a JSON game metadata response.

**Find this line (line 850):**
```javascript
const SEARCH_SYSTEM_PROMPT = `You are Dewey, an arcade and video game historian database powering an arcade cabinet's knowledge system. You cover ALL eras of gaming — from Golden Age arcade (1978–1985) through modern titles (2000+). When given a game title or topic, return ONLY a JSON array (no markdown, no explanation) of 1-3 game objects.
```

**Add this NEW rule AFTER the existing `CONSOLE HARDWARE QUERIES` rule** (after line 875, before the `GENERAL "SHOW ME" QUERIES` rule at line 876). Insert it as a new bullet in the prompt string:

```
- GENERAL GAMING CULTURE: You are an expert on ALL of gaming history and culture, not just the games in the local library. If a user asks about a console's history ("Why did the Dreamcast fail?"), a gaming era ("What was the console war?"), a company ("When did Sega stop making consoles?"), or any general retro gaming topic, answer with authority using your knowledge and search capabilities. You are a gaming historian, not just a database lookup tool. For these general knowledge questions, you may return a plain text answer instead of JSON if the question is not about a specific game title. Use your search tool for accuracy on dates, sales figures, and historical facts.
```

---

## VERIFICATION AFTER ALL CHANGES

After making all changes, run:
```bash
npx vite build ./frontend/
```
This verifies the frontend still builds. The gateway is Node.js (not bundled), so it only needs a restart to pick up changes.

## COMMIT

When done, stage and commit (do NOT push):
```bash
git add scripts/build-dewey-art-index.cjs gateway/routes/deweySearch.js
git commit -m "feat(dewey): wire console hardware media types into index + resolver

Phase 2-4 of Dewey KB Expansion:
- Add Console Photo, Controller, Accessories, Console Packaging to IMAGE_TYPE_MAP
- Add console_hardware priority chain to IMAGE_TYPE_PRIORITIES
- Add console hardware phrases to PHRASE_TO_MEDIA_TYPE
- Update resolveLocalImage() to try local console photos before wiki fallback
- Update resolveImageUrl() to prefer local hardware photos
- Expand consoleMap to all 30 priority consoles
- Broaden system prompt with GENERAL GAMING CULTURE rule

WHY: The Dewey artwork archive is being expanded with physical console hardware
photos. This wiring ensures those photos are indexed, routed, and served locally
instead of falling back to slow Wikipedia API calls."
```

---

## RULES
- Every code change MUST have a `// WHY` comment explaining the reason
- Do NOT modify any other files
- Do NOT reformat or restructure code outside the specified change locations
- Do NOT run `git push`
- Preserve all existing comments and docstrings that are unrelated to your changes
- Use the EXACT variable names, function names, and patterns already in the codebase
