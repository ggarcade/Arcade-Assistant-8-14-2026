# Arcade Assistant Catalog Foundation — Session 5 Persona Projections v1

Status: implemented as an isolated shadow artifact. No live consumer is
registered.

## Authority and purpose

This contract implements the approved Session 5 Slice 1 interpretation:
cabinet-local overlay evidence may exist only inside the sealed local shadow
artifact, and the locked-v1 field gaps are accepted. The artifact accelerates
discovery; it has no route, writer, launcher, configuration operation, hardware
command, or action authority. Existing persona stores, resolvers, preview/apply
flows, rollback systems, and hardware services remain authoritative.

The artifact is:

`.aa/state/catalog-foundation/shadow-persona-projections-v1.sqlite3`

It is cabinet-local and must be removed with `.aa` by Factory Seal. It must not
survive cloning. The separate portable catalog remains the portable source.

## Authenticated sources and envelope

The builder authenticates the following before consuming rows and rehashes them
after the read:

- Session 2 taxonomy SHA-256:
  `51c7566fdb4521f63c605a133390e990b73dbad5906585f2b9b521f066e980bb`
- Session 3 portable catalog SHA-256:
  `de4a11ca1705fe4cb277d0ea7ceb2aee6a13ad278db75bcac66d0eedf308ec9a`
- PS3 overrides SHA-256:
  `d0261bba577c0bb1b0e405ff9fd0f501f842c37069e24f550eed99ae9991e359`
- The current Session 4 overlay through immutable, query-only access, exact
  application/user versions, object and column allowlists, integrity and
  foreign-key checks, namespace validation, portable seal, sanitized source
  projection seal, and a stable pre/post file hash.

The portable and overlay inputs are opened with `mode=ro&immutable=1` and
`PRAGMA query_only=ON`. The projection database uses SQLite application ID
`0x41414333`, user version `10000`, rollback journaling, foreign keys, and
`synchronous=FULL`.

Each of `current`, `next`, and `lkg` has the same separate table families. Exact
object, column, declared-type, nullability, default, primary-key, generated
column, table-flag, index, and foreign-key allowlists reject schema drift.
`current`, `next`, and `lkg` must all exactly match the currently authenticated
sources, and `current` and `next` must also be logically identical. Restore is
allowed only when LKG still matches those sources. A stale or tampered artifact
is never trusted as rollback material; `projection-build` regenerates all three
namespaces from the authenticated reference.

The only shared metadata table in each namespace is
`<namespace>_projection_meta`, containing exactly:

- `catalog_schema_version`
- `cabinet_overlay_schema_version`
- `taxonomy_sha256`
- `portable_logical_seal`
- `sanitized_source_projection_seal`
- `cabinet_revision`

It never stores `cabinet_id`, provenance locators, paths, device instances, or
physical bindings.

## Persona table contracts

### LaunchBox Laura

`<namespace>_launchbox_laura_games`

- `core_game_id`
- `canonical_platform_id`
- `canonical_rom_alias`
- `source_system`
- `source_game_id`
- `platform_display_name`
- `platform_alias`
- `catalog_schema_version`
- `availability_state`

No launch, ROM, emulator, application, working-directory, or media path is
present. Laura must continue to submit source identity to the authoritative
launcher.

### Dewey

`<namespace>_dewey_games`

- `core_game_id`
- `canonical_platform_id`
- `canonical_rom_alias`
- `catalog_schema_version`

`<namespace>_dewey_platforms`

- `canonical_platform_id`
- `platform_display_name`
- `catalog_schema_version`

`<namespace>_dewey_platform_aliases`

- `canonical_platform_id`
- `platform_alias`

The projection does not invent a game title, game alias, knowledge relation, or
media relation. `canonical_rom_alias` is not a title.

### Scorekeeper Sam

`<namespace>_scorekeeper_sam_games`

- `core_game_id`
- `canonical_platform_id`
- `canonical_rom_alias`
- `source_system`
- `source_game_id`
- `score_state`
- `score_basis`

No score history, player identity, or tenant session is copied or invented.

### LED Blinky

`<namespace>_led_blinky_games`

