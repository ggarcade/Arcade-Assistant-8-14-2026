# Session 6 — Shadow Comparison and Security v1

## Decision

The local shadow comparison is complete and fail-closed.

The authenticated source set contains 9,889 LaunchBox records: 9,782 installed,
106 missing, and one unresolved non-portable record. The portable catalog,
cabinet overlay, and all seven persona projections preserve their approved
identity and aggregate baselines. The existing Python and Node legacy readers
do not provide exact source-identity parity, however. Therefore:

- `verification_state=failed`
- `local_shadow_canary_eligible=no`
- `saas_sync_eligibility=blocked_lora_session_storage`
- `legacy_authority=active`

This slice does not replace, modify, bypass, or become an authority for any
legacy reader. It produces aggregate evidence only.

## Scope and authority boundary

The artifact is cabinet-local:

`.aa/state/catalog-foundation/shadow-comparison-security-v1.sqlite3`

It has no live reader, route, service, writer, scheduler, watcher, feature
flag, UI, launcher, configuration operation, hardware operation, or network
operation. It is never imported by runtime code. It contains no raw game
record, title, path, cabinet identifier, tenant identifier, session identifier,
private value, provenance locator, prompt content, or persona-scoped row.

The commands are explicit, local, and stdlib-only:

- `comparison-build` authenticates all locked sources, computes the comparison,
  validates a same-directory staged database, fsyncs it, atomically replaces
  the report, and retains a validated prior until post-replace verification.
- `comparison-verify` re-authenticates and recomputes the source evidence. It
  reports stale with exit code 2 if valid report content no longer matches the
  authenticated source state.
- `comparison-audit` repeats verification and runs isolated adversarial checks
  in an operating-system temporary directory. The directory is removed before
  the command returns.

A valid report that documents incompatible legacy behavior exits 1 and prints
`status=failed`; this is the expected Session 6 result. A future fully compatible
report may exit 0 only when parity, collision, and security gates all pass.
Status is aggregate, path-free, and suitable for audible reporting.

## Locked inputs

Every build, verify, and audit authenticates these locked inputs before
consumption and rehashes them after consumption:

| Input | SHA-256 |
| --- | --- |
| Field taxonomy | `51c7566fdb4521f63c605a133390e990b73dbad5906585f2b9b521f066e980bb` |
| Portable catalog | `de4a11ca1705fe4cb277d0ea7ceb2aee6a13ad278db75bcac66d0eedf308ec9a` |
| Cabinet overlay | `9abf948a39d1ca423ee48dd5beee027dfa1a2c1402cf7a49b71ab892fba0b78c` |
| Persona projections | `88fe4a36b2bd79f32e16950d43fd8da97238e3cd3ba9d6d13124d16b1152caba` |
| Session 4 contract | `05d0177f93c2af58605d224e98b15e902a472c80d629c1ff2383b4f676644a33` |
| Session 5 contract | `883f303cccf07bed6ac428ad7ea107183bbe1ddad3a6d00d6e9e6fc0d9e24908` |
| PS3 overrides | `d0261bba577c0bb1b0e405ff9fd0f501f842c37069e24f550eed99ae9991e359` |

The raw LaunchBox platform XML set and the actual Python and Node legacy
projections receive deterministic logical hashes. Optional legacy cache
availability and physical file hashes are authenticated transiently but are
not persisted in the aggregate artifact.

Both sealed SQLite inputs are opened with `mode=ro&immutable=1` and
`query_only=ON`. Their application IDs, user versions, exact schemas, object
allowlists, integrity, foreign keys, logical seals, namespaces, source hashes,
and required baselines are validated before rows are compared.

## Exact artifact contract

SQLite application ID is `0x41414334`; user version is `10000`. Rollback
journaling and `synchronous=FULL` are used while staging. The only objects are
these four tables, with no index, trigger, view, or hidden/generated column:

### `verification_meta`

