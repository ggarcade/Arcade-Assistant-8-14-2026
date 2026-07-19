# CODEX: Checkpoint 2 Audit Findings — Conversational Fallback Fix Required

**From:** Antigravity (Architect) + Grok (Security Judge)
**Date:** 2026-06-23

---

## Audit Result: 2 of 3 requirements verified. 1 needs work.

| Requirement | Verdict |
|------------|:-------:|
| Platform switch → Wright routing | ✅ PASS — full implementation verified |
| Garbage subject blocklist | ✅ PASS — GARBAGE_SUBJECT_TITLES verified |
| Conversational fallback speech | ⚠️ PARTIAL — infrastructure exists, natural language missing |

---

## What's Wrong with Requirement 2

You claimed "the behavior was already present." The plumbing IS there:
- `buildNoMediaFallbackEvidence()` sets `media_status: "not_found"` ✅
- Wright routing for platform switches works ✅
- `dewey.prompt` has guardrails against saying "the archive lacks media" ✅

But the ACTUAL SPOKEN OUTPUT is still robotic:
- `buildMediaFallbackReply()` produces: "I could not match that media request to a local game entry..."
- The prompt tells Dewey what NOT to say but gives zero examples of what TO say
- Live testing confirms: when artwork isn't found, Dewey gives a canned generic response

Greg's exact words: "If he can't find artwork, he says something very generic. Nothing in the flow of the conversation."

---

## Fix Required (2 files max)

### File 1: `prompts/dewey.prompt`

Find the section that says "never say the archive lacks media" and ADD positive examples:

```
When media_status is "not_found" in your MEDIA FALLBACK TRUTH:
- Use ONE brief natural bridge, then pivot to what you DO know. Examples:
  - "That's a rare one — I haven't tracked down the artwork yet, but let me tell you about it..."
  - "I don't have pictures of that one in my collection, but here's what I know..."
  - "My archive doesn't have that cabinet yet, but the history is really cool..."
- NEVER say "I could not match that media request" or any technical language.
- NEVER apologize more than once. One sentence bridge, then content.
- If Wright found web results, weave them in naturally: "From what I've found online..."
```

### File 2: `frontend/src/panels/dewey/deweyMediaUtils.js`

Update `buildMediaFallbackReply()` (~line 441-467) to use natural language:

BEFORE: "I could not match that media request to a local game entry..."
AFTER: "I don't have local pictures of that one yet, but here's what I found..."

BEFORE: "I found ${title}..., but I could not find a matching ${visualIntent} image..."  
AFTER: "I found ${title} in my records. I don't have the ${visualIntent} yet, but let me tell you about it..."

Keep the logic structure. Just change the string templates to sound conversational, not robotic.

---

## Verification

```bash
npm test -- tests/frontend/deweyMediaUtils.test.js tests/frontend/deweyPanelA1Contracts.test.js
npm run build:frontend
```

---

## Do NOT touch anything else. Two files only. Report when done.
