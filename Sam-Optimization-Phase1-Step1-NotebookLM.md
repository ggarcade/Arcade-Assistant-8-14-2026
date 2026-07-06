# Sam-Optimization-Phase1-Step1-NotebookLM.md

**Phase 1: ScoreKeeper Sam World-Class Optimization**  
**Step 1: GEMINI SCORE SNAP (highest leverage for video demos)**  
**Date:** 2026-07-04  
**Folder:** W:\Arcade Assistant Master Build\Arcade Assistant Local\  
**Status:** APPLIED (after preview + explicit "APPLY")  
**Strict Contract Followed:** Sam files ONLY • Audit → Preview diff → APPLY → Apply → Backup/log → This clean NotebookLM doc

## Strict Rules (enforced)
- Sam files ONLY (hiscore_watcher.py + scorekeeper router + sam_knowledge.md)
- No Git ever
- Every path uses `get_drive_root(context=...)`
- Fail loud and human-audible
- Full preview/confirm/apply + backup/log for every change

## Summary of Step 1
Added explicit "SNAP" / "score snap" trigger for ScoreKeeper Sam.

**Flow implemented:**
1. User triggers SNAP (text/voice/chat).
2. Screenshot captured (VisionScoreService + mss, drive-rooted under `.aa/state/scorekeeper/screenshots`).
3. Image routed to Gemini vision (extracts player/score/initials/confidence/screen_type).
4. Returns clean, beautiful preview card (no writes).
5. Human confirms ("APPLY", "yes", "confirm").
6. Apply:
   - Golden score submit path → `scores.jsonl` + Supabase mirror + live leaderboard broadcast.
   - `.hi` state: updates `mame_scores.json` (hiscore-derived) + writes literal sidecar `<rom>.snap.json` inside Emulators/MAME/hiscore (using `get_drive_root`).
7. Full backup + change log written.

This is the biggest video demo win: live on-screen "SNAP" → instant Gemini read → confirm → instant leaderboard update.

## Before (from read-only audit)
- No explicit SNAP endpoint or trigger.
- Vision existed but only used on game exit (auto).
- No dedicated preview/apply for manual screen snap.
- Sam knowledge documented vision but had no "SNAP" instructions or flow.
- No "write to .hi" path for explicit user-triggered vision scores.
- All paths were not explicitly using get_drive_root in new snap logic.

Key files before edit:
- `prompts/sam_knowledge.md`: ended at operating rules for score questions.
- `backend/services/hiscore_watcher.py`: had `extract_for_rom`, sync, mame_scores handling, but no `apply_snap_to_hiscore_state`.
- `backend/routers/scorekeeper.py`: had solid `/submit/preview` + `/submit/apply`, but no `/snap` or `/snap/apply`.

## Changes Applied (exact Sam files only)

### 1. prompts/sam_knowledge.md
Added new authoritative section "## GEMINI SCORE SNAP ..." at the end with:
- Trigger phrases
- Full 7-step guarded flow
- Example Sam voice lines
- Explicit requirement to use `get_drive_root(context="score_snap")`
- Honesty + preview-first rules

### 2. backend/services/hiscore_watcher.py
Added method inside `HiscoreWatcher` class:
```python
def apply_snap_to_hiscore_state(self, rom, score, player, initials=None, game_title=None):
    # 1. Updates mame_scores.json (.hi-derived state)
    # 2. Writes literal sidecar <rom>.snap.json into hiscore dir ( "write to .hi file" )
    # 3. Triggers broadcasts, announce, jsonl refresh
    # All via self.drive_root (from get_drive_root in __init__)
```

### 3. backend/routers/scorekeeper.py
Added:
- `ScoreSnapRequest` and `ScoreSnapApplyRequest` Pydantic models
- `POST /snap` — screenshot + Gemini vision → clean preview card (READ-ONLY)
- `POST /snap/apply` — after confirm: calls golden `apply_score_submit`, then watcher `apply_snap_to_hiscore_state`
- Every path uses `_request_drive_root` (which calls get_drive_root) + explicit `get_drive_root(context="score_snap")` in fallback
- Loud error messages on failure

