# chuck_detect_fix Plan

**Pre-load (confirmed via tools)**: nlm (Master Log + Chuck notes on Proof Live, Input Learn, Detection Fix, Raw Monitor, Mic+Board Fix); ARCADE_ASSISTANT_MISSION_CONTROL.md (NotebookLM primary, HW verify gate); G&G (local-first, export); supabase schema (user_tendencies).

**Targets**: backend/services/chuck/detection.py , input_detector.py , hardware.py , hot-plug/polling logic.

**Diagnosis (from runs + code inspect)**:
- usb_detector + device_scanner fallback DOES detect the real board (VID_0C12&PID_0EF8 Brook UFB, listed in known_encoders.json, recommended_for_chuck).
- But chuck BoardDetectionService has no public detect_boards() listing all (only detect_board(vid,pid) which works for specific, and internal polling/_last).
- Smoke tests called non-existent .detect_boards() -> [] .
- pyusb NoBackend -> relies on PnP/device_scanner.
- input_detector: module sets SDL dummy; auto/brook_ufb falls to generic.json with warning; mappings exist for generic.
- hot-plug: polling exists but not auto-started in smoke; XInput spoof boards have special handling in usb_detector (pacto etc) and input (xinput/winmm threads).
- hardware.py has separate KNOWN_BOARDS (mostly ultimarc d209); not including brook.
- Live pin ready once proper board_type and input service with real (non-dummy if possible) + learn/raw handlers.

**Minimal patches** (ponytail: reuse existing _build, detect, fallback; no new deps/files):
1. detection.py: add detect_boards() method to service that reuses detect_usb + detect_board/fallback. Update get_ and top level if needed.
2. input_detector.py: auto-resolve brook/auto to generic without warning; ensure ready for live pin (raw/learn).
3. hardware.py: add brook entry to KNOWN for consistency (minimal).
4. Minor hot-plug: ensure polling can surface.

After patch: re-run detect -> should list the board.
Re-verify smoke: detect board + input ready + etc.
Log exact.

**Verify**: run the full phases, expect board in list, input init clean, configs etc.
**Backup**: nlm note, repomix on targets + plan + log.
**Export**: /export_to_bench status with diagnosis, patch, results.

All per notebook_lm_primary, anti-contam (only verified fixes, surface errors).
