# GROK WORK ORDER: Index-First Resolver Redesign for Dewey

**Date:** 2026-06-19
**Priority:** CRITICAL — core architecture change
**Estimated Time:** 45-60 minutes
**Scope:** 1 file: `gateway/routes/deweySearch.js`
**Branch:** `master`

---

## CONTEXT: What You're Working On

You are working in the **Arcade Assistant** codebase at:
```
c:\Users\Dad's PC\Desktop\AI-Hub\
```

The file you are editing is the Dewey resolver:
```
c:\Users\Dad's PC\Desktop\AI-Hub\gateway\routes\deweySearch.js
```

**Dewey** is a chat-based AI that answers questions about retro video games and consoles. When a kid asks "Show me pictures of Sonic the Hedgehog," Dewey needs to:
1. Figure out which game/console they mean
2. Find the right images in a local artwork archive (226,000+ entries)
3. Send back the correct image + metadata

The artwork archive is indexed in `gateway/data/dewey_art_index.json`. Each entry has a composite key like `sonic the hedgehog|sega genesis` and contains image paths organized by media type (`box_front`, `cabinet`, `clear_logo`, `screenshot`, etc.).

---

## THE PROBLEM: Why Dewey Gives Inconsistent Answers

The current flow is:

```
User query → findBestGameEntryForQuery (scores ALL 226K entries) → LLM guesses metadata
→ Post-LLM title correction (tries to fix LLM's guess) → Image resolution → Display
```

This breaks because:

1. **The scorer scans 226K entries and picks ONE winner.** For "Sonic the Hedgehog," there are 70+ entries across 10 platforms (Genesis, GBA, Game Gear, Master System, PS3, Hacked Games, etc.). The scorer uses word overlap + heuristic bonuses (arcade +20, Genesis +30) to pick one, but these heuristics are fragile and game-specific.

2. **The LLM doesn't know what's in the index.** It guesses titles and platforms from its own knowledge, which may not match the index keys. Then 100+ lines of post-LLM correction code tries to fix the guess.

3. **Follow-up queries lose context.** "Show me the control panel" has no game title — the resolver gets an empty search and returns nothing.

4. **The plain key `sonic the hedgehog` (without platform) resolves to a WRONG entry** — it hits a Future Pinball entry due to index key pollution.

---

## THE FIX: Search Index First, Give LLM a Short List

### New flow:

```
User query → searchIndexCandidates (fuzzy match → top 5 results)
           → If 1 clear winner: resolve image directly, ask LLM for description only
           → If ambiguous: inject candidate list into LLM prompt, let LLM pick from REAL data
           → Image resolution uses the resolved entry directly (no re-lookup)
```

### Why this is better:

- The LLM never guesses a title that doesn't exist in the index
- Disambiguation shows real platforms we actually have images for (not imagined ones)
- No more 226K full-scan on every query — we search once, smartly
- Follow-ups can carry the resolved entry forward

---

## STEP 1: Read the file from disk FIRST

Before making ANY changes, read the full content of:
```
gateway/routes/deweySearch.js
```

Find and understand these existing functions (approximate line numbers):
- `findBestGameEntryForQuery()` (~line 495) — the current scorer
- `resolveLocalImage()` (~line 605) — image resolution
- `resolveImageUrl()` (~line 854) — unified image resolver
- `SEARCH_SYSTEM_PROMPT` (~line 1086) — the LLM system prompt
- `router.post('/')` (~line 1117) — the main route handler

---

## STEP 2: Add `findTopCandidates()` function

Add this new function AFTER `findBestGameEntryForQuery()` (after approximately line 607). This is the core of the index-first approach.

**WHY:** Instead of returning only the single best match (which may be wrong), we return the top N candidates with their platforms and available media types. This gives the LLM (and the resolver) real choices to work with.

