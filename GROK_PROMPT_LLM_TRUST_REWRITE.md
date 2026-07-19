# GROK WORK ORDER: Dewey Resolver Rewrite — Trust the LLM

**Date:** 2026-06-19
**Session:** BRAND NEW — No previous context. Start fresh.
**Scope:** ONE file only: `gateway/routes/deweySearch.js`
**Goal:** Rewrite the image resolver to trust the LLM for game identification instead of fighting it with heuristics

---

## WHO YOU ARE AND WHERE YOU ARE

You are working in `c:\Users\Dad's PC\Desktop\AI-Hub\` — the Arcade Assistant repo.

The file `gateway/routes/deweySearch.js` is the backend resolver for **Dewey**, a chat AI that shows retro video game images to kids at an arcade. When a kid asks "Show me Zelda for the Super NES" or "I want to see Pac-Man," the resolver must:

1. Figure out which game and platform they mean
2. Find images in a **local artwork archive** (226,652 index entries, 327,197 images on a W: drive)
3. Return image URLs + metadata to the frontend

---

## THE PROBLEM (WHY WE'RE REWRITING)

The current resolver uses a **heuristic scoring system** (`scoreGameMatch`, `findTopCandidates`, `findBestGameEntryForQuery`) that searches the 226K-entry index BEFORE the LLM runs, then OVERRIDES the LLM's answer with its own guess.

This approach has failed for 6 days straight. Examples of what goes wrong:

| Query | Expected | Actual | Why it failed |
|-------|----------|--------|---------------|
| "Show me Zelda super NES" | SNES A Link to the Past | NES Legend of Zelda (1986) | "super nes" matched "nes" keyword → platform filter locked to NES |
| "I want to see Mario from the NES" | NES Super Mario Bros. box art | Arcade Mario Bros. cabinet | Stop words stripped "from," scorer picked arcade version |
| "Show me pictures of Sonic" | Sega Genesis Sonic box art | Future Pinball Sonic entry | Plain index key "sonic the hedgehog" pointed to Future Pinball |
| "Super Mario Bros. NES" | NES box art | GBA "Classic NES Series" entry | "NES" in the GBA title inflated the score |

**Root cause:** We're using dumb keyword matching and hand-tuned score bonuses (+20 arcade, +30 Genesis Sonic, etc.) to do what the LLM already does perfectly: understand natural language.

The LLM already knows:
- "super NES" = SNES
- "Zelda SNES" = A Link to the Past
- "Mario NES" = Super Mario Bros.
- "Pac-Man" = Pac-Man (Arcade)
- "Sonic" = Sega Genesis Sonic the Hedgehog

We've been second-guessing it with dumber code. **Stop doing that.**

---

## THE NEW APPROACH: Trust the LLM, Use the Index as a Lookup Table

### The flow (this is the entire architecture):

```
User query ("Show me Zelda for the Super NES")
  │
  ▼
Step 1: LLM CALL
  - System prompt tells the LLM: "You identify games. Return JSON with the
    EXACT canonical title and EXACT platform name from our archive."
  - LLM returns: { title: "The Legend of Zelda  A Link to the Past",
                    platform: "Super Nintendo Entertainment System",
                    description: "...", year: 1991 }
  │
  ▼
Step 2: INDEX LOOKUP (not search — LOOKUP)
  - Build composite key: "the legend of zelda  a link to the past|super nintendo entertainment system"
  - Look up artIndex.games[key]
  - If found → serve images from that entry
  - If not found → try plain key (title only), then try fuzzy fallback
  │
  ▼
Step 3: SERVE IMAGES
  - Pick best image from the entry's images{} based on what the user asked for
  - Build gallery from remaining media types
  - Return to frontend
