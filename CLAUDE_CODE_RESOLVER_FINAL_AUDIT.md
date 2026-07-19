# CLAUDE CODE WORK ORDER: Dewey Resolver Final Audit + Fix

**Date:** 2026-06-19
**Mode:** Ultra / Deep Scan
**Scope:** ONE file only: `gateway/routes/deweySearch.js` (1,625 lines)
**Goal:** Make image resolution work correctly and consistently for all query types

---

## CONTEXT

You are in `c:\Users\Dad's PC\Desktop\AI-Hub\` — the Arcade Assistant repo.

The file `gateway/routes/deweySearch.js` is the backend resolver for Dewey, a chat-based AI that shows retro video game images to kids at an arcade. When a kid asks "Show me pictures of Sonic the Hedgehog" or "I want to see Mario from the NES," the resolver must:

1. Figure out which game/platform they mean
2. Find the correct images in a local artwork archive (226,652 entries, 327,197 images)
3. Send back the image URLs + metadata to the frontend

The artwork is indexed in `gateway/data/dewey_art_index.json`. Each entry has:
- Composite key: `title|platform` (lowercase), e.g. `sonic the hedgehog|sega genesis`
- Plain key: `title` (lowercase), e.g. `sonic the hedgehog`
- `images` object with media types: `box_front`, `cabinet`, `clear_logo`, `screenshot_title`, `fanart`, `marquee`, `cart_front`, `cart_3d`, `box_3d`, `box_back`, `box_full`, `banner`, etc.

---

## WHAT HAS BEEN DONE TODAY (6 commits, in order)

1. **MEDIA-TRUTH pass** (`22dcaf3`): Keyword-to-media mapping, possessive filter removal, default-to-box intent
2. **PLATFORM_MAP aliases** (`95cbf6a`): Corrected 5 mismatched aliases, added 5 missing consoles
3. **Index-first resolver** (`76ae234`): Added `findTopCandidates()` to search index BEFORE LLM
4. **Gallery expansion** (`67b7ebe`): Raised gallery cap from 4 to 10, added all media types
5. **Stop word filtering** (`6e7ef76`): Added 50+ stop words to `scoreGameMatch` to prevent "from", "the", etc. from inflating scores
6. **Removed 4 conflicting correction passes** (`690c0f5`): Deleted FORCE, Dynamic Title Correction, Legacy Substring, and IRONCLAD grounding — replaced with single title stamp from index-first result

---

## CURRENT ARCHITECTURE (after all 6 commits)

```
User query
  → isConsoleHardwareQuery?
    YES → resolveLocalImage (console photo / wiki fallback)
    NO  → findTopCandidates(query, intent, 5)
           → If clear winner (score gap ≥ 15): use directly
           → If ambiguous: inject candidate list into LLM prompt
         → LLM called for metadata/description only
         → items[0].title = preResolvedTitle (single stamp, no corrections)
         → INDEX-FIRST image block: iterate preResolvedEntry.images by priority
         → Gallery enrichment: pull up to 10 media types from same entry
         → Return items[]
