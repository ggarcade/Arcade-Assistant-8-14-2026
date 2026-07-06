# Gunner (Light Guns) V1 Safety Package - Evidence Pack

Date: 2026-05-30
Branch: codex/2026-04-23-baseline
Scope: V1 = voice-write safety infrastructure ONLY. No router consolidation, no
UI redesign, no new features (all deferred to V2).

This pack documents the V1 safety work for the Gunner persona, which spans two
HTTP routers (gunner.py and lightguns.py) and the live GunnerPanel frontend.
This evidence pack is 242 lines after the Codex fix pass; every path below was verified against the live tree on
W:\Arcade Assistant Master Build\Arcade Assistant Local (not the handed-in
spec, which contained stale paths - see "Spec deviations" at the end).

---

## 1. Endpoint inventory (both routers)

### Router registration (backend/app.py:691-694)

    app.include_router(lightguns.router, prefix="/lightguns", tags=["lightguns"])
    app.include_router(lightguns.router, prefix="/api/local/lightguns", tags=["lightguns"])
    app.include_router(gunner.router)                                  # gunner.py has prefix="/gunner"
    app.include_router(gunner.router, prefix="/api/local", tags=["gunner"])

Effective prefixes:
- gunner.py    -> `/gunner/*`    and `/api/local/gunner/*`
- lightguns.py -> `/lightguns/*` and `/api/local/lightguns/*`

### gunner.py (backend/routers/gunner.py, 973 lines, prefix /gunner)

| Method | Path                  | Handler                     | Persists? | Tier      |
|--------|-----------------------|-----------------------------|-----------|-----------|
| GET    | /devices              | get_devices                 | No        | readable  |
| GET    | /profiles             | list_profiles               | No        | readable  |
| GET    | /registry             | get_gun_models              | No        | readable  |
| GET    | /modes                | get_retro_modes             | No        | readable  |
| GET    | /advice               | get_hardware_advice         | No        | readable  |
| POST   | /profile/load         | load_profile                | No (read) | readable  |
| POST   | /tendencies/preview   | preview_tendencies          | No        | readable  |
| POST   | /test                 | gunner_test                 | No (probe)| readable  |
| POST   | /calibrate/point      | capture_calibration_point   | Yes       | writable  |
| POST   | /calibrate            | calibrate_device            | Yes       | writable  |
| POST   | /calibrate/stream     | calibrate_device_stream     | Yes       | writable  |
| POST   | /profile/save         | save_profile                | Yes       | writable  |
| POST   | /profile/apply        | apply_legacy_profile (stub) | No (stub) | writable* |
| POST   | /tendencies/apply     | apply_tendencies            | Yes       | writable  |
| WS     | /ws                   | websocket_endpoint (legacy) | -         | route_only|

\* /profile/apply is a legacy acknowledgement stub that currently writes nothing,
but its contract is a profile write and the Engineering Bay allowlist classifies
`/api/local/gunner/profile/apply` as config scope, so it is guarded as a write.

### lightguns.py (backend/routers/lightguns.py, prefix /lightguns)

| Method | Path                | Handler             | Persists? | Tier     |
|--------|---------------------|---------------------|-----------|----------|
| GET    | /devices            | list_lightgun_devices | No      | readable |
| POST   | /calibrate/preview  | preview_calibration | No        | readable |
| POST   | /profile/preview    | preview_profile     | No        | readable |
| POST   | /test/preview       | preview_test        | No        | readable |
| POST   | /calibrate/apply    | apply_calibration   | Yes       | writable |
| POST   | /profile/apply      | apply_profile       | Yes       | writable |
| POST   | /profile/restore    | restore_profile     | Yes       | writable |
| POST   | /test/apply         | apply_test          | Yes       | writable |

---

## 2. Voice-write guard matrix

Guard mechanism: `from ..services.controller_shared import reject_voice_write`,
called immediately after the scope check on each persistent-write route.
`reject_voice_write(request, action)` reads the `x-turn-mode` header (fail-open to
chat) and raises HTTP 403 when the turn is voice. This is the same shared helper
used by Chuck, LoRa, Console Wizard, and Dewey.

