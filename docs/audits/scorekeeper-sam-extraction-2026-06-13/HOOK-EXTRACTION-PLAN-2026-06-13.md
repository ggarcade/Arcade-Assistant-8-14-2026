# ScoreKeeperPanel.jsx — Extraction Plan (executor-ready, all three prompts)

**Author:** Claude (advisor). **Date:** 2026-06-13. **Executor:** Codex.
**Source:** `frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx` @ clean HEAD (2,872 lines).
**Verification:** every claim below was produced by code-reading agents and independently re-checked by adversarial verifiers against the real file (A: 7+anchors, B: 7, C: 7, D: 15), then key boundaries spot-checked by the advisor directly. Verdicts: **A sound, B sound, C sound, D minor-fixes** (all fixes folded in). Each: relocation anchors real, **no shared symbol wrongly moved, no missed external ref, no forbidden file touched, interface faithful.**

> **Note on process:** one workflow drafter pre-wrote `useSamVoice.js` to disk; the advisor removed it so the repo stays clean and each extraction remains Codex's to create+commit. Its full verified content is embedded below (§C). The Prompt-1 inventory workflow stalled (never wrote output); its substance — the hook inventory, dead-code confirmation, coupling — was independently re-established by the advisor's ground-truth and the solution verifiers, and is included below.

---

## PROMPT 1 — Audit (evidence)

### Hook inventory — 44 `useState` (not 47; the extra 3 in the brief are `useRef`/`useMemo`), grouped
| Subsystem | Hooks (line) |
|---|---|
| **Tournament** (→ D) | selectedPlayerCount(381), playerNames(382), tournament(389), pendingTournamentAction(414), tournamentList(453), archivedTournamentList(454), tournamentSaveWarning(461), tournamentPersistPending(462) — **8** |
| **Leaderboard / scores** | leaderboardData(418), leaderboardLoading(419), topScoreBanner(420), currentGameContext(421), mameCaptureStatus(422), topScoreLoading(423), scoresCached(424), pluginPaused(425), **gameFilter(428 — DEAD)**, coverage(429), byGame(437) — **11** |
| **Sam chat** | chatMessages(400), inputMessage(409), isProcessing(410), aiStatus(411), chatOpen(412), pendingSamActionIntent(415) — **6** |
| **Session / profile** | activeArcadeSession(432), paused(438), consent(439), fallbackProfileData(440), useProfileForScore(442) — **5** |
| **Score form / backup** | scoreForm(457), scorePreview(458), scoreIdentityNotice(459), guestScoreConfirmKey(460), lastBackup(465) — **5** |
| **Review** | reviewQueue(430), reviewBusyId(431), winnerCandidates(433), winnerCandidateBusyId(434) — **4** |
| **Voice** (→ C) | isListening(468), isSamSpeaking(469), voiceDraftMessage(470), voiceDraftStatus(471) — **4** |
| **Other** | activeView(413) — **1** |

### Dead-code inventory (confirmed; both self-documented with `TODO(sam-v2)`)
- **`gameFilter` (428):** whole-frontend grep of `\bgameFilter\b|\bsetGameFilter\b` returns ONLY the TODO @426 + the decl @428. **Zero readers. `setGameFilter` never invoked.** Safe to delete.
- **`sam-view` listener (1108–1119, cleanup 1202):** **no dispatcher anywhere in `frontend/src`** — no `dispatchEvent`/`CustomEvent('sam-view')` exists; the persona card switches views via URL params (effect 703–708). The `.sam-view-toggle` CSS class (render 1997 + `scorekeeper.css`) is a **different identifier** — leave it alone. Safe to remove. **Entanglement:** the listener lives *inside* the recognition `useEffect`, so its disposition is coordinated with extraction C (below).

### Candidate coupling/risk (summary; full contracts in Prompt 2)
- **A** (bracket helpers): pure, zero React/component coupling — confirmed. Only inbound coupling is internal (helpers call each other) + shared with the component body.
- **B** (leaderboard rank rows): reads leaderboard entry fields + the `fetchByGame` closure (must be a prop).
- **C** (voice): owns 4 states + 5 refs; the refs/setters are **co-owned by `submitChatMessage` + `handleChatInputChange` which stay in the panel** → they must be returned.
- **D** (tournament): the deepest coupling — ~30 returned symbols; touches chat, view, backup, Sam-action confirm.

---