```

---

## BUGS THAT STILL REPRODUCE (as of commit 690c0f5)

### Bug 1: "I want to see Mario from the NES" → Shows arcade cabinet, not NES box art

**Expected:** NES Super Mario Bros. box art (exists in index with 11 media types)
**Actual:** Mario Bros. arcade cabinet

**Root cause hypothesis:** `extractPlatformFromQuery("I want to see Mario from the NES")` should return `"Nintendo Entertainment System"` because "nes" is in PLATFORM_MAP. `findTopCandidates` should filter to NES-only entries. But something is bypassing this. Possible issues:
- `isConsoleHardwareQuery` might be triggering (sending it to the hardware path instead of the game path). Check `hasGameTitle("i want to see mario from the nes")` — after stripping fillers, are there > 3 meaningful words? If not, `isConsoleHardwareQuery` returns true and the image resolves via the console hardware path (which shows the NES console photo, not Mario box art).
- The `scoreGameMatch` stop words list includes "want" and "see" — after stripping, the query might be just "mario nes" which has only 2 words, making `hasGameTitle` return false.
- `findTopCandidates` might be returning empty (no NES Mario entry scores ≥ 12) causing fallback to `resolveImageUrl` which uses `findBestGameEntryForQuery` with the arcade +20 bias.

**What to check:**
1. Run `hasGameTitle("i want to see mario from the nes")` and confirm result
2. Run `isConsoleHardwareQuery("I want to see Mario from the NES")` and confirm result
3. Run `findTopCandidates("I want to see Mario from the NES", "box", 5)` and inspect results
4. If the issue is `hasGameTitle`, the filler strip list in that function (line 404) needs to match the stop words in `scoreGameMatch` (line 462-470) so they're consistent

### Bug 2: "Show me pictures of Sonic the Hedgehog" → Shows only 1 cartridge image

**Expected:** Gallery of 10+ images (box art, cartridge, fanart, screenshots, marquee, etc.)
**Actual:** Single cartridge image, sometimes no image at all

**Root cause hypothesis:** The `isBroadPictures` logic (around line 1440) reorders the priority chain to prefer fanart/screenshot/video FIRST. But the Genesis Sonic entry has `fanart` (1 image) and `screenshot_title` (1 image). The code picks the FIRST hit and sets `items[0].image` via the INDEX-FIRST block (line 1447). Then the gallery enrichment block (line 1553-1600) tries to add more, but uses a `desiredExtra` list that may skip some types. If the primary image was set to fanart, does it prevent fanart from appearing in the gallery enrichment?

**What to check:**
1. The enrichment block uses `const existing = new Set(...)` to avoid duplicates. What feeds into this set? Does the primary item's `resolvedImageTypeKey` get added to `existing`?
2. If the INDEX-FIRST block sets `items[0].mediaTypeDisplayed = imageType` but NOT `items[0].resolvedImageTypeKey`, the duplicate check might miss it, OR the enrichment might work fine. Verify both.
3. The enrichment block at line ~1553 re-looks up the game entry using `entryKey = ${tkey}|${plat}`. Does this match the pre-resolved entry? Or does it find a different one?

### Bug 3: "Mario" alone (no platform specified) defaults to arcade instead of NES

**Expected:** For "Mario" alone, default to the most iconic version (NES Super Mario Bros.)
**Actual:** Arcade +20 bias makes it pick the arcade Mario Bros. cabinet

**Root cause:** `findTopCandidates` has `if (!platformHint && game.platform.toLowerCase() === 'arcade') score += 20` at line 658. This always prefers Arcade when no platform is specified. For Pac-Man this is correct (Pac-Man IS an arcade game). For Mario, the iconic version is NES. There's no equivalent console bias for home consoles.

**Possible fix:** The arcade +20 bias should only apply to games that are PRIMARILY arcade games (Pac-Man, Galaga, Donkey Kong, etc.), not games that are primarily associated with home consoles (Mario, Sonic, Zelda, Metroid, etc.). Or: remove the arcade bias entirely and instead use "media richness" as the tiebreaker.

---

## SPECIFIC QUESTIONS FOR YOU TO ANSWER

1. **Is `hasGameTitle` consistent with `scoreGameMatch` stop words?** The filler strip list in `hasGameTitle` (line 404) is different from the stop words list in `scoreGameMatch` (lines 462-470). This means a query could be classified as "no game title" by `hasGameTitle` but still produce meaningful scoring words in `scoreGameMatch`. If `hasGameTitle` returns false, `isConsoleHardwareQuery` returns true, and the entire game resolution path is skipped. **These two lists must agree.**

2. **Is `findTopCandidates` being called when it should be?** If `isConsoleHardwareQuery` returns true, the code skips `findTopCandidates` entirely and goes to the console hardware photo path. For "I want to see Mario from the NES," this is wrong — it's a game query, not a hardware query.

3. **Does the enrichment block (line ~1553) use `preResolvedEntry` or re-lookup?** The enrichment block constructs `entryKey = ${tkey}|${plat}` and does `artIndex.games[entryKey]`. If `preResolvedTitle` was "Mario Bros." and `preResolvedPlatform` was "Nintendo Entertainment System", the entryKey would be `mario bros.|nintendo entertainment system`. Does this key exist in the index? If the title in the index has a period (e.g., "Mario Bros.") but `tkey` doesn't, the lookup fails.

4. **Should the arcade +20 bias be removed?** It was added for Pac-Man/arcade games. But it causes every query without a platform to default to arcade versions, which is wrong for console-first games like Mario, Sonic, Zelda.

---

## WHAT I WANT YOU TO DO

1. **Read `gateway/routes/deweySearch.js` end-to-end** (1,625 lines). Understand the full flow.
2. **Trace each bug** through the actual code. Don't guess — follow the exact code path.
3. **Fix every bug** with the MINIMUM code changes needed. Do not add new heuristics. Do not add new correction passes. If anything, DELETE code that's causing conflicts.
4. **Ensure `hasGameTitle` and `scoreGameMatch` use the SAME stop word list.** This is likely the root cause of Bug 1.
5. **Make the enrichment block use `preResolvedEntry` directly** instead of re-looking up the game by title+platform string. This eliminates lookup failures from title normalization mismatches.
6. **Test your changes** by running these queries through the scorer:
   - "I want to see Mario from the NES" → should resolve to NES Super Mario Bros.
   - "Show me pictures of Sonic the Hedgehog" → should resolve to Sega Genesis Sonic with 10+ gallery items
   - "Pac-Man arcade cabinet" → should resolve to Arcade Pac-Man cabinet
   - "Show me the Dreamcast" → should resolve to console hardware photo (NOT a game)
   - "Donkey Kong" → should resolve to Arcade Donkey Kong

---

## RULES

- **ONE FILE ONLY:** `gateway/routes/deweySearch.js`. Do not touch frontend, electron, or other files.
- **DELETE before adding.** If code is redundant or conflicting, remove it.
- **No new heuristic hacks.** No game-specific score bonuses (no more Sonic +30, no Mario +25). The architecture should work generically.
- **Human-readable comments.** Every block of logic must have a WHY comment explaining what it does and why.
- **Commit locally only.** Do not push.
- **Commit message format:** `fix(dewey): [description]`

---

## FILE STRUCTURE REFERENCE

```
c:\Users\Dad's PC\Desktop\AI-Hub\
├── gateway/
│   ├── routes/
│   │   └── deweySearch.js          ← THE FILE TO FIX (1,625 lines)
│   ├── data/
│   │   └── dewey_art_index.json    ← 226K game entries, 327K images
│   ├── adapters/
│   │   ├── gemini.js
│   │   ├── openai.js
│   │   └── anthropic.js
│   └── config/
│       └── env.js
├── frontend/
│   └── src/panels/dewey/
│       ├── DeweyPanel.jsx          ← DO NOT EDIT
│       └── DeweyPanel.css          ← DO NOT EDIT
└── scripts/
    └── build-dewey-art-index.cjs   ← Index builder (DO NOT EDIT)
