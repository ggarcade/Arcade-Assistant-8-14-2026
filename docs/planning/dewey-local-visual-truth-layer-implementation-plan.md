# Dewey Local Visual Truth Layer - Implementation Plan

**Date:** 2026-06-17  
**Context:** AI-Hub (Desktop checkout), branch master, Supabase zlkhsxacfyxsctqpvbsh (Arcade Assistant)  
**Agent Role:** Execution Coder (following Claude.md guardrails) + AGENTS.md protocols  
**Source of Truth Check:** Completed via `nlm query notebook` on "Dewey The Interpreter" (53e73c0d...) and Master Project Log. NLM explicitly calls out the silo problem between visual/gallery and chat paths, "no evidence injection", "art index gap", and proposes the "Visual Truth Layer" exactly as specified in this task. Validation: proceed.

## Initial Verification (Completed)
- `pwd`: C:\Users\Dad's PC\Desktop\AI-Hub
- `git branch`: master
- Declaration: "I am in AI-Hub. I am linking to Supabase Project zlkhsxacfyxsctqpvbsh and preparing to sync to branch master."
- Read ROLLING_LOG.md (latest: Dewey knowledge expansion to 179 platforms / 340GB on W:, local AI plans, no prior code changes for visual truth layer in this session).
- Used `npx repomix` to bundle Dewey files (10 core files, ~47k tokens) into `logs/dewey-visual-truth-context-pack.md` (per AGENTS.md "use repomix", avoid hundreds of reads).
- Read all referenced files (via bundle + targeted reads/greps) BEFORE any edits.
- Current git: ahead + uncommitted (pre-existing, unrelated to this task; will not mix).

## Architecture Summary (From Code + NLM + Task Spec)
- **Path A (Visual/Gallery works somewhat):** `DeweyPanel.jsx` -> `deweySearchClient` -> Gateway `POST /api/dewey/search` -> `deweySearch.js` (loads `dewey_art_index.json`, AI metadata for title/platform, `resolveImageUrl` local-first + wiki, returns items with image + metadata).
- **Path B (Chat has no visual knowledge):** `DeweyPanel` -> `streamDeweyChat` -> Backend `POST /api/local/dewey/chat` -> `dewey_chat.py` (`_render_system_prompt` from `dewey.prompt` + `dewey_knowledge.md` + news, `_build_messages`, `_call_gemini` via SecureAIClient, SSE stream). **No media_evidence passed or injected.**
- Legacy prompt uses JSON metadata block (old gallery trigger). Newer search resolver is richer but chat ignores resolved evidence.
- Index: Currently collapses multi-platform titles (prefers Arcade), uses compact keys, limited per-image info.
- Resolver: Has `IMAGE_TYPE_PRIORITIES`, `detectImageIntent`, wiki fallback. Arcade-centric.
- Evidence needed to constrain Gemini so answers match what gallery actually resolved (local paths, media_type folders, source_type, disambig cases).

## 10 Priorities - Execution Order (Dependencies First)
Follows task exactly:
1. P8 (foundational scan)
2. P1 (rich structure)
3. P2 (vocab)
4. P4 (platform)
5. P9 (console)
6. P3 (source_type)
7. P5 (disambig)
8. P6 (evidence inj - CRITICAL)
9. P7 (prompt rules)
10. P10 (guards)

## Strict Constraints (Claude.md + AGENTS.md - Non-Negotiable)
- **3-File Rule:** Stop after modifying 3 or fewer files. Commit, summary, HITL checkpoint (ask "Clear for Execution?" via ask_user_question). Do not proceed without explicit approval.
- **NEVER git push.** Only `git add` + `git commit -m "[Claude] ..."`
- After ANY frontend edit: MUST `cd frontend; npx vite build` and fix errors before marking done.
- Read every file before edit. Minimum viable change. Preserve comments. Match style (double quotes in JS, etc.).
- Comments explain WHY (not what). Human readable names. No magic, no emojis in code.
- Plan first (this doc), use todos.
- At end of session/batch: repomix if major, append to `logs/2026-06-17.md` + `ROLLING_LOG.md`, local commit only.
- Post major work: `nlm note create` to relevant notebook + `.md` summary as source.
- Do NOT touch W:\ production mirror. All in AI-Hub.
- Artwork scan root via env `DEWEY_ART_ROOT` or default W: (tests may set env or skip full scan if drive absent).
- AI routing: Gemini via proxy (no hardcoded other providers in new logic).

