# PRE-BASEMENT PUNCH LIST — Wave 2 Codex Batch

You are performing five surgical UI fixes on the Arcade Assistant frontend.
The code lives on the W: drive:

    W:\Arcade Assistant Master Build\Arcade Assistant Local

## READABILITY MANDATE

Every line of code you write or modify MUST be:
- **Human-readable**: Another developer (or the project owner reading diffs
  at 11 PM) should understand each change without needing to run the app.
- **Human-auditable**: No magic numbers, no unexplained constants, no
  compressed ternaries that hide logic. If a value means something, name it.
  If a decision was made, comment why.
- **Minimal**: Only touch the lines required for each fix. Do NOT refactor
  surrounding code, rename unrelated variables, or reformat existing style.

If you add a new constant, give it a descriptive name.
If you change a CSS value, leave a comment explaining what it was and why
it changed. Example: `/* was 200px; raised to 320px so the profile
section has room for the 4 player dropdowns */`

## READ FIRST

Before writing any code, read these files to understand the current state:

1. `frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx` — lines 2439-2446
   (champion trophy display)
2. `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx` — lines 43-56
   (CHUCK_PERSONA config, voiceProfile, TTS_VOICE_ID at line 208)
3. `frontend/src/panels/controller/ControllerChuckPanel.jsx` — lines 48, 76-77
   (CHUCK_VOICE_ID, voiceProfile)
4. `frontend/src/panels/voice/VoicePanel.jsx` — lines 94-114
   (VICKY_PERSONA, layout structure)
5. `frontend/src/panels/voice/voice.css` — primary section layout styles

## SCOPE CONSTRAINT

This batch covers ONLY these five items. Each is small and self-contained.
DO NOT touch backend Python files, AI chat logic, or Supabase functions.
Your total diff across all five fixes should be under 60 lines changed.

---

## FIX 1: Sam Champion Trophy — Missing Visual (#7)

**Location**: `frontend/src/panels/scorekeeper/ScoreKeeperPanel.jsx`
**Lines**: 2439-2446

**Problem**: When a tournament completes and has a winner, the trophy icon
section shows `<img src="/champion-trophy.png" ...>` but the trophy image
is small and does not visually celebrate the champion. The trophy container
needs a gold glow animation and larger display when a champion is crowned.

**What to do**:
1. Add a conditional CSS class `champion-crowned` to `tournament-winner-display`
   when `tournament.winner` is truthy.
2. In `frontend/src/panels/scorekeeper/scorekeeper.css`, add:
   - `.tournament-winner-display.champion-crowned` — gold glow shadow,
     scale bump (1.1), smooth transition
   - `.trophy-img` — ensure `max-height: 80px` (currently unconstrained)

**Verification**: Search for `trophy-img` and `tournament-winner-display` in
the CSS file. If styles already exist, modify in-place. Do not duplicate.

---

## FIX 2: Hide Vita3K, Xenia, Yuzu from Default Wizard View (#13)

**Location**: `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx`

**Problem**: Vita3K, Xenia, and Yuzu are dead emulators (no game library on
the cabinet). They clutter the Console Wizard dashboard. The existing
filtering logic already has `WIZARD_DEFERRED_EMULATOR_IDS` (line 458) for
emulators that should not appear by default.

**What to do**:
1. At line 458, add `'vita3k'`, `'xenia'`, and `'yuzu'` to the
   `WIZARD_DEFERRED_EMULATOR_IDS` Set:
   ```js
   // Emulators deferred from the default Wizard dashboard view.
   // These have no active game library on the cabinet.
   const WIZARD_DEFERRED_EMULATOR_IDS = new Set([
     'retroarch_gamepad',
     'vita3k',   // No Vita games on cabinet
     'xenia',    // No Xbox 360 games on cabinet
     'yuzu',     // No Switch games on cabinet (dead project)
   ]);
   ```

**Verification**: `isWizardDeferredEmulator()` at line 498 already reads
from this Set and feeds into `isDefaultWizardDomain()` at line 501. The
filter chain at line 509 already excludes deferred emulators. Adding IDs
to the Set is all that is needed — no new logic required.

