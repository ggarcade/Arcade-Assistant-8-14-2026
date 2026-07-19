# CODEX WORK ORDER: Dewey Decimal Catalog — LLM-First Exact Lookup

**Repo:** `C:\Users\Dad's PC\Desktop\AI-Hub\` (branch `master`)
**Author (planner):** Claude · **Executor:** Codex · **Auditor:** Claude (reviews every step)
**Status:** Architecture change. Follow this order exactly. If a step can't be done as written, STOP and report — do not improvise or substitute a scoring/heuristic shortcut.

---

## 0. THE NORTH STAR (read first, it governs every decision)

We are replacing a **rating/scoring resolver** with a **Dewey-Decimal catalog + exact lookup**.

- **The LLM decides which game** (title + platform). It is a super-intelligence; it knows Pac-Man ≠ Ms. Pac-Man and that Super Mario Bros. is NES, not a Game Boy Advance game. Stop re-deriving that with code.
- **The index is a dumb, exact card catalog.** Everything is labeled exactly what it is. Look-up is exact-match only.
- **NO rating system. NO scoring. NO fuzzy "best match." NO hit-rate measuring.** If you find yourself ranking candidates, you are doing it wrong — stop and report.
- **Confidently right or honest.** Exact hit → serve it. No exact hit → say what we *do* have (clarify) or admit the miss. **Never silently substitute a different game/platform.**
- We get a clean **baseline** first, then learn from **real queries** and fix the **labels** (or add a platform synonym) — never by adding scoring.

---

## 1. SCOPE (touch ONLY these)

| File | Change |
|---|---|
| `scripts/build-dewey-art-index.cjs` | ADD a `catalog` to the generated index (Phase 1) |
| `gateway/routes/deweySearch.js` | REPLACE scoring with catalog exact-lookup (Phase 2); DELETE scoring (Phase 3) |
| `gateway/data/dewey_art_index.json` | Regenerated artifact (gitignored — do not commit it) |
| `gateway/tests/dewey_catalog.spec.*` or `scripts/dewey_verify.mjs` | NEW verification harness (Phase 4) |

**Do NOT touch:** `frontend/**`, `DeweyPanel.*`, any other route/adapter, `.gitignore`, `package.json`.

---

## 2. DEFINITIONS / CONTRACTS (implement these exactly)

### 2.1 `normalizeTitle(s)` — used identically in the builder AND the resolver
```
lowercase
remove every "(...)" group and "[...]" group        // region/version tags
replace every run of non-[a-z0-9] characters with a single space
collapse multiple spaces, trim
```
Examples (these are the contract — assert them in tests):
- `"Super Mario Bros. (USA)"` → `"super mario bros"`
- `"Ms. Pac-Man"` → `"ms pac man"`
- `"Pac-Man"` → `"pac man"`
- `"Sonic the Hedgehog (USA, Europe)"` → `"sonic the hedgehog"`
- `"Super Mario Bros. + Duck Hunt (USA)"` → `"super mario bros duck hunt"`  *(distinct from plain SMB — correct)*

### 2.2 Platform synonyms (resolver side) — FACTUAL, not a heuristic
Reuse the existing `PLATFORM_MAP` (keyword → exact source-folder platform name) as the synonym table, and extend it as real queries reveal missing phrasings. It must resolve every natural way the LLM/a human names a platform to the **exact folder-name label** used in the catalog. Seed coverage to confirm/extend:
- `nes / nintendo / nintendo entertainment system / famicom` → `Nintendo Entertainment System`
- `snes / super nintendo / super famicom / super nintendo entertainment system` → `Super Nintendo Entertainment System`
- `genesis / mega drive / sega genesis` → `Sega Genesis`
- `gba / game boy advance` → `Nintendo Game Boy Advance`
- `game boy / gb` → `Nintendo Game Boy`
- `arcade / mame / coin-op` → `Arcade`
- `dreamcast` → `Sega Dreamcast`; `ps1 / psx / playstation` → `Sony Playstation`; etc.

Adjustments after real queries = **add a synonym here**. That is the only "tuning" allowed.

### 2.3 The `catalog` (ground zero — the card catalog)
Added to the index JSON next to `games`:
```jsonc
"catalog": {
  "<normalizedTitle>": {
    "display": "Super Mario Bros.",                       // cleanest human title for chat/UI
    "platforms": {
      "Nintendo Entertainment System": "super mario bros.|nintendo entertainment system"
      // platform label (exact source-folder name) -> composite key into `games`
    }
  }
}
```
- Built ONLY from composite (`title|platform`) keys in `games`. Ignore the legacy plain keys.
- If multiple region variants map to the same `(normalizedTitle, platform)`, pick ONE composite key by a documented deterministic rule (no scoring of *which game* — this is just *which region's images for the same game*): **prefer a variant whose title has no region tag or contains `(USA` / `(World`; tie-break by the variant with the most image types.** Document the rule in a `WHY` comment.
- `display` = the chosen variant's original title.

### 2.4 LLM resolve contract
One LLM call returns STRICT JSON (no prose, no fences):
```json
{ "type": "game" | "hardware",
  "title": "<exact canonical game title>",
  "platform": "<the platform name>",
  "description": "...", "year": "...", "publisher": "...", "genre": "...", ... }
```
Prompt rules to add to the system prompt:
- "Return the SINGLE game the user means. Treat variants as distinct: Ms. Pac-Man ≠ Pac-Man; Super Mario Bros. ≠ Super Mario Bros. 2."
- "ALWAYS include a `platform`. If the user named one, use it. If not, choose the **original / most iconic** platform for that game (e.g. Pac-Man→Arcade, Super Mario Bros.→Nintendo Entertainment System, Sonic the Hedgehog→Sega Genesis)."
- "`type` is `hardware` only when the user asks about the console/controller itself, not a game."

### 2.5 `resolveFromCatalog(rawTitle, rawPlatform)` outcomes — exact-match only
```
ct = normalizeTitle(rawTitle); entry = catalog[ct]
if !entry                                   -> { status: 'miss' }
cp = rawPlatform ? canonicalPlatform(rawPlatform) : null
if cp && entry.platforms[cp]                -> { status: 'hit', compositeKey: entry.platforms[cp], platform: cp }
if !rawPlatform && one platform in entry    -> { status: 'hit', ...that one }
otherwise                                   -> { status: 'clarify', available: Object.keys(entry.platforms), title: entry.display }
```
No ranking anywhere. `clarify` and `miss` are first-class, honest outcomes.

---

## 3. STEP-BY-STEP

### PHASE 1 — Build ground zero (catalog) — *no resolver change yet*
1. Add `normalizeTitle()` (§2.1) to the builder.
2. After `cleanupPlatformMislabels(games)` and before output, build `catalog` per §2.3.
3. Add `catalog` to the output object; log `catalog titles: N`.
4. Regenerate the local index. (You may reuse the `require.main` guard + an exported helper to avoid a full rescan, OR run `node scripts/build-dewey-art-index.cjs` for a full rebuild. The index is gitignored — keep the existing `.bak`.)
5. **STOP. Report to auditor** with the printed catalog entries for: `pac man`, `ms pac man`, `super mario bros`, `sonic the hedgehog`, `tetris`, `donkey kong`, `super mario world`. Auditor confirms the labels are exactly right before Phase 2.

### PHASE 2 — Exact-lookup resolver behind a flag (`DEWEY_LLM_FIRST`)
6. Add `normalizeTitle()` (identical to builder), `canonicalPlatform()` (§2.2), and `resolveFromCatalog()` (§2.5) to `deweySearch.js`.
7. Update the LLM system/user prompt to the §2.4 contract.
8. New handler flow when `process.env.DEWEY_LLM_FIRST` is truthy:
   - `isConsoleHardwareQuery(query)` → existing hardware path (unchanged).
   - else: call LLM → if `type==='hardware'` route hardware; else `resolveFromCatalog(llm.title, llm.platform)`:
     - `hit` → set `preResolvedEntry = games[compositeKey]`, `preResolvedTitle = entry.display`, `preResolvedPlatform = platform`; reuse the EXISTING image-selection + enrichment block unchanged.
     - `clarify` → set `disambiguation_needed = true`, `platforms_available = available` (reuse existing UI contract).
     - `miss` → existing web/wiki fallback, else honest "not in the local archive."
   - When the flag is OFF, the OLD path runs unchanged.
9. **STOP. Report.** Auditor runs the Phase-4 harness against the flagged path.

### PHASE 3 — Delete the rating system (only after Phase 2 is green)
10. Remove `scoreGameMatch`, `findTopCandidates`, `findBestGameEntryForQuery`, the `+20` arcade bias, the `+30` Sonic bias, and any scoring-only helpers (`normalizeForMatch`, `stripPlatformWords`, `QUERY_STOP_WORDS` if now unused — keep whatever `hasGameTitle`/hardware detection still needs).
11. Make the LLM-first path the default; remove the flag and the old INDEX-FIRST candidate block.
12. (Cleanup) Stop emitting the legacy plain `title` keys from the builder so `games` is composite-only ground truth. Regenerate.
13. **STOP. Report** the final diff + `git grep` proving no scoring remains.

### PHASE 4 — Verification (provide evidence; do NOT measure hit-rates)
14. NEW harness that:
    - **(a) Deterministic catalog test (no LLM):** call `resolveFromCatalog(title, platform)` directly and assert the EXACT composite key for the battery below.
    - **(b) Live smoke test:** run 4–5 real queries end-to-end through the LLM-first path and print `{llm.title, llm.platform} → resolved key`.
15. `node --check` every changed `.js`/`.cjs`. Confirm the hardware path still returns console photos. Confirm a deliberate miss returns honest/clarify (never a wrong game).

#### Acceptance battery (must resolve to EXACTLY these)
| Query | type | Expected composite key (or behavior) |
|---|---|---|
| `Pac-Man` | game | `pac-man\|arcade` |
| `Miss Pac-Man` / `Ms. Pac-Man` | game | `ms. pac-man\|arcade` |
| `Super Mario Bros` / `I want to see Mario from the NES` | game | `super mario bros.\|nintendo entertainment system` |
| `Show me pictures of Sonic the Hedgehog` | game | `sonic the hedgehog\|sega genesis` |
| `NES Tetris` | game | `tetris\|nintendo entertainment system` |
| `SNES Super Mario World` | game | `super mario world\|super nintendo entertainment system` |
| `Donkey Kong` | game | `donkey kong\|arcade` |
| `Show me the Dreamcast` | hardware | console photo path (NOT a game) |
| `Mario Pinball Land on Game Boy Advance` | game | a `…\|nintendo game boy advance` key (NEVER Arcade) |
| a title not in the archive | miss | honest miss / web fallback (NEVER a wrong local game) |

---

## 4. RULES
- Commit locally per phase, message `feat(dewey): …` / `fix(dewey): …`. **Never push.**
- Every non-obvious block gets a `WHY` comment. Fail loud, don't lie, code must match what runs.
- Do not exceed the file scope in §1. If you think another file needs changing, STOP and ask the auditor.
- Do not add any scoring, ranking, weighting, or "confidence threshold." If a problem seems to need one, it's a labeling/synonym fix — report it.

## 5. WHAT THE AUDITOR (Claude) WILL CHECK each phase
1. **Catalog labels are factually correct** (spot-check the battery titles → real platforms).
2. **Zero rating logic** — `git grep -nE "score|\\+ 20|\\+ 30|bestScore|findTopCandidates|scoreGameMatch"` is clean after Phase 3.
3. **Exact-match determinism** — `resolveFromCatalog` returns the exact composite keys in the battery; no ranking path exists.
4. **Honest behavior** — platform-mismatch → `clarify` with real availability; unknown title → `miss`; never a silent substitution.
5. **Hardware path unchanged**, build/syntax clean, flag gating correct, plain keys removed in Phase 3.
6. **No scope creep** beyond §1.
