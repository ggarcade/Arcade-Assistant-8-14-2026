# CODEX WORK ORDER: Dewey Arcade Cabinet Storyteller + Wright Internet Search

**Date:** 2026-06-23
**Authored by:** Antigravity (Architect)
**Executor:** Codex
**Auditor:** Antigravity + Greg (post-execution review)
**Branch:** master
**Supabase Ref:** `zlkhsxacfyxsctqpvbsh` (Arcade Assistant Backend — DO NOT touch Website resources)

> ⚠️ **WORKING DIRECTORY: ALL files are on the W: drive.**
> ```
> W:\Arcade Assistant Master Build\Arcade Assistant Local\
> ```
> This is NOT in the AI-Hub repo on C:. The gateway, frontend, and all Dewey code live on W:.
> Do NOT look for or modify files on C:\Users\Dad's PC\Desktop\AI-Hub.

---

## Context Brief

Dewey is the arcade cabinet historian on G&G Arcade touchscreen cabinets. Currently, when someone asks "Tell me about Pac-Man," the system returns ONE image with a factual JSON response. Greg wants a **magical experience**: all available media (cabinet photo, marquee, control panel, video snap, flyers) displayed as a scrollable gallery while Dewey narrates the cabinet's history like a museum docent.

**Two personas, two jobs:**
- **Dewey** = Arcade cabinet storyteller. LOCAL media only. Creates wonder and delight.
- **Wright** = Internet researcher for console games and general gaming questions. Gemini + Google Search grounding.

**Priority:** Nail the arcade cabinet experience first. Wright is mechanical routing only — no persona polish yet.

---

## Ponytail Rules (MANDATORY)

- Default mode: `full`. The decision ladder applies to ALL code.
- No new dependencies. No abstractions nobody asked for.
- Deletion over addition. Boring over clever. Fewest files possible.
- Mark intentional simplifications with `ponytail:` comments.
- **Never lazy about:** input validation, error handling, security, accessibility.

---

## Scope Constraint

You are modifying **at most 4 files**. If you find yourself touching more, STOP and document why.

| File | Drive | Action |
|------|-------|--------|
| `gateway/routes/deweySearch.js` | W: | MODIFY — arcade routing + storyteller prompt + Wright routing |
| `gateway/services/launchboxIndex.js` | W: | MODIFY — new `resolveAllArcadeMedia()` export |
| `frontend/src/panels/dewey/DeweyPanel.jsx` | W: | MODIFY — minimal, only if needed for multi-item gallery |
| `frontend/src/panels/dewey/deweyMediaUtils.js` | W: | MODIFY — minimal, only if needed for video snap handling |

