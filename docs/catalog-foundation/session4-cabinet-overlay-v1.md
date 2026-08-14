# Cabinet Overlay Contract — Session 4

| Property | Value |
| --- | --- |
| Overlay schema | `1.1.0` |
| Portable schema | `1.0.0` (read-only and unchanged) |
| Status | Shadow-only |
| Taxonomy authority | `session2-field-taxonomy-v1.md` SHA-256 `51c7566fdb4521f63c605a133390e990b73dbad5906585f2b9b521f066e980bb` |

## Boundary and authority

The cabinet overlay is a local, read-only shadow projection. It does not launch games, configure emulators, control hardware, replace a resolver, expose a runtime route, or grant action authority. Existing launchers, persona services, configuration writers, and hardware services remain authoritative.

The portable catalog is pinned to SHA-256 `de4a11ca1705fe4cb277d0ea7ceb2aee6a13ad278db75bcac66d0eedf308ec9a` and opened with SQLite `mode=ro&immutable=1` plus `query_only=ON`. Before any row is consumed, construction authenticates application ID `0x41414331`, user version `10000`, the exact table/FTS object and column allowlist, integrity and foreign-key checks, and the complete logical content of `current`, `next`, and `lkg`. Core IDs, normalized identity tuples, mappings, revisions, provenance, content hashes, logical references, and exact FTS parity must all validate. The portable file is hashed again after the read.

Overlay construction joins LaunchBox records to exact authenticated `current_source_mappings` GUIDs and validates their platform against authenticated `current_core_games`; it never recalculates or substitutes a `core_game_id`.

## Schema and resolution contract

Every `current`, `next`, and `lkg` namespace contains exactly:

- `cabinet_meta`: cabinet UUID, overlay version, locked-taxonomy SHA-256, portable logical seal, sanitized source-projection seal, canonical aggregate counts, revision, provenance, and content hash.
- `game_installations`: portable ID, LaunchBox source ID/platform, exact join state, availability evidence, local launch/ROM paths, resolved emulator identity/title/executable state, explicit libretro core evidence, working-directory evidence, revision, provenance, and content hash.
- `game_capabilities`: score, controls, lighting, and gun-support evidence with independent software/profile and cabinet-hardware states.
- `device_instances` and `control_bindings`: opaque local configured roles and physical assignments only; they contain no HID/USB instance identifiers, VID/PID, serials, or hardware fingerprints.
- `unresolved_source_records`: the one authorized non-portable LaunchBox audit record. It has no core ID, alias, title, path, FTS entry, or portable mapping.

Launch targets are resolved relative to the explicit LaunchBox root and stored only as absolute cabinet-local paths. Emulator resolution uses an explicit `Game/Emulator` value; otherwise it accepts only one exact-platform `Default` entry from `Emulators.xml`. There is no name, title, path-stem, or multi-candidate fallback.

An emulator executable comes only from its resolved definition. A working directory is emitted only when that executable exists, with basis `existing_launcher_executable_parent`. A libretro core is recognized only from an explicit `*_libretro.dll` token in the platform command line, then the emulator command line. Non-RetroArch launches are `not_applicable`; a RetroArch launch without explicit core evidence is `unknown`.

Availability is `installed` only when the launch target exists, `missing` when an explicit target does not exist, and `unknown` when the target is absent. The ROM path equals the launch target only for emulator-resolved games.

## Evidence-only capabilities

- Score support is `available` only for a MAME-resolved record whose exact portable canonical ROM alias is a member of `hi2txt.zip`. No score history, player data, or score file is read.
- Genre profile selection evaluates each semicolon-delimited genre in order: case-folded profile key, configured alias, exact `applies_to_genres`, the existing partial-containment rule, then the explicit default profile.
- Profile keys are transient resolver inputs only. The compatibility columns `control_profile_key` and `lighting_profile_key` are always `NULL`; verification rejects any persisted profile key. Derived control requirements, lighting availability, and lightgun support remain explicit evidence states.
- Controls are `available` only when the selected profile’s required logical controls are a subset of a valid, non-factory mapping. Missing controls or a byte-identical factory default yields `unknown`; an explicit gap yields `unavailable`.
- A lighting profile is `available` only when the selected profile contains a nonempty `led_profile`. Lighting hardware is independently `available` only from a valid local LED channel map.
- Gun-game support is `available` only from an explicit lightgun profile/genre match. Cabinet gun hardware is always `unknown`; no device discovery or gun identity source is read.
- Optional controls, factory defaults, genre profiles, LED channels, and hi2txt sources yield `unknown` when absent. If present but malformed, construction fails closed.

