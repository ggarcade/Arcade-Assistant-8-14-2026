# PRE-BASEMENT PUNCH LIST — Wave 3 Claude Code Architecture Batch

You are performing four architecture-level fixes on the Arcade Assistant.
The code lives on the W: drive:

    W:\Arcade Assistant Master Build\Arcade Assistant Local

## READABILITY MANDATE

Every line of code you write or modify MUST be:
- **Human-readable**: The project owner will read every diff line-by-line.
  If a human can't understand the change in under 10 seconds, rewrite it.
- **Human-auditable**: Name every constant. Comment every non-obvious
  decision. No compressed logic, no ternary chains longer than one line.
- **Minimal**: Change only what is required. Do not reorganize imports,
  reformat existing code, or rename things that are not broken.
- **Tested**: Each fix must include a verification step that can be
  confirmed WITHOUT running the full app (grep, build check, or unit test).

## SAFETY CONSTRAINTS

- ALL AI chat MUST remain cloud-dependent via Supabase proxy layer or
  the engineering_bay/ai.py Gemini endpoint. Do NOT reroute any panel
  to local-only AI.
- Do NOT modify Supabase Edge Functions.
- Do NOT modify backend RLS policies.
- Do NOT install new dependencies.

---

## FIX 1: Vicki Mic/Prompt Confusion (#17)

**Location**: `frontend/src/panels/voice/VoicePanel.jsx`

**Problem**: Vicky's voice panel has a mic button that doubles as a chat
prompt trigger. When the user clicks the mic, it sometimes starts voice
recording AND sends a prompt to Vicky's AI — confusing the user about
whether they should speak or type.

**Root Cause**: The `handleVoiceTranscript` callback (line ~345) fires on
ANY transcript output from `useGemSpeech`, including partial transcripts.
The mic button onClick at line ~750 calls `toggleMic`, which starts
recording. But the `onTranscript` callback in `useGemSpeech` (line 400)
immediately fires with partial text, which triggers `addMessage` +
`chatWithVicky` — creating a premature AI call.

**What to do**:
1. Guard `handleVoiceTranscript` to only fire on FINAL transcripts:
   ```js
   // Only process final transcripts — ignore partials to avoid
   // premature AI calls while the user is still speaking.
   const handleVoiceTranscript = useCallback((text, isFinal) => {
     if (!text || !isFinal) return;
     // ... existing logic ...
   }, [addMessage, chatWithVicky, tryLightingCommand]);
   ```
2. Verify `useGemSpeech` passes `isFinal` to the callback. If it doesn't,
   add it. The hook is at `frontend/src/hooks/useGemSpeech.js`.

**Verification**: Grep for `onTranscript` in `useGemSpeech.js`. Confirm
the callback signature includes `(text, isFinal)` and only fires
`isFinal=true` when the transcript is complete (not during streaming).

---

## FIX 2: Lora Auto-Launch + Single-Result NLP (#18)

**Location**: `frontend/src/panels/launchbox/LaunchBoxPanel.jsx`

**Problem**: When Lora's game search returns exactly ONE result, the user
still has to click "Launch" manually. For a voice-first arcade cabinet,
this extra click is friction. The expected behavior: if exactly one game
matches, auto-launch after a short confirmation delay.

**What to do**:
1. Find the search results handler (likely `handleSearchResults` or the
   callback that processes `/api/local/launchbox/search` responses).
2. After results are set, add auto-launch logic:
   ```js
   // Auto-launch when exactly one game matches the search query.
   // A 1.5s delay gives the user time to see the match and cancel.
   if (results.length === 1 && autoLaunchEnabled) {
     const AUTO_LAUNCH_DELAY_MS = 1500; // human-readable delay
     autoLaunchTimerRef.current = setTimeout(() => {
       handleLaunchGame(results[0]);
     }, AUTO_LAUNCH_DELAY_MS);
     // Show countdown feedback so the user knows what's happening
     setAutoLaunchTarget(results[0]);
   }
   ```