```

### What this eliminates:
- `scoreGameMatch()` — DELETE (the scorer that was fooled by stop words)
- `findTopCandidates()` — DELETE (the pre-LLM index search)
- `findBestGameEntryForQuery()` — DELETE (the post-LLM title correction)
- All game-specific score bonuses (arcade +20, Sonic +30) — DELETE
- The STOP_WORDS list — DELETE
- The `preResolvedTitle` / `preResolvedEntry` stamping — DELETE
- The INDEX-FIRST block that overrides the LLM title — DELETE

### What stays:
- `PLATFORM_MAP` — KEEP (used by `isConsoleHardwareQuery` for hardware routing)
- `extractPlatformFromQuery()` — KEEP (used only for `isConsoleHardwareQuery`)
- `isConsoleHardwareQuery()` — KEEP (routes "show me the Dreamcast" to console photos)
- `hasGameTitle()` — KEEP (helps `isConsoleHardwareQuery` distinguish hardware from game queries)
- `detectImageIntent()` — KEEP (determines box/cabinet/screenshot/etc. priority chain)
- `IMAGE_TYPE_PRIORITIES` — KEEP (priority chains for different media types)
- `PHRASE_TO_MEDIA_TYPE` — KEEP (maps "box art," "cartridge," etc. to folder names)
- `resolveLocalImage()` — KEEP (console hardware photo resolution)
- `resolveImageUrl()` — KEEP as final fallback
- `checkDisambiguation()` — KEEP (but may need updating)
- LaunchBox cache and `isPlayableInLaunchbox()` — KEEP
- Gallery enrichment block — KEEP (but must use the LLM-identified entry, not the scorer)
- All LLM call logic (building messages, calling geminiChat/openaiChat) — KEEP

---

## THE SYSTEM PROMPT CHANGE

The LLM system prompt (the big string starting around line 1150) needs a critical addition. The LLM must return the **EXACT title and platform as they appear in our archive.** Here is the list of platform names the archive uses:

```
Arcade
Nintendo Entertainment System
Super Nintendo Entertainment System
Nintendo 64
Nintendo GameCube
Nintendo Wii
Nintendo DS
Nintendo Game Boy
Nintendo Game Boy Advance
Nintendo Game Boy Color
Sega Genesis
Sega Dreamcast
Sega Saturn
Sega Master System
Sega Game Gear
Sega CD
Sega 32X
Sony Playstation
Sony Playstation 2
Sony Playstation 3
Sony PSP
Microsoft Xbox
Microsoft Xbox 360
Atari 2600
Atari 7800
Atari Jaguar
Atari Lynx
NEC TurboGrafx-16
SNK Neo Geo AES
ColecoVision
Mattel Intellivision
Panasonic 3DO
Nintendo Virtual Boy
CD-i
```

Add a paragraph to the system prompt like:

```
PLATFORM NAMES: When you identify a game's platform, you MUST use one of these exact strings:
[list above]
Do not abbreviate. Do not use "NES" — use "Nintendo Entertainment System". 
Do not use "SNES" — use "Super Nintendo Entertainment System".
Do not use "Genesis" — use "Sega Genesis".