## PROMPT 2 — Interface contracts (verified)
All four interface-faithful (A accurate, B accurate, C minor-corrections, D minor-corrections). The contracts are the basis for the Prompt-3 packages below; the corrections (C's full return surface, D's missing props) are already folded into the solutions.

---

## PROMPT 3 — The four executor-ready packages

### GLOBAL RULES
1. **Behavior-identical:** zero UI/API/rendered-output change. Bodies move **VERBATIM** (cut from source); the only edits are mechanical reference re-sourcing under the **same identifier**.
2. **Anchor-based diffs:** A→B→C→D all edit the same file; line numbers shift. Re-locate every cut by **symbol + quoted first/last source line**, never by the original-HEAD number.
3. **Order: A → B → C → D.** **A MUST land before D** (D imports `./bracketHelpers`). B and C are independent. Each is one independently-committable commit.
4. **Forbidden:** `samActionSafety.js`, `scoreSubmitSafety.js`, `LiveScoreWidget.jsx`, `CabinetHighScoresPanel.jsx`, `liveScoreState.js`, any `.css`, any backend. (Importing *from* `samActionSafety.js`/`scorekeeperClient.js` is allowed; modifying them is not.) Don't rename/restructure existing exports.
5. **Tests:** confirmed **no frontend test** asserts against the panel source or any moved symbol (frontend has no `test` npm script). No test edits required.

---

### ⚖️ THE ONE CROSS-EXTRACTION REFINEMENT (advisor recommendation, evidence-backed)
Your A spec keeps `inferPlayerCount`(131) and `deriveCurrentRound`(145) in the panel. **Grep proves each is called exactly once — at 714 and 717, both inside `adaptTournamentFromBackend`, which moves to D.** After D lands they have **zero panel consumers** → leaving them in the panel makes them orphans imported only by D (a panel→hook back-import smell).
**Recommendation:** move `inferPlayerCount` + `deriveCurrentRound` (and `PLAYER_COUNTS`, used by `inferPlayerCount` and JSX@2617) into `bracketHelpers.js` in **extraction A**. Then D imports all 11 helpers cleanly from `./bracketHelpers` with no back-import. This is the only change to your stated plan; everything else honors it.

---

### EXTRACTION A — `bracketHelpers.js` (new pure module) — verdict: **sound**
**Create** `frontend/src/panels/scorekeeper/bracketHelpers.js` containing these functions **cut verbatim** from `ScoreKeeperPanel.jsx`, each prefixed with `export` (no other edit). They form a closed, pure, React-free set (verified: `roundKeyFor`→`ROUND_KEY_MAP`; `buildBracketFromMatches`→`roundKeyFor`+`createPlayerObject`; `playerNameIsReady`→`normalizePlayerToken`; none reference any panel-scope symbol):

| Export | Source lines |
|---|---|
| `ROUND_KEY_MAP` | 52–57 |
| `roundKeyFor` | 118–122 |
| `createPlayerObject` | 124–129 |
| `extractPlayersFromMatches` | 173–191 |
| `buildBracketFromMatches` | 193–235 |
| `buildLocalBracket` | 237–335 |
| `normalizePlayerToken` | 337–342 |
| `playerNameIsReady` | 344–347 |
| `extractScoreText` | 349–352 |
| **+refinement →** `PLAYER_COUNTS` | 45 |
| **+refinement →** `inferPlayerCount` | 131–143 |
| **+refinement →** `deriveCurrentRound` | 145–161 |

**Panel diff:** delete the moved declarations; add one import:
`import { ROUND_KEY_MAP, PLAYER_COUNTS, roundKeyFor, createPlayerObject, extractPlayersFromMatches, buildBracketFromMatches, buildLocalBracket, normalizePlayerToken, playerNameIsReady, extractScoreText, inferPlayerCount, deriveCurrentRound } from './bracketHelpers'`
Every panel-body/JSX consumer (`ROUND_KEY_MAP`@146/719/1318, `roundKeyFor`@153/1266/1284/1585/1669, `PLAYER_COUNTS`@2617, `createPlayerObject`@721, `normalizePlayerToken`@1341/1356/1357, `playerNameIsReady`@1329/1330, `extractScoreText`@1362/1365/1375, the build fns@710/715/716) now resolves to the import under the same identifier — zero behavior change. *(D later moves several of these consumers; at that point the panel drops the now-unused imports.)*
**Checklist:** `rg "export" bracketHelpers.js` → all 12; `vite build`; `lint`; grep panel for each moved def name → only the import + consumers remain, no `function`/`const` definition; manual: bracket generate/advance at 4/8/16/32 unchanged.

---