3. Add a `useRef` for `autoLaunchTimerRef` and clear it on unmount or
   new search.
4. Add a state `autoLaunchEnabled` (default `true`) and expose a toggle.
5. Add a state `autoLaunchTarget` for UI feedback during the delay.
6. Cancel the timer if the user types a new search query.

**Verification**: The auto-launch timer should be clearable. Confirm
`clearTimeout` is called in: the search input onChange, the component
unmount cleanup, and any manual cancel button onClick.

---

## FIX 3: Lora Game Library Context (#2)

**Location**: `frontend/src/panels/launchbox/LaunchBoxPanel.jsx` +
`backend/routers/launchbox.py`

**Problem**: Lora's AI chat sidebar cannot see the game library. When a
user asks "Do we have Galaga?", Lora has no context about which games
are installed.

**What to do**:
1. Find the Lora persona config (likely `LORA_PERSONA` or similar) in
   `LaunchBoxPanel.jsx`. It should have a `contextAssembler` property.
2. If no `contextAssembler` exists, create one:
   ```js
   /**
    * Assembles runtime context for Lora's AI chat.
    * Includes the current game library summary so Lora can answer
    * questions like "Do we have Pac-Man?" without guessing.
    */
   const assembleLoraContext = useCallback(() => {
     const librarySnapshot = {
       totalGames: gameList?.length ?? 0,
       // Send up to 50 game titles — keeps token count manageable
       sampleTitles: (gameList || []).slice(0, 50).map(g => g.title || g.name),
       platformCounts: countByPlatform(gameList),
       searchQuery: currentSearch || null,
     };
     return {
       panel: 'launchbox',
       library: librarySnapshot,
     };
   }, [gameList, currentSearch]);
   ```
3. Pass it to the EngineeringBaySidebar: `contextAssembler={assembleLoraContext}`

**Verification**: After this change, Lora's chat request body should
include `extra_context.library.totalGames`. Verify by logging the
request body in the browser console Network tab.

---

## FIX 4: Vicki Session Dropdowns (#14)

**Location**: `frontend/src/panels/voice/VoicePanel.jsx`

**Problem**: The player-to-controller assignment dropdowns in Vicki's
panel do not persist their selection. When a user selects "Dad" for
Player 1, then navigates away and back, the selection resets to "None".

**Root Cause**: The `players` state at line 142 is initialized from
`buildDefaultPlayers()` every mount. It never reads from the saved
profile.

**What to do**:
1. In the `useEffect` that loads the profile (starting at line ~765),
   after setting `setProfile(...)`, check if the profile has saved
   player assignments:
   ```js
   // Restore player assignments from the saved profile.
   // This prevents the "reset to None" bug on re-mount.
   const savedPlayers = primaryProfile?.preferences?.players;
   if (Array.isArray(savedPlayers) && savedPlayers.length === 4) {
     setPlayers(savedPlayers);
   }
   ```
2. In the profile save handler (find `handleSaveProfile` or the Apply
   button handler), ensure `players` is included in the saved preferences:
   ```js
   preferences: {
     ...existingPreferences,
     players: players,       // persist player assignments
     vocabulary: vocabText,
     voiceAssignments,
   }
   ```

**Verification**: The `players` state should appear in the saved profile
JSON under `preferences.players`. Grep for `preferences` in the save
handler to confirm it's being sent to the backend.

---

## FINAL CHECKLIST

After all four fixes:

1. `npx vite build` from `frontend/` exits 0.
2. `python -m py_compile backend/routers/launchbox.py` exits 0.
3. Total diff is under 120 lines changed (these are bigger changes).
4. No new npm/pip dependencies added.
5. Every new function has a JSDoc/docstring explaining what it does.
6. Every non-obvious constant has a comment.
7. Auto-launch timer (#18) has at least 3 clearTimeout safety points.
8. Library context (#2) limits data to 50 game titles max.