TITLE ACCURACY: Use the game's full canonical title as it appears on the box/cartridge.
For example: "The Legend of Zelda  A Link to the Past" (not "Zelda: A Link to the Past").
"Super Mario Bros." (not "Super Mario Brothers").
```

---

## THE INDEX STRUCTURE

The index is at `gateway/data/dewey_art_index.json`. It has this structure:

```json
{
  "metadata": { "total_games": 226652, "total_images": 327197 },
  "games": {
    "the legend of zelda  a link to the past|super nintendo entertainment system": {
      "title": "The Legend of Zelda  A Link to the Past",
      "platform": "Super Nintendo Entertainment System",
      "images": {
        "marquee": [{ "path": "Super Nintendo Entertainment System/Arcade - Marquee/...", ... }],
        "box_front": [{ "path": "Super Nintendo Entertainment System/Box - Front/...", ... }],
        "box_3d": [...],
        "cart_front": [...],
        "screenshot_title": [...],
        "fanart": [...],
        ...
      }
    },
    "the legend of zelda  a link to the past": {
      // PLAIN KEY — same game, no platform in key
      // Use as fallback when composite key doesn't match
    }
  }
}
```

**Key format rules:**
- Composite key: `lowercase_title|lowercase_platform` (e.g., `pac-man|arcade`)
- Plain key: `lowercase_title` (e.g., `pac-man`)
- Titles are lowercased, punctuation preserved (periods, hyphens, colons stay)
- Some titles use double-space instead of colon (e.g., `the legend of zelda  a link to the past` instead of `the legend of zelda: a link to the past`)

**Image paths** are relative to the art root: `W:\Arcade Assistant Master Build\Dewey Images Artwork for Arcade Assistant General Questions\`

Images are served via: `/api/dewey/image?path=${encodeURIComponent(relativePath)}`

---

## THE INDEX LOOKUP FUNCTION (write this)

Replace the scorer/candidates system with a simple lookup:

```javascript
/**
 * Look up a game in the art index by title and platform.
 * WHY: The old approach scored 226K entries with heuristics. This just looks up the key.
 * The LLM already identified the correct game — we just need to find it in the index.
 *
 * Strategy:
 *   1. Try exact composite key: "title|platform" (best match)
 *   2. Try plain key: "title" (fallback when platform doesn't match)
 *   3. Try normalized variants (strip colons, extra spaces, region tags)
 *   4. Return null if nothing found (rare — means the game isn't in our archive)
 */
function lookupGameInIndex(title, platform) {
  if (!artIndex?.games || !title) return null;

  const normTitle = title.toLowerCase().trim();
  const normPlatform = (platform || '').toLowerCase().trim();

  // 1. Exact composite key
  if (normPlatform) {
    const compositeKey = `${normTitle}|${normPlatform}`;
    if (artIndex.games[compositeKey]) return artIndex.games[compositeKey];
  }

  // 2. Plain title key
  if (artIndex.games[normTitle]) return artIndex.games[normTitle];

  // 3. Normalize: replace colons with double-space (LaunchBox convention)
  const altTitle = normTitle.replace(/:/g, ' ').replace(/\s+/g, ' ').trim();
  if (normPlatform) {
    const altKey = `${altTitle}|${normPlatform}`;
    if (artIndex.games[altKey]) return artIndex.games[altKey];
  }
  if (artIndex.games[altTitle]) return artIndex.games[altTitle];

  // 4. Try double-space variant (some titles use "  " instead of ": ")
  const dblSpaceTitle = normTitle.replace(/:\s*/g, '  ');
  if (normPlatform) {
    const dblKey = `${dblSpaceTitle}|${normPlatform}`;
    if (artIndex.games[dblKey]) return artIndex.games[dblKey];
  }
  if (artIndex.games[dblSpaceTitle]) return artIndex.games[dblSpaceTitle];

  return null;
}
```

---

## THE NEW POST-LLM FLOW

After the LLM returns its JSON response and you parse `items[]`, the flow is:

```javascript
// 1. Take the LLM's answer at face value
const llmTitle = items[0].title;
const llmPlatform = items[0].platform;

// 2. Look up the index — NOT search, just lookup
const entry = lookupGameInIndex(llmTitle, llmPlatform);

// 3. If found, serve images from the entry
if (entry) {
  // Pick best image by priority chain based on detectImageIntent
  // Build gallery from remaining media types
  // Set items[0].image, items[0].platform, etc.
}

