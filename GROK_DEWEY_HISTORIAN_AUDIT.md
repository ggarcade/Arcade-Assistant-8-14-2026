# GROK AUDIT ORDER: Dewey Full System Audit — "What's Blocking the Historian?"

**Author:** Antigravity (Architect)  
**Date:** 2026-06-24  
**Mode:** READ-ONLY deep audit. You may NOT modify any files.  
**Output:** A structured report with line-level findings, severity ratings, and a prioritized blocker list.

---

## Mission

Dewey is G&G Arcade's AI Historian — an interactive museum guide for an arcade cabinet. He should be able to:
1. Show arcade cabinet galleries (photos, videos, marquees, control panels, flyers, circuit boards)
2. Tell stories about any game's history with kid-safe narration (ages 8-14)
3. Handle platform switching ("now show me the console version")
4. Cross-reference related games mentioned in his narration
5. Answer general gaming culture questions via Wright (cloud grounded search)
6. Fall back gracefully when data is missing

**Your job:** Audit the ENTIRE Dewey codebase and produce a line-level report of everything that is a blocker, a bug, dead code, a divergence, or a missing feature. Greg wants Dewey to be **A1 quality** — a historian that works perfectly on the arcade cabinet.

---

## The Dewey Codebase (Full Inventory)

### PRODUCTION (W: drive — Master Build, what runs on the cabinet)

| File | Lines | Role |
|------|-------|------|
| `W:\...\gateway\routes\deweySearch.js` | 1,039 | **Primary search router** — hybrid: hardware → arcade media → cloud grounded → V2 fallback |
| `W:\...\gateway\routes\deweyResolve.js` | 950 | **Media resolver** — LLM-first entity resolution, web fallback, media type selection |
| `W:\...\gateway\services\launchboxIndex.js` | 3,051 | **Index service** — LaunchBox XML → in-memory index, subject extraction, arcade media resolver, title scanner |
| `W:\...\gateway\services\deweySearchV2.js` | 909 | **V2 archive search** — SQLite FTS5 catalog, exact/fuzzy matching, similarity scoring |
| `W:\...\gateway\services\deweyWebImageFallback.js` | 172 | **Web fallback** — image search when local media is missing |
| `W:\...\gateway\data\dewey_art_index.json` | 152MB | **Art index** — 130K+ games, 327K images, 1,729 arcade cabinets |
| `W:\...\gateway\tests\dewey_media_resolver.spec.js` | ~1,000 | Tests for resolve route |
| `W:\...\gateway\tests\dewey_resolve_route.spec.js` | ~1,000 | Tests for resolve route |
| `W:\...\gateway\tests\dewey_search_v2.spec.js` | ~1,000 | Tests for V2 search |
| `W:\...\gateway\tests\tts.dewey_profile.spec.js` | ~100 | TTS profile tests |

### DEVELOPMENT (C: drive — AI-Hub repo, what's in git)

| File | Lines | Role |
|------|-------|------|
| `C:\...\gateway\routes\deweySearch.js` | 1,393 | ⚠️ **DIVERGENT COPY** — different architecture from W: version |
| `C:\...\gateway\routes\deweyImages.js` | 68 | Image serving route |
| `C:\...\backend\routers\dewey.py` | 969 | **Python backend** — profile management, chat streaming, media evidence injection |
| `C:\...\backend\routers\dewey_chat.py` | 485 | **Chat backend** — conversation orchestration, TTS coordination |
| `C:\...\frontend\src\panels\dewey\DeweyPanel.jsx` | 1,595 | **Frontend panel** — gallery rendering, search calls, streaming, routing chips |
| `C:\...\frontend\src\panels\dewey\DeweyPanel.css` | ~800 | Gallery styling |
| `C:\...\frontend\src\services\deweySearchClient.js` | 31 | **Search client** — `searchArcadeLore()` → `/api/dewey/search` |
| `C:\...\frontend\src\services\deweyClient.js` | 153 | **Dewey API client** — profile CRUD |
| `C:\...\prompts\dewey.prompt` | 58 | **System prompt** — Dewey persona, capabilities, routing, media mode |
| `C:\...\prompts\dewey_knowledge.md` | 115 | **Knowledge base** — gaming history context |
| `C:\...\config\dewey-source-policy.json` | 44 | **Source policy** — allowlist/blocklist (NOT loaded by code) |
| `C:\...\scripts\build-dewey-art-index.cjs` | 402 | **Index builder** — scans W: artwork folders → dewey_art_index.json |
| `C:\...\scripts\build-dewey-catalog.cjs` | ~500 | **Catalog builder** — builds SQLite FTS5 catalog for V2 |

