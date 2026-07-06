# cabinet_smoke_test Plan

**Pre-loaded and cross-referenced (notebook_lm_primary)**: 
NotebookLM (Master Log + Chuck Persona Memory with Proof Live Hardening note), ARCADE_ASSISTANT_MISSION_CONTROL.md (Chuck TBD, hardware verify gate), G&G_ARCADE_RULES.md (local-first, export_to_bench, read MC+schema), supabase/schema.sql (user_tendencies for overrides, RLS).

**Recon done**: Existing cabinet_smoke_test.py (Supabase connectivity base). Chuck: detection (USB/hotplug), input_detector (headless proof), appliance_mapping (arcade_encoders_misc guard), controller_mapping (tendency), cascade (full configure), ControllerChuckPanel (lanes + Full Arcade override section). Tests exist. Configure via cascade/mame-config.

**Detailed Steps (execute from W: root, log to logs/2026-07-03_cabinet_smoke.log)**:

1. Env check: pwd; git branch; git status; nlm queries; pytest chuck non-ai (206 expected); frontend build.

2. Base smoke: python cabinet_smoke_test.py (extend if needed for chuck context).

3. Hardware sim+real: python exercises or pytest test_chuck_detection.py ; log boards (real or sim).

4. Input proof: exercise input_detector headless + pytest test_chuck_input_detector_raw.py ; prove signal (ref NotebookLM proof hardening).

5. Teaching targets: mapping updates for players.

6. Full configure-all + override: set test tendency, trigger cascade for ['mame','mame_gamepad','model2','supermodel'] + override; verify appliance guard + mame generator.

7. GUI lanes: Select-String for section + player cards; build verify.

8. Generated configs + tendency: inspect files post-configure; confirm override/m misc applied.

9. Log breaks: all errors, HW notes.

10. Backup: nlm note create (results) to both notebooks; repomix logs/context-pack.md ; update bench/ md.

11. /export_to_bench "cabinet_smoke_test status: 206 passed + build ok + GUI/guard present + configs generated + tendency applied. [any breaks]. Ready..."

**Success**: All phases pass or logged; no silent failures; backups done; hardware note included.

See full in docs/planning/cabinet_smoke_test.md (to be created).