## Batch Strategy (To Comply with 3-File Rule)
- **Batch 1 (this session start):** P8 + P1 + P2 (script + gateway/routes/deweySearch.js = 2 files). Commit. Summary. Ask for clear.
- **Batch 2 (after clear):** P4 + P9 (still gateway only).
- **Batch 3:** P3 + P5 (gateway + prompt updates).
- **Batch 4 (major):** P6 (py + jsx + prompt) — stop at 3rd file or split, build frontend after JSX.
- **Batch 5:** P7 + P10 (prompt + py).
- **Final:** Verify + full commit.

Each batch: edit <=3, test syntax/build where applicable, git commit "[Claude] Dewey visual truth: batch X - ...", update todos, update rolling + plan.

## Detailed Steps per Priority (With Code Comments Required)

### P8: Dynamic Scanning Foundation
**Files:** `scripts/build-dewey-art-index.cjs` (only)
- Verify: walks ALL platform dirs dynamically (skip only caches as today).
- Walks ALL sub media type dirs (no hardcoded game lists).
- Uses `IMAGE_TYPE_MAP` only for known mapping (extend if needed but keep as-is).
- Add to metadata: `lastScanned: new Date().toISOString()`, keep `platforms`.
- In console output + index, report freshness.
- WHY comment: "The art index must be generated by scanning the folder structure, NOT by maintaining a list of known games. Re-running picks up new artwork automatically."
- No title hardcodes.

### P1: Richer Index for Evidence
**Files:** build script + deweySearch.js
- In build: For each image, capture and store richer metadata alongside relativePath.
  Suggested structure upgrade (back compat where possible):
  ```js
  // games[`${titleLower}|${platform}`] = {
  //   title, platform, year?, developer?, ...
  //   images: { [compactType]: [ { path: rel, media_type: 'Box - Front', folder: 'Nintendo.../Box - Front', filename: 'Super Mario Bros-01.png', region: '(USA)', is_local_artwork: true }, ... ] }
  // }
  ```
  Or augment existing images arrays with objects (or parallel `imageDetails`).
  Task: "each image entry preserves: platform, title, media_type (folder), folder, region, filename, is_local_artwork"
- In deweySearch.js resolver (`resolveLocalImage` etc): consume richer structure, include in returned metadata or new `resolvedMedia` field.
- WHY: "Flattened keys hid the human-readable folder names and regions that Dewey must reference accurately in text. Rich entries become the local visual truth layer injected into AI context."

### P2: Data-Driven Vocabulary
**Files:** deweySearch.js
- Add const:
  ```js
  const PHRASE_TO_MEDIA_TYPE = {
    'box art': 'Box - Front',
    'cover': 'Box - Front',
    // ... all listed in spec + more
    'cabinet': 'Arcade - Cabinet',
    ...
  };
  ```
- Use it in improved `detectImageIntent` or new `resolveRequestedMediaType(query)` .
- Keep/enhance IMAGE_TYPE_PRIORITIES for fallback chains.
- WHY: "Mapping must be data-driven (a const object), not a chain of regex special cases. Allows easy extension for new media types without code changes."
- Update resolver to prefer exact media_type match when phrase hits.

