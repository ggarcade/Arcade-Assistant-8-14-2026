# Golden Drive Clone Readiness

Arcade Assistant is designed to be cloned as a cabinet drive, but local cabinet
truth should stay separated from reusable application code.

## Safe To Clone

- Application source, frontend assets, backend routers, gateway routes, prompts,
  panel constitutions, and tests.
- LaunchBox media and ROM library content that is licensed and intended for the
  target cabinet.
- Default profile templates and documented config examples.

## Regenerate Or Reconfirm Per Cabinet

- `.aa/state/profile/active_actor.json`, because it represents who is using one
  physical cabinet right now.
- Cabinet identity files such as `.aa/device.json`, `.aa/cabinet.json`,
  `.aa/state/device.json`, and `.aa/state/cabinet_id.json`.
- Local secrets such as `.env` and `.aa/credentials.dat`.
- Hardware calibration state when the physical hardware differs, especially
  Gunner calibration profiles and LED mapping proof.
- Manifest paths that point to a different drive letter or to folders outside
  the cloned cabinet root.

The cabinet overview endpoint reports these as warnings only. It never deletes,
rewrites, or resets clone-local state automatically.
