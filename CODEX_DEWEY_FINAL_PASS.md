# CODEX WORK ORDER: Dewey "A1 Historian" Final Pass

**Author:** Antigravity (Architect), synthesized from Grok full-system audit (2026-06-24)
**Date:** 2026-06-24
**Working Directory:** `W:\Arcade Assistant Master Build\Arcade Assistant Local`
**Branch:** `master` (or current working branch on W:)
**Constraint:** Max 3 files per checkpoint. MUST stop and report before modifying more than 3.
**Audit Source:** `GROK_DEWEY_HISTORIAN_AUDIT.md` — Grok read all 17 Dewey files (~13,000 lines) and produced a 7-section report

---

## Mission

Dewey is "so close to being a perfect historian" (Greg, June 23). Grok's audit identified 2 blockers, 2 major issues, and 2 minor items. This work order addresses everything actionable on the W: drive in 4 checkpoints.

The **C: ↔ W: divergence** (Grok's #1 blocker) will be handled AFTER all W: improvements are done. Antigravity will reconcile C: by copying the finalized W: files to git. You do NOT touch C: drive files.

---

## Context Brief

### Architecture (what runs on the cabinet)

```
User voice query
  → POST /api/local/dewey/search
    → Hardware? → resolvePlatformHardwareMediaQuery() → local console photos
    → Arcade cabinet? → resolveAllArcadeMedia() → local gallery (cabinet, video, marquee, etc.)
    → Neither? → runGroundedSearch() → Wright persona, Gemini + Google Search grounding
    → Cloud fails? → searchDeweyArchive() → V2 SQLite FTS5 catalog fallback
  → Response flows to DeweyPanel.jsx → gallery cards + streaming chat + TTS
```

### Key Files on W:

| File | Lines | Role |
|------|-------|------|
| `gateway/routes/deweySearch.js` | 1,039 | Hybrid search router (the main route) |
| `gateway/routes/deweyResolve.js` | 950 | LLM-first media resolver |
| `gateway/services/launchboxIndex.js` | 3,051 | Index service — subject extraction, media resolution, title scanner |
| `gateway/services/deweySearchV2.js` | 909 | V2 FTS5 catalog — exact/fuzzy/similarity search |
| `gateway/services/deweyWebImageFallback.js` | 172 | Web image fallback |
| `gateway/tests/dewey_search_v2.spec.js` | ~1,000 | V2 + hybrid route tests (43 passing) |
| `gateway/tests/dewey_media_resolver.spec.js` | ~1,000 | Media resolver tests (46 passing) |

### What's Working (verified by Grok + live testing)

- ✅ Arcade gallery rendering (cabinet, video, marquee, controls, circuit, flyers)
- ✅ Hardware/console photo resolution (Dreamcast, NES, etc.)
- ✅ Wright grounded search for general game queries (kid-safe, source-filtered)
- ✅ Platform switch detection → Wright routing
- ✅ Related arcade title cross-referencing (scanTextForArcadeTitles)
- ✅ Garbage subject blocklist (20+ terms)
- ✅ TTS deferred until gallery confirmed
- ✅ 177 tests passing across all layers

---

## Checkpoint 1: V2 FTS5 Recall Fix (🔴 BLOCKER)

**Problem:** V2 FTS5 returns `miss` for canonical titles like "Pac-Man" and "Zelda." The exact path (`fetchExactRows`) relies on `title_key` and `compact` columns. The FTS path (`fetchFtsRows`) uses trigram MATCH. Normalization strips punctuation/hyphens, but "Pac-Man" → "pac man" doesn't reliably match index keys. Titles with "The" prefix ("The Legend of Zelda") also fail.

**Root cause (from Grok):** `deweySearchV2.js:763` (`fetchExactRows`) and `:794` (`fetchFtsRows`) — title key generation in catalog build doesn't produce enough normalized variants. `launchboxIndex.js:202` (`normalizeKey`) strips differently than V2's `normalizeText`/`compactText`.

**Files (3):**
1. `gateway/services/deweySearchV2.js`
2. `gateway/tests/dewey_search_v2.spec.js`
3. (if needed) `gateway/services/launchboxIndex.js`

**Changes:**

### 1a. Strengthen `fetchExactRows` in `deweySearchV2.js`

Current exact matching uses `title_key` and `compact` columns. Add these improvements:

```javascript
// In fetchExactRows (line ~763):
// Current: SELECT ... WHERE title_key = ? OR compact = ?
// Add: also try with hyphens stripped AND with "the " prefix stripped
// Example: "Pac-Man" → try "pac-man", "pac man", "pacman"
// Example: "The Legend of Zelda" → try "legend of zelda", "the legend of zelda"
```

Specific changes:
- Generate additional lookup keys: strip hyphens (`pac-man` → `pac man`), collapse spaces (`pac man` → `pacman`), strip "the " prefix
- Query with OR across all generated keys
- Do NOT change the normalization for catalog build — only broaden the query-side matching

### 1b. Add alias expansion for common problem titles

In the same `fetchExactRows` or a new `expandQueryAliases()` helper:

```javascript
// Known problematic titles that users say differently than they're indexed:
// "Pac-Man" / "Pac Man" / "Pacman" → all should find the same entry
// "Ms. Pac-Man" / "Ms Pac Man" / "Ms. Pac-Man" → same
// "Zelda" → "The Legend of Zelda"
// "Mario" → "Super Mario Bros." (when platform = NES/Arcade context)
```

This does NOT need to be a huge map. Keep it minimal — only add aliases for titles that have been observed failing in live testing.

### 1c. Add test fixtures

In `dewey_search_v2.spec.js`, add test cases:

```javascript
describe('FTS5 recall for canonical titles', () => {
  it('finds "Pac-Man" via exact match with hyphen normalization');
  it('finds "Zelda" via prefix-stripped match');
  it('finds "Ms. Pac-Man" with period and hyphen variations');
  it('finds "Donkey Kong" via exact match');
  it('finds short titles (4+ chars) like "Pong"');
});
```

**Success criteria:**
- `searchDeweyArchive("Pac-Man")` returns items (not miss)
- `searchDeweyArchive("Zelda")` returns items
- `searchDeweyArchive("Ms. Pac-Man")` returns items
- All existing 43 tests still pass
- New tests pass

**Stop and report after Checkpoint 1.**

---

## Checkpoint 2: Error Handling + Source Policy (🟠 MAJOR × 2)

**Problem A:** `deweyResolve.js:982-985` outer catch returns generic 500 `"resolve failed"` — swallows diagnostic details, hard to debug on cabinet.

**Problem B:** `dewey-source-policy.json` exists on C: drive with full allow/block rules but is never loaded. `TRUSTED_SOURCE_DOMAINS` in `deweySearch.js:388-406` is a hardcoded Set with a `ponytail:` comment noting the upgrade path.

**Files (3):**
1. `gateway/routes/deweyResolve.js`
2. `gateway/routes/deweySearch.js`
3. `gateway/tests/dewey_search_v2.spec.js` (or `dewey_resolve_route.spec.js` — whichever is more appropriate for the new test)

**Changes:**

### 2a. Structured error propagation in `deweyResolve.js`

At the outer catch (line ~982):

```javascript
// BEFORE (generic):
catch (error) {
  console.error('[Dewey Resolve] resolve failed:', error);
  return res.status(500).json({ error: 'resolve failed' });
}

// AFTER (structured, matches search router pattern):
catch (error) {
  const status = error?.status || 500;
  const code = error?.code || error?.name || 'resolve_failed';
  console.error('[Dewey Resolve] unexpected failure:', {
    code,
    message: error?.message || String(error),
    details: error?.details || {},
  });
  return res.status(status).json({
    error: code,
    message: error?.message || 'Dewey media resolution failed.',
    diagnostic: {
      reason: 'resolve_error',
      persona: 'dewey',
      code,
      details: error?.details || {},
    },
  });
}
```

Keep the same pattern used in `deweySearch.js` (`errorSummary()` helper). If `errorSummary` is not importable, inline the same shape.

### 2b. Load source policy from JSON OR delete the ponytail comment

**Option A (preferred, minimal):** Load `dewey-source-policy.json` at startup and build the `TRUSTED_SOURCE_DOMAINS` Set from it. This is the upgrade path the `ponytail:` comment already documents.

```javascript
// At module load (near line 388):
// 1. Try to load config/dewey-source-policy.json (relative to gateway root)
// 2. If found, extract allowlist.domains[].domain → build Set
// 3. If not found or parse error, fall back to current hardcoded Set
// 4. Remove the ponytail: comment (debt resolved)
```

**Option B (if file doesn't exist on W:):** Simply update the `ponytail:` comment to note the file is on C: only and the decision is to keep hardcoded for now. Change nothing else.

Check if `config/dewey-source-policy.json` exists on W: drive first. If yes, wire it. If no, leave the hardcoded Set and just update the comment.

### 2c. Add test for structured resolve error

In the appropriate test file, add:

```javascript
it('returns structured error with diagnostic on unexpected resolve failure', async () => {
  // Mock a throw from the resolve internals
  // Assert response has { error, message, diagnostic: { reason, persona, code } }
  // Assert status is 500 (or propagated from error)
});
```

**Success criteria:**
- Resolve errors now include diagnostic object (not just string "resolve failed")
- Source policy either loaded from JSON or comment updated
- All existing tests pass
- New error test passes

**Stop and report after Checkpoint 2.**

---

## Checkpoint 3: Prompt Alignment (🟡 MINOR)

**Problem:** `prompts/dewey.prompt` (C: drive, line 35-42) still references a legacy JSON metadata block format (`{ "title", "publisher", "year", ... }`) that the current gallery card implementation doesn't use. The gallery now uses `archiveCards` / inline gallery items from the search/resolve response, not a JSON block at the end of Dewey's chat response.

**NOTE:** This checkpoint modifies C: drive files. Antigravity will handle this directly. Codex does NOT need to do this checkpoint.

**Deferred to Antigravity.**

---

## Checkpoint 4: Phase 3A — Cross-Reference Related Cabinets

**Status:** Work order already exists at `CODEX_DEWEY_PHASE3.md`. Grok confirmed the infrastructure is in place:
- `scanTextForArcadeTitles` exists in `launchboxIndex.js:2996` ✅
- `RELATED_ARCADE_SCAN_MODE` handler exists in `deweySearch.js:856-893` ✅
- Frontend `appendRelatedArcadeGalleries` wiring exists in `DeweyPanel.jsx:1410` ✅

**Assessment from Grok:** "Solid. arcadeTitleMentionRegex avoids 'Asteroids-style'. Max 2 titles, arcade-only, longer-title preference."

**If time permits after Checkpoints 1+2**, execute `CODEX_DEWEY_PHASE3.md` as originally written. The infrastructure is verified and ready.

---

## Ponytail Rules (MANDATORY)

All code must follow the Ponytail decision ladder:
1. Does this need to exist at all? → YAGNI: skip it
2. Stdlib does it? → Use stdlib
3. Native platform feature covers it? → Use native
4. Already-installed dependency solves it? → Use it
5. Can it be one line? → One line
6. Only then: → Write the minimum code that works

**Specific constraints:**
- No new dependencies
- No abstractions nobody asked for
- Deletion over addition
- Mark intentional simplifications with `ponytail:` comments
- NEVER be lazy about: input validation, error handling, security, accessibility

---

## What NOT To Do

- Do NOT touch C: drive files. Antigravity handles C: ↔ W: reconciliation.
- Do NOT refactor launchboxIndex.js beyond what's needed for the FTS5 fix.
- Do NOT change the hybrid routing order (hardware → arcade → cloud → V2).
- Do NOT add new npm dependencies.
- Do NOT modify the Wright grounded search system prompt (it passed Grok's audit).
- Do NOT create new API endpoints.

---

## Verification

After each checkpoint:

```bash
cd "W:\Arcade Assistant Master Build\Arcade Assistant Local"
npm test -- gateway/tests/dewey_search_v2.spec.js
npm test -- gateway/tests/dewey_media_resolver.spec.js
npm test -- gateway/tests/dewey_resolve_route.spec.js
```

All tests must pass. Report results with counts.

---

## Execution Signal

**Checkpoint 1:** Cleared for immediate execution.
**Checkpoint 2:** Execute after Checkpoint 1 report is verified.
**Checkpoint 3:** Deferred to Antigravity.
**Checkpoint 4:** Execute if time permits after Checkpoint 2, using `CODEX_DEWEY_PHASE3.md`.

---

## Audit Findings Reference (from Grok)

| # | Severity | Category | Issue | Checkpoint |
|---|----------|----------|-------|------------|
| 1 | 🔴 BLOCKER | DIVERGENCE | C: vs W: deweySearch.js completely different | Antigravity (post-work) |
| 2 | 🔴 BLOCKER | DATA_FLOW | V2 FTS5 misses Pac-Man/Zelda class titles | **CP1** |
| 3 | 🟠 MAJOR | DEAD_CODE | dewey-source-policy.json never loaded | **CP2** |
| 4 | 🟠 MAJOR | ERROR_HANDLING | Resolve outer catch returns generic 500 | **CP2** |
| 5 | 🟡 MINOR | PROMPT | Prompt references legacy JSON metadata block | CP3 (Antigravity) |
| 6 | 🟡 MINOR | TEST_GAP | No real large-index smoke tests | Future |

---

## Summary for Codex

**You have 2 checkpoints to execute today:**

1. **Checkpoint 1** (FTS5 recall fix) — Make "Pac-Man" and "Zelda" findable. Broaden query-side matching in `fetchExactRows`. Add test fixtures. 3 files max.

2. **Checkpoint 2** (Error handling + source policy) — Structured errors in resolve. Wire or acknowledge source policy. 3 files max.

Both are clearly scoped, have explicit success criteria, and respect the 3-file constraint. The architecture is solid — you're polishing, not rebuilding.

**Cleared for Execution: Checkpoint 1.**