`schema_version`, `catalog_schema_version`, `overlay_schema_version`,
`projection_schema_version`, `taxonomy_sha256`, `portable_sha256`,
`overlay_sha256`, `projection_sha256`, `overlay_contract_sha256`,
`projection_contract_sha256`, `raw_logical_sha256`,
`python_legacy_logical_sha256`, `node_legacy_logical_sha256`,
`verification_state`, `saas_sync_eligibility`,
`local_shadow_canary_eligible`, `legacy_authority`

### `parity_summary`

`comparison_domain`, `expected_count`, `observed_count`, `exact_match_count`,
`explained_difference_count`, `unexplained_mismatch_count`, `state`

### `collision_summary`

`collision_domain`, `candidate_count`, `distinct_key_count`,
`collision_key_count`, `explained_collision_key_count`,
`unexplained_collision_key_count`, `state`

### `security_gate_results`

`gate_name`, `state`, `failure_count`, `canary_eligible`

The builder rejects every unexpected object, column, constraint, row width,
duplicate summary key, unsafe value, path-like value, and forbidden field
name. Logical report rows are sorted before insertion so unchanged inputs
produce identical logical content.

## Comparison findings

The shadow identity chain is exact:

- Raw authoritative records: 9,889
- Portable mappings: 9,888
- Overlay resolved records: 9,888
- Laura resolved records: 9,888
- Installed: 9,782
- Missing: 106
- Unresolved non-portable: 1

All Session 5 projection baselines remain exact: Dewey has 47 platforms and 47
aliases; Sam has 707 available and 9,181 unknown score states; Chuck has 49
logical controls; Wizard has 9,695 available and 193 unknown emulator states,
with libretro states 5,672 available, 4,020 not applicable, and 196 unknown;
Gunner has 321 supported and 9,567 unknown games and one portable lightgun
model.

The source-faithful legacy comparison finds:

| Legacy behavior | Result |
| --- | ---: |
| Python installed candidates containing the authoritative source record | 9,782 / 9,782 |
| Python exact singleton results | 9,552 |
| Python ambiguous records | 230 |
| Python normalized title/platform collision groups | 110 |
| Node indexed source records | 9,887 / 9,889 |
| Node installed source records contained | 9,780 / 9,782 |
| Node correct source identities | 9,484 |
| Node wrong source identities from first-wins collisions | 105 |
| Node content-only fallbacks | 193 |
| Node normalized title/platform collision groups | 97 |
| Node installed records in those collision groups | 204 |
| Literal application values differing only by XML entity encoding | 155 |

The entity-encoding differences are recorded as explained content differences;
they are not promoted to exact identity parity. The report has six failed
parity rows and three failed collision rows. These facts prohibit a local
shadow canary. No remediation or normalization change is made in this slice.

## Security and adversarial verification

The artifact records independent aggregate results for locked-input
authentication, raw accounting, portable and projection value scans, persona
allowlists, private/local isolation, content non-authority, offline-only
execution, deterministic content, Factory Seal coverage, stale and drift
denial, schema and unsafe-value denial, current/LKG/whole-file corruption
denial, mixed-scope denial, legacy isolation, and publication rollback.

`comparison-audit` proves denial using temporary copies only:

- a valid but mismatched expected report is classified stale;
- a rogue report column, path-like report value, and corrupt report are denied;
- corrupted projection `current`, corrupted projection `lkg`, unsafe logical
  control JSON, and whole-file projection corruption are denied;
- duplicate and mixed cabinet metadata are denied;
- an injected post-replace failure restores the byte-identical prior report;
- the original locked inputs remain unchanged; and
- every audit fixture and publication sidecar is removed.

Factory Seal treats this report as cabinet-local state: the report is removed
while the separate portable catalog survives. No service or runtime reference
is required for that behavior.

## Residual blockers and next checkpoint

Canary execution remains blocked until a separately approved slice resolves or
formally accepts the Python ambiguity and Node identity gaps, then regenerates
this report with zero unexplained parity or collision failures. SaaS sync
remains independently blocked by the LoRA/session-storage gate.

This slice stops before staging, commit, push, deployment, Supabase access,
service restart, hardware operation, game launch, cache write, or LaunchBox XML
write. Security Judge approval is required before a separate commit/push
checkpoint.
