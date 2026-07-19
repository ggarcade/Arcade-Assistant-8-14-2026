# CODEX CONTEXT BRIEF — Arcade Assistant (Living Document)

**Last Updated:** 2026-06-22
**Maintained By:** Antigravity (Lead Architect)
**Paste this at the TOP of every Codex work order.**

---

## WHO YOU ARE AND WHERE YOU ARE

You are working on the **Arcade Assistant** — a touchscreen kiosk system for G&G Arcade (a registered business). Each arcade cabinet runs a local Node.js/Python backend with a React frontend, connected to Supabase Edge Functions for AI.

**Workspace:** `W:\Arcade Assistant Master Build\Arcade Assistant Local\`
**Supabase Project:** `zlkhsxacfyxsctqpvbsh`
**Branch:** `master`
**Do NOT touch the C: drive** (`c:\Users\Dad's PC\Desktop\AI-Hub\`) — that is the dev repo managed by the Lead Architect.

---

## THE PRODUCT

Kids ages 8-14 walk up to arcade cabinets and interact via touchscreen and voice. The system has these major panels:

| Panel | What It Does | Status |
|-------|-------------|--------|
| **Dewey** (Arcade Historian) | Answers game/console questions, shows images | 🔧 Active development |
| **Engineering Bay** | AI personas for technical game help | ✅ Production |
| **LoRa** (Crash Patterns) | Analyzes game crash patterns | ✅ Production |
| **Score Announcer** | Reads scores via vision OCR | ✅ Production |
| **Console Wizard** | Emulator controller configuration | ✅ Production |
| **LaunchBox** | Game library management | ✅ Production |

---

## ARCHITECTURE DECISIONS (follow these, don't override)

### 1. Dewey = Hybrid Search (decided 2026-06-22)

```
User query → Hardware? → YES → Local photos (W: drive) → Return
                       → NO  → Gemini 3.5 Flash + Google Search grounding → Return
                                    ↓ (fails)
                              V2 archive fallback → Return
```

- **Local:** Cabinet/console hardware photos ONLY (30+ consoles, curated on W: drive)
- **Cloud:** EVERYTHING else — game info, history, images, trivia → Gemini with Google Search grounding
- **Why:** Local entity resolution across 226K entries was too complex for the timeline. Google already indexes all game knowledge. Use each system where it's strongest.
- **Do NOT** build new local game lookup systems, scoring engines, or catalog normalization. That approach was tried for a week and abandoned.

### 2. Model = gemini-3.5-flash (migrated 2026-06-22)

- ALL model references are `gemini-3.5-flash` (18 references across 15 files)
- `GEMINI_MODEL` env var takes precedence everywhere — hardcoded values are fallback defaults
- The old `gemini-2.5-pro` and `gemini-2.0-flash` are being sunset
- 3.5 Flash = faster, cheaper, better for arcade cabinet UX

### 3. Grounding via Supabase Edge → Gemini API

```
Cabinet → Supabase Edge Function (gemini-proxy) → Gemini 3.5 Flash
```

- The `gemini-proxy` Edge Function handles auth, rate limiting, and Google Search grounding
- Callers pass `grounding: true` to enable Google Search
- The proxy adds `{ google_search: {} }` to the Gemini tools array
- Grounding metadata (search queries, source chunks) flows back to the caller

### 4. Future: Agent Builder migration (NOT YET — don't build this)

We plan to migrate heavy services to Vertex AI Agent Builder with data stores to use $1,000 in GenAI credits. **This is planned but NOT started.** Do not build Agent Builder integrations unless explicitly told to.

---

## CODE STANDARDS (Ponytail — Lazy Senior Dev)

Every line of code must pass the Decision Ladder:
1. Does this need to exist at all? → Skip it.
2. Stdlib does it? → Use stdlib.
3. Native platform feature covers it? → Use native.
4. Already-installed dependency solves it? → Use it.
5. Can it be one line? → One line.
6. Only then: Write the minimum code that works.

