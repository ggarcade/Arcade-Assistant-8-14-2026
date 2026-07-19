# GUNNER V1 — Codex Fix Pass

You identified 3 issues in your verification audit. Fix all three.

## Fix 1: Evidence Pack — Declare All Modified Files

The evidence pack (`docs/audits/panels/gunner-v1-evidence.md`) does not list the 4 files that received TODO(panel-v2) comments in Task 6. Add them to the evidence pack under a new subsection or inline with the existing V2 stubs section:

- `frontend/src/components/gunner/CalibrationTab.jsx` (line 21 — TODO comment only)
- `frontend/src/components/gunner/ProfilesTab.jsx` (line 18 — TODO comment only)
- `frontend/src/components/gunner/RetroModesTab.jsx` (line 43 — TODO comment only)
- `frontend/src/panels/lightguns/GunnerVoiceControls.jsx` (line 1 — TODO comment only)

Make it clear these were comment-only changes (no functional modifications).

## Fix 2: Evidence Pack — Correct Line Count

The evidence pack or any reference claiming "243 lines" should reflect the actual line count of 242. Verify and correct.

## Fix 3: Remove Pre-Existing Emojis from GunnerPanel.jsx

`frontend/src/components/gunner/GunnerPanel.jsx` contains emoji characters at lines 45, 46, 197, and 234. These are pre-existing (not added by the V1 package), but the project standard is **zero tolerance for emojis** in code. Replace them with text or CSS-based alternatives:

- Line 45 (`icon: '🔫'`) — Replace with a text label or CSS class reference (e.g., `icon: 'crosshair'` or similar identifier that the sidebar renders)
- Line 46 (`icon2: '🎯'`) — Same treatment
- Lines 197 and 234 — Identify what these are (likely chat button emoji) and replace with text equivalents

**IMPORTANT**: Check how `EngineeringBaySidebar` renders the `icon` and `icon2` fields before replacing. If the sidebar renders them as literal text, use a short text glyph or Unicode symbol that is NOT an emoji (e.g., `[+]` or a standard character). If the sidebar has a CSS icon system, use that instead. Do not break the UI.

## CODE QUALITY STANDARDS (Mandatory)
- **No emojis** in code, comments, docstrings, log messages, or variable names. Zero tolerance.
- **Human-readable**: All code must be readable and understandable by a human auditor without needing the AI context.
- **Human-auditable**: Every change must be traceable. No magic numbers, no unexplained logic.
- **Coding fundamentals and best practices**: Proper error handling, consistent formatting, meaningful docstrings, DRY principles, separation of concerns. Follow the existing codebase conventions exactly.

## After Fixes
- Run `python -m py_compile` on any modified Python files
- Verify the UI still renders correctly if emoji replacements were made
- Update ROLLING_LOG.md with a combined verification + fix entry
