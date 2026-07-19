# CODEX WORK ORDER: Dewey Production Hardening

**Date:** 2026-06-22
**Agent:** Codex
**Workspace:** `W:\Arcade Assistant Master Build\Arcade Assistant Local\`
**Constraint:** Do NOT touch C: drive, Supabase proxy, or frontend files.

---

## CONTEXT (read this first)

You are working on **Dewey**, the Arcade Historian panel in the Arcade Assistant. Kids ages 8-14 walk up to arcade cabinets and ask Dewey questions about games and consoles via touchscreen and voice.

Dewey uses a **hybrid search** architecture:

```
User query
  → Is it console/controller hardware? → YES → Local photos (W: drive) → Done
  → NO → Gemini 3.5 Flash + Google Search grounding → Done
              ↓ (fails)
         Local archive fallback (SQLite FTS5) → Done
```

**Two independent audits** (Grok + Lead Architect) confirmed these findings on the W: drive codebase today. Every finding was agreed on by both auditors. Your job is to fix the confirmed issues.

**What works:** Local console hardware photos (18 platforms), hardware shape contract, arcade cabinet exclusion logic, grounding chain (`grounding: true` → adapter → proxy), JSON parse resilience, archive architecture (FTS5 + trigram), 24 unit tests.

**What's broken:** See tasks below.

---

## TASK 1: Build the Art Index

**Risk:** 🔴 HIGH — Every non-hardware query that fails cloud falls to archive. Archive always returns 503 because `gateway/data/dewey_art_index.json` doesn't exist.

**Action:** Run the builder script that was placed at `scripts/build-dewey-art-index.cjs`. This scans the Dewey artwork tree on W: and generates the index.

```bash
cd "W:\Arcade Assistant Master Build\Arcade Assistant Local"
node scripts/build-dewey-art-index.cjs
```

**Verify:**
- `gateway/data/dewey_art_index.json` exists
- File size > 50 MB
- Validate: `node -e "const j = require('./gateway/data/dewey_art_index.json'); console.log('Games:', Object.keys(j.games).length, 'Images:', j.metadata.total_images, 'Platforms:', j.metadata.platforms.length)"`
- Confirm Arcade platform is in the output with cabinet entries

**If the script fails** because `DEWEY_ART_ROOT` can't find the artwork folder, check if the path `W:\Arcade Assistant Master Build\Dewey Images Artwork for Arcade Assistant General Questions` exists. If not, report the error and stop — do NOT try to fix the path.

**No files modified.** This task only runs an existing script that creates one output file.

---

## TASK 2: Harden the System Prompt + Add Source Filtering

**Risk:** ⚠️ MEDIUM-HIGH — Dewey's grounded search prompt has no kid-safety guardrails and no source filtering. A kid could get citations from sketchy sites, age-inappropriate content, or off-topic answers.

### 2a: Harden GROUNDED_SEARCH_SYSTEM prompt

**File:** `gateway/routes/deweySearch.js`
**Location:** `GROUNDED_SEARCH_SYSTEM` constant (line 70)

Replace the existing 22-line prompt with this expanded version. Keep the exact same const name and string format:

```javascript
const GROUNDED_SEARCH_SYSTEM = `
You are Dewey, the friendly arcade cabinet historian at G&G Arcade.
Your audience is kids ages 8-14. Use simple, enthusiastic language. No jargon.

SCOPE: You ONLY answer questions about video games, arcade cabinets, game consoles,
game history, game developers, and gaming culture. If asked about anything else,
respond: "That's outside my specialty! I'm all about arcade and video game history."

SAFETY RULES:
- Never discuss violence in graphic detail. Keep it age-appropriate.
- Never mention online accounts, purchases, downloads, or microtransactions.
- Never provide ROM, emulator download, or piracy information.
- Never reference mature-rated content, horror, or gambling.
- If a game has mature themes, focus on its historical significance and gameplay mechanics.

SOURCE RULES:
Use Google Search grounding for facts. ONLY cite these source types:
- Wikipedia (game history, release dates, developer info)
- Official publisher/manufacturer sites (Nintendo, Sega, Capcom, Atari, etc.)
- The Arcade Museum / KLOV (arcade cabinet database)
- MobyGames (comprehensive game database)
- IGDB (game database)
- Arcade-History.com (arcade game history)
Do NOT cite: ROM sites, social media, fandom wikis, ad-farm sites, AI-generated content.
If a source doesn't match the above, omit the sourceUrl field entirely.

RESPONSE FORMAT:
Return ONLY valid JSON with this exact shape:
{
  "items": [
    {
      "title": "short game/console title",
      "description": "2-4 sentence answer in kid-friendly language",
      "year": "release year or empty string",
      "publisher": "publisher or empty string",
      "developer": "developer or empty string",
      "genre": "genre or empty string",
      "platform": "platform or empty string",
      "image": "direct https image URL from grounded result, or empty string",
      "sourceUrl": "best trusted source URL, or empty string"
    }
  ],
  "sources": [{ "title": "source name", "url": "https://..." }]
}

RULES:
- Do NOT invent image URLs. Only include image when the grounded result provides one.
- Keep descriptions SHORT — this displays on an arcade cabinet touchscreen.
- For sequels/variants, be specific (Pac-Man vs Ms. Pac-Man vs Jr. Pac-Man).
- For arcade cabinets, mention the cabinet type (upright, cocktail, dedicated, conversion).
`.trim();
```

### 2b: Add source domain filtering

**File:** `gateway/routes/deweySearch.js`
**Location:** After `normalizeGroundedItems()` (line ~294), add a filtering step.

Add a `TRUSTED_SOURCE_DOMAINS` set and a `filterTrustedSources()` function. The filter runs AFTER normalization, BEFORE returning results. It strips `sourceUrl` from items and removes entries from `sources[]` that don't match trusted domains. It does NOT drop items — just removes untrusted URLs so the kid never sees a sketchy link.

```javascript
// ponytail: domain list is intentionally flat. Upgrade path: load from config/dewey-source-policy.json at startup.
const TRUSTED_SOURCE_DOMAINS = new Set([
  'wikipedia.org',
  'en.wikipedia.org',
  'mobygames.com',
  'arcade-museum.com',
  'klov.com',
  'arcade-history.com',
  'igdb.com',
  'giantbomb.com',
  'nintendo.com',
  'sega.com',
  'capcom.com',
  'atari.com',
  'snk-corp.co.jp',
  'konami.com',
  'bandainamcoent.com',
  'retrorgb.com',
]);