**Rules:**
- No abstractions nobody asked for
- No new dependencies if avoidable
- Deletion over addition
- Boring over clever
- Fewest files possible
- Mark shortcuts with `// ponytail:` comments

**Never lazy about:** Input validation, error handling, security (RLS), accessibility.

---

## SCOPING RULES

1. **3-file max per work order** unless explicitly approved for more
2. **Do NOT touch:** frontend styling, `.gitignore`, `package.json` (unless adding a required dependency), `CLAUDE.md`, `AGENTS.md`
3. **Do NOT commit or push** — the Lead Architect handles git operations
4. **Do NOT create new abstractions** — use existing patterns. If you think a new abstraction is needed, stop and report.
5. **WHY comments** on every non-obvious block
6. **Tests required** for new logic — extend existing spec files, don't create new ones unless necessary

---

## CURRENT STATE (as of 2026-06-22)

### What's Working
- Hybrid Dewey search (local hardware + grounded cloud) — 19/19 tests passing
- All model references migrated to gemini-3.5-flash
- Console hardware photo lookup (30+ consoles)
- Engineering Bay, LoRa, Score Announcer, Console Wizard — all production

### What's Uncommitted on W:
- Dewey hybrid route (`gateway/routes/deweySearch.js` — 540 lines)
- Gemini adapter grounding support (`gateway/adapters/gemini.js`)
- V2 search service (`gateway/services/deweySearchV2.js` — 947 lines)
- Test spec (`gateway/tests/dewey_search_v2.spec.js` — 19 tests)
- Model migration (18 references across 15 files)
- 50+ other files from V2/chat work

### What's Pending
- gcloud re-authentication
- Live cabinet test of gemini-3.5-flash
- Billing verification (which SKU the API calls bill under)
- Git commit/push of all W: changes

---

## COST AWARENESS

- Each Gemini API call costs money. The arcade runs 24/7.
- Prefer fewer, more efficient calls over multiple small ones.
- Use `temperature: 0.2` for factual queries (lower = cheaper tokens in practice).
- Set reasonable `max_tokens` caps (900 for search, 1024 for chat, 512 for scores).
- The `grounding: true` flag adds Google Search cost — only enable it when the query needs web knowledge.
- Local lookups (hardware photos) cost $0 — always prefer local when the data exists locally.

---

## HOW TO REPORT

When finishing a work order:
1. List every file you modified with line counts (+added / -deleted)
2. State what tests you ran and their results
3. Note anything you chose NOT to do and why
4. If something seems wrong but is outside your scope, flag it — don't fix it silently

---

# WORK ORDER: Dewey Hybrid End-to-End Integration

## Goal
Verify the Dewey hybrid search system works end-to-end on W:, from frontend to backend. Fix any integration gaps so both paths produce usable results:
1. **Local hardware path**: "Show me the Dreamcast" → local console photo displayed in DeweyPanel
2. **Cloud grounded path**: "Tell me about Pac-Man" → Gemini grounded response displayed in DeweyPanel with source citations

## System Map (how data flows)

```
DeweyPanel.jsx
  ↓ searchArcadeLore(query)
  ↓
deweySearchClient.js
  ↓ POST /api/local/dewey/search { query }
  ↓
server.js (line 199)
  ↓ routes to deweySearchRoutes
  ↓
gateway/routes/deweySearch.js (540 lines, hybrid)
  ├─ Hardware? → resolveHardwareMediaQuery() from launchboxIndex.js → local items[]
  └─ Non-hardware? → geminiChat({ grounding: true }) → gemini.js adapter
       ↓
       gateway/adapters/gemini.js
         ↓ POST ${SUPABASE_URL}/functions/v1/gemini-proxy { grounding: true }
         ↓
       supabase/functions/gemini-proxy/index.ts
         ↓ adds { google_search: {} } to Gemini tools
         ↓ calls Gemini 3.5 Flash API
         ↓ returns response + grounding_metadata
       ↓
     deweySearch.js parses JSON → normalizeGroundedItems() → items[] response
  ↓
DeweyPanel.jsx receives { items[], sources[], grounding_metadata }
  ↓ buildArchiveCardsFromItems(items, 'lore_search') → InlineArchiveCard
```

