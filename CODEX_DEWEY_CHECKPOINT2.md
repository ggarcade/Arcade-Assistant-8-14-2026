# CODEX WORK ORDER: Dewey Checkpoint 2 — Subject Intelligence + Conversational Fallback

**Author:** Antigravity (Architect) + Grok (Security Judge)
**Date:** 2026-06-23
**Branch:** `chore/golden-prep-2026-06`
**Working Directory:** `W:\Arcade Assistant Master Build\Arcade Assistant Local`
**Constraint:** Max 3 files per checkpoint. MUST stop and report before modifying more than 3.

---

## Context

Checkpoint 1 is VERIFIED PASS (61 tests green, 3 auditors signed off).
Arcade gallery rendering works at ~99% for cabinet queries.
Two bugs surfaced during live testing that need to be fixed before Dewey is production-ready.

---

## Bug 1: "Tell me about the console version" repeats the arcade cabinet

### What happens now
1. User: "Tell me about Killer Instinct" → Dewey shows arcade cabinet gallery ✅
2. User: "Tell me about the console version" → Dewey shows the SAME arcade cabinet again ❌

### Root cause
`activeSubjectRef` still holds the arcade title. The subject arbitration doesn't distinguish
"same game, different platform" from "same game, elaborate." The words "console version,"
"SNES version," "home version," "Nintendo 64 version" should trigger a platform context switch,
not a replay of the arcade gallery.

### Expected behavior
- "Tell me about the console version" → Wright grounded search for the console version
- "What about the SNES version?" → Wright grounded search for SNES specifically
- "Tell me about the home version" → Wright grounded search for the home release
- "Tell me more" (no platform change) → Continue elaborating on the current subject (no switch)

### Detection patterns (add to DeweyPanel.jsx or deweySearchClient.js)
```
PLATFORM_SWITCH_RE = /\b(console|snes|super nintendo|nintendo 64|n64|genesis|mega drive|
  playstation|ps1|ps2|game boy|gba|home version|console version|port|ported|
  home release|sega version|nintendo version)\b/i
```

When `PLATFORM_SWITCH_RE` matches AND the user's query references the current active subject:
1. Clear the arcade gallery state
2. Route to Wright grounded search with the full context: "{active_title} {matched_platform}"
3. Wright handles the console/home version lookup via internet
4. Do NOT call resolveAllArcadeMedia() for this turn

### What NOT to break
- "Tell me more about the cabinet" should still stay in arcade context
- "Show me the marquee" should still resolve local media
- If user names a completely different game, the existing stale-clear logic handles it

---

## Bug 2: Generic fallback speech when no artwork is found

### What happens now
When Dewey can't find local artwork for a query, the response is a canned generic message
that feels disconnected from the conversation flow.

### Expected behavior
Dewey should transition naturally:
- "I don't have pictures of that one in my collection, but here's what I know about it..."
- "That's a rare one — I haven't tracked down the artwork yet, but let me tell you about it..."
- "I couldn't find local media for [title], but Wright found some info online..."

### Implementation
In the fallback path (when `resolveAllArcadeMedia()` returns `found: false` or the gallery
comes back empty), modify the chat `media_evidence` to include:
```json
{
  "media_status": "not_found",
  "attempted_title": "Discs of Tron",
  "fallback_action": "wright_search"
}
```

Update the Dewey chat prompt (`prompts/dewey.prompt` or the inline system prompt) to handle
`media_status: "not_found"` with a natural conversational bridge:
- Acknowledge the gap briefly (one sentence)
- Transition to what IS known (facts, history, context)
- If Wright found web results, reference those naturally

### What NOT to do
- Do NOT apologize repeatedly ("I'm sorry, I couldn't find...")
- Do NOT use technical language ("The local index returned no results...")
- Keep it conversational and brief — one sentence bridge, then pivot to content

---

## Bug 3 (Carryover from Checkpoint 1): Garbage subject blocklist

### What's needed
Add an explicit reject list for generic words that should never become the active subject
when a real title exists:

```javascript
const GARBAGE_SUBJECTS = new Set([
  'arcade', 'cabinet', 'machine', 'game', 'video game',
  'a', 't', 'the', 'it', 'this', 'that', 'one',
  'marquee', 'control panel', 'controls', 'board', 'circuit board',
  'flyer', 'screenshot', 'logo', 'artwork', 'picture', 'image',
]);
```

When title extraction produces a value in GARBAGE_SUBJECTS and there's already a valid
`activeSubjectRef.current`, keep the existing subject. Only clear if the user explicitly
names a DIFFERENT real game title.

---

## File Scope (Checkpoint 2A — max 3 files)

1. **`frontend/src/panels/dewey/DeweyPanel.jsx`**
   - Platform switch detection + Wright routing
   - Garbage subject blocklist
   - Conversational fallback media_evidence payload

2. **`prompts/dewey.prompt`**
   - Add `media_status: "not_found"` handling instructions
   - Conversational bridge templates

3. **`tests/frontend/deweyPanelA1Contracts.test.js`**
   - Test: "routes console version follow-up to Wright instead of repeating arcade gallery"
   - Test: "rejects garbage subjects when real active title exists"
   - Test: "provides conversational fallback when gallery search returns empty"

---

## Checkpoint 2B (if needed — max 3 more files)

If backend changes are required to support 2A:

1. **`gateway/routes/deweySearch.js`** — garbage subject rejection at API level
2. **`gateway/services/launchboxIndex.js`** — fail-loud diagnostics, fuzzy match reporting
3. **`gateway/tests/dewey_search_v2.spec.js`** — backend test coverage

---

## Success Criteria

1. "Tell me about Killer Instinct" → arcade gallery
2. "Tell me about the console version" → Wright internet search for KI console ports
3. "Show me Discs of Tron" → natural conversational fallback + Wright search
4. Typing "arcade" or "cabinet" alone doesn't overwrite an active subject
5. All existing tests still pass
6. All new tests pass

---

## Execution Signal

**Wait for: "Clear for Execution: Checkpoint 2A"**

Do NOT begin until you receive this signal.

---

## Verification Plan

After implementing:
```bash
npm test -- tests/frontend/deweyPanelA1Contracts.test.js tests/frontend/deweyMediaUtils.test.js
npm test -- gateway/tests/dewey_search_v2.spec.js
npm run build:frontend
```

Report results before proceeding to Checkpoint 2B.