### EXTRACTION B — `LeaderboardRankRow` (inline memo, NOT a new file) — verdict: **sound**
Insert this memo at module scope **immediately after the `BracketMatch` memo's closing `))` (≈L370)**, before the `// TODO(sam-v2)` comment — mirrors `BracketMatch`. It reproduces the 3 Gold/Silver/Bronze blocks (2106–2186) byte-for-byte per rank (verifier confirmed line-by-line parity of every class/icon/tag/handler):

```jsx
// Memoized leaderboard podium row (top 3). Consolidates the verbatim
// Gold/Silver/Bronze blocks (formerly the idx===0/1/2 branches of the
// leaderboard .map) into one rank-driven component. rank is 1|2|3.
const LeaderboardRankRow = React.memo(({ rank, playerName, score, dateStr, gid, onSelectGame }) => (
  <tr className={`sam-rank-row rank-${rank}`} onClick={() => gid && onSelectGame(gid)} style={{ cursor: gid ? 'pointer' : 'default' }}>
    <td colSpan="4">
      <div className="rank-row-inner">
        <div className="rank-info-left">
          <div className="rank-badge">
            <span className="material-symbols-outlined" style={{ fontSize: rank === 1 ? '1.125rem' : '1rem' }}>{rank === 1 ? 'emoji_events' : 'military_tech'}</span>
          </div>
          <span className="rank-number">#{rank}</span>
          <div className="rank-player-section">
            <span className="rank-player-name">{playerName}</span>
            {rank === 1 && <span className="rank-tag">MVP</span>}
          </div>
        </div>
        <div className="rank-info-right">
          <div className="rank-score-section">
            <span className="rank-score">{score}</span>
            {rank === 1 && <div className="rank-new-record">RECORD HOLDER</div>}
          </div>
          <span className="rank-date">{dateStr}</span>
        </div>
      </div>
    </td>
  </tr>
))
```
**Panel diff:** remove the three `// Rank N --` comment + `if (idx === 0/1/2) { return (...) }` blocks (2105–2132, 2134–2159, 2161–2186). Keep the `.map` derivations (2099–2103). Replace the three branches with one guarded return after `const gid = ...`:
```jsx
// Top 3 podium rows (Gold/Silver/Bronze)
if (idx < 3) {
  return (<LeaderboardRankRow key={idx} rank={idx + 1} playerName={playerName} score={score} dateStr={dateStr} gid={gid} onSelectGame={fetchByGame} />)
}
```
`fetchByGame` (parent closure @1050) is passed as `onSelectGame` — same function, same `fetchByGame(gid)` call. `formatScoreValue` stays module-level; the parent keeps computing `score` and passes the string. Standard row (idx≥3) + loading/empty rows **unchanged**.
**Checklist:** `rg "rank-1|rank-2|rank-3"` → gone (now `rank-${rank}`); `rg "LeaderboardRankRow"` → exactly 2 hits (def + use); `vite build`; manual: top-3 render identically (badges/tags/click), standard rows unchanged.
*Note (non-blocking): `React.memo` gives no real memo benefit since `fetchByGame` re-creates each render — output identical to today; useCallback is out of scope.*

---

