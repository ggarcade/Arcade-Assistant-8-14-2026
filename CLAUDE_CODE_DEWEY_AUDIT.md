# CLAUDE CODE AUDIT: Dewey Resolver — Full Consistency Fix

**Priority:** CRITICAL — system is giving inconsistent answers
**Mode:** Ultra deep scan — read every line, trace every path
**Time Budget:** ~90 minutes
**Scope:** 2 files ONLY. Do not touch anything else.

---

## SCOPE LOCK

You are fixing **exactly 2 files**:

1. `gateway/routes/deweySearch.js` (~1,478 lines) — the resolver backend
2. `frontend/src/panels/dewey/DeweyPanel.jsx` — the frontend gallery/search client

**DO NOT** modify: `build-dewey-art-index.cjs`, `main.cjs`, any CSS, any other route, any adapter, any config. If you find an issue outside these 2 files, log it and move on.

---

## STEP 1: READ BEFORE YOU TOUCH (mandatory)

Before making ANY edit, read these files in full:
```
gateway/routes/deweySearch.js        (entire file)
frontend/src/panels/dewey/DeweyPanel.jsx  (entire file)
```

Then run these diagnostic commands to understand the actual index state:

```bash
# What keys exist for "super mario bros" in the index?
node -e "const idx=require('./gateway/data/dewey_art_index.json'); const keys=Object.keys(idx.games).filter(k=>k.includes('super mario bros')); keys.forEach(k=>console.log(k,'->',idx.games[k].platform,Object.keys(idx.games[k].images||{}).join(',')));"

# What keys exist for "sonic the hedgehog"?
node -e "const idx=require('./gateway/data/dewey_art_index.json'); const keys=Object.keys(idx.games).filter(k=>k.includes('sonic the hedgehog')); keys.forEach(k=>console.log(k,'->',idx.games[k].platform,Object.keys(idx.games[k].images||{}).join(',')));"

# What are the exact platform strings in the index?
node -e "const idx=require('./gateway/data/dewey_art_index.json'); const plats=new Set(); for(const g of Object.values(idx.games)){if(g.platform)plats.add(g.platform);} [...plats].sort().forEach(p=>console.log(p));"

# Verify composite key format
node -e "const idx=require('./gateway/data/dewey_art_index.json'); const sample=Object.keys(idx.games).filter(k=>k.includes('|')).slice(0,10); sample.forEach(k=>console.log(k));"
```

**You must understand the actual key format before fixing lookups.**

---

## STEP 2: FIX THE 6 ROOT CAUSES

### Bug A: PLATFORM_MAP values don't match actual folder names (line ~234)

**The problem:** `PLATFORM_MAP` maps keywords to folder names, but 7 values don't match the real W: drive folders. When `extractPlatformFromQuery("show me the Intellivision")` returns `'Intellivision'`, but the index key is `mattel intellivision console|mattel intellivision`, the lookup fails silently.

**Verified mismatches:**

| Current MAP value | Actual folder on disk | 
|---|---|
| `'Intellivision'` | `'Mattel Intellivision'` |
| `'TurboGrafx-16'` | `'NEC TurboGrafx-16'` |
| `'SNK Neo Geo'` | `'SNK Neo Geo AES'` |
| `'3DO'` | `'Panasonic 3DO'` |

**Missing entries (no mapping at all):**
- `'Sega 32X'` — no keyword maps to it
- `'Sega CD'` — no keyword maps to it  
- `'Nintendo Virtual Boy'` — no keyword maps to it

**Fix:** Correct existing values and add missing entries. The values MUST exactly match the folder names on the W: drive because those are the platform strings in the art index.

---

### Bug B: `isConsoleHardwareQuery` is too aggressive (line ~345-382)

**The problem:** Three compounding issues make game queries get misrouted to the hardware path:

1. **`hasHardwareWord` regex includes filler words** (line ~360): `my|had|owned|have|got` are in the regex. So "my favorite NES game" matches `hasHardwareWord=true`.

2. **`hasGameTitle()` threshold is too high** (line ~397): It requires `> 3` meaningful words after stripping fillers. "Atari 2600 Pac-Man" strips to `["atari", "2600", "pac-man"]` = 3 words, returns `false`. So the system thinks there's no game title.

3. **Final condition is too broad** (line ~376): `(platformMentioned && !hasGameTitle(q))` means ANY platform mention without 4+ extra words = hardware. "NES Tetris" → platform=true, hasGameTitle=false → **hardware path → shows NES console photo instead of Tetris**.

**Fix all three:**
- Remove `my|had|owned|have|got` from `hasHardwareWord`
- Lower `hasGameTitle` threshold or strip the platform name itself before counting
- Tighten the final condition so "NES Tetris" is NOT treated as hardware

**Test cases that must pass AFTER fix:**

| Query | Expected | Must NOT |
|---|---|---|
| `"NES Tetris"` | Game query → Tetris box art | Hardware → NES console photo |
| `"Super Mario Bros from the NES"` | Game query → SMB box art on NES | Hardware → NES console photo |
| `"my favorite NES game"` | Game query | Hardware |
| `"show me the NES"` | Hardware → NES console photo | Game query |
| `"what does a Dreamcast look like"` | Hardware → Dreamcast photo | Game query |
| `"show me the N64 controller"` | Hardware → N64 controller photo | Game query |
| `"Atari 2600"` (bare) | Hardware → Atari console photo | Game query |