- `core_game_id`
- `canonical_platform_id`
- `canonical_rom_alias`
- `required_logical_controls_json`
- `configured_logical_controls_json`
- `lighting_profile_state`
- `lighting_hardware_state`

Every logical-control reference must resolve to an authenticated portable
`logical_control_id`. Profile keys, profile contents, RGB values, channels,
endpoints, wiring, and physical commands are absent.

### Controller Chuck

`<namespace>_controller_chuck_logical_controls`

- `logical_control_id`
- `catalog_schema_version`

`<namespace>_controller_chuck_games`

- `core_game_id`
- `required_logical_controls_json`
- `configured_logical_controls_json`
- `control_state`

Cabinet IDs, device instances, pins, channels, endpoints, board assignments,
HID/USB instance identifiers, and all physical evidence are absent.

### Controller Wizard

`<namespace>_controller_wizard_games`

- `core_game_id`
- `canonical_platform_id`
- `required_logical_controls_json`
- `configured_logical_controls_json`
- `control_state`
- `emulator_id`
- `emulator_title`
- `emulator_state`
- `libretro_core_state`

Emulator executables, core paths, working directories, ROM/application paths,
BIOS information, configuration files, and device-instance evidence are
absent. The table reports applicability evidence only.

### Gunner

`<namespace>_gunner_games`

- `core_game_id`
- `canonical_platform_id`
- `canonical_rom_alias`
- `gun_game_support_state`
- `cabinet_gun_hardware_state`

`<namespace>_gunner_device_models`

- `device_model_id`
- `model_name`
- `capabilities_json`
- `catalog_schema_version`

Only authenticated portable models whose canonical capability list contains
`lightgun` are included. Device instances, discovery/calibration state,
identifiers, paths, serials, fingerprints, and gun-control actions are absent.
`cabinet_gun_hardware_state` must always be `unknown`.

## Publication, recovery, and commands

The implementation is stdlib-only. It creates a same-directory staged database,
validates it completely, fsyncs it, and atomically replaces the artifact. A
source-current, validated same-directory prior copy is retained only during
publication. Rollback copies that trusted prior into a separately validated and
fsynced rollback stage. Because rollback replaces the whole SQLite file, the
stage and published result must pass full source-current validation across all
three namespaces even when the caller originally retained the prior to read
LKG. The trusted prior is not consumed until the restored artifact validates
successfully. Post-replace failure restores that prior when available; a failed
first or stale-source build removes the incomplete artifact. Locks, temporary
files, rollback stages, and successful prior copies are removed.

Commands:

- `python -B scripts/build_shadow_catalog.py projection-build`
- `python -B scripts/build_shadow_catalog.py projection-verify`
- `python -B scripts/build_shadow_catalog.py projection-restore`

Status output contains aggregate counts only and never prints a source or local
path. Regeneration is explicit after an approved overlay refresh. No watcher,
route, feature flag, scheduler, service, or automatic consumer is registered.

## Initial v1 acceptance baseline

- Laura: 9,888 games; 9,782 installed and 106 missing.
- Dewey: 9,888 games, 47 platforms, and 47 platform aliases.
- Sam: 707 score-available and 9,181 unknown.
- LED Blinky: 9,888 logical-control/lighting evidence rows.
- Chuck: 49 logical controls and 9,888 game rows.
- Wizard: 9,695 emulator-available, zero missing, and 193 unknown; libretro
  5,672 available, zero missing, 4,020 not applicable, and 196 unknown.
- Gunner: 321 supported and 9,567 unknown games; one authenticated portable
  lightgun model.

The unresolved LaunchBox source record
`7c03fb73-3062-496d-a579-60b2578d866f` remains only in the Session 4 overlay as
non-portable, with `core_game_id=NULL`, `availability_state=unknown`, and
`missing_application_path`. It appears in no persona table.

## Explicit exclusions

No live persona integration, source-of-truth change, launch, score write,
mapping edit, emulator apply, LED/gun control, device probe, Supabase access,
service restart, production deployment, taxonomy edit, field invention,
unresolved-record remediation, LED Blinky repair, or WO-26 work belongs to this
contract.
