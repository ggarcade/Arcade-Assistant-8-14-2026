# Change Detection & Incremental Reindexing — Two-Report Synthesis & Findings

**Date:** 2026-06-13. **Branch:** chore/golden-prep-2026-06. **HEAD:** 5ea1737 (SAM-EXTRACT R4).
**Scope:** evidence-only. Synthesize two independent AI research reports on local change detection into an actionable plan for Arcade Assistant's two staleness-check subsystems (Dewey media index, LoRa game library), grounded in the real backend source. **No code, config, or database was changed. No commits.**
**Method:** read both research reports in full; read the real backend source (`dewey_image_index_maintenance.py`, `launchbox_parser.py`, `launchbox_cache.py`, `embedding_engine.py`, `app.py`, `routers/health.py`); cross-checked every load-bearing claim with a 7-agent verification workflow (independent re-extraction of each report + adversarial fact-check + anti-fabrication attribution audit); settled the one contested number by direct observation of the live cache.
**Sources:**
- **R1** = *"Production-grade local change detection and incremental reindexing"* (practitioner survey, 8 techniques + USN deep-dive + library variant + recommended architecture).
- **R2** = *"Production-Grade Architectures for Local Change Detection and Incremental Reindexing"* (academic survey, 5 named architectural approaches + comparison table).
- Companion: `docs/audits/backend-startup-audit-2026-06-13/FINDINGS.md` (the startup audit this builds on).

---

## The short version (read this first)

Both reports independently land on the **same architecture** for a Windows NTFS appliance that boots daily over rarely-changing data: **keep a durable local catalog, ask the OS/filesystem "what changed since last time?" instead of re-checking everything, update only the affected records, and keep a full rescan as a recovery path — not the normal boot path.** The attribution audit found **no fabricated agreement** between the reports — the convergence is real.

Your two subsystems share the symptom (full traversal to answer "did anything change?") but need **different cures**, because their scale is opposite:

- **Dewey (252k media files):** the *check* is the cost. The right primary is the **NTFS USN Change Journal** (ask the OS for the delta), with full rescan as the fallback. Bigger job; needs a privilege check and a fallback chain.
- **LoRa (~dozens of XML files, ~10–14k game entries):** the *check* is free; the *recompute* (a recorded **362-second** parse) is the cost. The right primary is a **per-file signature** — and that machinery **already exists in the code but is switched off.**

The single highest-value, lowest-risk first code change is therefore **LoRa: wire the existing-but-disabled XML signature into the default cache-freshness check**, replacing a pure 7-day timer that today both (a) serves stale data for up to 7 days when LaunchBox is edited, and (b) pays the full 362-second reparse every 7 days even when nothing changed. See the work order: `ORDER-SS-LORA-FINGERPRINT-01.md`.

---

## 1. Convergent & divergent signals (attribution-verified)

### Convergent (both reports endorse)

| Principle | R1 framing | R2 framing |
|---|---|---|
| **NTFS USN journal as the Windows change feed** | "the **best primary mechanism**… turns 'scan 500,000 files' into 'read the journal records since the last successful run.'" | Approach 2: USN tailing gives "**unmatched speed**… index millions of files in seconds with almost zero disk overhead." |
| **Runtime watchers are runtime-only, not a boot answer** | "Alone, they are not enough for your boot problem." | Approach 1: watchers "**cannot detect changes made while the application was offline.**" |
| **Full rescan is the recovery floor, not the boot path** | headline: "keep a full rescan as a recovery path — **not as the normal boot path.**" | on wrap/rollback "must fall back to a **full MFT rescan.**" |
| **Incremental index updates, not full rebuilds** | "incremental parse + incremental document update, **NOT rebuilding the search index on boot**" (delete-by-id + add). | Approach 5 (LSM): immutable segments + tombstones + merges → "incremental index updates without requiring full index rebuilds." |
| **USN failure modes are detectable → clean fallback** | failure table: wrap, journal-ID change, non-NTFS, each with a required response. | wrap via `FSCTL_QUERY_USN_JOURNAL` boundary check; **rollback** (VM snapshot/failover) via `UsnJournalID` change. |

### Divergent (one report only) — all attribution-confirmed, none a true contradiction