```

---

## IMPORTANT INDEX FACTS

- **226,652 game entries**, many are duplicates (composite key + plain key for same game)
- **Hacked Games:** ~3,000+ entries under "Hacked Games" platform (ROM hacks). These should NOT be preferred over real games.
- **Future Pinball:** The plain key `sonic the hedgehog` (without platform) resolves to a Future Pinball entry. This is index pollution. The resolver must always use composite keys when possible.
- **GBA "Sonic the Hedgehog Genesis":** This GBA game has "Genesis" in its title, causing false matches when the word "genesis" appears.
- **Region variants:** Many games have both "Sonic the Hedgehog" and "Sonic the Hedgehog (USA, Europe)" as separate entries on the same platform. The deduplication in `findTopCandidates` handles this.

---

## SUCCESS CRITERIA

After your fixes:
1. "I want to see Mario from the NES" → Shows NES Super Mario Bros. box art + gallery of 10 images
2. "Show me pictures of Sonic the Hedgehog" → Shows Sega Genesis Sonic box art + gallery of 10 images
3. "Pac-Man" → Shows Pac-Man arcade cabinet (arcade preference for arcade-native games)
4. "Show me the Dreamcast" → Shows console hardware photo (not a game)
5. "Mario" alone → Shows a reasonable Mario result (NES Super Mario Bros. preferred, but arcade Mario Bros. is acceptable)
6. No query should return 0 images when images exist in the index