### EXTRACTION C — `useSamVoice.js` (new hook) — verdict: **sound**
**Interface reconciliation (load-bearing):** your stated 6-member return is **insufficient** — `submitChatMessage` + `handleChatInputChange` stay in the panel and read/write the voice setters+refs, so the hook must return **12**. `stopSpeaking` is dropped from args (voice never uses it; render@2849 keeps the panel's import). The recognition `useEffect` is **split**: voice → hook; the `sam-view` listener → a standalone panel `useEffect` (handed to D). Create `frontend/src/panels/scorekeeper/useSamVoice.js`:

```js
/**
 * Arcade Assistant Human Index
 * Owner: ScoreKeeper Sam | Panel: sam | Layer: Frontend hook (extracted from ScoreKeeperPanel.jsx)
 * Purpose: Owns Sam's Web Speech API microphone capture lifecycle (recognition
 * init, transcript handling, auto-send debounce/dedup, mic toggle). Surfaces
 * voice-draft UI state plus the recognition refs the panel's submitChatMessage /
 * handleChatInputChange still read and write.
 * Safety: Behavior-identical extraction; bodies verbatim from ScoreKeeperPanel.jsx;
 * only closure deps (isProcessing, submitChatMessageRef, setAiStatus, setInputMessage) became args.
 * Related files: frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx.
 */
import { useState, useEffect, useRef, useCallback } from 'react'

export function useSamVoice({ isProcessing, submitChatMessageRef, setAiStatus, setInputMessage }) {
  // Voice / Speech Recognition state
  const [isListening, setIsListening] = useState(false)
  const [isSamSpeaking, setIsSamSpeaking] = useState(false)
  const [voiceDraftMessage, setVoiceDraftMessage] = useState('')
  const [voiceDraftStatus, setVoiceDraftStatus] = useState('')
  const recognitionRef = useRef(null)
  const voiceSessionRef = useRef({ id: 0, transcript: '', sent: false, error: false })
  const voiceAutoSendInFlightRef = useRef('')
  const voiceAutoSendTimerRef = useRef(null)
  const lastAutoSentTranscriptRef = useRef({ sessionId: 0, transcript: '' })

  // Initialize Web Speech API recognition  (verbatim from panel 1117-1206 minus sam-view)
  useEffect(() => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition
    if (!SpeechRecognition) {
      return undefined
    }

    const recognition = new SpeechRecognition()
    recognition.continuous = false
    recognition.interimResults = false
    recognition.lang = 'en-US'
    let finalTranscript = ''

    recognition.onresult = (event) => {
      const transcript = event.results[0]?.[0]?.transcript?.trim()
      if (transcript) {
        finalTranscript = transcript
        voiceSessionRef.current.transcript = transcript
        setInputMessage(transcript)
        setVoiceDraftStatus('transcribing')
        setVoiceDraftMessage('Transcribing...')
      }
    }

    recognition.onend = () => {
      setIsListening(false)
      const session = voiceSessionRef.current
      const transcript = (session.transcript || finalTranscript || '').trim()
      finalTranscript = ''

      if (session.error && !transcript) return

      if (!transcript) {
        setVoiceDraftStatus('no-audio')
        setVoiceDraftMessage('No speech detected. Try again when you are ready.')
        setAiStatus('No speech detected')
        return
      }

      if (session.sent) return

      session.sent = true
      setInputMessage(transcript)
      setVoiceDraftStatus('final')
      setVoiceDraftMessage(transcript)
      setAiStatus('Voice transcript captured - sending to Sam')

      if (voiceAutoSendTimerRef.current) {
        clearTimeout(voiceAutoSendTimerRef.current)
      }
      voiceAutoSendInFlightRef.current = transcript
      const sessionId = session.id
      voiceAutoSendTimerRef.current = setTimeout(async () => {
        voiceAutoSendTimerRef.current = null
        if (voiceAutoSendInFlightRef.current !== transcript) return
        if (
          lastAutoSentTranscriptRef.current.sessionId === sessionId &&
          lastAutoSentTranscriptRef.current.transcript === transcript
        ) {
          voiceAutoSendInFlightRef.current = ''
          return
        }
        const sent = await submitChatMessageRef.current?.(transcript, { source: 'voice', sessionId })
        if (!sent && voiceAutoSendInFlightRef.current === transcript) {
          voiceAutoSendInFlightRef.current = ''
        }
      }, 150)
    }
    recognition.onerror = (event) => {
      const transcript = (voiceSessionRef.current.transcript || finalTranscript || '').trim()
      voiceSessionRef.current.error = true
      setIsListening(false)
      if (event?.error === 'aborted' && transcript) return
      if (event?.error === 'no-speech' || !transcript) {
        setVoiceDraftStatus('no-audio')
        setVoiceDraftMessage('No speech detected. Try again when you are ready.')
        setAiStatus('No speech detected')
        return
      }
      setVoiceDraftStatus('error')
      setVoiceDraftMessage('Voice input failed. Try again when you are ready.')
      setAiStatus('Voice input failed')
    }

    recognitionRef.current = recognition

    return () => {
      if (voiceAutoSendTimerRef.current) clearTimeout(voiceAutoSendTimerRef.current)
      try { recognition.abort() } catch { /* ignore */ }
    }
  }, [])

  const toggleListening = useCallback(() => {
    const recognition = recognitionRef.current
    if (!recognition) {
      setVoiceDraftStatus('error')
      setVoiceDraftMessage('Voice input is not available in this browser.')
      setAiStatus('Voice unavailable')
      return
    }

    if (isProcessing) {
      setVoiceDraftStatus('blocked')
      setVoiceDraftMessage('Sam is still responding. Try the mic again when he is ready.')
      setAiStatus('Sam is still responding')
      return
    }

    if (isListening) {
      setVoiceDraftStatus('transcribing')
      setVoiceDraftMessage('Transcribing...')
      try { recognition.stop() } catch { /* already stopped */ }
    } else {
      try {
        voiceSessionRef.current = { id: voiceSessionRef.current.id + 1, transcript: '', sent: false, error: false }
        if (voiceAutoSendTimerRef.current) {
          clearTimeout(voiceAutoSendTimerRef.current)
          voiceAutoSendTimerRef.current = null
        }
        voiceAutoSendInFlightRef.current = ''
        setInputMessage('')
        setVoiceDraftStatus('listening')
        setVoiceDraftMessage('Listening...')
        setAiStatus('Listening...')
        recognition.start()
        setIsListening(true)
      } catch {
        setVoiceDraftStatus('error')
        setVoiceDraftMessage('Voice input is already active.')
      }
    }
  }, [isListening, isProcessing])

  return {
    isListening, isSamSpeaking, setIsSamSpeaking, voiceDraftMessage, voiceDraftStatus, toggleListening,
    // extra surface the panel's submitChatMessage / handleChatInputChange still read/write:
    setVoiceDraftMessage, setVoiceDraftStatus, voiceSessionRef, voiceAutoSendInFlightRef, voiceAutoSendTimerRef, lastAutoSentTranscriptRef,
  }
}

export default useSamVoice
```

**Panel diff:**
- Add `import { useSamVoice } from './useSamVoice'` with the sibling imports.
- Remove voice state/refs 467–478 **except keep** `submitChatMessageRef`(473) + `sendGuardRef`(474). Replace with the hook call (after `isProcessing`/`setAiStatus`/`setInputMessage` are in scope):
  ```js
  const submitChatMessageRef = useRef(null)
  const sendGuardRef = useRef(false)
  const { isListening, isSamSpeaking, setIsSamSpeaking, voiceDraftMessage, voiceDraftStatus, toggleListening,
          setVoiceDraftMessage, setVoiceDraftStatus, voiceSessionRef, voiceAutoSendInFlightRef,
          voiceAutoSendTimerRef, lastAutoSentTranscriptRef } = useSamVoice({ isProcessing, submitChatMessageRef, setAiStatus, setInputMessage })
  ```
  (The effect @1881–1883 `submitChatMessageRef.current = submitChatMessage` is unchanged.)
- **Effect split:** replace the recognition `useEffect` (1105–1206) with the voice-removed version (moved to the hook) AND leave this standalone sam-view effect in the panel for D:
  ```js
  // TODO(sam-v2): latent — no code dispatches the 'sam-view' event (persona card uses URL params).
  useEffect(() => {
    const handleViewSwitch = (e) => {
      if (e.detail === 'tournament') setActiveView('tournament')
      else if (e.detail === 'highscores') setActiveView('highscores')
    }
    window.addEventListener('sam-view', handleViewSwitch)
    return () => window.removeEventListener('sam-view', handleViewSwitch)
  }, [])
  ```
- Remove `toggleListening` (1208–1252) — now from the hook. Render unchanged (`stopSpeaking` import stays).
**Checklist:** `vite build`; lint (no new exhaustive-deps); grep panel → `recognitionRef`/`setIsListening` = 0 hits; the other refs/setters appear only in `submitChatMessage`/`handleChatInputChange` + the destructure; `useSamVoice` = 2 hits; hook file has no `sam-view`/`sendGuardRef`/`setActiveView`/`stopSpeaking`; manual: mic toggle, recognition, 150ms auto-send + dedup, isSamSpeaking around TTS, blocked-while-processing.

---

### EXTRACTION D — `useTournament.js` (new hook) + 2 dead-code removals — verdict: **minor-fixes (all folded in)**
**Interface reconciliation (gaps closed):** your stated props miss three that `confirmPendingSamAction` needs — **`undoLast`, `restoreFromBackup`, `setPendingSamActionIntent`** (added). The pure bracket helpers are **imported directly from `./bracketHelpers`** (cleaner than 11 props; this is A's purpose). The 7 service fns are imported from `scorekeeperClient`. `speakAsSam` stays a prop. Final signature:
```js
export function useTournament({ addChatMessage, setActiveView, setLastBackup, setAiStatus, setIsProcessing,
                                lastBackup, speakAsSam, undoLast, restoreFromBackup, setPendingSamActionIntent })
```
**Hook imports:** React; `{ previewTournamentCreate, applyTournamentCreate, previewTournamentReport, applyTournamentReport, getTournament, listTournaments, archiveTournament } from '../../services/scorekeeperClient'`; `{ isSamConfirmableAction } from './samActionSafety'`; the 11 helpers `from './bracketHelpers'`; and re-declare `const TOURNAMENT_SAVE_FAILURE_MESSAGE = '…'` (copy of panel L68; only `advancePlayer` reads it).
**Hook body — move VERBATIM (cut by anchor):** 8 states [381,382,389,414,453,454,461,462], 2 refs [484,485], `generateBracket`[710], `adaptTournamentFromBackend`[712–738], `applyBackendTournament`[740–773], `refreshTournamentLists`[775–785], the **2 auto-bracket effects**[1254–1287] *(recommended — they depend entirely on moved refs/state)*, `computeMatchIndex`[1289–1315], `getPlayableTournamentMatches`[1317–1337], `parseTournamentWinnerIntent`[1339–1381], `applyConfirmedTournamentResult`[1383–1417], `advancePlayer`[1419–1488], `createCustomBracket`[1540–1597], and the contiguous `archiveCurrentTournament`+`currentMatchInfo`+`savedTournamentList`+`resetTournamentLocally`+`confirmPendingSamAction`[1599–1702]. **Do NOT cut** the interleaved `undoLast`[1491–1509], `restoreFromBackup`[1511–1529], `updatePlayerName`[1531–1538] — cut around them.
**Return (~30):** the 8 states + their 8 setters + `generateBracket, applyBackendTournament, refreshTournamentLists, advancePlayer, createCustomBracket, archiveCurrentTournament, resetTournamentLocally, computeMatchIndex, getPlayableTournamentMatches, parseTournamentWinnerIntent, applyConfirmedTournamentResult, confirmPendingSamAction, currentMatchInfo, savedTournamentList`. *(`adaptTournamentFromBackend` is internal-only — not returned.)*

**Panel diff:**
- Add `import { useTournament } from './useTournament'`. **Keep** the `scorekeeperClient`(25) and `ttsClient`(30) imports (staying code still uses them).
- **Wiring (the one non-mechanical step):** place the `useTournament(...)` call near the top (after `addChatMessage`). `confirmPendingSamAction` needs `undoLast`(1491)+`restoreFromBackup`(1511) which are declared *later* → **relocate those two `const` declarations above the call** (mechanical move; verified safe — they only reference panel-resident symbols and only execute inside callbacks, so `useCallback` identity is stable). Destructure the ~30 returns.
- **Render: zero JSX edits** — every reference resolves to the destructured return under the same identifier (verified across 2012–2803).
- **Dead-code removal #1 (`gameFilter`):** delete lines 426–428.
- **Dead-code removal #2 (`sam-view`):** in the standalone sam-view effect C left, **remove it** (no dispatcher) — or comment it latent (your call; recommend **remove**, it's confirmed unreachable). If D lands before C, remove the 3 event sites by content (delete 1107–1115; change 1119 → `return undefined`; delete 1202). **Do not touch** the `.sam-view-toggle` className.
**Checklist:** **first** confirm `bracketHelpers.js` exists with all 11 exports (else STOP); `vite build`; lint; grep panel → no moved def/state/ref remains; `gameFilter`/`'sam-view'` event gone (CSS toggle stays); `undoLast`/`restoreFromBackup`/`setPendingSamActionIntent` still defined in panel AND passed into the hook; manual: full tournament CRUD (create 4/8/16/32, advance, archive, load/resume), winner-intent + confirm, Sam-action undo/restore, dead-code invisible.

---

## APPENDIX — verifier verdicts
| Extraction | Verdict | Anchors | Shared moved | Missed refs | Forbidden | Interface | Dead-code |
|---|---|---|---|---|---|---|---|
| A bracketHelpers.js | sound | 7+ | none | none | no | faithful | n/a |
| B LeaderboardRankRow | sound | 7 | none | none | no | faithful | n/a |
| C useSamVoice.js | sound | 7 | none | none | no | faithful | n/a (splits effect for D) |
| D useTournament.js | minor-fixes | 15 | none | none | no | faithful | both removals behavior-neutral |

**D's "minor-fixes" (folded in):** (a) hard precondition — A must land first; (b) the `undoLast`/`restoreFromBackup`/`setPendingSamActionIntent` interface gap (closed in the signature) + the mechanical reorder of those two decls above the hook call. **Cross-extraction refinement:** move `inferPlayerCount`/`deriveCurrentRound`/`PLAYER_COUNTS` into A (grep-proven no panel consumer after D).
