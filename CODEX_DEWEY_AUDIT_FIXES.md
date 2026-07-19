# CODEX WORK ORDER: Dewey Resolver Audit Fixes

**Date:** 2026-06-22
**Source:** Grok full panel audit (12 sections, 22 findings)
**Scope:** ONE file only: `gateway/routes/deweySearch.js` (1,393 lines)
**Goal:** Fix 3 bugs and 6 high-priority concerns identified in the post-rewrite audit

---

## WHO YOU ARE AND WHERE YOU ARE

You are working in `c:\Users\Dad's PC\Desktop\AI-Hub\` — the Arcade Assistant repo.

The file `gateway/routes/deweySearch.js` is the backend resolver for **Dewey**, a retro video game historian chatbot on arcade cabinets. It was recently rewritten to trust the LLM for game identification instead of using heuristic scoring. A detailed audit found 3 bugs and several concerns that need fixing.

---

## FIX 1: PHRASE_TO_MEDIA_TYPE SUBSTRING MATCHING (🔴 BUG)

**Problem:** `detectImageIntent()` (around line 408) uses `q.includes(phrase)` to match user queries against the `PHRASE_TO_MEDIA_TYPE` map. This causes false positives because `includes()` has no word boundaries:
- "shadow" matches `'ad'` → returns `flyer` (wrong)
- "immediate" matches `'media'` → returns `box` (wrong)
- "keyboard" matches `'board'` → returns `circuit` (wrong)
- "show me cabinet pictures" matches `'picture'` before `'cabinet'` → returns `box` instead of `cabinet`

**Fix:** Replace the `q.includes(phrase)` check with word-boundary regex matching AND sort phrases longest-first so longer/more-specific phrases win over short ones.

Replace this block (inside `detectImageIntent`, the `for` loop over `PHRASE_TO_MEDIA_TYPE`):

```javascript
// P2 data-driven pass: check phrase map for direct folder hits
for (const [phrase, folder] of Object.entries(PHRASE_TO_MEDIA_TYPE)) {
  if (q.includes(phrase)) {
```

With:

```javascript
// P2 data-driven pass: check phrase map for direct folder hits
// WHY: Sort longest-first so "control panel" beats "ad", "box art" beats "art".
// Use word-boundary regex to prevent substring false positives
// (e.g. "shadow" must NOT match the phrase "ad").
const sortedPhrases = Object.entries(PHRASE_TO_MEDIA_TYPE)
  .sort((a, b) => b[0].length - a[0].length);
for (const [phrase, folder] of sortedPhrases) {
  const escaped = phrase.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  if (new RegExp(`\\b${escaped}\\b`).test(q)) {
```

**Test cases to verify mentally:**
- "shadow" → should NOT match 'ad' → returns `default` ✅
- "immediate" → should NOT match 'media' → returns `default` ✅
- "keyboard" → should NOT match 'board' → returns `default` ✅
- "show me cabinet pictures" → 'cabinet' (7 chars) checked before 'picture' (7 chars) but 'arcade machine' (14) checked even earlier → returns `cabinet` ✅
- "show me the box art" → 'box art' (7 chars) → returns `box` ✅
- "show me pictures of Pac-Man" → 'pictures' → returns `box` ✅

---

## FIX 2: checkDisambiguation WRONG QUERY HINT (🔴 BUG)

**Problem:** At approximately line 1218, `checkDisambiguation` is called with `items[0]?.platform || originalQuery` as the second argument. When the LLM guesses a platform (e.g. "Super Nintendo Entertainment System"), `extractPlatformFromQuery()` inside `checkDisambiguation` detects "super nintendo" as a user-specified platform and suppresses legitimate disambiguation — even though the USER never said a platform.

**Fix:** Always pass `originalQuery` as the queryHint, never `items[0].platform`.

Replace this line:

```javascript
      : checkDisambiguation(primaryTitle, items[0]?.platform || originalQuery);
```

With:

```javascript
      // WHY: Always use the user's original query for disambiguation, not the LLM's
      // guessed platform. Passing items[0].platform would make extractPlatformFromQuery
      // think the user specified a platform, suppressing legitimate "which platform?" prompts.
      : checkDisambiguation(primaryTitle, originalQuery);
```

---

## FIX 3: resolveFromCatalog SINGLE-PLATFORM CLARIFY (🔴 BUG)

**Problem:** In `resolveFromCatalog()` (around line 349), when the LLM returns a platform that doesn't match the catalog entry but only ONE platform exists for that title, the function returns `{ status: 'clarify' }` instead of auto-selecting the only available platform.

Example: LLM says "Super Mario Bros." on "Sony Playstation" (wrong), but the catalog only has it on "Nintendo Entertainment System". Current code returns `clarify` with `available: ['Nintendo Entertainment System']` — forcing the kid to answer "which platform?" when there's only one option.

**Fix:** Add a check after the platform mismatch: if `available.length === 1`, return `hit` with the sole platform.

In the `resolveFromCatalog` function, find this block:

```javascript
  const available = Object.keys(entry.platforms || {});
  if (!rawPlatform && available.length === 1) {
    const onlyPlatform = available[0];
    return {
      status: 'hit',
      title: entry.display,
      platform: onlyPlatform,
      compositeKey: entry.platforms[onlyPlatform],
    };
  }

  return { status: 'clarify', title: entry.display, available };
```

Replace with:

```javascript
  const available = Object.keys(entry.platforms || {});
  // WHY: If only one platform exists for this title, auto-select it regardless of
  // whether the LLM guessed wrong or the user didn't specify. Asking "which platform?"
  // when there's only one option is a bad UX for kids at an arcade cabinet.
  if (available.length === 1) {
    const onlyPlatform = available[0];
    if (rawPlatform) {
      console.log(`[Dewey Catalog] Platform "${rawPlatform}" not found for "${entry.display}", auto-selecting sole platform: ${onlyPlatform}`);
    }
    return {
      status: 'hit',
      title: entry.display,
      platform: onlyPlatform,
      compositeKey: entry.platforms[onlyPlatform],
    };
  }

  return { status: 'clarify', title: entry.display, available };
```

---

## FIX 4: SUPPRESS IMAGES ON CLARIFY (⚠️ HIGH PRIORITY)

**Problem:** When `resolveFromCatalog` returns `status: 'clarify'` (multiple platforms, no user preference), the primary item still goes through `resolveImageUrl()` which may attach a wrong-platform image before the user answers "which platform?"

**Fix:** In the POST handler, when `llmCatalogResolution.status === 'clarify'`, skip image resolution for the primary item.

Find the block around line 1237 (inside `items.map`):

```javascript
      } else {
        const resolverQueryHint = i === 0 && g.platform ? `${originalQuery} ${g.platform}` : originalQuery;
        resolved = await resolveImageUrl(title, resolverQueryHint);
      }
```

Replace with:

```javascript
      } else if (i === 0 && items[0].disambiguation_needed) {
        // WHY: When disambiguation is needed (multiple platforms available), do NOT resolve
        // images yet — we'd likely pick the wrong platform's artwork. Let the frontend ask
        // "which platform?" first, then re-query with the user's choice.
        resolved = { url: null, metadata: null };
        console.log(`[Dewey Search] Skipping image resolution for "${title}" — disambiguation needed (${(items[0].platforms_available || []).join(', ')})`);
      } else {
        const resolverQueryHint = i === 0 && g.platform ? `${originalQuery} ${g.platform}` : originalQuery;
        resolved = await resolveImageUrl(title, resolverQueryHint);
      }
```

---

## FIX 5: DELETE 226K GALLERY SCAN FALLBACK (⚠️ HIGH PRIORITY)

**Problem:** Lines approximately 1321–1332 contain a full scan of `artIndex.games` (130K+ entries) when the catalog lookup and direct key lookup both miss. This is O(130K) per request and can stall the cabinet.

**Fix:** Delete the full-scan block entirely. Post-rewrite, we rely on the catalog exclusively. If the catalog misses, so does gallery enrichment — that's acceptable.

Find and DELETE this entire block:

```javascript
      if (!gameEntry && artIndex?.games) {
        // Robust exact title + platform scan (handles punctuation/ spacing variants in keys)
        const targetTitle = tkey;
        const targetPlat = plat;
        for (const [k, g] of Object.entries(artIndex.games)) {
          if (g && g.title && g.title.toLowerCase().trim() === targetTitle &&
              (g.platform || '').toLowerCase().trim() === targetPlat) {
            gameEntry = g;
            break;
          }
        }
      }
```

Replace with a log-only fallback:

```javascript
      if (!gameEntry) {
        // WHY: Post-rewrite, catalog is the only lookup path. The old 226K full-scan
        // fallback was O(130K) per request and could stall the cabinet. If catalog misses,
        // gallery enrichment is skipped — acceptable tradeoff for performance.
        console.log(`[Dewey Search] Gallery enrichment skipped — no catalog entry for "${primary.title}" (${plat || 'no platform'})`);
      }
```

---

## FIX 6: MEMOIZE catalogPlatformNames (⚠️ HIGH PRIORITY)

**Problem:** `catalogPlatformNames()` iterates the entire catalog (~63K entries) to collect ~100 unique platform names. It's called inside `canonicalPlatform()`, which can be called multiple times per request.

**Fix:** Compute platform names once at index load and cache them.

Find the `catalogPlatformNames` function:

```javascript
function catalogPlatformNames(index = artIndex) {
  const platforms = new Set();
  for (const entry of Object.values(index?.catalog || {})) {
    for (const platform of Object.keys(entry?.platforms || {})) {
      platforms.add(platform);
    }
  }
  return Array.from(platforms);
}
```

Replace with a memoized version:

```javascript
// WHY: catalogPlatformNames iterates ~63K catalog entries to extract ~100 unique platforms.
// Memoize at index load so canonicalPlatform() doesn't re-scan on every call.
let _cachedCatalogPlatforms = null;

function catalogPlatformNames(index = artIndex) {
  if (_cachedCatalogPlatforms) return _cachedCatalogPlatforms;
  const platforms = new Set();
  for (const entry of Object.values(index?.catalog || {})) {
    for (const platform of Object.keys(entry?.platforms || {})) {
      platforms.add(platform);
    }
  }
  _cachedCatalogPlatforms = Array.from(platforms);
  return _cachedCatalogPlatforms;
}
```

Also, inside `loadArtIndex()`, after `artIndex = JSON.parse(raw)`, add:

```javascript
      _cachedCatalogPlatforms = null; // bust memo on reload
```

---

## FIX 7: ADD GAME BOY COLOR TO PLATFORM_MAP (⚠️ HIGH PRIORITY)

**Problem:** The system prompt lists "Nintendo Game Boy Color" as a valid platform, but `PLATFORM_MAP` has no entry for it. If the LLM returns "Nintendo Game Boy Color", `canonicalPlatform()` may fail to resolve it.

**Fix:** Add these entries to `PLATFORM_MAP`, near the existing Game Boy entries:

```javascript
  'game boy color': 'Nintendo Game Boy Color',
  'gameboy color': 'Nintendo Game Boy Color',
  'gbc': 'Nintendo Game Boy Color',
```

---

## FIX 8: QUERY LENGTH CAP (⚠️ CONCERN)

**Problem:** No length cap on user queries. A very long query gets sent directly to the LLM with a 20s timeout. On an arcade cabinet this wastes resources.

**Fix:** At the top of the POST handler, after the empty-query check, add a length cap:

```javascript
    if (!query || typeof query !== 'string' || query.trim().length === 0) {
      return res.status(400).json({ error: 'query string required' });
    }

    // WHY: Arcade cabinet queries are spoken sentences — anything over 500 chars is
    // likely garbage, a paste attack, or a stuck microphone. Cap early to save LLM cost.
    if (query.trim().length > 500) {
      return res.status(400).json({ error: 'query too long (max 500 characters)' });
    }
```

---

## FIX 9: CLEAN UP STALE COMMENTS (MINOR)

**Problem:** `lookupGameInIndex` (around line 548-549) still has a stale numbered comment from the old flow.

Find:

```javascript
 * This function is a pure catalog lookup. No plain-title fallback, no scoring, no pre-LLM search.
 *   4. Return null if nothing matches (game not in archive → caller falls back to wiki/resolveImageUrl)
```

Replace with:

```javascript
 * This function is a pure catalog lookup. No scoring, no pre-LLM search.
 * Returns null if nothing matches (game not in archive → caller falls back to wiki/resolveImageUrl).
```

---

## FILES

```
c:\Users\Dad's PC\Desktop\AI-Hub\
└── gateway/
    └── routes/
        └── deweySearch.js    ← THE ONLY FILE TO EDIT
```

---

## RULES

1. **ONE FILE ONLY:** `gateway/routes/deweySearch.js`
2. Apply fixes in order (1 → 9). Each fix is independent.
3. **Human-readable WHY comments** on every change.
4. **Commit locally** after all fixes. Do not push. Message: `fix(dewey): audit fixes — phrase matching, disambiguation, gallery scan, memoization`
5. The file should stay roughly the same size (small net decrease from deleted scan block).
6. Do NOT touch: the system prompt, the LLM call logic, the hardware routing, resolveLocalImage, resolveImageUrl, Wikipedia functions, or exports.

---

## SUCCESS CRITERIA

After your changes:
1. `detectImageIntent("shadow")` → `default` (not `flyer`)
2. `detectImageIntent("show me cabinet pictures")` → `cabinet` (not `box`)
3. `resolveFromCatalog("Super Mario Bros.", "Sony Playstation")` with only NES in catalog → `hit` (not `clarify`)
4. Disambiguation check uses `originalQuery`, never LLM platform
5. No 226K scan in gallery enrichment
6. `catalogPlatformNames()` only scans once per index load
7. "Nintendo Game Boy Color" resolves via PLATFORM_MAP
8. Queries over 500 chars rejected with 400

---

## IMPORTANT: Read the ENTIRE file first

Before making any changes, read `gateway/routes/deweySearch.js` end-to-end. Understand the current flow. Then apply fixes in order.
