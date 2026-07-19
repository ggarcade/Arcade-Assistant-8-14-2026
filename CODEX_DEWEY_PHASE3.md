# CODEX WORK ORDER: Phase 3 — Cross-Reference Related Arcade Cabinets

**Author:** Antigravity (Architect)
**Date:** 2026-06-23
**Branch:** `chore/golden-prep-2026-06`
**Working Directory:** `W:\Arcade Assistant Master Build\Arcade Assistant Local`
**Constraint:** Max 3 files per checkpoint. MUST stop and report before modifying more than 3.

---

## Feature Description

When Dewey talks about an arcade cabinet, he often naturally references other games in his narration.
Example: explaining Run and Gun, Dewey mentions NBA Jam as a comparison. Currently, Dewey shows
Run and Gun's gallery but does NOT show NBA Jam's media — even though it's right there in the index.

**Goal:** After Dewey's narration is assembled, scan the text for other known arcade titles in the
local index. For any matches, resolve their media and append them as a "Related Cabinets" section
below the primary gallery.

This is the "wonder and delight" feature — a kid asks about one game and discovers related games
they didn't know existed.

---

## How It Works

```
1. User: "Show me Run and Gun"
2. Dewey resolves Run and Gun gallery → cabinet, video, marquee, etc. (existing behavior)
3. Dewey generates narration: "...often compared to NBA Jam..."
4. POST-NARRATION SCAN: extract "NBA Jam" from Dewey's text
5. resolveAllArcadeMedia("NBA Jam") → found: true, 10 items
6. Append NBA Jam gallery as "Related: NBA Jam" below the Run and Gun gallery
7. User sees both cabinets and can scroll through both
```

---

## Implementation

### Step 1: Title Scanner (gateway/services/launchboxIndex.js)

Add a new exported function: `scanTextForArcadeTitles(text, excludeTitle = '')`

```javascript
export function scanTextForArcadeTitles(text, excludeTitle = '') {
  // Scan text against the title index for known arcade games
  // Return array of matched titles (max 2) excluding the primary subject
  // Only match titles on the "Arcade" platform
  // Use word-boundary matching to avoid false positives
  // Sort by longest match first to prefer "Ms. Pac-Man" over "Pac-Man"
}
```

Rules:
- Only scan against titles where `platformContextForGame(game) === 'arcade'`
- Exclude the primary subject (don't cross-reference the game we're already showing)
- Max 2 related titles per narration (don't flood the gallery)
- Require word boundaries (don't match "Asteroids" inside "master of Asteroids-style gameplay")
- Sort matches by title length descending (prefer specific titles over generic ones)
- Skip very short titles (< 4 chars) to avoid false positives

### Step 2: Post-Narration Cross-Reference (frontend/src/panels/dewey/DeweyPanel.jsx)

After the chat response text is fully assembled (NOT during streaming — wait for completion):

```javascript
// After final narration text is available:
const mentionedTitles = await scanForRelatedArcadeTitles(finalText, primaryTitle);
for (const title of mentionedTitles) {
  const related = await searchArcadeLore(title);
  if (isVerifiedLocalArcadeGalleryResult(related)) {
    appendRelatedGallery(title, related.items);
  }
}
```

Key constraints:
- Do NOT delay the primary gallery or narration — this fires AFTER everything is displayed
- The related gallery appears BELOW the primary content with a visual separator
- Label it clearly: "Related: NBA Jam" so the user knows it's a cross-reference
- If no related titles are found, do nothing (no empty "Related" section)
- If resolveAllArcadeMedia returns found: false for a mentioned title, skip silently

### Step 3: Tests (tests/frontend/deweyPanelA1Contracts.test.js)

Add test contracts:
- "appends related arcade gallery when Dewey mentions another known cabinet in narration"
- "limits related cross-references to 2 titles maximum"
- "does not cross-reference the primary subject against itself"
- "does not delay primary gallery or narration for cross-reference resolution"

---

## File Scope (Phase 3A — max 3 files)

1. **`gateway/services/launchboxIndex.js`** — `scanTextForArcadeTitles()` function
2. **`frontend/src/panels/dewey/DeweyPanel.jsx`** — post-narration cross-reference logic
3. **`tests/frontend/deweyPanelA1Contracts.test.js`** — test coverage

---

## What NOT To Do

- Do NOT scan during streaming — wait for complete text
- Do NOT delay the primary gallery render
- Do NOT show more than 2 related cabinets (keep it focused)
- Do NOT cross-reference non-arcade titles (console games stay in Wright's domain)
- Do NOT create new API endpoints — use the existing search endpoint
- Do NOT add new dependencies

---

## Edge Cases

| Scenario | Expected |
|----------|----------|
| Dewey mentions a game not in the index | Skip silently, no error |
| Dewey mentions 5 games in narration | Show only the first 2 matches |
| Dewey mentions the same game he's already showing | Exclude it (it's the primary subject) |
| Short words that are also game titles (e.g. "Pong") | Only match if 4+ chars AND word boundary |
| Dewey doesn't mention any other games | No "Related" section appears at all |

---

## Success Criteria

1. Ask for "Run and Gun" → see Run and Gun gallery + Dewey's narration mentioning NBA Jam → NBA Jam gallery appears below
2. Ask for "Galaga" → if Dewey mentions Galaxian, Galaxian gallery appears below
3. Primary gallery and narration are NOT delayed
4. All existing tests still pass
5. All new tests pass

---

## Verification

```bash
npm test -- tests/frontend/deweyPanelA1Contracts.test.js tests/frontend/deweyMediaUtils.test.js
npm test -- gateway/tests/dewey_search_v2.spec.js
npm run build:frontend
```

---

## Execution Signal

**✅ CLEAR FOR EXECUTION: Phase 3A** (authorized 2026-06-24 09:46 ET by Greg)

### Context from Today (June 24)

A full Grok audit of all 17 Dewey files (~13,000 lines) confirmed Phase 3A infrastructure is ready:

- `scanTextForArcadeTitles` exists and works at `launchboxIndex.js:2996` ✅
- `RELATED_ARCADE_SCAN_MODE` handler exists in `deweySearch.js:856-893` ✅
- `resolveAllArcadeMedia` is production-verified ✅
- Grok assessment: *"Solid. arcadeTitleMentionRegex avoids 'Asteroids-style'. Max 2 titles, arcade-only, longer-title preference."*

Two prior checkpoints completed today on W: (71/71 tests passing):
- CP1: V2 FTS5 recall fix (broadened query-side matching for Pac-Man/Zelda class titles)
- CP2: Structured error propagation in deweyResolve.js outer catch

All existing tests green. Execute Phase 3A now.
