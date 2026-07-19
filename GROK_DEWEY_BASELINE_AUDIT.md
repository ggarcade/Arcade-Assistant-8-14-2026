# GROK DEWEY BASELINE AUDIT — Full End-to-End Assessment

**Date:** 2026-06-22
**Agent:** Grok (Composer 2.5 fast)
**Mode:** READ-ONLY AUDIT — do NOT modify any files
**Workspace:** `W:\Arcade Assistant Master Build\Arcade Assistant Local\`

---

## MISSION

Produce a structured baseline report of where Dewey (the Arcade Historian panel) stands right now. We need honest, specific findings — not a summary of what the code *should* do, but what it *actually* does. This report will be used to scope the final implementation pass.

---

## CONTEXT

Dewey is part of the Arcade Assistant — a touchscreen kiosk for G&G Arcade cabinets. Kids ages 8-14 ask Dewey questions about games and consoles. Dewey has been through a major architectural pivot:

**Old approach (abandoned):** Heuristic scorer that searched a 226K-entry local index. Spent 6 days debugging. Every fix broke something else.

**New approach (hybrid, in progress):**
```
User query → Hardware/console? → YES → Local photos (W: drive) → Return
                               → NO  → Gemini 3.5 Flash + Google Search grounding → Return
                                            ↓ (fails)
                                      V2 archive fallback → Return
```

**What's been done:**
- Hybrid route rewritten (deweySearch.js, 682 lines)
- Gemini adapter supports `grounding: true` (gemini.js, 255 lines)
- V2 search service built (deweySearchV2.js, 947 lines)
- 22 unit tests passing
- Local hardware path verified working (Dreamcast console, NES controller)
- Cloud path currently returns 503 (proxy contract mismatch — fix is staged, not deployed)
- Art index (`gateway/data/dewey_art_index.json`) does not exist on W: yet

---

## FILES TO AUDIT

Read these files in order. For each, report what you find against the checklist below.

### Core Route (the brain)
1. `gateway/routes/deweySearch.js` (682 lines) — the hybrid search route

### Adapters & Services
2. `gateway/adapters/gemini.js` (255 lines) — Gemini API adapter with grounding
3. `gateway/services/deweySearchV2.js` (947 lines) — V2 archive search with SQLite FTS5
4. `gateway/services/launchboxIndex.js` — specifically:
   - `HARDWARE_ENTITIES` array (line ~233) — what hardware is hardcoded
   - `matchHardwareEntity()` function (line ~270) — how hardware matching works
   - `resolveHardwareMediaQuery()` function (line ~2992) — hardware image resolution
   - `getPreferredPlatformsFromQuery()` — platform alias detection
   - `resolvePreferredMedia()` — media resolution pipeline

### Tests
5. `gateway/tests/dewey_search_v2.spec.js` — what's tested and what's not

### Supporting Config
6. `supabase/functions/gemini-proxy/index.ts` — the Supabase proxy (W: version)
7. `supabase/functions/_shared/auth.ts` — proxy authentication

---

## AUDIT CHECKLIST

For each section, give a verdict: ✅ PASS, ⚠️ CONCERN, or 🔴 BUG. Include line numbers.

### Section 1: Local Hardware Path
- [ ] How many console platforms are covered by `PLATFORM_HARDWARE_ALIASES`? List them all.
- [ ] How many special hardware entities are in `HARDWARE_ENTITIES`? List them.
- [ ] Does the hardware detection handle natural language? (e.g., "what does a Dreamcast look like", "show me the NES", "Nintendo 64 controller")
- [ ] What happens if a kid asks about a platform NOT in the aliases? (e.g., "show me the TurboGrafx-16")
- [ ] Does the hardware path correctly exclude arcade cabinet requests? (e.g., "Pac-Man cabinet" should NOT go through the console hardware path)
- [ ] Does `resolveHardwareMediaQuery` return the shape that `hardwareSearchResult()` expects? Check field names.

### Section 2: Cloud Grounded Search Path
- [ ] What does the system prompt tell Gemini? Is it appropriate for kids ages 8-14?
- [ ] Does the prompt instruct Gemini on trusted sources? Which ones?
- [ ] Does the prompt instruct Gemini to avoid unsafe content?
- [ ] What JSON shape does the prompt request from Gemini? Does `normalizeGroundedItems()` handle all fields?
- [ ] Is there any source filtering after Gemini returns results? (domain allowlist/blocklist)
- [ ] What happens if Gemini returns garbage JSON? Is parsing robust?
- [ ] What happens if the cloud path fails entirely? Does V2 fallback work?
- [ ] Is `grounding: true` correctly passed through the full chain? (route → adapter → proxy)

### Section 3: Arcade Cabinet Consistency
- [ ] If a kid says "show me the Pac-Man cabinet" — trace the EXACT code path. Where does it end up?
- [ ] If a kid says "Donkey Kong arcade" — trace the code path. Does it go local or cloud?
- [ ] The `Arcade/Arcade - Cabinet/` folder has thousands of images. Is any code path capable of looking up a specific game's cabinet photo from the local archive?
- [ ] Is there a gap between "console hardware" (handled locally) and "arcade game cabinet" (not handled locally)?

### Section 4: V2 Archive Fallback
- [ ] Does `deweySearchV2.js` load? What does it need? (`gateway/data/dewey_art_index.json`)
- [ ] What happens when the art index file is missing? Does it fail gracefully or crash?
- [ ] How does V2 search work? (SQLite FTS5? What's indexed?)
- [ ] What's the quality of V2 results? (Does it handle "Pac-Man", "Super Mario Bros NES", "Zelda"?)

### Section 5: Test Coverage
- [ ] What do the 22 tests actually cover?
- [ ] What's NOT tested? (List specific gaps)
- [ ] Are there integration tests or only unit tests?
- [ ] Are the cloud path tests mocked or live?

### Section 6: Data Dependencies
- [ ] List every file/path the system reads at runtime
- [ ] Which of those exist on W: right now?
- [ ] Which are missing?
- [ ] Is the `DEWEY_ART_ROOT` path correct for W:?

### Section 7: Golden Drive Readiness
- [ ] If we cloned W: to a cabinet drive today, would Dewey work at all?
- [ ] What would be broken?
- [ ] What env vars / secrets are required?
- [ ] Is there any hardcoded path that would break on a different drive letter?

---

## REPORT FORMAT

Use this structure:

```
## Executive Summary
One paragraph: what works, what's broken, what's missing.

## Section 1: Local Hardware Path
[findings with line numbers and verdicts]

## Section 2: Cloud Grounded Search Path
[findings with line numbers and verdicts]

... (sections 3-7)

## Risk Register
| # | Risk | Severity | Location | Recommendation |
|---|------|----------|----------|----------------|

## Missing Pieces (Prioritized)
1. [highest priority gap]
2. ...

## Verdict
One sentence: is Dewey ready for the golden drive? What's the shortest path to "yes"?
```

---

## SCOPE CONSTRAINTS

- **READ ONLY** — do not create, modify, or delete any files
- **W: drive only** — do not look at C: drive
- **No git operations** — do not commit, push, or pull
- **No network calls** — do not curl endpoints or test live
- **Be specific** — line numbers, function names, exact field names. Not "it looks like it might work."
- **Be honest** — if something is broken, say so. We need the truth, not encouragement.
