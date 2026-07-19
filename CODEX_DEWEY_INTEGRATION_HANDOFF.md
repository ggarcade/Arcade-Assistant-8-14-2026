# CODEX DEWEY INTEGRATION HANDOFF
## Post-Hardening Smoke Test & Bug Fix Report

**Date:** 2026-06-22
**Author:** Antigravity (verified by live smoke tests)
**Context:** After Codex delivered the hardening pass (art index, prompt, source filter, W: path fix), Antigravity deployed the gemini-proxy, ran live smoke tests, found 4 integration bugs, and fixed all of them. This document gives Codex complete context so the next work order doesn't re-break these fixes or go in blind.

---

## WHAT CODEX DELIVERED (VERIFIED ✅)

All 4 hardening tasks passed verification:

| Task | File | Status |
|------|------|--------|
| Art index built | `gateway/data/dewey_art_index.json` (145 MB, 130K games, 327K images, 1729 cabinets) | ✅ |
| Kid-safe prompt | `gateway/routes/deweySearch.js` line 70 — `GROUNDED_SEARCH_SYSTEM` | ✅ |
| Source filter | `gateway/routes/deweySearch.js` lines 375–422 — `TRUSTED_SOURCE_DOMAINS` + `filterTrustedSources()` | ✅ |
| W: path fix | `scripts/build-dewey-art-index.cjs` — derives from env or workspace parent | ✅ |
| Tests | 24/24 pass | ✅ |

---

## INTEGRATION BUGS FOUND DURING LIVE SMOKE TEST

### Bug 1: Write Guard Blocks SQLite Cache (FIXED)

**Symptom:** V2 archive fallback returned `code: 78, "Gateway local write blocked by policy (mkdirSync)"` when the grounded cloud path failed and the system tried the FTS5 fallback.

**Root Cause:** `gateway/policies/manifestValidator.js` has `installNoLocalWritesGuard()` which globally patches ALL `fs.writeFileSync`, `fs.mkdirSync`, `fs.renameSync` etc. The Dewey V2 service (`gateway/services/deweySearchV2.js` line 509) calls `fs.mkdirSync()` to create the `.aa/cache/` directory for the SQLite FTS5 cache, and lines 511/519/526 do file writes for the temp-and-rename cache build pattern.

**Fix Applied:** Added a cache path allowlist to `installNoLocalWritesGuard()` in `gateway/policies/manifestValidator.js`. Writes to `.aa/cache/` are now allowed through; all other gateway writes remain blocked. The allowlist resolves the path relative to the gateway root so it's portable.

**File Changed:** `gateway/policies/manifestValidator.js` — `installNoLocalWritesGuard()` function (full rewrite with allowlist)

**IMPORTANT FOR CODEX:** If you modify this function, preserve the `cacheAllowlist` array and `isAllowedWrite()` check. Without it, Dewey V2's FTS5 cache cannot build and every archive fallback will 503.

---

### Bug 2: Corrupted GCP Service Account JSON (FIXED)

**Symptom:** Cloud grounded search returned `Gemini 500: {"error":"Expected property name or '}' in JSON at position 1 (line 1 column 2)"}`.

**Root Cause:** The `GCP_SERVICE_ACCOUNT_JSON` Supabase Edge Function secret was corrupted (invalid JSON stored). The proxy tried `JSON.parse(GCP_SA_JSON)` at line 341 (now wrapped in try-catch) and it failed. This caused a 500 from the catch block, which the gateway adapter reported as `PROVIDER_ERROR`.

**Fix Applied:**
1. **Unset the corrupted secret** via `npx supabase secrets unset GCP_SERVICE_ACCOUNT_JSON --project-ref zlkhsxacfyxsctqpvbsh`
2. The proxy now falls through to AI Studio (`GOOGLE_API_KEY`) as its fallback path. This works correctly and supports Google Search grounding.
3. Added diagnostic try-catch blocks to the proxy (`supabase/functions/gemini-proxy/index.ts`) around `req.json()` (line ~166) and `JSON.parse(GCP_SA_JSON)` (line ~341) so future parsing errors return clear error messages instead of generic 500s.

**File Changed:** `supabase/functions/gemini-proxy/index.ts` — diagnostic try-catch for request body and SA JSON parse