**DO NOT** modify:
- Any file on C: drive
- Supabase Edge Functions
- Backend Python files
- Any test files (we'll add tests after verification)

---

## Design Decisions (Pre-Resolved)

| Question | Answer |
|----------|--------|
| Wright placement | Lives inside the same Dewey chat. Routing is backend-only. No new panel/UI. |
| TTS timing | Narrate in parallel while gallery loads (current streaming behavior — no change). |
| Gallery rendering | Use existing `expandedItems[]` in `InlineArchiveCard`. No new component. |

---

## Task 1: `resolveAllArcadeMedia()` in launchboxIndex.js

**Goal:** New exported function that, given a game title, returns ALL available media for that title on the Arcade platform.

**Input:** `resolveAllArcadeMedia(title: string)`

**Output:**
```js
{
  found: boolean,
  game: { title, platform: 'Arcade', publisher, developer, year, notes, ... },
  media: [
    { type: 'Cabinet', folder: 'Arcade - Cabinet', url: '/api/launchbox/image/...', kind: 'image', source_tree: 'dewey_artwork' },
    { type: 'Marquee', folder: 'Arcade - Marquee', url: '/api/launchbox/image/...', kind: 'image', source_tree: 'dewey_artwork' },
    { type: 'Video Snap', folder: 'Video - Snap', url: '/api/launchbox/video/...', kind: 'video', source_tree: 'dewey_artwork' },
    // ... all found media types
  ]
}
```

**Implementation notes:**
- Use the existing `deweyImageIndex` (loaded from `dewey_art_index.json`, 145 MB, 130K games).
- For each title match on platform "Arcade", iterate ALL `IMAGE_TYPES` and collect every media entry that exists.
- Include video snaps from both:
  - `Dewey Images Artwork.../Arcade/Video - Snap/` (7,995 files)
  - `LaunchBox/Videos/Arcade/` (262 files) — already in `videoManifest`
- Use existing `buildIndexedImageUrl()` and `buildVideoUrl()` helpers for URL construction.
- Sort media: Cabinet first, then Marquee, Control Panel, Video Snap, Flyer, Screenshot, others.
- If no exact title match, try the existing `titleCandidates` fuzzy lookup.

**Media priority order (this IS the gallery order — the whole cabinet in one interaction):**
1. Arcade - Cabinet (the machine itself)
2. Video - Snap (gameplay in motion)
3. Arcade - Control Panel (the controls layout)
4. Arcade - Marquee (the sign on top)
5. Arcade - Circuit Board (the actual board inside)
6. Arcade - Controls Information (how-to-play card)
7. Advertisement Flyer - Front (original promo art)
8. Screenshot - Gameplay (still screenshot)
9. Clear Logo

**Greg's rule: ONE interaction = the COMPLETE cabinet.** No follow-up needed to see more. The user scrolls through the full story of the machine.

**Existing code to study:**
- `resolvePreferredMedia()` (line ~800+) already does single-media resolution per IMAGE_TYPES priority
- `buildIndexedMediaUrl()` (line 326) builds URLs from index entries
- `videoManifest` Map (line 125) stores video candidates by `platform::title` key

---

## Task 2: Arcade Cabinet Routing in deweySearch.js

**Goal:** When someone asks about an arcade game/cabinet, return a multi-media gallery from local files + a storyteller narration from Gemini.

**New regex:**
```js
const ARCADE_GAME_QUERY_RE = /\b(tell me about|what is|show me|pull up|bring up|who made|when was|history of)\b.{0,120}\b(arcade|cabinet|coin.?op|mame)\b|\b(arcade|cabinet)\b.{0,120}\b(tell|show|what|who|when|history)\b/i;
```

But also: ANY query that resolves to an Arcade platform game in the art index should use this path. The regex is a hint, the index match is the truth.

**New flow in the POST handler (line 684+):**

```
1. Check hardware resolver (existing — unchanged)
2. Check: is this an arcade cabinet/game query?
   a. Try resolveAllArcadeMedia(title)
   b. If found → build multi-item response + fire storyteller narration
   c. Return items[] with all media + narration text
3. Else → Wright grounded internet search (existing runGroundedSearch with Wright prompt)
4. Fallback → V2 archive search (existing — unchanged)
```

**Storyteller prompt** (new constant, replaces GROUNDED_SEARCH_SYSTEM for arcade queries):

```js
const ARCADE_STORYTELLER_SYSTEM = `
You are Dewey, the storyteller of arcade cabinets at G&G Arcade.
Your audience is kids and families (ages 8-14). You tell arcade history
like a museum docent who genuinely loves these machines.

When someone asks about an arcade cabinet:
- Tell them WHEN it came out and WHO made it
- Describe what the CABINET looked like (upright, cocktail, dedicated, conversion)
- Mention what made the GAMEPLAY special or groundbreaking
- Share one surprising or fun fact that creates wonder
- Keep it to 3-5 sentences — this plays on a touchscreen with TTS

Tone: enthusiastic, warm, knowledgeable. Make them feel like they are
standing in a 1980s arcade.

SAFETY RULES:
- Never discuss violence in graphic detail. Keep it age-appropriate.
- Never mention online accounts, purchases, downloads, or microtransactions.
- Never provide ROM, emulator download, or piracy information.
- Never reference mature-rated content, horror, or gambling.

SOURCE RULES:
Use Google Search grounding for facts. ONLY cite these source types:
- Wikipedia, The Arcade Museum / KLOV, Arcade-History.com, MobyGames, IGDB
- Official publisher/manufacturer sites (Namco, Midway, Atari, Capcom, etc.)

RESPONSE FORMAT:
Return ONLY valid JSON:
{
  "narration": "3-5 sentence storyteller narration for TTS",
  "title": "exact game title",
  "year": "release year",
  "publisher": "publisher/manufacturer",
  "developer": "developer",
  "cabinet_type": "upright|cocktail|dedicated|conversion|mini",
  "fun_fact": "one surprising fact"
}

RULES:
- Your ENTIRE response must be the JSON object above. No text before or after.
- Do NOT wrap in markdown code fences. Raw JSON only.
`.trim();
```

**Response construction for arcade queries:**

The items[] array should contain one item per media type found, structured like the existing `hardwareSearchResult()` output but with multiple items:

```js
// Primary item gets the narration as description
items[0] = {
  title: 'Pac-Man',
  description: narration,  // from LLM storyteller
  image: cabinetPhotoUrl,
  mediaTypeDisplayed: 'Cabinet',
  kind: 'image',
  isLocalArtwork: true,
  source: 'dewey_artwork',
  sourceType: 'local',
  // ... standard fields
}

// Additional items for each media type
items[1] = { ...marqueeItem, mediaTypeDisplayed: 'Marquee' }
items[2] = { ...controlPanelItem, mediaTypeDisplayed: 'Control Panel' }
items[3] = { ...videoSnapItem, mediaTypeDisplayed: 'Video Snap', kind: 'video' }
items[4] = { ...flyerItem, mediaTypeDisplayed: 'Advertisement Flyer' }
// etc.
```

**Important:** Remove the video URL filter on line 490 of `mediaUrl()` for arcade queries. Video snaps should be returned with `kind: 'video'` as separate items. The current filter was correct for single-image responses but wrong for gallery responses.

---

## Task 3: Wright Internet Search Routing

**Goal:** Non-arcade queries use a Wright-flavored grounded search prompt instead of Dewey's.

**Implementation:** Rename/fork `GROUNDED_SEARCH_SYSTEM` to `WRIGHT_SEARCH_SYSTEM`. Change the persona line:

```js
const WRIGHT_SEARCH_SYSTEM = `
You are Wright, a gaming research assistant at G&G Arcade.
Your audience is kids ages 8-14. Use simple, enthusiastic language. No jargon.
${/* ... rest is identical to current GROUNDED_SEARCH_SYSTEM ... */}
`.trim();
```

In the POST handler, the routing becomes:
- Arcade cabinet query → `ARCADE_STORYTELLER_SYSTEM` + local media
- Everything else → `WRIGHT_SEARCH_SYSTEM` + `runGroundedSearch()`

**This is mechanical.** Copy the existing prompt, change the name. No new route, no new endpoint, no new frontend component.

---

## Task 4: Frontend Multi-Media Gallery (MINIMAL)

**Goal:** Ensure the frontend correctly renders multi-item search results with video snaps.

**Check first:** The existing `buildArchiveCardsFromItems()` in DeweyPanel.jsx (line 511) already creates `expandedItems[]` from multiple items. And `InlineArchiveCard` (line 730+) already renders `<video>` elements for items with `videoUrl`. 

**You may not need to change any frontend code.** The backend returning multiple items with proper `kind` and `videoUrl` fields may be sufficient. Test this first.

**If you DO need changes**, they should be limited to:
- Ensuring `buildArchiveCardsFromItems()` doesn't `.slice(0, 1)` when source is `arcade_storyteller`
- Ensuring video items get their `videoUrl` passed through correctly

---

## File Structure Reference

```
W:\Arcade Assistant Master Build\
├── Dewey Images Artwork for Arcade Assistant General Questions\
│   └── Arcade\
│       ├── Arcade - Cabinet\          (2,896 files, 1,567 unique titles)
│       ├── Arcade - Marquee\          (13,109 files)
│       ├── Arcade - Control Panel\    (1,507 files)
│       ├── Arcade - Controls Information\  (2,686 files)
│       ├── Arcade - Circuit Board\    (1,607 files)
│       ├── Advertisement Flyer - Front\   (2,531 files)
│       ├── Advertisement Flyer - Back\    (1,486 files)
│       ├── Video - Snap\              (7,995 files)
│       ├── Screenshot - Gameplay\     (3,851 files)
│       ├── Clear Logo\
│       └── ... (Box art, Cart, Fanart, etc.)
├── LaunchBox\
│   ├── Videos\Arcade\                 (262 files)
│   └── Images\Arcade\                 (more media)
└── Arcade Assistant Local\
    ├── gateway\
    │   ├── routes\deweySearch.js       (763 lines — YOUR MAIN TARGET)
    │   ├── services\launchboxIndex.js  (3,055 lines — add resolveAllArcadeMedia)
    │   ├── adapters\gemini.js          (DO NOT MODIFY)
    │   └── data\dewey_art_index.json   (145 MB, 130K games — READ ONLY)
    └── frontend\
        └── src\panels\dewey\
            ├── DeweyPanel.jsx          (3,257 lines — MINIMAL changes only)
            └── deweyMediaUtils.js      (476 lines — MINIMAL changes only)
```

**File naming convention for media:**
```
Pac-Man-01.png          (first cabinet photo)
Pac-Man-02.png          (second cabinet photo)
10-Yard Fight _85-01.png  (underscores replace special chars)
```

---

## Success Criteria

Run these test queries against the gateway and verify:

| # | Query | Expected |
|---|-------|----------|
| 1 | "Tell me about Pac-Man" | Full cabinet gallery: cabinet photo, video snap, control panel, marquee, circuit board, flyer + storyteller narration |
| 2 | "Show me the Donkey Kong cabinet" | Full cabinet gallery (all available media types) + storyteller narration |
| 3 | "What is Galaga?" | Full cabinet gallery + storyteller narration |
| 4 | "Show me the Dreamcast" | Hardware resolver (unchanged — console photo) |
| 5 | "Tell me about Zelda for NES" | Wright internet search (console game) |
| 6 | "What is an Atari 2600?" | Hardware resolver (unchanged — console photo) |

**Greg's "whole cabinet" rule:** One interaction = the COMPLETE picture. Cabinet, video snap, control panel, marquee, circuit board — everything available for that title. The user scrolls through the full story of the machine without asking follow-up questions.

**Arcade query response shape (verify):**
```json
{
  "items": [
    { "title": "Pac-Man", "description": "storyteller narration...", "image": "/api/launchbox/image/...", "mediaTypeDisplayed": "Cabinet", "kind": "image", "isLocalArtwork": true },
    { "title": "Pac-Man", "videoUrl": "/api/launchbox/video/...", "mediaTypeDisplayed": "Video Snap", "kind": "video" },
    { "title": "Pac-Man", "image": "/api/launchbox/image/...", "mediaTypeDisplayed": "Control Panel", "kind": "image" },
    { "title": "Pac-Man", "image": "/api/launchbox/image/...", "mediaTypeDisplayed": "Marquee", "kind": "image" },
    { "title": "Pac-Man", "image": "/api/launchbox/image/...", "mediaTypeDisplayed": "Circuit Board", "kind": "image" },
    { "title": "Pac-Man", "image": "/api/launchbox/image/...", "mediaTypeDisplayed": "Advertisement Flyer", "kind": "image" }
  ],
  "diagnostic": { "reason": "arcade_storyteller", "sourceType": "local", "media_count": 6 }
}
```

---

## What NOT To Do

1. **Do NOT create new files.** No new routes, no new services, no new components.
2. **Do NOT modify tests.** We'll add tests after verifying the implementation works.
3. **Do NOT touch the gemini-proxy Edge Function** or any Supabase resources.
4. **Do NOT add npm dependencies.**
5. **Do NOT modify the art index JSON.** It's a build artifact from `build-dewey-art-index.cjs`.
6. **Do NOT refactor existing working code** that isn't related to these tasks.
7. **Do NOT push to git.** Leave that for the architect review.

---

## Completion Checklist

- [ ] `resolveAllArcadeMedia()` exported from `launchboxIndex.js`
- [ ] Arcade cabinet queries return multi-media gallery items
- [ ] Video snaps included in gallery (kind: 'video', videoUrl populated)
- [ ] Storyteller narration fires via Gemini grounded search with `ARCADE_STORYTELLER_SYSTEM`
- [ ] Non-arcade queries route through `WRIGHT_SEARCH_SYSTEM`
- [ ] Existing hardware queries unchanged
- [ ] Frontend renders multi-item gallery (verify, may need zero changes)
- [ ] All changes documented with WHY comments
- [ ] No new files created
- [ ] No new dependencies added