## What Already Works (verified)
- Route mounted at `/api/local/dewey/search` (server.js line 199)
- Legacy alias at `/api/dewey/search` (server.js line 286)
- Frontend calls `POST /api/local/dewey/search` via `deweySearchClient.js`
- Hybrid route: hardware → local, non-hardware → Gemini grounded, V2 fallback
- `grounding: true` flows from adapter → proxy → Gemini API (field name matches)
- 19/19 unit tests pass
- `node --check` clean on all 3 gateway files

## What To Verify / Fix (3 files max)

### Task 1: Verify `resolveHardwareMediaQuery` returns the shape the hybrid route expects

The hybrid route's `hardwareSearchResult()` (line 344) expects:
```js
{ entity, game, images[], primaryMedia, video }
```

Check that `launchboxIndex.js:resolveHardwareMediaQuery()` (line 2992) returns this shape. If not, adapt `hardwareSearchResult()` in `deweySearch.js` to match what `resolveHardwareMediaQuery` actually returns.

### Task 2: Verify `normalizeGroundedItems()` output matches `buildArchiveCardsFromItems()` input

The frontend's `buildArchiveCardsFromItems(items, source)` at DeweyPanel.jsx line 509 calls `normalizeGalleryItem(item)` which expects:
```js
{ title, publisher, developer, year, genre, platform, description, image/imageUrl, source, sourceUrl, tags[], era }
```

The hybrid route's `normalizeGroundedItems()` (line 225) returns items with these fields. Verify the field names match. Pay special attention to:
- `image` vs `imageUrl` — frontend checks both (line 498: `item.image || item.imageUrl`)
- `source` — frontend uses this to determine `isWebMediaSource()` 
- `sourceUrl` — frontend checks `item.sourceUrl || item.source_url`

### Task 3: Verify the Supabase proxy is deployed with `grounding` support

The proxy at `supabase/functions/gemini-proxy/index.ts` on W: has `body.grounding` (line 258). But is this deployed? Check:
```bash
npx supabase functions list
```
If the deployed version is stale, redeploy:
```bash
npx supabase functions deploy gemini-proxy --project-ref zlkhsxacfyxsctqpvbsh
```

## Verification Plan

Run these 5 queries against the running gateway and report the full response:

| # | Query | Expected Path | Expected items[].sourceType |
|---|-------|--------------|---------------------------|
| 1 | `"Show me the Dreamcast"` | Local hardware | `local` |
| 2 | `"What does an NES controller look like?"` | Local hardware | `local` |
| 3 | `"Tell me about Pac-Man"` | Cloud grounded | `web` |
| 4 | `"What year did Sonic come out?"` | Cloud grounded | `web` |
| 5 | `"Robotron 2084 cabinet"` | Cloud grounded | `web` |

For each query, run:
```bash
curl -X POST http://localhost:8787/api/local/dewey/search \
  -H "Content-Type: application/json" \
  -H "x-scope: state" \
  -d '{"query":"<QUERY>"}'
```

### Success Criteria
- Queries 1-2 return `items[]` with `sourceType: 'local'` and a valid `image` URL starting with `/api/launchbox/image`
- Queries 3-5 return `items[]` with `sourceType: 'web'` and populated `title`, `description`, `sources[]`
- No 500s, no empty items on cloud path, no unhandled exceptions

## Scope Constraints
- Fix integration gaps in `deweySearch.js` only (response shaping)
- Do NOT modify `launchboxIndex.js`, `deweySearchV2.js`, or `DeweyPanel.jsx`
- Do NOT add new abstractions or helpers
- Do NOT commit, push, or deploy
- If the proxy needs redeployment, report it — do not deploy without approval