**IMPORTANT FOR CODEX:** The proxy currently runs on AI Studio (API key), NOT Vertex AI (service account). To re-enable Vertex AI, someone needs to re-upload a valid `GCP_SERVICE_ACCOUNT_JSON` secret to Supabase. DO NOT set this secret to invalid JSON or the proxy will crash. The proxy has a diagnostic that distinguishes which JSON.parse failed, so future errors will say "Invalid request body" vs "Invalid GCP service account JSON" instead of a generic 500.

---

### Bug 3: Gemini Returns Prose Instead of JSON (FIXED)

**Symptom:** "Tell me about Zelda" query returned `"Gemini returned non-JSON grounded-search text"` with the textPreview showing `"Hey there, gamer! You're asking about a true legend!..."` — natural language, not JSON.

**Root Cause:** The system prompt (`GROUNDED_SEARCH_SYSTEM`) told Gemini to return JSON and showed the exact schema, but didn't explicitly forbid non-JSON output. For specific queries like "Pac-Man cabinet", the context was strong enough that Gemini returned JSON. For vaguer queries like "Tell me about Zelda", Gemini defaulted to conversational prose.

**Fix Applied:** Added two strict rules to the RULES section of `GROUNDED_SEARCH_SYSTEM`:
```
- CRITICAL: Your ENTIRE response must be the JSON object above. No text before or after it.
- Do NOT wrap the JSON in markdown code fences. Output raw JSON only.
```

**File Changed:** `gateway/routes/deweySearch.js` — `GROUNDED_SEARCH_SYSTEM` prompt, lines ~115-117

**IMPORTANT FOR CODEX:** `response_mime_type: "application/json"` (which would force JSON at the API level) is NOT compatible with Google Search grounding (`tools: [{google_search: {}}]`). The Gemini API returns `400: "Tool use with a response mime type: 'application/json' is unsupported"`. JSON enforcement MUST come from the prompt, not the API config.

---

### Bug 4: Gemini API Rejects responseMimeType with Tools (REVERTED)

**Symptom:** When `response_mime_type: 'application/json'` was sent alongside `grounding: true`, Gemini returned `400: "Tool use with a response mime type: 'application/json' is unsupported"`.

**Root Cause:** Gemini's generateContent API does not support `responseMimeType` when `tools` (including `google_search`) are specified. This is a Google API limitation.

**Fix Applied:** Removed `response_mime_type` from the Dewey grounded search call. The `response_mime_type` pass-through infrastructure remains in the adapter and proxy for use by non-grounded callers (e.g., structured data extraction).

**Files Changed:**
- `gateway/adapters/gemini.js` — accepts and passes `response_mime_type` to proxy body (available for non-grounded calls)
- `supabase/functions/gemini-proxy/index.ts` — passes `responseMimeType` in `generationConfig` when set
- `gateway/routes/deweySearch.js` — does NOT send `response_mime_type` for grounded calls

**IMPORTANT FOR CODEX:** DO NOT add `response_mime_type` to any call that also sets `grounding: true` or `enable_search: true`. It will cause a 400 error.

---

## CURRENT STATE OF DEWEY (POST-FIX)

### Smoke Test Results (All Pass ✅)

| Query | Route | Source | Key Response Fields |
|-------|-------|--------|---------------------|
| "Show me the Dreamcast" | Local hardware entity | `dewey_artwork` / `local` | Console photo from LaunchBox, `/api/launchbox/image/Sega%20Dreamcast/Console%20Photo/...` |
| "Show me the Pac-Man cabinet" | Cloud → Google Search grounding | `web-grounded` / `web` | Wikipedia image, `platform: "Arcade (Upright, Cocktail, Cabaret)"`, 3 untrusted sources stripped |
| "Tell me about Zelda" | Cloud → Google Search grounding | `web-grounded` / `web` | Wikipedia source only, kid-safe description, 5 untrusted sources stripped |

### Source Filter In Action
The `filterTrustedSources()` function was observed stripping:
- fandom.com ❌ (not in trusted list)
- pngitem.com ❌ (not in trusted list)
- archive.org ❌ (not in trusted list)

While keeping:
- en.wikipedia.org ✅
- wikipedia.org ✅

The 16 trusted domains are hardcoded in `TRUSTED_SOURCE_DOMAINS` (line 375). The `ponytail:` comment notes the upgrade path: load from `config/dewey-source-policy.json` at startup.

---

## FILES MODIFIED BY ANTIGRAVITY (NOT BY CODEX)

These are the files Antigravity changed AFTER Codex's hardening pass. If Codex modifies these files in the next pass, it must preserve these changes:

### On W: Drive

| File | Lines Changed | What |
|------|--------------|------|
| `gateway/policies/manifestValidator.js` | Full rewrite of `installNoLocalWritesGuard()` | Added `.aa/cache/` allowlist for SQLite V2 cache |
| `gateway/routes/deweySearch.js` | +2 lines in `GROUNDED_SEARCH_SYSTEM` prompt | JSON enforcement rules |
| `gateway/adapters/gemini.js` | +5 lines | `response_mime_type` param pass-through |

### On C: Drive (Supabase proxy)

| File | Lines Changed | What |
|------|--------------|------|
| `supabase/functions/gemini-proxy/index.ts` | +20 lines | Diagnostic try-catch, `responseMimeType` support, interface update |

### On Supabase Cloud

| Change | What |
|--------|------|
| `GCP_SERVICE_ACCOUNT_JSON` | UNSET (was corrupted). Proxy uses `GOOGLE_API_KEY` fallback. |
| `gemini-proxy` function | Redeployed 3x during debugging |

---

## KNOWN REMAINING ISSUES

1. **V2 FTS5 returns `miss` for known titles.** "Pac-Man cabinet" and "Zelda" both fell through V2 with 0 results. The SQLite cache builds, but the FTS5 search doesn't match these queries. This is not blocking because the cloud grounded path handles them, but it means the archive fallback is weak. The `normalizeTitle()` / `canonicalRows()` pipeline in `deweySearchV2.js` may need tuning.

2. **Telemetry write error.** The gateway logs show: `Error sending telemetry: { code: '22P05', message: 'unsupported Unicode escape sequence' }`. The grounding metadata contains null bytes (`\u0000`) that PostgreSQL rejects. The telemetry insert needs to strip null bytes before writing.

3. **`response_mime_type` unusable with grounding.** This is a Google API limitation. JSON enforcement relies entirely on the system prompt. If Gemini starts ignoring the prompt again, the only option is a client-side retry or a fallback parser.

4. **No `GCP_SERVICE_ACCOUNT_JSON` for Vertex AI.** The proxy runs on AI Studio (API key) which may have different rate limits or quota. To re-enable Vertex AI credit-covered path, upload a fresh service account JSON key.

5. **HotkeyBridge reconnect spam.** The FastAPI backend isn't running during gateway-only testing, so the logs are flooded with `[HotkeyBridge] Backend connection error: connect ECONNREFUSED 127.0.0.1:8000` every 5 seconds. Not a bug, just noisy.

---

## ARCHITECTURAL CONSTRAINTS FOR CODEX

1. **W: drive only.** All gateway/scripts changes go on W: (`W:\Arcade Assistant Master Build\Arcade Assistant Local\`). C: drive changes are limited to `supabase/functions/`.

2. **Write guard is real.** The gateway globally patches `fs.*` write methods. Only `.aa/cache/` is exempted. If you add code that writes files from the gateway process, it WILL throw code 78.

3. **No `response_mime_type` with `google_search` tool.** The Gemini API rejects it with 400. JSON must be enforced via prompt engineering.

4. **Proxy uses AI Studio, not Vertex.** `GOOGLE_API_KEY` is the active path. `GCP_SERVICE_ACCOUNT_JSON` is unset.

5. **Source filter is post-processing.** Grounded results come back with any sources Google finds. `filterTrustedSources()` strips untrusted ones AFTER the response. The LLM may still cite untrusted sources in the `description` text — the filter only removes URLs from `sourceUrl` and `sources[]`.

6. **Ponytail rules apply.** Fewest files, stdlib first, no new dependencies.

---

## WHAT TO WORK ON NEXT

Per the original plan, the remaining hardening items are:
1. ~~Build art index~~ ✅ Done (Codex)
2. ~~Prompt + source filter~~ ✅ Done (Codex)
3. ~~Fix W: paths~~ ✅ Done (Codex)
4. ~~Deploy proxy~~ ✅ Done (Antigravity)
5. ~~Smoke test~~ ✅ Done (Antigravity)
6. **V2 FTS5 tuning** — improve `deweySearchV2.js` match quality so archive fallback isn't always a miss
7. **Telemetry null byte fix** — strip `\u0000` from grounding metadata before Supabase insert
8. **Source policy config** — load trusted domains from `config/dewey-source-policy.json` instead of hardcoded Set