Raw source fingerprints are transient stability checks only. No game title, raw genre, prohibited identifier, source path, source-file hash, secret, score history, or hardware discovery result enters the database or terminal output. Profile, layout, control, pin, endpoint, device, and channel inputs use narrow allowlists before row construction. Logical control references must exist in the authenticated portable catalog. Absolute or embedded paths and identifier-shaped HID, VID, PID, USB, serial, BIOS, secret, token, password, credential, private/private-key, API-key, email, account, customer, tenant, player, session, or actor values are rejected. Compact hardware prefixes followed by digits, such as `hid123`, `vid1234`, `pid5678`, `usb123`, `serial123`, or `bios1`, are also rejected without rejecting ordinary containing words.

Content hashes remain bucket-specific. Portable join IDs, LaunchBox source IDs/platforms, the taxonomy seal, the portable logical seal, `core_game_id`, and required/configured logical-control JSON may be stored for authenticated joins and validation, but are excluded from cabinet revisions, `cabinet_overlay_content_hash` inputs, and the sanitized cabinet-local projection seal. Profile reference keys are not persisted. Those local hashes cover only cabinet identity and cabinet-local evidence states and bases: installation/emulator/path state, capability availability evidence, device roles, wiring, and local unresolved-state evidence.

The hi2txt archive is tested for ZIP integrity before its score evidence is accepted. Only regular `.xml` members contribute aliases. Absolute, traversal, empty-component, reserved-device, drive-qualified, colon-bearing, and backslash paths are rejected, as are non-regular members and case-folded duplicate member names or stems.

## Publication, recovery, and clone behavior

Overlay construction writes a same-directory temporary SQLite database with rollback journaling and `synchronous=FULL`, validates all three namespaces, fsyncs it, and atomically replaces the active overlay. Before replacement, a compatible active database is copied, fsynced, hash-compared, and independently revalidated as the retained prior file. Its validated `current` namespace becomes the new `lkg`; first construction initializes `lkg` from the validated new snapshot. Post-replace verification occurs while the same exclusive lock and prior file are retained. If it fails, the prior file is atomically restored and verified; if even that restoration fails, the prior file is preserved for recovery.

`overlay-restore` does not trust `current` or `next`. Under the same exclusive lock, it validates only the database envelope/schema and `lkg`, reads the authenticated LKG rows, creates a fresh database whose `current`, `next`, and `lkg` namespaces all equal that snapshot, validates and fsyncs the staged file, atomically replaces the active file, and verifies it. A damaged LKG fails closed without replacement. A post-replace restore failure reinstates the retained source file whose envelope and LKG were validated.

The overlay is cabinet-local and must never be copied to a clean clone. Factory Seal removes it together with cabinet identity, installation paths, device instances, capabilities, wiring, and unresolved audit state. Only the separate portable catalog may survive cloning.

## Current acceptance baseline

- LaunchBox total: `9,889`
- Portable GUID joins: `9,888`
- Authorized unresolved: `1` — source ID `7c03fb73-3062-496d-a579-60b2578d866f`, platform `pc gun games`, reason `missing_application_path`
- Installed launch targets: `9,782`
- Missing launch targets: `106`
- Duplicate or recomputed identity joins: `0`

All commands are standalone Python standard-library operations: `overlay-build`, `overlay-verify`, `overlay-restore`, and `overlay-watch`. Status output is aggregate and path-free.

The Session 3 command names remain as a fail-closed compatibility surface after the portable catalog is locked. `verify` authenticates the pinned portable catalog and validates the 1.1 overlay. `restore` authenticates the pinned portable catalog, restores only the independently validated 1.1 overlay LKG, and never writes the portable file. Legacy `build` and `watch` return their stable aggregate, path-free failed status before opening a writable database; portable refresh is prohibited after the approved Session 3 artifact becomes a pinned Session 4 input. `identity-audit` remains read-only. The `overlay-*` names are the explicit Session 4 interfaces.