---

## FIX 3: Vicki Primary Section Squished (#15)

**Location**: `frontend/src/panels/voice/voice.css`

**Problem**: The primary section of the Voice (Vicky) panel — containing
the profile card, player assignment grid, and session controls — is
vertically compressed, making it hard to read and interact with.

**What to do**:
1. Find the `.voice-primary` or `.vp-main` container rule and increase
   its `min-height` from whatever it currently is to `420px`.
2. Find the player assignment grid (`.vp-players-grid` or similar) and
   increase `gap` to at least `0.75rem`.
3. If `.vp-profile-card` exists, ensure its `padding` is at least `1rem`.
4. Add a comment: `/* Punch List #15: increased min-height so player
   dropdowns and profile card are not squished */`

**Verification**: After edits, visually confirm that the profile section
has breathing room. The 4-player dropdown grid should not overlap the
session start button.

---

## FIX 4: Vicki Chat Sidebar Colors Blown Out (#16)

**Location**: `frontend/src/panels/voice/VoicePanel.jsx` (persona config)
and `frontend/src/panels/voice/voice.css`

**Problem**: Vicki's chat sidebar accent color `#c8ff00` (lime green) is
extremely bright against the dark panel background, making text in the
sidebar hard to read. The glow `rgba(200, 255, 0, 0.35)` is also too
intense.

**What to do**:
1. In `VoicePanel.jsx` at line 100-101, soften the accent color:
   ```js
   // Softened from #c8ff00 / 0.35 glow — the raw lime was eye-burning
   // against the dark sidebar background.
   accentColor: '#a3e635',
   accentGlow: 'rgba(163, 230, 53, 0.22)',
   ```
2. If there is a `.vicky-sidebar` or `.eb-sidebar` override in `voice.css`
   that also hardcodes `#c8ff00`, update it to match.

**Verification**: The sidebar header, chip buttons, and send button should
still read as "green" (Vicky's brand) but should no longer wash out text.

---

## FIX 5: Swap Chuck / Wiz TTS Voices (#21)

**Location**:
- `frontend/src/panels/console-wizard/ConsoleWizardPanel.jsx` (line 208)
- `frontend/src/panels/controller/ControllerChuckPanel.jsx` (line 48)

**Problem**: Chuck and the Console Wizard panel accidentally share the same
ElevenLabs voice ID (`CwhRBWXzGAHq8TQ4Fs17` on Wiz, `vDchjyOZZytffNeZXfZK`
on Chuck). The plan is to swap them so each panel has a distinct voice.

**What to do**:
1. In `ConsoleWizardPanel.jsx` line 208, change:
   ```js
   // Wiz TTS voice — distinct from Chuck's voice on the Controller panel.
   // ElevenLabs voice: "Adam" (warm, technical narrator).
   const WIZ_TTS_VOICE_ID = 'pNInz6obpgDQGcFmaJgB';
   ```
   Also rename `TTS_VOICE_ID` → `WIZ_TTS_VOICE_ID` for clarity, and update
   the one reference at line ~5978.
2. In `ControllerChuckPanel.jsx` line 48, add a comment:
   ```js
   // Chuck TTS voice — ElevenLabs voice: "Antoni" (assertive, mechanical).
   // This is distinct from WIZ_TTS_VOICE_ID in ConsoleWizardPanel.
   const CHUCK_VOICE_ID = 'vDchjyOZZytffNeZXfZK';
   ```

**Verification**: Search globally for `CwhRBWXzGAHq8TQ4Fs17`. After this
fix, it should appear ZERO times in the codebase (replaced by the new Wiz
voice ID). `vDchjyOZZytffNeZXfZK` should appear only in
`ControllerChuckPanel.jsx`.

---

## FINAL CHECKLIST

After all five fixes:

1. Run `npx vite build` from `frontend/` — must exit 0 with no errors.
2. Confirm the total diff is under 60 changed lines.
3. Confirm no Python files were modified.
4. Confirm every new constant has a descriptive name and a comment
   explaining its purpose.
5. Confirm every CSS change has an inline comment explaining what changed
   and why.
