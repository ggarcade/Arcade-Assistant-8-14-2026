# Arcade Assistant Factory Seal Contract

Status: current as of 2026-07-20. The live source is drive root `W:\`; the application checkout is `W:\Arcade Assistant Local`. Runtime code must still resolve paths dynamically through `AA_DRIVE_ROOT`.

## Core law

Every cabinet-, person-, or session-specific byte must be removed by the factory seal or written only during final-cabinet bench provisioning. Commercial/vendor data and runtime artifacts explicitly listed below must remain byte-identical.

The seal runs from the golden source against a verified disposable target. It must never run against its own checkout or the live `W:\` source.

## Remove or reset

| Target data | Seal action |
|---|---|
| Drive-root and repo `.aa` identity, vault, state, logs, backups, proofs, run/cache/tmp residue | Remove; preserve only drive `.aa\manifest.json` |
| Target `.env` | Set `AA_DEVICE_ID=generate-a-uuid-on-first-boot`; blank device/service/provisioning tokens, service-role keys, personal API keys, cabinet name/serial, and fixed drive paths; preserve public Supabase settings and model configuration |
| ScoreKeeper history and tournaments | Remove only after exact `DELETE SCOREKEEPER` confirmation |
| Profiles, handoffs, controller state, hardware fingerprints, input proofs, Wizard sync state | Remove |
| `config\mappings\controls.json` | Reset byte-for-byte from `factory-default.json` |
| `config\mappings\cabinet_bindings.json`, `natural_fit.json`, and `controls.json.*` backups | Remove; these are cabinet-specific evidence, applied state, or donor input residue |
| `configs\ledblinky\led_channels.json` | Remove; final-cabinet LED Blinky calibration must create the active map |
| Receipt-owned generated groups in `LEDBlinky\LEDBlinkyControls.xml` | Remove only when the exact stored Natural Fit/coordination receipt matches; otherwise block the seal |
| `config\mappings\cabinet_layout_intents.json` | Preserve; it contains portable logical game intent only and no encoder codes or LED channels |
| MAME and MAME Gamepad `default.cfg` | Regenerate from factory controls |
| Other MAME/MAME Gamepad per-game `*.cfg` | Remove |
| Repo/drive `.git`, `.venv`, caches, agent scratch, internal Markdown, logs, backups | Remove |
| `LaunchBox\License.xml`, personalized LEDBlinky registration `.dat`, LEDBlinky `reg.dat` | Remove; each customer cabinet receives a purchased seat later |
| Service-role/`sb_secret_` material or credential backups | Block before mutation; do not silently scrub |

Wizard-owned live console/emulator configuration is not reset by the seal. Commercial LEDBlinky configuration and binaries remain product data; only donor activation artifacts and receipt-owned generated game groups are removed. Checked-in LED board templates remain untrusted starting points; a clone never treats the donor cabinet's active `led_channels.json` as truth.

## Strict preservation manifest

- `frontend\dist`
- `frontend\node_modules\electron\dist\electron.exe` and its shipped Electron tree
- repo-root `node_modules`, the current gateway dependency location
- `gateway\node_modules` if a future build adds it
- drive `.aa\manifest.json`
- `backend\data\known_encoders.json`
- `backend\configs\encoder_boards.json`
- `gateway\data\dewey_art_index.json`
- `backend\data\dewey_library_index_v1.json`
- `backend\data\dewey_library_index_nes_v1.json`
- `prompts`
- `docs\config\operational_sequence_manifest.yaml`
- `backend\cache\launchbox_parser_cache.json`
- `runtime\python\wheels` and its hash manifest
- LaunchBox, ROMs, emulators, BIOS, artwork, gun, and other product payloads except residue explicitly listed above

The seal snapshots hashes before mutation and rejects any mismatch afterward. A missing required artifact blocks the seal.

## Runtime contract

- Factory Windows image prerequisite: Python 3.11 and Node 18 or newer.
- Backend dependencies ship as an offline wheelhouse and install with `pip --no-index`; there is no network fallback.
- Gateway dependencies ship in repo-root `node_modules`.
- Electron ships in `frontend\node_modules`; deleting that directory makes the native shell unavailable and is forbidden.
- The browser UI ships prebuilt in `frontend\dist`.
- Models are product configuration. The seal never rewrites `GEMINI_MODEL` or `DEWEY_GEMINI_MODEL`.

## Identity and authorization contract

The sealed state has no device identity or token in any of the three locations: `.aa` identity files, target `.env`, and the DPAPI vault. The unprovisioned `.env` sentinel is not a cabinet identity.

Factory-bench provisioning occurs on the final cabinet PC. A factory-station service role atomically creates the cabinet row and hashed scoped credential, but the privileged key never enters the customer drive. The target stores only the UUID and machine-bound `AA_DEVICE_TOKEN`. Customer first boot verifies registration; it never mints credentials or performs an admin upsert.

`factory_issue_cabinet_credential` is a security-invoker database function. Execution is explicitly revoked from `PUBLIC`, `anon`, and `authenticated` and granted only to `service_role`. The function accepts a SHA-256 token hash, rotates the prior active credential atomically, grants exactly `ai`, `heartbeat`, `telemetry`, and `scores`, and never accepts or returns plaintext. Normal `start-aa.bat` startup refuses a sealed sentinel, mismatched identity, or unreadable scoped vault. Development bootstrap retains its explicit generation mode outside that launcher.

## Evidence and release gates

1. Drive Manager verifies the blank target clone.
2. The target marker authorizes that exact source/target pair.
3. Factory seal exits 0 and emits an external JSON report containing removed paths, preservation hashes, environment-key verdicts, and donor-license hashes—never secret values.
4. Sealed preflight exits 0.
5. Final-cabinet provisioning and separate vendor activations complete.
6. Provisioned preflight proves consistent UUID, decryptable scoped-token vault, successful cabinet-api receipt, runtime prerequisites, and license hashes different from the donor.
7. Two zero-download boots and the physical acceptance list pass.

Any failure or missing evidence blocks shipment. Phase 3 blank-drive rehearsal begins only after independent review of the Phase 1 and Phase 2 commits.