```javascript
/**
 * INDEX-FIRST SEARCH: Find top N game candidates from the art index.
 * WHY: The old approach scanned 226K entries and returned ONE winner using fragile
 * heuristics (arcade +20, Genesis +30 for Sonic, etc.). This meant "Sonic the Hedgehog"
 * could resolve to a Future Pinball entry, GBA port, or arcade version depending on
 * which heuristic fired. The fix: return the TOP candidates and let the caller (or LLM)
 * pick from real data.
 *
 * Returns an array of { title, platform, score, mediaTypes } sorted by score descending.
 * The caller can use this to:
 *   - Pick the top match if the score gap is large (clear winner)
 *   - Ask the LLM to disambiguate if multiple entries score similarly
 *   - Inject the candidate list into the LLM prompt so it picks from REAL entries
 */
function findTopCandidates(queryHint, intent, limit = 5) {
  if (!artIndex?.games || !queryHint || queryHint.trim().length < 2) return [];

  const prios = IMAGE_TYPE_PRIORITIES[intent] || IMAGE_TYPE_PRIORITIES.default;
  const platformHint = extractPlatformFromQuery(queryHint);
  const results = [];

  for (const [indexKey, game] of Object.entries(artIndex.games)) {
    if (!game || !game.title) continue;

    // Skip junk/polluted entries
    if (indexKey.startsWith('.') || indexKey.includes('default-') || indexKey.includes(' import')) continue;

    // Platform constraint: if user specified a platform, only show entries from that platform
    if (platformHint) {
      const gamePlatform = (game.platform || '').toLowerCase();
      const wanted = platformHint.toLowerCase();
      if (gamePlatform !== wanted) continue;
    }

    let score = scoreGameMatch(queryHint, game.title, indexKey);

    // Arcade preference when no platform specified (existing behavior, kept for backward compat)
    if (!platformHint && (game.platform || '').toLowerCase() === 'arcade') {
      score += 20;
    }

    // Check which media types this entry actually has
    const availableMedia = [];
    for (const p of ['box_front', 'cabinet', 'clear_logo', 'screenshot', 'marquee', 'cart_front', 'disc', 'fanart']) {
      if (game.images?.[p]?.length > 0) availableMedia.push(p);
    }

    // Bonus for entries that have the requested media type
    for (const p of prios) {
      if (game.images?.[p]?.length > 0) {
        score += 10;
        break;
      }
    }

    if (score >= 12) {
      results.push({
        title: game.title,
        platform: game.platform || 'Unknown',
        score,
        mediaTypes: availableMedia,
        indexKey,
        _entry: game  // carry the full entry for direct use (not re-looked-up)
      });
    }
  }

  // Sort by score descending, take top N
  results.sort((a, b) => b.score - a.score);

  // WHY: Deduplicate by title+platform to avoid showing "Sonic the Hedgehog (USA, Europe)"
  // and "Sonic the Hedgehog" from the same platform as separate choices.
  const seen = new Set();
  const deduped = [];
  for (const r of results) {
    const key = `${r.title.toLowerCase()}|${r.platform.toLowerCase()}`;
    // Also deduplicate entries that are region variants of the same base title
    const baseTitle = r.title.replace(/\s*\(.*?\)\s*/g, '').trim().toLowerCase();
    const baseKey = `${baseTitle}|${r.platform.toLowerCase()}`;
    if (!seen.has(key) && !seen.has(baseKey)) {
      seen.add(key);
      seen.add(baseKey);
      deduped.push(r);
    }
    if (deduped.length >= limit) break;
  }

  return deduped;
}
```

---

## STEP 3: Modify the main route handler to use `findTopCandidates()`

Find the pre-filter block in the `router.post('/')` handler (approximately lines 1131-1161). This is the section that starts with:
```javascript
    // === STRONGER PRE-FILTER: Resolve title from the local art index BEFORE the LLM call ===
```

**Replace the pre-filter logic** (from the `let preFilterIntent` line through the `preResolvedPlatform` assignment) with this:

```javascript
    // === INDEX-FIRST RESOLVER: Search the art index BEFORE the LLM call ===
    // WHY: The old approach asked the LLM to guess the game title, then tried to find
    // that guess in 226K entries. This caused "Sonic the Hedgehog" to resolve to
    // Future Pinball, GBA ports, or wrong platforms. The fix: search the index first
    // to get real candidates, then give the LLM the short list to work with.
    let preFilterIntent = detectImageIntent(query);
    const platHint = extractPlatformFromQuery(query);
    let preResolvedTitle = null;
    let preResolvedPlatform = null;
    let preResolvedEntry = null;  // NEW: carry the full entry to avoid re-lookup

    if (isConsoleHardwareQuery(query)) {
      preResolvedTitle = null;
      preResolvedPlatform = platHint;
      console.log(`[Dewey Search] Hardware query detected for ${platHint} - skipping game title prefilter, will use console wiki image`);
    } else {
      if (preFilterIntent === 'default') {
        preFilterIntent = 'box';
      }

      // INDEX-FIRST: Get top candidates from the art index
      const candidates = findTopCandidates(query, preFilterIntent, 5);

      if (candidates.length > 0) {
        const topScore = candidates[0].score;
        const runnerUpScore = candidates.length > 1 ? candidates[1].score : 0;
        const scoreGap = topScore - runnerUpScore;

        // WHY: If the top candidate has a big score lead (>= 15 points ahead of runner-up),
        // it's a clear winner — use it directly without asking the LLM to disambiguate.
        // If the scores are close, multiple entries are viable and the LLM should pick.
        if (scoreGap >= 15 || candidates.length === 1) {
          // Clear winner — use directly
          preResolvedTitle = candidates[0].title;
          preResolvedPlatform = candidates[0].platform;
          preResolvedEntry = candidates[0]._entry;
          console.log(`[Dewey Search] INDEX-FIRST: Clear winner "${preResolvedTitle}" (${preResolvedPlatform}) score=${topScore}, gap=${scoreGap}`);
        } else {
          // Ambiguous — let LLM pick from the candidate list
          // We still set the top candidate as default, but inject the list into the LLM prompt
          preResolvedTitle = candidates[0].title;
          preResolvedPlatform = candidates[0].platform;
          preResolvedEntry = candidates[0]._entry;
          console.log(`[Dewey Search] INDEX-FIRST: Ambiguous (${candidates.length} candidates, gap=${scoreGap}). Top: "${preResolvedTitle}" (${preResolvedPlatform})`);
          candidates.forEach((c, i) => console.log(`  [${i+1}] "${c.title}" (${c.platform}) score=${c.score} media=[${c.mediaTypes.join(',')}]`));
        }
      }
    }
```

