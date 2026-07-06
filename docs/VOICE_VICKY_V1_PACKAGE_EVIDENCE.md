# Voice Vicky V1 Package Evidence

Date: 2026-06-03
Package: Voice Vicky + Active Actor Appliance-Grade V1

## Current Contract

Vicky owns the cabinet active actor signal, profile broadcast, consent
visibility, voice profile state, microphone/TTS readiness, and custom vocabulary
write lane. The AI prompt is advisory; `vicky_constitution.py` is the auditable
source of safety truth.

Canonical local state:

- `.aa/state/profile/active_actor.json`
- `.aa/state/profile/primary_user.json`
- `.aa/state/profile/user.json`
- `.aa/state/profile/consent.json`

Primary APIs:

- `GET /api/local/profile/active-actor`
- `POST /api/local/profile/save-and-broadcast`
- Existing profile/consent read and compatibility routes remain available.

## Capability Wiring

| Capability ID | Behavior | Route/Handler |
| --- | --- | --- |
| `voice.status` | Read profile and voice status | `getPrimaryProfile()` and Vicky context |
| `voice.profile_save` | Chat/UI-confirmed bundled profile save | `POST /api/local/profile/save-and-broadcast` |
| `voice.position_assign` | Set local seat state for next confirmed save | no standalone write route |
| `voice.vocab_update` | Chat/UI-confirmed vocabulary update | `POST /api/voice/update-user-vocab` |
| `lighting.temporary_voice_command` | Temporary, non-persistent lighting command | routed to Blinky-owned lighting lane |

Voice-origin profile, consent, vocabulary, active actor, and tendency writes are
blocked by the Vicky constitution and backend route guards. Temporary lighting
commands remain voice-available but cannot save LED profiles, mappings, or
configuration.

## Active Actor Notes

`ProfileContext` reads active actor first, then falls back to legacy profile
files. ScoreKeeper SAM now prefers fresh active actor state for player
attribution. Dewey no longer persists active primary profile identity; it may
display local identity context and route profile changes back to Vicky.

## Verification

- Backend: `test_vicky_constitution.py`, `test_profile_state_service.py`,
  `test_profile_active_actor_routes.py`, `test_tendency_vicky_guards.py`,
  `test_sam_player_context.py`
- Gateway/frontend: `turn_mode_proxy.spec.js`,
  `cors.not_configured.spec.js`, `vickyActiveActorContracts.test.js`