| Item | Which | Scope/substance | Matters? |
|---|---|---|---|
| **Admin/SYSTEM privilege for raw MFT/USN** | R2 only | substance (a fact R1 under-stressed) | Yes — but softened; see §3. |
| **Raw MFT direct-scan for the cold build** ("millions/sec") | R2 only | substance refinement | Yes — accelerates the rare cold/recovery rebuild. |
| **USN rollback** distinct from wrap | R2 only | scope | Mildly (imaged/VM cabinets). |
| **ReFS 128-bit file IDs** | R2 only | scope | No — W: is NTFS. |
| **Multi-process sandboxed extraction + idle throttle state machine** | R2 only | scope | Nice-to-have for a *polite* background rebuild. |
| **Durable local catalog as *foundational*** | **R1 only** | substance | Yes — adopt R1's framing. R2 never proposes a system-of-record catalog; it cites SQLite only inside its out-of-scope CDC approach and as a *bloat failure mode*. |
| **App-owned-write event sourcing / WAL** (the app's own config/score/thumbnail writes) | R1 only | scope | Mildly — complements, ties to AA's existing read→preview→backup→apply→log→rollback. |
| **Per-XML source signatures + two-layer model for the ~10k library** | R1 only | substance | **Yes — this is the LoRa answer.** |
| **SQLite + FTS5 vs Tantivy/Lucene** | split | substance (different engines; same LSM family) | For change detection, no. For the engine pick, FTS5 fits an appliance better (no daemon). |
| **Bloom filters / rolling hashes ruled out as primary freshness** | R1 only (named) | scope | Guardrail: don't over-engineer v1. |
| **LSM write-amplification / "No-Merge" degenerate state** | R2 only | scope | Low for rarely-changing data. |

**No material contradictions.** R1 is decision-oriented; R2 is pattern-oriented. They reinforce each other.

---

## 2. NTFS USN journal — go/no-go (corrected)

**Verdict: GO** as Dewey's primary, behind a mandatory fallback. Two corrections to the naive framing, both from the verification pass:

1. **Privilege is the recommended *default*, not an absolute gate.** `FSCTL_QUERY/READ_USN_JOURNAL` run on a `\\.\W:` volume handle. Opening it with `GENERIC_READ` generally needs elevation — but a **zero-desired-access (`FILE_READ_ATTRIBUTES`) handle open can let a standard user read the journal on default NTFS ACLs.** So elevation is the robust default (and the raw-MFT cold-build accelerator *does* require it), but journal *read* is not a hard blocker.
2. **R2's rationale is wrong for the journal-read API.** R2 attributes the admin requirement to "reading raw disk sectors." `FSCTL_READ_USN_JOURNAL` is a **filesystem-mediated IOCTL, not a raw-sector read.** Raw-sector reads are the *MFT-enumeration* route. Any spec text must not repeat the "raw sectors" justification for the journal read.

**Python access:** no production-grade, maintained, pip-installable *live* USN library exists (the prominent `usnparser` is an **offline forensic** `$UsnJrnl:$J` parser with no `DeviceIoControl` call). Production route = `ctypes`/`pywin32` `DeviceIoControl(FSCTL_QUERY/READ_USN_JOURNAL)`, parse `USN_RECORD_V2/V3`, ~200–400 LOC you own and test.

**Detectable failure modes** (each → clean fallback): journal-ID mismatch, USN-too-old/wrap, USN rollback, journal absent/disabled, non-NTFS. Appliance hardening (R1): enlarge the journal at provisioning (`FSCTL_CREATE_USN_JOURNAL` `MaximumSize`) beyond the worst offline-churn window.

---

## 3. Ground truth — what the real code does today

### Dewey (`dewey_image_index_maintenance.py`, `tools/build_dewey_image_index.py`, `app.py`)

- The every-boot work is **change-detection, not a re-parse.** `app.py:902` (deferred-startup) → `check_dewey_image_index_staleness()` → `_scanned_root_drift(manifest)` → for each of 3 roots, `_tree_mtime(root)` = `root.rglob("*") + .stat().st_mtime` over **every file** to find the newest mtime, compared to the manifest (tolerance +0.001s).
- This is a genuine **full recursive stat walk of 252,611 files**, running **synchronously on the asyncio loop thread, *before* `ready=True`** (`app.py:994`). The *rebuild* that may follow is backgrounded (`asyncio.to_thread`); the **drift walk that decides whether to rebuild is not** — it blocks `/health` reporting ready.
- Staleness reasons: `missing` / `missing_or_legacy_manifest` / `invalid_built_at` / `scanned_root_changed` (the walk) / `older_than_threshold` (**24 HOURS**, `DEWEY_IMAGE_INDEX_MAX_AGE_HOURS`, default 24 — not days) / `fresh`.
- **Blind spot:** the max-mtime signal catches additions/edits but **not deletions** (removing a file doesn't lower the max mtime). USN would close this.
- `app.state.dewey_image_index_status` is set by the maintenance module but **never surfaced in `/health`** — a rebuild-in-progress is invisible to the readiness API.

### LoRa (`launchbox_parser.py`, `launchbox_cache.py`, `embedding_engine.py`, `app.py`)

- **No per-boot walk; lazy by default.** With `AA_PRELOAD_LB_CACHE` default false, the parser isn't initialized at startup at all (`app.py:409` logs "deferred to lazy load on first request"); `_ensure_initialized()` runs on first API call.
- `initialize()` → `_load_parser_cache_from_disk()` (`launchbox_parser.py:557-594`): if the cache exists, version ∈ {1.0, 1.1}, and **`created_at` age ≤ 7 days** (`PARSER_CACHE_MAX_AGE_DAYS=7`, :174) → loads ~14k Game objects from JSON, **skips the XML parse.**
- **The correctness gap:** that freshness check is a **pure 7-day timestamp with zero XML fingerprinting.** Editing LaunchBox XMLs does **not** invalidate the parser cache for up to 7 days.
- **The disabled fix already in-tree:** `launchbox_cache.py:41-53` `_compute_signature()` already hashes `filename + size + int(mtime)` (SHA1) over `LaunchBoxPaths.get_platform_xml_files()`; `revalidate()/force_reload()` reload on change; `start_auto_revalidate_if_enabled()` polls — **but only when `AA_LB_AUTO_REVALIDATE` is truthy (default `'0'`/off), and it is never consulted by the default cache load.** Two parallel, non-integrated mechanisms.
- **Vectors:** `embedding_engine._load_or_build_vector_index()` (`embedding_engine.py:206`) compares cached `vector_ids` to current `game_ids` and **rebuilds the entire vector index on any drift** — an ID-set check, not incremental upsert. So "re-embed only changed entries" is genuine new work, not a tweak.

---

## 4. Confirmed numbers (observed, not assumed)

| Metric | Value | Source |
|---|---|---|
| Dewey index file | 119,396,856 bytes (≈119 MB) | `backend/data/dewey_image_index.json` on disk |
| Dewey media files | **252,611** | `manifest.entry_count` |
| Dewey scanned roots | 3 (artwork, LaunchBox/Images, LaunchBox/Videos) | manifest |
| Dewey staleness age gate | **24 hours** (`DEWEY_IMAGE_INDEX_MAX_AGE_HOURS`) | source |
| LoRa parser cache | 22.76 MB | `backend/cache/launchbox_parser_cache.json` |
| LoRa vector cache | 14.49 MB | `backend/cache/launchbox_vectors.npy` |
| LoRa image cache | 5.13 MB | `backend/cache/image_cache.json` |
| LoRa cache age gate | **7 days** (`PARSER_CACHE_MAX_AGE_DAYS`) | `launchbox_parser.py:174` |
| **LoRa cold-parse duration** | **362.50 s** | **observed** `parse_duration_seconds` in the live cache (v1.1, written 2026-06-13) |

> The "<3 seconds for 14k+ games" comment at `launchbox_parser.py:5-7` is **stale and misleading** — the live cache records 362.5 s. (Same finding as the startup audit; now confirmed by direct read of the cache value.)

---

## 5. Corrections the verification forced (errata to the first synthesis)

1. **USN privilege** was overstated as a hard go/no-go — corrected in §2 (zero-access handle route; "raw sectors" rationale is wrong for the journal read).
2. **"Both reports converge on a SQLite catalog as foundational"** was overstated — that is **R1's** position only (§1).
3. **"Re-embed only changed entries"** is the right target but **not current behavior** — today's path is a full vector rebuild on any ID drift (§3). New work, costed accordingly.
4. **362 s** was flagged "unverifiable" by the source-only agent (it read the comment, not the cache) — **settled as real by direct observation** (§4).

---

## 6. Recommended action order

| Step | Effort | Risk | Why |
|---|---|---|---|
| 1. Ship the readiness gate | frontend-only | low | Signal already at `/health`; primary UX fix. |
| 2. Background the Dewey drift walk off the ready path | ~2–4 h | low | Confirmed it's the synchronous blocker at `app.py:902`; pure ordering change. |
| 3. **Wire LoRa's existing XML signature into the cache-freshness check** | **~4–8 h** | **low** | Activates disabled code; closes the up-to-7-day staleness gap *and* the wasteful 362 s reparse. **→ `ORDER-SS-LORA-FINGERPRINT-01.md`** |
| 4. Dewey USN journal + 3-tier fallback | ~24–40 h | medium | The real change-detection upgrade; run elevated by default. |
| 5. Incremental LoRa re-embed | new work | medium | Today's path is full vector rebuild on drift. |

---

*Evidence-only synthesis. No source, config, or database was modified. No commits were made. Verification workflow run id: wf_3270bb26-b87 (7 agents).*
