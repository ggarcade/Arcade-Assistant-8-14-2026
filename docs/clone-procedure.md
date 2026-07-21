# Arcade Assistant Clone Procedure

This is the factory procedure for producing a customer cabinet data drive from the validated source at `W:\`. The application checkout is `W:\Arcade Assistant Local`; LaunchBox, emulators, `.aa`, and the other product trees are siblings under the drive root.

Never run the seal against `W:\`. A clone is shippable only after Drive Manager verification, factory seal, sealed preflight, final-cabinet bench provisioning, per-cabinet license activation, provisioned preflight, and physical acceptance.

## 1. Prepare and validate the golden source

1. Confirm the source branch/commit and physical validation record.
2. Run `scripts\prepare_golden_image.bat` from `W:\Arcade Assistant Local`.
3. The preparation must build `frontend\dist`, retain repo-root `node_modules`, retain the Electron runtime under `frontend\node_modules`, and build `runtime\python\wheels` with a verified hash manifest.
4. Start the source through `start-aa.bat` and prove backend, gateway, Electron, and the prebuilt frontend start without downloading dependencies.
5. Stop Arcade Assistant before cloning.

## 2. Clone and mark the target

1. Clone the approved drive tree through Arcade Drive Manager to a verified blank target.
2. Record the target drive root and Drive Manager verification result.
3. From the golden source checkout—not from the target—mark the verified target:

   ```powershell
   py -3.11 scripts\factory_seal.py mark-target --source-root W:\ --target-root X:\ --clone-verified
   ```

4. The marker records the resolved source, target, source commit, and verification state. Equal, nested, unrecognized, or unverified targets are rejected.

## 3. Seal the disposable target

1. Choose a report directory outside the target, such as `W:\Factory Seal Reports\<cabinet>`.
2. Run from the source checkout:

   ```powershell
   clean_for_clone.bat W:\ X:\ "W:\Factory Seal Reports\<cabinet>"
   ```

3. Type the exact separate ScoreKeeper confirmation `DELETE SCOREKEEPER`.
4. The seal blocks before mutation if required runtime assets are missing, the offline wheelhouse is invalid, service-role material or credential backups exist, or the target vault is malformed.
5. The seal journals removals in a target-local quarantine, sanitizes the target `.env`, resets factory controls/MAME defaults, removes donor licenses and identity, verifies every preserved hash, writes the external report, then deletes the quarantine. Ordinary failures roll the target back.
6. Any `[BLOCKED]` result is a stop condition.

## 4. Run sealed-stage preflight

```powershell
py -3.11 scripts\preflight_clone.py --root X:\ --stage sealed --report-dir "W:\Factory Seal Reports\<cabinet>"
```

Exit code 0 is required. The sealed gate proves:

- `.aa` identity files, target `.env` identity/token values, and the DPAPI vault contain no donor identity;
- donor LaunchBox and LEDBlinky licenses are absent;
- service-role material, credential backups, `.git`, caches, agent tooling, and internal Markdown documents are absent;
- frontend, gateway, Electron, Python wheelhouse, prompts, board registries, LaunchBox cache, Dewey indexes, and drive manifest are present.

## 5. Bench-provision on the final cabinet PC

1. Install the sealed drive in the final cabinet PC before encrypting credentials; DPAPI is machine- and user-bound.
2. Apply `supabase/migrations/20260720210904_factory_issue_cabinet_credential.sql` from the secured factory Supabase CLI session. Verify that `PUBLIC`, `anon`, and `authenticated` cannot execute it and only `service_role` can.
3. On the secured factory station, put `SUPABASE_SERVICE_ROLE_KEY` in process memory and issue one credential. The command prints the UUID and plaintext token exactly once and writes neither to disk:

   ```powershell
   scripts\issue_factory_credential.ps1 -SupabaseUrl "https://<project>.supabase.co" -CabinetName "Cabinet 001" -CabinetSerial "AA-001"
   ```

4. On the final cabinet PC, install the issued values through the non-echoing prompt. This command refuses any process containing a service-role key, writes matching identity state, encrypts only the scoped credential set with DPAPI, and verifies `cabinet-api` status:

   ```powershell
   scripts\provision_and_verify.ps1 -Root "X:\Arcade Assistant Local" -DriveRoot "X:\" -DeviceId "<issued-uuid>"
   ```

5. Activate a separately purchased LaunchBox seat and LEDBlinky seat on this cabinet. Never copy the donor license files.
6. Run provisioned preflight with the original factory-seal report:
   ```powershell
   py -3.11 scripts\preflight_clone.py --root X:\ --stage provisioned --seal-report "<factory-seal-report.json>" --report-dir "<external-report-dir>"
   ```

## 6. Boot and physical acceptance

1. Start only through `start-aa.bat` and confirm no dependency download occurs.
2. Confirm backend, gateway, Electron, prebuilt frontend, and Dewey indexes are available on two consecutive boots.
3. Confirm donor profiles, scores, handoffs, mappings, logs, hardware fingerprints, and proofs did not travel.
4. Complete the cabinet hardware acceptance list: LEDBlinky per-game output; Chuck detect/prove/apply/rollback; Wizard detect/preview/apply/restore; mic→STT→AI→TTS; LoRa launch/exit; SAM capture; Gunner calibration; Dewey handoff; Doc readiness.
5. The cabinet ships only after Greg reviews both external reports and accepts the physical proof.
