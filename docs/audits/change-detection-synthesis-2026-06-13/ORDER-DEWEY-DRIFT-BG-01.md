# ORDER DEWEY-DRIFT-BG-01 — background the Dewey drift walk off the ready path

**Mode:** PLAN MODE (re-read, plan, STOP on any mismatch before editing).
**One commit. ≤ 3 files. Hazard class: startup ordering (medium — fenced below).**
**Executor first read:** `CODE_STANDARD.md` (fail loud, don't lie, leave the why).

---

## WHY (the finding)

The Dewey image-index staleness check runs **synchronously on the startup critical path** (`app.py:902`), blocking `ready=True` (`app.py:994`). The check calls `check_dewey_image_index_staleness()` which calls `_scanned_root_drift()` → `_tree_mtime()` → `root.rglob("*") + .stat()` over **252,611 files** on 3 scanned roots on the W: drive. This is a full recursive stat walk — not a quick metadata read — and it runs on **every boot**, even when the index is only minutes old. On a cold filesystem cache, this is the prime suspect for the occasional multi-minute "stuck" feeling before the cabinet reports ready.

The actual **rebuild** that may follow the staleness check is already correctly backgrounded (`asyncio.to_thread` in `start_dewey_image_index_maintenance`, line 199). Only the **decision** ("is it stale?") blocks the ready flag. This order moves the entire `start_dewey_image_index_maintenance(app)` call — both the decision and the rebuild — off the ready path and into a background task, so the cabinet reports `ready=True` without waiting for the W: drive walk.

## EVIDENCE BASIS (live-tree reads, HEAD 16f8ef8)

- `backend/app.py:902` — `start_dewey_image_index_maintenance(app)` is called inside `_run_deferred_startup()`.
- `backend/app.py:880-910` — `_run_deferred_startup()` runs sequentially; everything after line 902 waits for the Dewey check.
- `backend/app.py:992` — `_run_deferred_startup()` is awaited inside `_run_startup_warmup()`.
- `backend/app.py:994` — `app.state.ready = True` is set **after** `_run_deferred_startup()` completes.
- `backend/services/dewey_image_index_maintenance.py:109-148` — `check_dewey_image_index_staleness()` calls `_scanned_root_drift()` at line 133.
- `backend/services/dewey_image_index_maintenance.py:69-106` — `_scanned_root_drift()` calls `_tree_mtime()` for each scanned root.
- `backend/services/dewey_image_index_maintenance.py:57-66` — `_tree_mtime()` does `root.rglob("*")` + `.stat().st_mtime` — the 252K-file walk.
- `backend/services/dewey_image_index_maintenance.py:165-207` — `start_dewey_image_index_maintenance()` already handles the rebuild in a background thread/task.
- No other caller of `start_dewey_image_index_maintenance` exists in the codebase (verified by grep).
- `app.state.dewey_image_index_status` is set by the maintenance module (line 205) but is **not** read by `/health` or any readiness gate — it is a diagnostic field only.

## BLAST RADIUS (working behavior at risk + the fences that pin it)

- **At risk:** the "Dewey index is stale on boot" detection. **Fence:** the staleness check + rebuild still run — they just run in a background task instead of blocking the ready flag. The index will still be rebuilt if stale; the only difference is `ready=True` fires before the walk finishes.
- **At risk:** `app.state.dewey_image_index_status` timing. **Fence:** the status is still set, just potentially after `ready=True`. This field is diagnostic-only and is not read by `/health` or any readiness check.
- **At risk:** ordering with other startup steps. **Fence:** `start_dewey_image_index_maintenance` has **no downstream dependencies** in `_run_deferred_startup()`. The only thing after it is `_start_panel_config_sync(app)` and `_start_dewey_trivia_scheduler()`, neither of which depend on the image index staleness result.
- **At risk:** error handling. **Fence:** `start_dewey_image_index_maintenance` already swallows its own errors (logs a warning, continues). Wrapping it in a background task preserves this behavior with an additional outer catch.

---

## CHANGES (scope-fenced)

### Change 1 — wrap Dewey maintenance in a background task
File: `backend/app.py`, inside `_run_deferred_startup()`.

Replace the synchronous call:
```python
        start_dewey_image_index_maintenance(app)
```

With a background task:
```python
        # WHY [DEWEY-DRIFT-BG-01]: the staleness check walks 252K+ files synchronously,
        # blocking ready=True. The check + rebuild have no downstream dependencies in the
        # startup sequence, so they run safely as a background task.
        asyncio.create_task(_run_dewey_maintenance_background(app))
```

### Change 2 — add the background wrapper function
File: `backend/app.py`, add a new async helper near `_run_deferred_startup()` (before it).

```python
async def _run_dewey_maintenance_background(app: FastAPI) -> None:
    """Run Dewey image-index maintenance off the ready path.

    WHY [DEWEY-DRIFT-BG-01]: _scanned_root_drift walks 252K+ files via rglob+stat
    on every boot.  Moving this to a background task lets ready=True fire without
    waiting for the W: drive walk.  The staleness check + rebuild still run; they
    just don't block the readiness flag.
    """
    try:
        await asyncio.to_thread(start_dewey_image_index_maintenance, app)
    except Exception as exc:
        logger.warning("Dewey image index maintenance failed (non-fatal): %s", exc)
```

### Change 3 — new test to pin the behavior
File: `backend/tests/test_dewey_startup_background.py` (new). Tests must **mock the maintenance function and verify it runs as a background task, not synchronously**. Never touch the real W: drive.

Cases:
1. **THE PIN:** `_run_deferred_startup()` completes (returns) while a mocked `start_dewey_image_index_maintenance` is still "running" (simulated with `asyncio.Event` gating). Proves the drift walk doesn't block the startup sequence.
2. `_run_dewey_maintenance_background()` calls `start_dewey_image_index_maintenance(app)` exactly once.
3. `_run_dewey_maintenance_background()` catches exceptions from the maintenance function without raising.

---

## STOP-on-mismatch (halt the order and report)

- `_run_deferred_startup` is not at `app.py:880`.
- `start_dewey_image_index_maintenance(app)` is not at `app.py:902`.
- `app.state.ready = True` is not at `app.py:994`.
- `start_dewey_image_index_maintenance` is called from more than one location.
- The function signature of `start_dewey_image_index_maintenance` has changed from the evidence basis.

(Any of these means the tree moved since HEAD 16f8ef8 — STOP.)

## Verify (paste verbatim)

```
python -m pytest backend/tests/test_dewey_startup_background.py backend/tests/test_dewey_trivia_scheduler_startup.py backend/tests/test_dewey_router.py backend/tests/test_dewey_service.py backend/tests/test_launchbox_cache_signature.py -q
```

(Cross-suite: includes Dewey test files that exercise startup/service paths, plus the newly-landed signature test to verify no regressions.)

## Commit (one commit)

```
DEWEY-DRIFT-BG-01: background Dewey image-index staleness check off the ready path

Moves start_dewey_image_index_maintenance(app) from the synchronous
_run_deferred_startup sequence into a background asyncio task.  The 252K-file
drift walk + optional rebuild still run on every boot, but ready=True no
longer waits for the W: drive stat walk to finish.  No change to the
maintenance module itself.
```

## Out of scope (do NOT do in this order)

- Do not modify `dewey_image_index_maintenance.py`.
- Do not change the Dewey staleness check logic or thresholds.
- Do not implement USN journal support (separate lane, Step 4).
- Do not add Dewey status to the `/health` endpoint (separate concern).
- Do not touch the readiness gate / loading screen (frontend, separate Step 1).
- Do not change `launchbox_parser.py` or `launchbox_cache.py`.