---

### Bug C: Platform-qualified box art returns wrong platform's image (Grok issues #1, #2, #6)

**The problem:** "Super Mario Bros. from the NES" correctly filters to NES in `findBestGameEntryForQuery`, but the enrichment block (post-LLM) rebuilds the game entry with a loose key lookup that can pull box_front from arcade or another platform.

**Trace the enrichment path.** Find every place where `artIndex.games[someKey]` is called AFTER the initial resolve, and verify the platform constraint is enforced. The enrichment `gameEntry = artIndex.games[entryKey] || artIndex.games[tkey]` fallback (`tkey` = title without platform) is the likely leak — it finds the arcade version's box art.

**Fix:** The enrichment lookup must respect the platform that was resolved in the primary search. If `primary.platform` is `'Nintendo Entertainment System'`, the enrichment MUST only pull images from that platform's entries.

---

### Bug D: Follow-up and "show me pictures" queries produce no visuals (Grok issues #3, #7, #10)

**The problem:** The frontend's follow-up rewriting (`looksLikeArtRequest` regex + `lastPrimaryTitleRef`) only catches narrow patterns. Queries like "I want to see the one from the Sega Genesis" or "show me pictures of X" fall through and produce an empty `searchItems` array, so no gallery appears.

**Fix approach:**
- In `DeweyPanel.jsx`, find the `looksLikeArtRequest` regex and the follow-up detection logic
- Broaden it to catch "pictures of", "show me", "I want to see", "yes", "the one from"
- When `searchItems` comes back empty but we have a `lastPrimaryTitleRef`, retry the search with the last known good title
- Force `setShowGallery(true)` when the query explicitly requests visuals ("show me", "pictures", "box art")

---

### Bug E: Bare game names return weak results (Grok issue #4)

**The problem:** "Sonic the Hedgehog" with no platform word lands on `default` intent → `effectiveIntent = 'box'` (good), but the arcade bias (+20 on line ~532) can pick the wrong version, and the LLM gets weak `mediaEvidence` → canned text.

**Current hack** (line ~542): There's already a +30 Sonic→Genesis boost. This is brittle.

**Fix:** Instead of title-specific hacks, make the scoring prefer entries that actually HAVE the requested media type MORE strongly. If the user says "show me pictures of Sonic" and the Genesis version has box_front but the arcade version doesn't, the Genesis version should win even without the +30 hack. Increase `hasDesiredMedia` bonus from 10 to 25-30.

---

### Bug F: Index key normalization mismatches (Grok issue #9)

**The problem:** Composite keys are `title.toLowerCase()|platform.toLowerCase()` but LLM-provided titles, `extractTitle()` output, and `plat` from `primary.platform` don't always produce exact matches. The "robust loop" exists in only a couple places.

**Fix:** Create a single `findIndexEntry(title, platform)` helper that:
1. Tries exact composite key `${title.toLowerCase()}|${platform.toLowerCase()}`
2. Tries normalized (strip punctuation) composite key
3. Falls back to scanning entries with `scoreGameMatch` constrained to platform
4. Use this helper EVERYWHERE an index lookup happens (resolveLocalImage, enrichment, etc.)

---

## STEP 3: VERIFY

After all fixes, run the frontend build to make sure it compiles:
```bash
cd frontend && npm run build
```

Then run this test battery:
```bash
node -e "
// Simulate the fixed resolver for key queries
const idx = require('./gateway/data/dewey_art_index.json');

const tests = [
  // [query, expected_behavior]
  ['NES Tetris', 'should find tetris on NES, NOT console photo'],
  ['Super Mario Bros from the NES', 'should find SMB on NES with box_front'],
  ['Sonic the Hedgehog', 'should prefer Genesis version'],
  ['show me the NES', 'should be hardware query → NES console photo'],
  ['Atari 2600', 'should be hardware → Atari console photo'],
  ['show me the Intellivision', 'should find Mattel Intellivision'],
  ['show me the 3DO', 'should find Panasonic 3DO'],
  ['show me the Sega CD', 'should find Sega CD'],
  ['show me the Virtual Boy', 'should find Nintendo Virtual Boy'],
];
tests.forEach(([q, expect]) => console.log('TEST:', q, '|', expect));
"
```

---

## STEP 4: COMMIT

```bash
git add gateway/routes/deweySearch.js frontend/src/panels/dewey/DeweyPanel.jsx
git commit -m "fix(dewey): comprehensive resolver consistency pass

Root causes fixed:
- PLATFORM_MAP: 7 values corrected to match actual W: drive folder names
- isConsoleHardwareQuery: removed filler words from regex, lowered hasGameTitle threshold
- Enrichment: platform constraint enforced in post-LLM art stack lookup
- Frontend: broadened follow-up detection, forced gallery on visual requests
- Scoring: increased hasDesiredMedia bonus for better media-aware matching
- Index lookups: centralized normalization helper for consistent key resolution"
```

**DO NOT push.**

---

## RULES

1. **Read both files fully before editing anything**
2. **Run the diagnostic commands in Step 1 to understand the actual index**
3. **Fix exactly the 6 bugs described — no refactoring, no new features**
4. **Every change must have a WHY comment**
5. **Test cases in Bug B table must all pass**
6. **Frontend must build clean after changes**
7. **Do not modify any file outside the 2 listed**
8. **Commit locally, do not push**
