# cabinet_real_smoke Plan

**Date**: 2026-07-03
**Pre-loaded (confirmed)**: nlm (Master Log f01b1814..., Chuck 1bd8318d... with Proof Live Hardening, Input Learn, Raw Input notes); ARCADE_ASSISTANT_MISSION_CONTROL.md (NotebookLM primary, Chuck TBD contract, hardware verify gate, anti-contam); G&G_ARCADE_RULES.md (local-first, /export_to_bench, read MC+schema every start); supabase/schema.sql (user_tendencies for Assistant overrides, devices/cabinet RLS). Cross-ref: recent notes on proof/input/hardware.

**Assumption**: Real encoder board (e.g. I-PAC, Ultimarc) attached via USB. User attached before run.

**Phases 1-6 (full end-to-end real)**:
1. Detect + hot-plug: use real detection service (no dummy), call detect multiple times, log boards, simulate hotplug by re-detect.
2. Input proof: real input_detector (pygame real if possible, or note), arm, prove live input from board buttons.
3. Teaching targets: use mapping to teach real pins for players/targets.
4. configure-all (MAME+arcade+override): full cascade or direct with arcade_encoders_misc guard + Assistant override from tendency.
5. GUI lanes: code verify (section, player cards, override) + build; check lanes reflect.
6. generated configs + tendency apply + live pin verify: inspect files, apply tendency, verify live pin in mapping/config.

**Commands**: All cd 'W:\...'; log to logs/2026-07-03_cabinet_real_smoke.log ; capture errors.

**Backup**: nlm note create (Master + Chuck); repomix; bench/.

**End**: /export_to_bench with status + breaks.

**Note**: If no board, log 'NO REAL BOARD ATTACHED - real paths exercised but no HW interaction. Attach and re-run.'

See previous cabinet_smoke_test.md for base.