function isDomainTrusted(url = '') {
  try {
    const hostname = new URL(url).hostname.toLowerCase();
    return Array.from(TRUSTED_SOURCE_DOMAINS).some(
      (domain) => hostname === domain || hostname.endsWith(`.${domain}`),
    );
  } catch {
    return false;
  }
}

function filterTrustedSources(items = [], sources = []) {
  const filteredItems = items.map((item) => ({
    ...item,
    sourceUrl: isDomainTrusted(item.sourceUrl) ? item.sourceUrl : '',
  }));
  const filteredSources = sources.filter((source) => isDomainTrusted(source.url));
  const blocked = sources.length - filteredSources.length;
  if (blocked > 0) {
    console.log(`[Dewey Source Filter] Stripped ${blocked} untrusted source(s)`);
  }
  return { items: filteredItems, sources: filteredSources };
}
```

Then wire it into `runGroundedSearch()` — after `normalizeGroundedItems` produces `items` and `normalizeSources` produces `sources`, call `filterTrustedSources(items, sources)` and use the filtered versions in the return object.

**Tests:** Add 2 tests to `gateway/tests/dewey_search_v2.spec.js`:
1. A grounded result with a trusted source URL (wikipedia.org) passes through
2. A grounded result with an untrusted source URL (example-sketchy-site.com) gets its sourceUrl stripped to ''

---

## TASK 3: Fix Hardcoded W: Paths

**Risk:** ⚠️ MEDIUM — Golden drive portability. If the drive letter changes, Dewey breaks.

### 3a: Fix the art index builder

**File:** `scripts/build-dewey-art-index.cjs`
**Location:** Line 20-21

Change the `DEWEY_ART_ROOT` default to use `AA_DRIVE_ROOT` env var:

```javascript
const AA_DRIVE_ROOT = process.env.AA_DRIVE_ROOT || 'W:\\Arcade Assistant Master Build';
const DEWEY_ART_ROOT = process.env.DEWEY_ART_ROOT
  || path.join(AA_DRIVE_ROOT, 'Dewey Images Artwork for Arcade Assistant General Questions');
```

### 3b: Check deweyImages.js for hardcoded paths

**File:** `gateway/routes/deweyImages.js` (or similar — Grok flagged line 18)

Find any hardcoded `W:\` path and replace with `process.env.AA_DRIVE_ROOT` or the existing `requireDriveRoot()` pattern if one exists in the codebase. Do NOT invent a new pattern — use whatever the rest of the gateway already uses for drive detection.

**Search first:** `grep -rn "W:\\\\" gateway/` to find all hardcoded W: references. Fix each one to use the env var or existing drive detection. Report every instance you find and fix.

---

## SCOPE CONSTRAINTS

- **3 files max** for edits: `deweySearch.js`, `build-dewey-art-index.cjs`, and one more (deweyImages.js or the test file)
- Exception: the test file (`dewey_search_v2.spec.js`) can also be edited for the 2 new tests
- **Do NOT** modify: `gemini.js`, `launchboxIndex.js`, `deweySearchV2.js`, `DeweyPanel.jsx`, proxy code, package.json
- **Do NOT** commit, push, or deploy
- **Do NOT** create new files (except the art index output from the builder)
- Mark intentional simplifications with `// ponytail:` comments

## CODE STANDARD: Ponytail (Lazy Senior Dev)

Before writing ANY code, stop at the first rung:
1. Does this need to exist? → Skip it.
2. Stdlib does it? → Use stdlib.
3. Native feature covers it? → Use native.
4. Already-installed dep? → Use it.
5. One line? → One line.
6. Only then → minimum code that works.

**Never lazy about:** Input validation, error handling, security, kid safety.

## SUCCESS CRITERIA

- [ ] `gateway/data/dewey_art_index.json` exists, > 50 MB, contains Arcade cabinet entries
- [ ] `GROUNDED_SEARCH_SYSTEM` prompt includes kid-safety, scope limits, and source rules
- [ ] `filterTrustedSources()` strips untrusted domains from grounded results
- [ ] 2 new tests for source filtering pass
- [ ] All existing tests still pass (24 it blocks)
- [ ] No hardcoded `W:\` in `deweySearch.js`, `build-dewey-art-index.cjs`, or `deweyImages.js`
- [ ] `node --check` passes on all modified files

## REPORT FORMAT

When done, list:
1. Every file modified with line counts (+added / -deleted)
2. Art index stats (games, images, platforms, file size)
3. Test results (total passing / failing)
4. Every hardcoded W: path found and its fix
5. Anything you chose NOT to do and why
