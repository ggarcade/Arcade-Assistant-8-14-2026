# ORDER SS-LORA-FINGERPRINT-01 — gate the LaunchBox parser cache on the XML signature, not a 7-day timer

**Mode:** PLAN MODE (re-read, plan, STOP on any mismatch before editing).
**One commit. ≤ 3 files. Hazard class: cache-freshness logic (medium — fenced below).**
**Executor first read:** `CODE_STANDARD.md` (fail loud, don't lie, leave the why).

---

## WHY (the finding)

The LaunchBox parser cache decides freshness on a **pure 7-day `created_at` timestamp with no XML fingerprinting** (`launchbox_parser.py:557-594`). This has two real costs, both observed at HEAD 5ea1737: (1) editing LaunchBox XMLs is **invisible for up to 7 days** — stale game data is served; (2) at day 7 the cache expires and pays the **recorded 362.5-second** cold reparse (`parse_duration_seconds` in the live cache) **even when nothing changed.** A correct change-signal **already exists in-tree but is switched off**: `launchbox_cache.py:41-53` `_compute_signature()` hashes `filename+size+int(mtime)` over the platform XMLs, but it lives behind `AA_LB_AUTO_REVALIDATE` (default `'0'`) and is never consulted by the default cache load. This order **wires the existing signature into the default load path** so a byte-identical XML set loads instantly (no reparse) and a changed XML set reparses immediately (no staleness window).

## EVIDENCE BASIS (live-tree reads, HEAD 5ea1737)

- `backend/services/launchbox_parser.py:174` — `PARSER_CACHE_MAX_AGE_DAYS = 7`.
- `backend/services/launchbox_parser.py:526-543` — `_save_parser_cache_to_disk` builds `cache_data` (version "1.1", `created_at`, `parse_duration_seconds`, …) with **no signature field**.
- `backend/services/launchbox_parser.py:557-594` — `_load_parser_cache_from_disk` gates on `cache_age > timedelta(days=PARSER_CACHE_MAX_AGE_DAYS)` only; no fingerprint.
- `backend/services/launchbox_cache.py:20-53` — `_iter_platform_xmls()` (via `LaunchBoxPaths.get_platform_xml_files()`) and `_compute_signature()` already exist and are import-safe to call read-only.
- Observed: live `launchbox_parser_cache.json` records `parse_duration_seconds = 362.50`, version "1.1".

## BLAST RADIUS (working behavior at risk + the fences that pin it)

- **At risk:** the warm fast-path load (skip the 362 s parse). **Fence:** legacy caches **without** an `xml_signature` keep the **existing 7-day behavior** (backward compatible); a matching signature only *adds* the ability to load past 7 days.
- **At risk:** the opt-in auto-revalidate poller in `launchbox_cache.py`. **Fence:** **do not modify `launchbox_cache.py`** — reuse `_compute_signature`/`_iter_platform_xmls` read-only via a **function-level import** (avoids the `launchbox_cache → launchbox_parser` import cycle).
- **At risk:** WSL path normalization, vector-index load, search-index build (all downstream of the freshness gate). **Fence:** insert the signature logic **only** in the freshness decision (between the `created_at`/`cache_age` computation and the `cache_dict` load); touch none of those blocks.
- **At risk:** other readers of the cache file. **Fence:** `xml_signature` is an **additive optional key**; keep `version` at **"1.1"** (do NOT bump — a version bump would invalidate the existing cache and force a 362 s reparse on first boot, defeating the order).

---

## CHANGES (scope-fenced)

### Change 1 — add a signature helper + write it at save time
File: `backend/services/launchbox_parser.py`.

(a) Add a method on `LaunchBoxParser` (near the other cache helpers). It returns `""` when no XMLs are discoverable, so the load falls back to the age gate rather than forcing a doomed reparse:

```python
def _current_xml_signature(self) -> str:
    """Signature (filename+size+mtime) of the platform XMLs, or "" if none.
    WHY [SS-LORA-FP-01]: reuses the existing detector in launchbox_cache so
    there is one source of truth for the change signal. Function-level import
    is REQUIRED to avoid the launchbox_cache -> launchbox_parser import cycle —
    do not hoist it to module top."""
    try:
        from backend.services.launchbox_cache import _compute_signature, _iter_platform_xmls
        if not _iter_platform_xmls():
            return ""  # no XMLs visible -> cannot trust a signature; fall back to age gate
        return _compute_signature()
    except Exception:
        return ""  # fail-soft: never break save/load on signature failure
```

(b) In `_save_parser_cache_to_disk`, add one key to `cache_data` (keep version "1.1"):

```python
        "xml_signature": self._current_xml_signature(),  # WHY [SS-LORA-FP-01]: lets load skip the 362s reparse when XMLs are unchanged; closes the 7-day staleness gap
```

### Change 2 — consult the signature at load time
File: `backend/services/launchbox_parser.py`, `_load_parser_cache_from_disk`.

Keep the existing `created_at`/`cache_age` computation (`:581-587`). **Replace** the pure age gate (`:589-594`) with a signature-primary gate:

```python
        cached_sig = cache_data.get("xml_signature")
        current_sig = self._current_xml_signature()

        if cached_sig and current_sig:
            if cached_sig != current_sig:
                logger.info("LaunchBox XMLs changed since cache was written - will reparse")  # WHY [SS-LORA-FP-02]: closes the up-to-7-day staleness gap
                return False
            if cache_age > timedelta(days=self.PARSER_CACHE_SIGNATURE_BACKSTOP_DAYS):
                logger.info(
                    f"Parser cache passed signature but exceeded backstop age "
                    f"({cache_age.days}d > {self.PARSER_CACHE_SIGNATURE_BACKSTOP_DAYS}d) - periodic reparse"
                )  # WHY [SS-LORA-FP-03]: defense-in-depth vs mtime-preserving edits (idle-verification principle)
                return False
            # signature matches within backstop -> load (skips the 362s reparse)
        else:
            # legacy cache without a signature, or signature unavailable -> original 7-day behavior
            if cache_age > timedelta(days=self.PARSER_CACHE_MAX_AGE_DAYS):
                logger.info(
                    f"Parser cache is stale ({cache_age.days} days old, max {self.PARSER_CACHE_MAX_AGE_DAYS}) "
                    f"- will reparse XML files"
                )  # WHY [SS-LORA-FP-02]: backward-compatible fallback when no signature is present
                return False
```

Add the constant next to `PARSER_CACHE_MAX_AGE_DAYS` (`:174`):

```python
    PARSER_CACHE_SIGNATURE_BACKSTOP_DAYS = 30  # WHY [SS-LORA-FP-03]: signature does the real freshness work; this is only a periodic safety reparse
```

> **DECISION D-LORA-FP — RATIFIED (Greg, 2026-06-13): backstop = 30 days.** Use `30` as written; do not stop on this. (Rationale: signature does the real freshness work; a monthly safety reparse covers the rare size+mtime-second-preserving edit, matching the library's ~monthly change cadence.)

### Change 3 — new test (the pin that matters)
File: `backend/tests/test_launchbox_cache_signature.py` (new). Tests must **mock the XML discovery/signature and use `tmp_path` for the cache file — never touch the real W: drive.** Spy on `_parse_all_platforms` to assert reparse vs load. Cases:

1. **THE PIN:** signature present + matches + age within backstop → cache **loads**, `_parse_all_platforms` **NOT called**. (Unchanged XMLs must never trigger a 362 s reparse.)
2. Signature present + **differs** → `_load_parser_cache_from_disk` returns `False` (reparse). (Closes the staleness gap.)
3. Signature present + matches + age **> backstop** → returns `False` (periodic safety reparse).
4. **Legacy** cache (no `xml_signature`) + age ≤ 7 d → loads. (Backward compat.)
5. Legacy cache (no `xml_signature`) + age > 7 d → returns `False`. (Backward compat.)
6. Round-trip: `_save_parser_cache_to_disk` writes a non-empty `xml_signature` into the file (with XMLs mocked present).

---

## STOP-on-mismatch (halt the order and report)

- `_load_parser_cache_from_disk` is not at ~`:557`, or its age gate is not at ~`:589-594`.
- `_save_parser_cache_to_disk`'s `cache_data` dict is not at ~`:527-539`.
- `_compute_signature` / `_iter_platform_xmls` are not in `launchbox_cache.py` at ~`:20-53`.
- `cache_age` is not in scope where Change 2 inserts. (Any of these means the tree moved since HEAD 5ea1737 — STOP.)

## Verify (paste verbatim)

```
python -m pytest backend/tests/test_launchbox_cache_signature.py backend/tests/test_launchbox_bm25_search.py backend/tests/test_launchbox_router.py backend/tests/test_lora_constitution.py backend/tests/test_launchbox_plugin_client.py backend/tests/test_sam4_loud_failures.py backend/tests/test_hiscore_watcher.py -q
```

(The last two are the cross-panel suites that reference parser/cache symbols — included per the cross-suite verify rule. Establish a GREEN baseline on these BEFORE editing; if any is already red at HEAD 5ea1737, STOP and report — do not fix unrelated failures in this order.)

## Commit (one commit)

```
SS-LORA-FP-01: gate parser cache freshness on XML signature, not 7-day age

Wires the existing launchbox_cache._compute_signature() into
_load_parser_cache_from_disk so an unchanged XML set loads instantly
(no 362s reparse) and a changed set reparses immediately (no up-to-7-day
staleness). Signature-absent caches keep the original 7-day behavior.
30-day backstop reparse as defense-in-depth. No change to launchbox_cache.py.
```

## Out of scope (do NOT do in this order)

- Do not enable `AA_LB_AUTO_REVALIDATE` or change the poller.
- Do not touch the vector/embedding rebuild path (`embedding_engine.py`).
- Do not modify `launchbox_cache.py`.
- Do not change Dewey (separate lane).