// 4. If not found, fall back to resolveImageUrl (existing fallback)
```

**Do NOT override `items[0].title` with anything from the index.** The LLM's title is the conversational title. The index entry provides images. They don't need to match exactly.

---

## WHAT TO DELETE (be thorough)

1. **`scoreGameMatch()`** function — the entire function
2. **`findBestGameEntryForQuery()`** function — the entire function
3. **`findTopCandidates()`** function — the entire function
4. **`normalizeForMatch()`** function — the entire function (only used by the scorer)
5. **`QUERY_STOP_WORDS`** constant — DELETE (only used by the scorer and hasGameTitle; if hasGameTitle needs it, keep ONLY for that)
6. **`HARDWARE_NOUNS`** constant — KEEP ONLY if hasGameTitle uses it
7. The **pre-LLM index search block** (the "INDEX-FIRST RESOLVER" block that calls `findTopCandidates` before the LLM) — DELETE the search, keep the `isConsoleHardwareQuery` check
8. The **"SINGLE SOURCE OF TRUTH" stamp** (lines ~1446-1456 that override `items[0].title` with `preResolvedTitle`) — DELETE
9. The **INDEX-FIRST image resolution block** (lines ~1467-1508 that uses `preResolvedEntry`) — REPLACE with the new `lookupGameInIndex` flow
10. All `preResolvedTitle`, `preResolvedPlatform`, `preResolvedEntry` variables — DELETE

---

## WHAT TO KEEP (do not touch these)

1. The entire `isConsoleHardwareQuery` flow — it correctly routes "show me the Dreamcast" to console photos
2. The `resolveLocalImage` function — used for console hardware photos
3. The `resolveImageUrl` function — final fallback for games not in the local index
4. The gallery enrichment block (the `items.map` that adds extra media types) — but update it to use the `lookupGameInIndex` result instead of `preResolvedEntry`
5. The LLM call logic (building messages, temperature, timeout, etc.)
6. The search cache
7. The LaunchBox cache

---

## FILES

```
c:\Users\Dad's PC\Desktop\AI-Hub\
├── gateway/
│   ├── routes/
│   │   └── deweySearch.js          ← THE ONLY FILE TO EDIT (~1,675 lines, will shrink)
│   │   └── deweyImages.js          ← Image serving (DO NOT EDIT)
│   ├── data/
│   │   └── dewey_art_index.json    ← 226K entries (DO NOT EDIT — read-only reference)
│   ├── adapters/
│   │   ├── gemini.js               ← DO NOT EDIT
│   │   ├── openai.js               ← DO NOT EDIT
│   │   └── anthropic.js            ← DO NOT EDIT
│   └── config/
│       └── env.js                  ← DO NOT EDIT
├── frontend/
│   └── src/panels/dewey/           ← DO NOT EDIT (frontend is fine)
└── scripts/
    └── build-dewey-art-index.cjs   ← DO NOT EDIT
```

---

## RULES

1. **ONE FILE ONLY:** `gateway/routes/deweySearch.js`
2. **DELETE before adding.** The file should SHRINK, not grow. Target: under 1,200 lines (currently ~1,675).
3. **No heuristic score bonuses.** No "+20 for arcade." No "+30 for Genesis Sonic." The LLM handles disambiguation.
4. **Trust the LLM.** If the LLM says "The Legend of Zelda: A Link to the Past on Super Nintendo Entertainment System," use that. Don't second-guess it.
5. **Human-readable comments.** Every function and block must have a WHY comment.
6. **Commit locally only.** Do not push. Use message format: `refactor(dewey): [description]`
7. **Test after making changes.** Restart the gateway and test at least these queries:
   - "Show me Zelda for the super NES" → SNES A Link to the Past
   - "I want to see Mario from the NES" → NES Super Mario Bros.
   - "Pac-Man" → Arcade Pac-Man
   - "Show me the Dreamcast" → Console hardware photo
   - "Sonic the Hedgehog" → Sega Genesis Sonic

---

## SUCCESS CRITERIA

After your changes:
1. The file is **shorter** (under 1,200 lines)
2. The `scoreGameMatch`, `findTopCandidates`, and `findBestGameEntryForQuery` functions are **gone**
3. The LLM's title/platform are used **as-is** for index lookup
4. The 5 test queries above all return correct results
5. No query that works today is broken by this change (arcade cabinets, console hardware, etc.)
6. The code is **simple enough that a human can read it and understand what it does**

---

## IMPORTANT: Read the ENTIRE file first

Before making any changes, read `gateway/routes/deweySearch.js` end-to-end. Understand what every block does. Then make your changes. Do not start editing until you've read the whole file.

Good luck. Keep it simple.