---

## STEP 4: Inject candidate list into LLM prompt for ambiguous queries

Find the block where `llmUserContent` is built (approximately lines 1173-1184). This is the section that starts with:
```javascript
    // Build user message for LLM.
    let llmUserContent = query.trim();
```

**Replace the `else if (preResolvedTitle)` and `else` branches** with this:

```javascript
    // Build user message for LLM.
    let llmUserContent = query.trim();
    if (isConsoleHardwareQuery(query)) {
      llmUserContent = `This is a query about the physical ${preResolvedPlatform || 'console'} hardware/console itself (not a game). Original: "${query.trim()}". ` +
        `Return metadata for the console: title as the console name, description of its physical appearance, features, color, design. Do not mention games or box art.`;
    } else if (preResolvedTitle) {
      // INDEX-FIRST: Tell the LLM exactly what we found in the archive.
      // WHY: The LLM used to guess titles from its own knowledge, often picking games
      // or platforms that don't exist in our archive. Now we tell it: "This is what we have.
      // Describe THIS specific game." The LLM becomes a description engine, not a guessing engine.
      const candidates = findTopCandidates(query, preFilterIntent, 5);
      const topScore = candidates[0]?.score || 0;
      const runnerUpScore = candidates[1]?.score || 0;

      if (candidates.length > 1 && (topScore - runnerUpScore) < 15) {
        // Ambiguous: give the LLM the candidate list to pick from
        // WHY: Instead of the LLM guessing "GBA or Arcade?", it sees: "We have Sega Genesis
        // (box art, cart, screenshots), Arcade (box art only), GBA (box art, cart)."
        // It picks from REAL data, not imagination.
        const candidateList = candidates.slice(0, 5).map((c, i) =>
          `${i+1}. "${c.title}" on ${c.platform} [has: ${c.mediaTypes.join(', ')}]`
        ).join('\n');

        llmUserContent = `The user asked: "${query.trim()}"

I found these games in the local artwork archive that match:
${candidateList}

INSTRUCTIONS:
- Pick the MOST LIKELY match based on the user's words. If no platform was specified, prefer the most iconic/famous version.
- Return metadata for ONLY the chosen game. Set the "title" field to the EXACT title from the list above.
- Set a "platform" field matching the EXACT platform string from the list above.
- If the user clearly means a specific platform (they said "NES", "Genesis", etc.), pick that one.
- Do NOT pick a game/platform that isn't in the list above.`;
      } else {
        // Clear winner: tell the LLM to describe this specific game
        llmUserContent = `The exact title resolved from the local artwork archive is: "${preResolvedTitle}"${preResolvedPlatform ? ` (Platform: ${preResolvedPlatform})` : ''}. ` +
          `Original user query: "${query.trim()}". ` +
          `Return metadata ONLY for this exact title. Do not substitute a different base game.`;
      }
    } else {
      // No index match at all — let LLM handle freely (rare: modern games, general knowledge)
      llmUserContent = query.trim();
    }