---

## Audit Scope: 7 Sections

### Section 1: C: ↔ W: Divergence Analysis

The C: drive `deweySearch.js` (1,393 lines) and the W: drive `deweySearch.js` (1,039 lines) are DIFFERENT files with different architectures:

- **C: version** uses: `loadArtIndex()`, `loadLaunchboxCache()`, `searchCache`, `ensureConfigured`, imports `openaiChat`, `anthropicChat`, `fs`, `path`, hardcoded `W:\\` paths
- **W: version** uses: `launchboxIndex.js` imports (`resolveAllArcadeMedia`, `scanTextForArcadeTitles`, etc.), `deweySearchV2.js`, dependency injection via `routeDependencies()`, Wright grounded search persona

**Audit requirements:**
- Which version is the canonical truth? (W: is production, C: is in git — this is a problem)
- List every function that exists in C: but NOT in W: (dead code on C:?)
- List every function that exists in W: but NOT in C: (missing from git?)
- Are there features in the C: version that were intentionally replaced on W:, or accidentally lost?
- Is the C: version safe to replace wholesale with the W: version?

### Section 2: Data Flow Integrity

Trace the full data flow for these 5 scenarios end-to-end. For each, identify every file involved and any break points:

1. **"Show me the Pac-Man cabinet"** → should return arcade cabinet gallery from local index
2. **"What does the Dreamcast look like?"** → should return console hardware photos from local media
3. **"Tell me about Zelda"** → should go to Wright (cloud grounded search), return kid-safe history + Wikipedia image
4. **"Now show me the console version"** (after showing arcade cabinet) → platform switch detection
5. **"Show me NBA Jam"** → resolve arcade media, narrate, then cross-reference any mentioned titles

For each scenario, check:
- Does the query reach the correct handler? (line numbers)
- Does the handler return the correct response shape?
- Does the frontend (`DeweyPanel.jsx`) correctly render the response?
- Does the backend (`dewey.py`) correctly inject media evidence into the chat prompt?
- Are there any silent failures (swallowed errors, empty arrays returned as success)?

### Section 3: Dead Code & Unused Features

Find and list (with line numbers):
- Functions that are defined but never called
- Imports that are never used
- Constants/variables that are declared but never referenced
- Config files that are never loaded by any code (e.g., `dewey-source-policy.json` — is it actually read?)
- Regex patterns or Sets that are defined but whose matching path is never reached
- Any `TODO`, `FIXME`, `HACK`, `ponytail:`, or `WHY(...)` comments that indicate deferred work

### Section 4: Prompt & Persona Quality

Audit the Dewey system prompts:

**`prompts/dewey.prompt` (C: drive, 58 lines):**
- Is the prompt clear about Dewey's capabilities?
- Are the routing rules correct? (Chuck vs Wizard vs specialists)
- Is the JSON metadata block format well-specified?
- Does the prompt handle the "I can't show images" problem? (Dewey should NEVER say he can't show images)
- Are there contradictions between the prompt and the actual code behavior?
- Is the disambiguation rule (P5) correctly implemented in the search route?
- Is the evidence grounding rule (P6+P7) correctly implemented in `dewey.py`?

**`WRIGHT_GROUNDED_SEARCH_SYSTEM` (W: deweySearch.js, lines 75-127):**
- Is the safety filter comprehensive enough for ages 8-14?
- Is the source rules list consistent with `TRUSTED_SOURCE_DOMAINS` (line 389-406)?
- Is the JSON response format correctly enforced?
- Are there any prompt injection vulnerabilities? (User could craft a query that breaks the JSON output)

### Section 5: Error Handling & Resilience

For every `try/catch` block in the Dewey codebase:
- Does the catch block provide actionable error information?
- Are errors silently swallowed (logged but then returning empty `{ items: [] }` as if success)?
- Is there a distinction between "no results found" and "search is broken"?
- Does the frontend handle error responses from the gateway?
- Does the backend propagate errors correctly from the gateway to the frontend?

Specific known issues to verify:
1. **Telemetry null byte error** — `grounding_metadata` contains `\u0000` that PostgreSQL rejects. Is this handled anywhere?
2. **V2 FTS5 low recall** — known issue where SQLite FTS5 returns `miss` for titles like "Pac-Man" and "Zelda." Root cause?
3. **HotkeyBridge reconnect spam** — noisy logs when backend isn't running. Handled?

### Section 6: Test Coverage Gaps

For each file, list which functions have test coverage and which don't:

**W: drive tests:**
- `dewey_media_resolver.spec.js` — what does it cover? what's missing?
- `dewey_resolve_route.spec.js` — what does it cover? what's missing?
- `dewey_search_v2.spec.js` — what does it cover? what's missing?

**C: drive tests (if any):**
- `tests/backend/test_dewey_router.py` — what does it cover?
- `tests/backend/test_dewey_service.py` — what does it cover?
- `tests/frontend/deweyPanelA1Contracts.test.js` — does this exist? what does it cover?

### Section 7: Architectural Blockers for "Perfect Historian"

Based on all the above, produce a PRIORITIZED list of what needs to happen for Dewey to be A1:

Format each finding as:

```
[SEVERITY] [CATEGORY] — Title
  File: path/to/file.js:L123-L456
  Issue: What's wrong
  Impact: How this blocks the historian experience
  Fix: What needs to change (1-2 sentences)
```

Severity levels:
- 🔴 BLOCKER — Dewey is broken or produces wrong results for this case
- 🟠 MAJOR — Feature is degraded or missing, noticeable to users
- 🟡 MINOR — Technical debt, cleanup, or polish item
- ⚪ INFO — Observation, no action needed

Categories:
- DATA_FLOW — Query doesn't reach the right handler
- DIVERGENCE — C:/W: mismatch
- DEAD_CODE — Unused code
- PROMPT — Prompt issues
- ERROR_HANDLING — Poor error handling
- MISSING_FEATURE — Feature not implemented
- TEST_GAP — No test coverage
- PERFORMANCE — Speed or resource issue

---

## Files to Read

You MUST read these files in order. Do not skip any.

### W: drive (Production)
1. `W:\Arcade Assistant Master Build\Arcade Assistant Local\gateway\routes\deweySearch.js` (1,039 lines — READ ALL)
2. `W:\Arcade Assistant Master Build\Arcade Assistant Local\gateway\routes\deweyResolve.js` (950 lines — READ ALL)
3. `W:\Arcade Assistant Master Build\Arcade Assistant Local\gateway\services\launchboxIndex.js` (3,051 lines — READ ALL, this is the biggest file)
4. `W:\Arcade Assistant Master Build\Arcade Assistant Local\gateway\services\deweySearchV2.js` (909 lines — READ ALL)
5. `W:\Arcade Assistant Master Build\Arcade Assistant Local\gateway\services\deweyWebImageFallback.js` (172 lines — READ ALL)
6. `W:\Arcade Assistant Master Build\Arcade Assistant Local\gateway\tests\dewey_search_v2.spec.js` (SKIM for coverage map)
7. `W:\Arcade Assistant Master Build\Arcade Assistant Local\gateway\tests\dewey_media_resolver.spec.js` (SKIM for coverage map)
8. `W:\Arcade Assistant Master Build\Arcade Assistant Local\gateway\tests\dewey_resolve_route.spec.js` (SKIM for coverage map)

### C: drive (Development/Git)
9. `C:\Users\Dad's PC\Desktop\AI-Hub\gateway\routes\deweySearch.js` (1,393 lines — READ ALL for divergence comparison)
10. `C:\Users\Dad's PC\Desktop\AI-Hub\backend\routers\dewey.py` (969 lines — READ ALL)
11. `C:\Users\Dad's PC\Desktop\AI-Hub\backend\routers\dewey_chat.py` (485 lines — READ ALL)
12. `C:\Users\Dad's PC\Desktop\AI-Hub\frontend\src\panels\dewey\DeweyPanel.jsx` (1,595 lines — READ ALL)
13. `C:\Users\Dad's PC\Desktop\AI-Hub\frontend\src\services\deweySearchClient.js` (31 lines — READ ALL)
14. `C:\Users\Dad's PC\Desktop\AI-Hub\prompts\dewey.prompt` (58 lines — READ ALL)
15. `C:\Users\Dad's PC\Desktop\AI-Hub\prompts\dewey_knowledge.md` (115 lines — READ ALL)
16. `C:\Users\Dad's PC\Desktop\AI-Hub\config\dewey-source-policy.json` (44 lines — READ ALL)
17. `C:\Users\Dad's PC\Desktop\AI-Hub\scripts\build-dewey-art-index.cjs` (402 lines — READ ALL)

### Total: ~13,000 lines across 17 files

---

## Output Format

Your report should have this exact structure:

```markdown
# Dewey Historian Audit Report — 2026-06-24

## Executive Summary
[2-3 paragraphs: overall state, biggest risks, top 3 recommendations]

## Section 1: C: ↔ W: Divergence Analysis
[Detailed comparison with line numbers]

## Section 2: Data Flow Integrity
[5 scenario traces with line-level breakpoint analysis]

## Section 3: Dead Code & Unused Features
[List with line numbers]

## Section 4: Prompt & Persona Quality
[Prompt audit findings]

## Section 5: Error Handling & Resilience
[Every try/catch reviewed]

## Section 6: Test Coverage Gaps
[Coverage map per file]

## Section 7: Prioritized Blocker List
[All findings sorted by severity, with line numbers and fix descriptions]

## Appendix: Full Function Inventory
[Every exported function across all Dewey files, with line numbers and whether it's tested]
```

---

## Rules

1. **Line numbers are MANDATORY.** Every finding must include the file path and line range.
2. **Do NOT modify any files.** This is a read-only audit.
3. **Do NOT skip files.** Read every file listed above.
4. **Be honest.** If something works well, say so. Don't invent problems.
5. **Focus on blockers.** Greg wants to ship Dewey as a perfect historian. What's stopping that?
6. **Note ponytail: comments.** These mark intentional simplifications with documented upgrade paths.

---

## Context From Previous Audits

Previous sessions identified these known issues. Verify whether they're fixed or still present:

1. ~~PHRASE_TO_MEDIA_TYPE substring matching~~ — believed fixed in V2 architecture
2. ~~checkDisambiguation wrong queryHint~~ — believed fixed
3. **V2 FTS5 returns `miss` for known titles** — STILL PRESENT as of June 22
4. **Telemetry null byte error** (`\u0000` in grounding_metadata) — STILL PRESENT as of June 22
5. **`dewey-source-policy.json` is never loaded by code** — STILL PRESENT, policy is hardcoded in `TRUSTED_SOURCE_DOMAINS` Set
6. **W: drive has 59 uncommitted files** — STILL PRESENT as of June 23

---

## Execution

Read all 17 files. Produce the report. Be thorough. Be brutal. Be specific.

**This audit determines Dewey's ship readiness.**
