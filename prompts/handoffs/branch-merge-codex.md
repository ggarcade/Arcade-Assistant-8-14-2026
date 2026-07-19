# BRANCH MERGE: codex/2026-04-23-baseline → master

You need to merge the `codex/2026-04-23-baseline` branch into `master`. These branches have diverged significantly — the codex branch has all V1 panel packages (Chuck, Wiz, PCSX2, Controller Wizard) while master has recent LoRa, Sam, and TTS work.

## Steps

1. `git fetch origin`
2. `git checkout master`
3. `git merge origin/codex/2026-04-23-baseline`
4. Resolve all conflicts. There will be approximately 24.

## Conflict Resolution Rules

### modify/delete conflicts (codex deleted, master modified)
For these files, **accept the codex deletion** — these were dead code removals:
- `frontend/src/panels/console-wizard/WizSidebar.jsx` — DELETE
- `frontend/src/panels/controller/MappingOverlay.jsx` — DELETE
- `frontend/src/panels/controller/MicButton.jsx` — DELETE
- `frontend/src/panels/led-blinky/ChatBox.jsx` — DELETE
- `frontend/src/panels/led-blinky/useBlinkyChat.js` — DELETE
- `frontend/src/panels/lightguns/LightGunsPanel.jsx` — DELETE

### content conflicts
For content conflicts, you MUST keep BOTH sides of the changes. These are additive — master added Sam guards and TTS circuit breaker, codex added Chuck/Wiz constitutions and panel refactors. Resolve by combining both contributions.

Key files to merge carefully:
- `ROLLING_LOG.md` — keep ALL entries from both branches, chronological order
- `backend/routers/scorekeeper.py` — keep Sam voice-write guards from master AND any codex changes
- `backend/services/controller_shared.py` — keep reject_voice_write from master AND codex additions
- `frontend/src/services/ttsClient.js` — keep TTS circuit breaker from master AND codex changes
- `frontend/src/panels/_kit/EngineeringBaySidebar.jsx` — CRITICAL: keep codex version (it has the latest refactors), but verify master additions are not lost
- `frontend/src/panels/index.json` — merge panel registry entries from both

## After Resolution
1. `git add .`
2. `git commit` (accept the default merge message)
3. `git push origin master`
4. Verify: `git log --oneline -n 5` should show the merge commit

## CODE QUALITY STANDARDS (Mandatory)
- **No emojis** in code, comments, docstrings, log messages, or variable names. Zero tolerance.
- **Human-readable**: All code must be readable and understandable by a human auditor.
- **Human-auditable**: Every change must be traceable.
- **Coding fundamentals and best practices**: Follow the existing codebase conventions exactly.