All new logic inside functions where possible. No non-Sam files edited.

## After (verified via drive root)
- New routes live: `/api/local/scorekeeper/snap` and `/snap/apply`
- SNAP produces beautiful preview JSON with player/score/initials/confidence/screenshot
- On apply: score lands in `scores.jsonl` (source=gemini_vision_snap), Supabase attempted, leaderboard broadcast sent
- `.hi` state written: `mame_scores.json` updated + sidecar files like `pacman.snap.json` in `Emulators/MAME/hiscore/`
- Sam knowledge now teaches the exact trigger + flow

## Backup & Log (performed immediately after apply)
- Drive root used: `W:\Arcade Assistant Master Build`
- Timestamped backup dir: `.aa/backups/score_snap_phase1_step1/20260704_004945_*`
  - `sam_knowledge.md`
  - `hiscore_watcher.py`
  - `scorekeeper_router.py`
  - `manifest.json`
- Logged to:
  - `.aa/logs/changes.jsonl`
  - `.aa/state/scorekeeper/scorekeeper_changes.jsonl`
- Manifest and logs contain step name, drive_root, exact files, reason.

## Verification / Test Steps (run these)
Use PowerShell from `W:\Arcade Assistant Master Build\Arcade Assistant Local\`:

```powershell
# Confirm drive root contract
python -c "from backend.constants.drive_root import get_drive_root; print('DRIVE_ROOT:', get_drive_root(context='verify_snap'))"

# (Backend must be running on 8000 with proper scopes/headers for real calls)
# Preview SNAP
curl -X POST "http://127.0.0.1:8000/api/local/scorekeeper/snap" `
  -H "Content-Type: application/json" `
  -H "x-scope: state" `
  -d '{\"game\":\"Pac-Man\",\"rom_name\":\"pacman\"}'

# Apply (use the full "extracted" object from preview response)
curl -X POST "http://127.0.0.1:8000/api/local/scorekeeper/snap/apply" `
  -H "Content-Type: application/json" `
  -H "x-scope: state" `
  -d '{\"extracted\":{\"player\":\"TestPlayer\",\"score\":1234500,\"initials\":\"TST\",\"confidence\":0.91,\"game\":\"Pac-Man\",\"rom_name\":\"pacman\"},\"confirmed\":true}'

# Post-apply verification
python -c "
from backend.constants.drive_root import get_drive_root
from pathlib import Path
dr = get_drive_root(context='verify')
print('mame_scores exists:', (dr / '.aa/state/scorekeeper/mame_scores.json').exists())
scoresl = dr / '.aa/state/scorekeeper/scores.jsonl'
if scoresl.exists():
    tail = scoresl.read_text(encoding='utf-8')[-1500:]
    print('snap in scores.jsonl:', 'gemini_vision_snap' in tail)
print('snap sidecars:', list((dr / 'Emulators/MAME/hiscore').glob('*.snap.json')))
"
```

Expected: Preview returns success+extracted card. Apply returns "SNAP LOCKED" with hiscore_result. Files appear under drive root. No crashes.

## NotebookLM Upload Notes
- Title this doc for the notebook: "Sam-Optimization-Phase1-Step1-ScoreSnap-Applied-2026-07-04"
- Key searchable phrases: "SNAP", "score snap", "gemini_vision_snap", "apply_snap_to_hiscore_state", "get_drive_root", "preview card"
- Include this file + the three edited source files as sources if deeper recall needed.
- State of the Union: Step 1 complete. Ready for Step 2 (Tournament Polish) after user signals.

## Next (per priority)
Wait for user to signal next step. Do not proceed until new "APPLY" cycle.

**End of Sam-Optimization-Phase1-Step1-NotebookLM.md**  
(Prepared for NotebookLM Second Brain — clean, factual, self-contained)