| Endpoint                              | Guarded | Action string                  | Reason |
|---------------------------------------|---------|--------------------------------|--------|
| gunner POST /calibrate/point          | YES     | gunner.calibrate.point         | Advances persistent calibration state |
| gunner POST /calibrate                | YES     | gunner.calibrate               | Persists calibration (local + Supabase) |
| gunner POST /calibrate/stream         | YES     | gunner.calibrate.stream        | Same persisting workflow as /calibrate |
| gunner POST /profile/save             | YES     | gunner.profile.save            | Writes 9-point profile to store |
| gunner POST /profile/apply (legacy)   | YES     | gunner.profile.apply_legacy    | Legacy profile-write contract (config scope) |
| gunner POST /tendencies/apply         | YES     | gunner.tendencies.apply        | Writes tendencies.json to disk |
| lightguns POST /calibrate/apply       | YES     | lightguns.calibrate.apply      | Writes calibration JSON to disk |
| lightguns POST /profile/apply         | YES     | lightguns.profile.apply        | Writes profile JSON to disk |
| lightguns POST /profile/restore       | YES     | lightguns.profile.restore      | Overwrites live profile from backup |
| lightguns POST /test/apply            | YES     | lightguns.test.apply           | Writes test record file to disk |
| gunner GET /devices                   | no      | -                              | Read (device scan); voice-allowed |
| gunner GET /profiles                  | no      | -                              | Read (profile list); voice-allowed |
| gunner GET /registry                  | no      | -                              | Read (gun registry); voice-allowed |
| gunner GET /modes                     | no      | -                              | Read (retro modes); voice-allowed |
| gunner GET /advice                    | no      | -                              | Read (advice); voice-allowed |
| gunner POST /profile/load             | no      | -                              | Read (loads profile, no write) |
| gunner POST /tendencies/preview       | no      | -                              | Preview (no write); voice-allowed |
| gunner POST /test                     | no      | -                              | Readiness probe, persists nothing (see note) |
| lightguns POST /calibrate/preview     | no      | -                              | Preview (no write); voice-allowed |
| lightguns POST /profile/preview       | no      | -                              | Preview (no write); voice-allowed |
| lightguns POST /test/preview          | no      | -                              | Preview (no write); voice-allowed |

Totals: 10 endpoints guarded (6 gunner.py + 4 lightguns.py); all reads/previews
left open to voice.

Note on gunner POST /test: the handed-in spec (Task 2) listed it as a write to
guard, but it is a read-only readiness probe that only calls
`detector.get_devices()` and persists nothing. The spec's own Task 1 classifies
"test readiness" as READABLE, and the Engineering Bay action allowlist
(EngineeringBaySidebar.jsx:57) classifies `/api/local/gunner/test` as `state`
scope (read tier), not `config`. Guarding it would block voice from a harmless
probe and contradict the constitution. It is therefore intentionally NOT guarded;
a clarifying comment was added at the endpoint so the absence is not read as an
oversight. The persisting test path is lightguns POST /test/apply, which IS
guarded.

### Functional verification (FastAPI TestClient)

    GET  /lightguns/devices        (x-turn-mode: voice) -> HTTP 200  (read allowed by voice)
    POST /gunner/profile/apply     (x-turn-mode: voice) -> HTTP 403  "Voice mode cannot perform 'gunner.profile.apply_legacy'"
    POST /lightguns/calibrate/apply(x-turn-mode: voice) -> HTTP 403  "Voice mode cannot perform 'lightguns.calibrate.apply'"
    POST /gunner/test              (x-turn-mode: voice) -> HTTP 200  (readiness probe not blocked)

backend/tests/test_gunner_constitution.py: 30 passed.

---

## 3. Constitution capability registry snapshot

File: backend/services/gunner_constitution.py (3-tier: readable / writable /
route_only; no ephemeral, no session). Mirrors lora_constitution.py.

readable (6):    gunner.devices, gunner.profiles_read, gunner.registry,
                 gunner.modes, gunner.advice, gunner.readiness
writable (5):    gunner.calibration, gunner.profile, gunner.tendencies,
                 gunner.profile_restore, gunner.test_run
route_only (9):  gunner.calibration_ws (legacy /ws) + 8 cross-persona handoff
                 lanes (Chuck, Wiz, LoRa, Blinky, Vicky, Doc, Sam, Dewey)

Voice rule (capability_registry_for_prompt / reject_voice_write):
- chat:  may read everything, stage previews, and perform confirmed calibration,
         profile, tendencies, restore, and test writes.
- voice: scan devices, list/load profiles, read advice and registry, stage
         previews. All writes must switch to chat.

Each writable capability shares one action spec (preview = voice-allowed; the
write verbs apply/save/restore = chat-only with requiresConfirmation), matching
the LoRa/Sam pattern. The registry maps capabilities to endpoints across BOTH
routers in each capability's targetHint.

---

## 4. Active vs legacy panel determination

ACTIVE (canonical): `frontend/src/components/gunner/GunnerPanel.jsx`
- Lazy-loaded in Assistants.jsx: `React.lazy(() => import('./gunner/GunnerPanel'))`
- Mounted for `agent=gunner`, `agent=lightguns`, and `agent=light-guns`.
- Declared `canonical_component` in frontend/src/panels/index.json.