### P4 + P9 + P3 + P5 (Later batches)
- Platform keyword map (NES -> 'Nintendo Entertainment System', etc.).
- When platform in query, filter index lookup to that platform first.
- Expand priorities for console (cartridge, disc, etc) - keep arcade untouched.
- Load launchbox cache (similar to backend: use AA_DRIVE_ROOT or hard W:), set source_type on each resolved item: 'playable' if title matches cache entry on platform, else 'archive_only' for local.
- Multi-platform detect: collect platforms_available, set disambiguation_needed.
- Return in search response: items now carry source_type, media_type_displayed, local_path?, disambiguation_needed, platforms_available.
- Update dewey.prompt for handling disambig case: "ask ONE clarifying question".

### P6 Evidence Injection (Most Critical)
**Files (will split):** 
- `backend/routers/dewey_chat.py` (add to model + inject in _render or before messages)
- `frontend/src/panels/dewey/DeweyPanel.jsx` (reorder search await before chat call; pass media_evidence in streamDeweyChat and payload)
- `prompts/dewey.prompt` (add grounding section)

Evidence block format exactly as in spec (=== MEDIA EVIDENCE ...).

Injection: append to rendered system_prompt or add as separate context message before user.

Frontend change: in deweyRespond, if searchPromise, await it first, then pass to streamDeweyChat({ ..., mediaEvidence: buildEvidenceFromSearch(searchResult) })

WHY: "The two paths must talk. Resolved media (title/platform/year/media_type/source) constrains generation so text cannot contradict visuals."

### P7 + P10
- Add "=== EVIDENCE GROUNDING RULES ===" section to prompt.
- In py after _call_gemini: if media_evidence indicates valid local, scan reply for contradiction phrases ("I don't have", "not in the library", "can't show" etc). If hit, log, replace with safe fallback using evidence fields, return with flag.
- Add to SSE or headers `x-dewey-contradiction: corrected`

## Verification Plan (After All)
1. `node scripts/build-dewey-art-index.cjs` (or with DEWEY_ART_ROOT=... if needed). Confirm >1 platform, total_games large, lastScanned, rich entries.
2. Python: `python -c "import py_compile; py_compile.compile('backend/routers/dewey_chat.py', doraise=True); print('PASS')"`
3. Gateway syntax: node --check gateway/routes/deweySearch.js
4. Manual resolver tests (via curl or temp script):
   - "NES Super Mario Bros box art" -> NES, Box - Front, source_type
   - "Pac-Man cabinet" -> Arcade, Arcade - Cabinet
   - "Donkey Kong box art" -> disambiguation_needed + list platforms
   - "Final Fantasy VII disc" -> Sony Playstation, Disc
   - "Game Boy Tetris cartridge" -> Nintendo Game Boy, Cart - Front
5. Arcade queries still work (regression).
6. After frontend change in batch: `cd frontend && npx vite build`
7. End-to-end: query that triggers gallery + chat, confirm text references the exact media_type/folder shown, no contradictions.
8. Rebuild bundle + append logs + nlm upload.

## Risks / Notes
- W: drive may not be present in pure Desktop session; use env override for build/test or mock index for unit. Production will have it.
- Index ~40MB+ now with 179+ platforms / hundreds K images; keep efficient.
- Back compat for old index consumers if any.
- Prompt still supports legacy JSON mode? Keep for now (gallery population prefers searchItems).
- Max tokens note from handoff: may increase in _call_gemini if empty responses appear during testing (but not in scope unless blocking).
- No web search here (we use NLM + code).
- After, post summary to NLM "Dewey The Interpreter" + Master log.

## Commit Discipline
- Per batch: `[Claude] Dewey visual truth layer batch N: Px-Py - short desc`
- Final full: `Dewey: implement local visual truth layer - evidence-grounded answers, platform-aware resolver, contradiction guards`
- No push.

## HITL Checkpoints
- After batch 1 (2 files): stop, commit, ask user.
- Before batch 4 (chat bridge + frontend): explicit "Clear for Execution".
- Security: no RLS changes here (no DB). No secrets.

## Session Handoff Prep
At true end: repomix (if changed), update logs/2026-06-17.md + ROLLING_LOG "Net Progress", nlm note create with summary, local commit.

This plan was written after full required checks and bundle. Ready for controlled execution.
