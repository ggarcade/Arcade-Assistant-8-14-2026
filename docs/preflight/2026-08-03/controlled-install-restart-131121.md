# Controlled Frontend Install and Application Restart — 2026-08-03

## Scope

Executed after explicit owner approval: `Clear for Controlled Frontend Install and Application Restart.`

Included:

- isolated production frontend build;
- recoverable same-volume frontend bundle swap;
- one canonical `stop-aa.bat` / `start-aa.bat` restart;
- GET-only health, readiness, served-asset, and LED status checks.

Excluded:

- calibration, audible speech, LED output, game launch, Physical Try, commit, push, deployment, branch change, and Catalog work.

## Installed frontend

- Served path: `W:\Arcade Assistant Local\frontend\dist`
- SPA build: `60b4aa62`
- Files: 123
- Bytes: 51,558,876
- Manifest SHA-256: `487cfda1c34b35fcac9db7bc5bc77acd78e603b833c8f21c147dcf9f184ae1ae`
- `/assistants`: HTTP 200 with `X-AA-SPA-Build: 60b4aa62`
- `/assets/index-60b4aa62.js`: HTTP 200
- `/assets/index-d4849f8c.css`: HTTP 200

## Retained rollback

- Path: `W:\.aa\recovery\frontend-dist-before-20260803-131121`
- Files: 123
- Bytes: 51,554,441
- Manifest SHA-256: `86ffa8ab0dc9d9705af3aa516030d70cb2b78b2a65b0c86c86d795d5020db148`

The rollback bundle remains intact pending owner physical acceptance.

## Restart readiness

- Canonical launcher exit: 0
- Backend `8000`: ready, 9,845 games, 47 platforms, zero startup errors, zero startup warnings
- Gateway `8787`: ready; FastAPI connected and ready; LaunchBox index ready
- Launcher agent `9123`: protocol ready
- Electron: exactly one Arcade Assistant `main.cjs` root process
- Vite development port `5173`: absent
- Gateway `/healthz`: `ok`
- Appliance readiness: degraded with zero blockers; warnings are the offline LaunchBox plugin bridge and 30/64 configured emulator paths validated
- TTS: configured through `supabase-elevenlabs-proxy`; deliberately not audibly tested during this checkpoint

## LED safety state

- Commercial executable available at `W:\LEDBlinky\LEDBlinky.exe`
- Manager state: idle/default, no game lighting, no selection, no pending selection, no restore error, no foreign process
- Commercial process is not resident while idle; no LED command was issued
- Shared legend: ready, zero mismatches, no proposed changes
- Translator: ready; generated InputMap validates against the wizard legend
- Calibration wizard: inactive
- LED appliance readiness: software ready with zero blockers; three LED-Wiz units detected
- Physical proof: `calibration_required` / operator confirmation required because the cabinet identity, board inventory, or mapping changed after the prior proof
- Device Doctor found two noncanonical LEDBlinky installations, but neither is running and `W:\LEDBlinky` remains the canonical authority

Authority SHA-256 values after restart:

- `W:\configs\ledblinky\led_channels.json`: `CEE9EA0E6571E9139F08931A5C94E48D45178B99E3D23837670515A302E4B094`
- `W:\LEDBlinky\LEDBlinkyInputMap.xml`: `2E7AC568DF1D1049492C4876BA48699A7EF44E13D792A2570E03A58B6A8F0247`
- `W:\LEDBlinky\LEDBlinkyControls.xml`: `88F8DA004DE98F217F7429BB2D88539D4A4A0DF0A4C00CD94F7A780F70BD4303`
- `W:\LEDBlinky\Settings.ini`: `32202A08683185577AE5675CA2D207C8DD133D810656F7AB85B01E7D9269D200`
- `LightPlayerStartCoin=1`: exactly one occurrence

Catalog Foundation files and shadow SQLite retain their July 30 timestamps and were not touched.

## Owner physical verification still required

1. Complete one stationary, voice-guided calibration, including Back One Output and Replay Voice.
2. Finish and save the calibration.
3. Run one bounded Design Try and confirm the cabinet receives the painted colors.
4. Launch and exit one known game.
5. Confirm exactly one revision-8/default neutral restore and the expected start/coin, P2 back row, A1/A2, mouse, and eligible trackball mappings.