LEGACY (already retired): `frontend/src/panels/lightguns/LightGunsPanel.jsx`
- DELETED from the tree (glob `frontend/src/**/LightGunsPanel.jsx` returns no
  file). The only surviving reference is the `legacy_component` marker in
  index.json (`legacy_status: "retired/deleted; do not reference as live"`).
- The handed-in spec's "53K legacy panel to read" no longer exists.

LEGACY residue: `frontend/src/panels/lightguns/GunnerVoiceControls.jsx`
- The last file in the retired panels/lightguns/ directory; zero importers
  (verified by grep). Flagged with a TODO(panel-v2) for confirmed deletion.

---

## 5. onCapabilityAction (Task 3): N/A - documented

GunnerPanel mounts EngineeringBaySidebar with the GUNNER_PERSONA config but does
NOT pass `onCapabilityAction`. This is intentionally N/A, and a comment was added
in GunnerPanel.jsx documenting it (mirroring the ScoreKeeperPanel.jsx:1734
precedent). Reasoning, verified in EngineeringBaySidebar.jsx:

- The sidebar only invokes `onCapabilityAction` for action blocks typed
  `wizard_capability_action` or `chuck_capability_action` (line 480). Panels that
  wire it (Chuck, Console Wizard, Vicky, Blinky) emit those typed blocks.
- Gunner's prompt emits endpoint-style action blocks
  (`{"type":"gun_config_fix","endpoint":...}`), which the sidebar executes through
  its built-in `validateActionEndpoint` allowlist path. The `/api/local/gunner/*`
  writes (tendencies preview/apply, profile apply, test) are already on
  `ACTION_ENDPOINT_RULES` (lines 54-57).
- The backend stays authoritative regardless: those writes are hard-guarded by
  reject_voice_write in gunner.py / lightguns.py (section 2).

V2: if Gunner's prompt is upgraded to emit `gunner_capability_action` blocks,
wire `onCapabilityAction` to a gunnerClient dispatcher following the Chuck/Wiz
pattern (TODO noted in GunnerPanel.jsx).

---

## 6. Prompt enrichment (Task 4)

prompts/gunner.prompt: inserted a single VOICE SAFETY line after the existing
CAPABILITIES section (DIAGNOSIS variant), no rewrite of existing content:

    VOICE SAFETY: Voice commands can scan devices and list profiles but CANNOT
    calibrate, save profiles, or modify tendencies. These require panel UI
    interaction.

The prompt is loaded by gunner_chat_service.py from prompts/gunner.prompt, so the
new line is live.

---

## 7. V2 deferred items (TODO(panel-v2) markers placed)

1. Router consolidation - merge lightguns.py into gunner.py. Marker at top of
   backend/routers/lightguns.py.
2. CalibrationTab live wiring: comment-only TODO at `frontend/src/components/gunner/CalibrationTab.jsx:21`; no functional change.
3. ProfilesTab live wiring: comment-only TODO at `frontend/src/components/gunner/ProfilesTab.jsx:18`; no functional change.
4. RetroModesTab live wiring: comment-only TODO at `frontend/src/components/gunner/RetroModesTab.jsx:43`; no functional change.
5. Legacy LightGunsPanel.jsx retirement: comment-only TODO at `frontend/src/panels/lightguns/GunnerVoiceControls.jsx:1`; no functional change.
   The Task 6 TODO markers are documentation-only; Codex later replaced pre-existing emoji icon literals in ProfilesTab/RetroModesTab with ASCII labels.
6. WebSocket calibration wizard live testing. Marker above the /ws endpoint in
   gunner.py.
7. Multi-gun support beyond Sinden (Gun4IR, AimTrak, 1P/2P pairing). Marker above
   the advice endpoint in gunner.py.

---

## 8. Spec deviations (verified against live code)

1. Constitution location. Spec Task 1 asked for
   `backend/services/gunner/gunner_constitution.py`, but all 5 existing persona
   constitutions (chuck, sam, lora, blinky, wiz) live FLAT in
   `backend/services/<persona>_constitution.py`, and every test imports
   `backend.services.<persona>_constitution`. The spec also mislocated
   sam_constitution.py (it is flat, not under scorekeeper/). To follow the EXACT
   same formula as the other panels, the file was created at
   `backend/services/gunner_constitution.py`. Trivial to move into the gunner/
   subpackage if desired.

2. gunner POST /test guard. Not guarded - see the note in section 2. It is a
   non-persisting readiness probe; Task 1's own tier model and the live frontend
   allowlist both classify it as a read.

3. Legacy panel "read". Spec Task 5 pre-audit asked to read
   `frontend/src/panels/lightguns/LightGunsPanel.jsx (53K)`. That file has been
   deleted; the active panel is components/gunner/GunnerPanel.jsx. Determination
   was made from index.json + Assistants.jsx instead.
