# cabinet_full_hw_smoke Plan - 2026-07-03

## Pre-load (done)
- NotebookLM: Master Project Log (f01b1814...) + Chuck Persona Memory (1bd8318d...) pre-loaded.
  Recent: Controller Chuck Proof Live Hardening, Input Learn, Raw Monitor, Mic + Board Detection Fix.
- ARCADE_ASSISTANT_MISSION_CONTROL.md: NotebookLM primary brain, anti-contamination, Chuck TBD contract (test defines live HW coverage), demo-readiness (hardware verified).
- G&G_ARCADE_RULES.md: local-first, /export_to_bench end, read MC + schema every start.
- supabase/schema.sql: user_tendencies (for overrides), devices/cabinet, RLS.

## Assumptions
- Real encoder board attached (I-PAC / Ultimarc / etc via USB).
- User has attached board.
- Run from W: root.
- Log exact output to logs/2026-07-03_cabinet_full_hw_smoke.log

## Full Live Phases (1-6+)
1. Detect + hot-plug event (real, no sim)
2. Real button presses (input proof + live)
3. Teaching targets (real pins)
4. configure-all (MAME + arcade profiles + Assistant override using guard + tendency)
5. GUI lanes verify (code + build)
6. Generated configs + tendency apply + live pin verify
7. Log exact hardware output + any breaks
8. Backup: nlm note create (Master + Chuck), repomix
9. /export_to_bench full status

## Execution Commands (to be run)
See below execution log for actual runs.

## Success
All phases produce real HW data. No mystery code. Verified on real board.

Plan created per notebook_lm_primary.
