# JULES REVIEW: Dewey Resolver — Full Architectural Review

**Date:** 2026-06-22
**Branch:** `master` (all commits pushed)
**Context:** This code has been worked on by 4+ AI agents (Antigravity, Claude Code, Grok, Codex) over 6 days. We need fresh eyes.

---

## WHAT HAPPENED THIS WEEK

Dewey is the retro video game historian chatbot on our arcade cabinets. When a kid asks "Show me Zelda for the Super NES," it identifies the game via LLM, looks up images in a 226K-entry local archive, and returns them.

**Days 1-5:** We used a heuristic scoring system (`scoreGameMatch`, `findTopCandidates`) to search the index BEFORE the LLM and override its answers. Every fix broke something else. 5 agents, 10+ commits, nothing worked consistently.

**Day 6 (June 19):** Architectural pivot. Deleted the scorer. New approach: trust the LLM to identify the game, then do a simple catalog key lookup in the index. Commit `0cadf52`.

**Days 7-8 (June 20-22):** Built the catalog lookup system (`resolveFromCatalog`, `canonicalPlatform`, `normalizeTitle`). Expanded platform aliases. Grok audited today — found 3 bugs and 12 concerns. Codex is fixing the bugs now.

---

## WHAT I NEED FROM YOU

### 1. Architectural Sanity Check

Read `gateway/routes/deweySearch.js` (1,393 lines) end-to-end and tell me:

- **Is the LLM-trust + catalog-lookup architecture sound?** The LLM identifies the game, we look it up by normalized title in a catalog, the catalog points to composite keys in the games index. Is this the right pattern or is there a simpler way?
- **Is the file too big?** 1,393 lines in one route file. Should it be split? If so, how would you decompose it?
- **Is the flow readable?** Could a new developer follow the code from POST handler to response without getting lost?
- **Are there hidden coupling issues?** The resolver depends on: artIndex, launchboxTitles, PLATFORM_MAP, PHRASE_TO_MEDIA_TYPE, the LLM system prompt, Wikipedia API, and the image serving endpoint. Is this too many concerns in one file?

### 2. Multi-Agent Damage Assessment

This file has been touched by Antigravity (Claude), Claude Code, Grok, and Codex over 6 days. Look for:

- **Inconsistent conventions** — different comment styles, naming patterns, or approaches from different agents
- **Layered patches** — fixes on top of fixes that could be simplified now that the architecture has settled
- **Dead abstractions** — things built for the old scorer approach that survived the rewrite
- **Conflicting design philosophies** — e.g., one agent adds data-driven phrase maps while another adds regex checks for the same thing

### 3. The Index Builder Connection

Read `scripts/build-dewey-art-index.cjs` and verify:

- **Is the catalog structure it generates correct for what deweySearch.js expects?**
- **`normalizeTitle()` is duplicated in both files** — is this a real risk or acceptable pragmatism?
- **`chooseCatalogVariant()` — does the variant preference logic (USA > World > other) make sense?**

### 4. Test Coverage Assessment

Look at `scripts/dewey_verify.mjs` (the existing verify script) and tell me:

- **What scenarios are covered?**
- **What critical paths are NOT covered?**
- **What test cases would you add?**

### 5. The System Prompt (lines ~998-1073)

The LLM system prompt is now the single most important piece of the resolver — it's what makes the LLM return the right title and platform for catalog lookup. Review it for:

- **Clarity** — would Gemini 2.5 Pro follow these instructions reliably?
- **Contradictions** — any rules that conflict with each other?
- **Missing guidance** — what common kid queries would trip the LLM up?
- **Platform list completeness** — the prompt lists 33 platforms; the PLATFORM_MAP has 40+ aliases. Any mismatches?

---

## FILES TO READ (in order)

1. `gateway/routes/deweySearch.js` — **THE main file** (1,393 lines)
2. `scripts/build-dewey-art-index.cjs` — Index builder (generates the catalog + games index)
3. `scripts/dewey_verify.mjs` — Existing verify/test script
4. `gateway/routes/deweyImages.js` — Image serving endpoint (2,428 bytes, should be fine)
5. `GROK_PROMPT_LLM_TRUST_REWRITE.md` — The original rewrite spec (for historical context)
6. `docs/DEWEY-ENTITY-RESOLUTION-BLUEPRINT.md` — Entity resolution design doc

---

## WHAT NOT TO DO

1. Do NOT modify any files. This is a **read-only review**.
2. Do NOT re-audit the same line-by-line issues Grok found — those are being fixed by Codex already.
3. Focus on **architecture, structure, and maintainability** — the "would I want to maintain this in 6 months?" question.

---

## OUTPUT FORMAT

Provide:

1. **Architecture Verdict:** 1-2 paragraphs on whether the LLM-trust + catalog approach is sound
2. **File Decomposition Recommendation:** If the file should be split, propose the split with file names and what goes where
3. **Multi-Agent Damage Report:** List of inconsistencies, layered patches, or dead abstractions
4. **Test Gap Analysis:** What's missing from dewey_verify.mjs
5. **System Prompt Review:** Specific improvements
6. **Top 5 Recommendations:** Ranked by impact

---

## COMMIT HISTORY (for context)

```
17ade7c docs: Dewey audit prompts, KB asset audit, entity resolution blueprint
1b3c185 feat(dewey): catalog lookup system + platform alias expansion + gemini search grounding
8ebe2b1 docs: rolling log for 2026-06-19 + LLM-trust rewrite prompt
0cadf52 refactor(dewey): trust the LLM — replace heuristic scorer with lookupGameInIndex
6dcf15d fix(dewey): add 'super nes' alias for SNES
f19f4fd fix(dewey): stop indexing Arcade/Clear Logo dump as real Arcade games
e266c81 fix(dewey): consistent hardware-vs-game routing + platform-correct gallery
690c0f5 fix(dewey): remove 4 conflicting title correction passes
6e7ef76 fix(dewey): add stop word filtering to scoreGameMatch
67b7ebe fix(dewey): expand gallery from 4 to 10 items
cb648e5 improve(dewey): richer contextual pictures for broad queries
76ae234 feat(dewey): index-first resolver — search index before LLM
```

Be honest. If the whole thing needs a rewrite, say so. If it's 90% there, say that too.