```

---

## STEP 5: Use `preResolvedEntry` directly for image resolution

Find the image resolution block AFTER the LLM response is parsed (approximately lines 1355-1400, the section with `resolveImageUrl`).

Add this optimization at the START of the image resolution section, BEFORE `resolveImageUrl` is called:

```javascript
      // === INDEX-FIRST: Use pre-resolved entry directly for image resolution ===
      // WHY: The old flow resolved the title from the index, sent it to the LLM, got back
      // a (possibly different) title, then looked up the index AGAIN to find the image.
      // This double-lookup was fragile — the second lookup could find a different entry.
      // Now we carry the pre-resolved entry forward and use it directly.
      if (preResolvedEntry && !isConsoleHardwareQuery(query)) {
        const prios = IMAGE_TYPE_PRIORITIES[preFilterIntent] || IMAGE_TYPE_PRIORITIES.default;
        for (const imageType of prios) {
          const paths = preResolvedEntry.images?.[imageType];
          if (paths && paths.length > 0) {
            const first = paths[0];
            const relativePath = (typeof first === 'string') ? first : first.path;
            const directUrl = `/api/dewey/image?path=${encodeURIComponent(relativePath)}`;
            console.log(`[Dewey Search] INDEX-FIRST: Direct image from pre-resolved entry "${preResolvedTitle}" [${imageType}]: ${relativePath}`);
            // Set imageUrl on the primary item so it's used for gallery
            if (items.length > 0) {
              items[0].image = directUrl;
              items[0].mediaTypeDisplayed = imageType;
              items[0].isLocalArtwork = true;
              items[0].platform = preResolvedPlatform || items[0].platform;
            }
            break;
          }
        }
      }
```

**WHERE to put this:** Find the line that starts with `// Resolve image for the primary item` or the first call to `resolveImageUrl`. Put this block BEFORE that call, with a check: `if (items[0]?.image)` skip the old `resolveImageUrl` call, else fall through to the existing logic as a safety net.

---

## STEP 6: Commit locally

```bash
git add gateway/routes/deweySearch.js
git commit -m "feat(dewey): index-first resolver — search index before LLM, not after

ARCHITECTURE CHANGE: The old flow asked the LLM to guess a game title, then
searched 226K index entries to find that guess. This caused inconsistent results:
'Sonic the Hedgehog' could resolve to Future Pinball, GBA, or Arcade depending
on which scoring heuristic fired.

New flow: Search the index FIRST with findTopCandidates(), get the top 5 real
matches, then either use the clear winner directly or inject the candidate list
into the LLM prompt so it picks from REAL data (not imagination).

Changes:
- Add findTopCandidates() — returns top N scored entries with deduplication
- Pre-filter now uses candidates: clear winner (score gap >= 15) or ambiguous
- LLM prompt for ambiguous queries includes candidate list with platforms + media
- Pre-resolved entry carried forward directly for image resolution (no re-lookup)
- Old findBestGameEntryForQuery kept as fallback (not removed)"
```

**DO NOT push to remote.** Just commit locally.

---

## WHAT NOT TO DO

1. **DO NOT** remove `findBestGameEntryForQuery()`. Keep it as a fallback — the new code calls it if `findTopCandidates` returns empty.
2. **DO NOT** modify `DeweyPanel.jsx` or any frontend file in this work order.
3. **DO NOT** modify `build-dewey-art-index.cjs` or rebuild the index.
4. **DO NOT** change the `SEARCH_SYSTEM_PROMPT` constant. The candidate list is injected in the user message, not the system prompt.
5. **DO NOT** remove any existing scoring heuristics (arcade +20, Sonic +30). They still help within `findTopCandidates`.
6. **DO NOT** remove any console hardware detection logic. That path is separate and working.
7. **DO NOT** push to git. Commit locally only.

---

## VERIFICATION

After making changes, run the frontend build to verify no syntax errors:
```bash
cd frontend && npm run build
```

Then check the gateway can start:
```bash
node -e "require('./gateway/routes/deweySearch.js'); console.log('✅ deweySearch.js loads without errors');" 2>&1 | Select-Object -First 5
```

Then test the new function directly:
```bash
node -e "
// Quick test of findTopCandidates concept
const idx = require('./gateway/data/dewey_art_index.json');
const query = 'sonic the hedgehog';

// Simulate a search
const results = [];
for (const [k, g] of Object.entries(idx.games)) {
  if (!g || !g.title) continue;
  const t = g.title.toLowerCase();
  if (t === 'sonic the hedgehog' && g.platform) {
    const media = Object.keys(g.images || {}).filter(m => (g.images[m]||[]).length > 0);
    results.push({ title: g.title, platform: g.platform, media: media.join(',') });
  }
}
console.log('Exact title matches for Sonic the Hedgehog:');
results.forEach(r => console.log('  ', r.platform, '| media:', r.media));
"
```

---

## SUMMARY

| Aspect | Before | After |
|---|---|---|
| **Index search** | After LLM, as correction | Before LLM, as source of truth |
| **LLM role** | Guess the game title | Describe the game we already found |
| **Disambiguation** | LLM imagines options | LLM picks from real index entries |
| **Image resolution** | Re-lookup from LLM title | Direct from pre-resolved entry |
| **"Sonic the Hedgehog"** | Could resolve to Future Pinball | Returns top 5 real Sonic entries |
| **Heuristic hacks** | Keep growing (arcade +20, Sonic +30...) | Contained within candidates, not decision-making |
