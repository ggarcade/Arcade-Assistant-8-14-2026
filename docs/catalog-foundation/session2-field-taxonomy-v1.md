# Shared Catalog Core Field Taxonomy Contract

| Contract property | Value |
| --- | --- |
| Contract version | `1.0.0` |
| Status | **LOCKED** |
| Catalog Foundation session | Session 2 — Freeze the Contracts |
| Change type | Human-readable contract only |

This document is the immutable version 1 contract for Shared Catalog Core identity, provenance, privacy boundaries, and synchronization eligibility. The terms **MUST**, **MUST NOT**, **REQUIRED**, **SHALL**, **SHALL NOT**, **SHOULD**, **SHOULD NOT**, and **MAY** are normative.

## Fixed four-layer boundary

The Shared Catalog Core has exactly these four architectural layers:

1. **Portable golden-drive catalog** — pure, shareable game, ROM, and platform identity and metadata.
2. **Cabinet-local installation/hardware overlay** — one cabinet's installed games, paths, emulators, and capabilities.
3. **Persona-scoped read-only projections** — each persona receives only its explicitly allowlisted view.
4. **Existing persona services** — retain all write and action authority.

The catalog accelerates discovery only. It does not launch software, change configuration, write through a persona service, or control hardware. Existing resolvers and persona services remain authoritative for every launch, write, configuration change, and hardware action.

Customer/tenant-private data is a classification and trust boundary, not an additional architectural layer. It may be exposed only through an authenticated tenant-scoped view controlled by the existing authoritative services.

## Classification invariants

Every field MUST have exactly one of the following classifications. Mixed classifications, conditional classifications, “portable with caveats,” and unclassified fields are forbidden.

- **Portable/global:** May enter the golden-drive catalog and synchronize across clean clones. It MUST contain no customer, tenant, cabinet, installation, or unique hardware identity.
- **Customer/tenant-private:** May synchronize only inside the authenticated tenant boundary. It MUST be excluded from the portable golden-drive catalog and removed by the Factory Seal.
- **Cabinet-local:** May exist only in the cabinet-local overlay. It MUST NOT be copied into the portable golden-drive catalog, tenant projections, or a clean clone.
- **Prohibited from synchronization:** May remain under an existing authoritative local service when operationally required, but MUST NOT enter Shared Catalog Core records, persona projections, exports, telemetry, synchronized logs, provenance, or content-hash inputs.

An unknown field introduced after version 1 defaults to **Prohibited from synchronization** until a new contract version explicitly classifies it. Persona projections MUST use explicit field allowlists; omission is the default.

## Locked field taxonomy

The rows below are the complete version 1 classification assignments. Each field or record named here has only the bucket shown.

### Portable/global

| Field or record | Normative definition and restrictions |
| --- | --- |
| `core_game_id` | Deterministic identity for one platform-specific canonical ROM record. Its generation contract is locked below. |
| `source_system` | Identifier for the source namespace. |
| `source_game_id` | Source-system game record identifier, including a LaunchBox game ID/GUID when LaunchBox is the source. |
| `canonical_platform_id` | Canonical platform identity used in the `core_game_id` tuple. |
| Platform display name | Shareable display metadata for the canonical platform. It is not an identity input. |
| Platform aliases | Shareable aliases for resolving the canonical platform. They are not identity inputs. |
| `canonical_rom_alias` | Canonical, path-free, extension-free ROM alias used in the `core_game_id` tuple. It MUST NOT be inferred from an absolute path. |
| `logical_control_id` | Identity for a logical control only; it MUST NOT identify physical wiring, an endpoint, or a device instance. |
| `device_model_id` | Identity for a device model, never a particular physical device. |
| Device model name | Shareable model-level display metadata. |
| Non-instance device capability definitions | Capabilities of a model or class only; they MUST contain no installed-instance or unique-hardware identity. |
| `catalog_schema_version` | Schema version for the portable golden-drive catalog. |
| `source_revision` | Revision of the portable source record or source snapshot. |
| `portable_provenance` | A portable provenance record limited to source system, source record ID, source revision, and transform-contract version. It MUST contain no local locator, path, tenant identity, cabinet identity, hardware identity, secret, or prohibited field. |
| `portable_content_hash` | Content hash computed exclusively from an explicit allowlist of canonical Portable/global fields. |

### Customer/tenant-private

| Field or record | Normative definition and restrictions |
| --- | --- |
| `tenant_id` or customer ID | Identity of the authenticated tenant/customer boundary. It MUST NOT enter the portable catalog and MUST be removed by the Factory Seal. |
| `actor_profile_id` | Identity of an actor or persona profile within its authenticated tenant boundary. |
| `session_id` | Identity of a tenant/user interaction session. |

### Cabinet-local

| Field or record | Normative definition and restrictions |
| --- | --- |
| `cabinet_id` | Local cabinet identity. It MUST be absent from the golden catalog and regenerated or reassigned after cloning. |
| `device_instance_id` | Opaque, locally assigned identity for one installed device instance. It MUST NOT be a HID identifier, serial number, USB identifier, or hardware-derived fingerprint. |
| Installed-state records | Records describing what is installed on this cabinet. |
| Cabinet-capability records | Records describing capabilities available on this cabinet or its installed instances. |
| Absolute game, ROM, emulator, media, and application paths | Installation-specific absolute filesystem paths. |
| Physical wiring, pin, channel, endpoint, and board-assignment records | Cabinet-specific physical topology and assignments. |
| `cabinet_overlay_schema_version` | Schema version for the cabinet-local overlay only. |
| Cabinet-local revision | Revision of cabinet-local overlay state. |
| Cabinet-local provenance | Local provenance for the cabinet overlay; it MUST remain local and MUST NOT contain prohibited data. |
| `cabinet_overlay_content_hash` | Content hash computed exclusively from an explicit allowlist of Cabinet-local fields and retained only in the cabinet overlay. |

### Prohibited from synchronization

| Field or record | Normative definition and restrictions |
| --- | --- |
| HID identifiers | All HID instance identifiers. |
| Instance-specific USB identifiers | Any USB identifier that distinguishes a physical device instance. |
| Serial numbers | All device, component, storage, and board serial numbers. |
| Hardware fingerprints | Any direct, derived, or composite value capable of fingerprinting unique hardware. |
| BIOS details | BIOS paths, filenames, versions, hashes, contents, keys, and all other BIOS details. |
| Secrets and credentials | Credentials, tokens, API keys, encryption material, owner/tenant secrets, and source credentials. |
| Prohibited-derived provenance locators and content hashes | Any provenance locator or content hash that contains, covers, or is derived from prohibited data. |

## `core_game_id` generation contract

### Meaning and immutable identity tuple

`core_game_id` identifies exactly one platform-specific canonical ROM record. It does not identify a franchise, abstract game work, installation, cabinet, tenant, actor/profile, session, or device.

Its immutable identity tuple, in order, is:

1. `canonical_platform_id`
2. `canonical_rom_alias`

Both tuple components are required and MUST be unambiguous before generation begins.

### Tuple normalization

Each component MUST independently undergo the following operations in this exact order:

1. Normalize the Unicode string using NFKC.
2. Trim leading and trailing whitespace.
3. Collapse each run of internal whitespace to one ASCII space (`U+0020`).
4. Apply Unicode case folding.
5. Encode the resulting string as UTF-8.

The resulting byte sequence, not the original string, is used in the hash preimage.

`canonical_rom_alias` MUST already be path-free and extension-free. A value containing a drive prefix, forward slash, or backslash MUST be rejected. The generator MUST NOT derive the alias from an absolute path or silently remove a path or extension. A title or absolute path MUST NOT substitute for the canonical alias.

### Hash preimage and encoding

The preimage MUST be assembled byte-for-byte as follows:

1. The UTF-8 bytes of the namespace `aa.core_game_id/v1`.
2. One zero byte.
3. The normalized tuple components in their declared order. Each component is encoded as a four-byte unsigned big-endian length containing its UTF-8 byte length, immediately followed by those UTF-8 bytes.

The generator MUST compute SHA-256 over that complete preimage. It MUST encode the complete 256-bit digest as lowercase RFC 4648 base32 with no padding, then prefix the encoded digest with `cg1_`.

No digest truncation, alternate alphabet, padding, random salt, cabinet-specific seed, or source-specific seed is permitted.

### Uniqueness, mappings, and failure behavior

- `core_game_id` MUST be unique.
- The tuple (`canonical_platform_id`, `canonical_rom_alias`) MUST be unique.
- Each (`source_system`, `source_game_id`) pair MUST map to exactly one `core_game_id`.
- A missing, invalid, or ambiguous tuple component MUST produce no ID. A later catalog generator MUST fail closed.
- If the same digest is observed for two different normalized tuples, catalog generation MUST hard-fail.
- Random salts, suffixes, retries, silent deduplication, and choosing one conflicting record are forbidden collision responses.

Cabinet, tenant/customer, actor/profile, session, path, device, hardware, BIOS, provenance-revision, title, and content-hash fields MUST NOT enter the ID preimage.

This Session 2 contract does not generate, assign, infer, or invent any actual `core_game_id` value.

## Content-hash boundaries

Content hashes are bucket-specific:

- `portable_content_hash` MUST cover only canonical Portable/global fields selected by an explicit allowlist.
- `cabinet_overlay_content_hash` MUST cover only Cabinet-local fields selected by an explicit allowlist and MUST remain local.
- A content hash MUST NOT combine fields from different classification buckets.
- Customer/tenant-private fields MUST NOT enter either named content hash.
- Prohibited fields MUST NOT enter any content-hash input. A hash that incorporates prohibited data is itself Prohibited from synchronization.

## Clone Protocol and Factory Seal

A clean clone may carry only the Portable/global golden-drive catalog. The Clone Protocol and Factory Seal MUST ensure that no originating owner, tenant/customer, actor/profile, session, cabinet, installation, device-instance, unique hardware identity, hardware fingerprint, secret, path, or wiring assignment survives the clone.

The Factory Seal MUST:

- remove all Customer/tenant-private data;
- exclude all Cabinet-local data from the clone;
- exclude all Prohibited-from-synchronization data and prohibited-derived values;
- leave `cabinet_id` absent so it can be regenerated or reassigned after cloning;
- require device-instance identities and cabinet overlay state to be assigned locally after cloning; and
- use explicit Portable/global allowlists so omission remains the default.

Factory sealing does not change the classification of a field and does not promote local or private data into the portable catalog.

## Resolver and persona authority

Persona projections are read-only, persona-scoped, and explicitly allowlisted. They MUST NOT receive Cabinet-local or Prohibited-from-synchronization fields. Customer/tenant-private fields may appear only inside their authenticated tenant boundary.

Existing resolvers and persona services remain the source of truth for all launches, writes, configuration, and hardware actions. This contract introduces no new action authority, write path, fallback, or runtime behavior. Natural Fit behavior and all existing resolver inputs and outputs remain unchanged.

## Immutability and versioning

**Version 1 classifications and identity inputs are immutable. Later sessions may consume but may not reinterpret, weaken, or edit them in place. A change requires a new major contract version, preservation of v1, and a separate human architecture checkpoint.**

Later schemas, generators, projections, and synchronization paths MUST conform to this contract. A minor or patch revision MUST NOT change a classification, identity meaning, tuple input, normalization operation, preimage format, digest algorithm, encoding, uniqueness rule, failure rule, or privacy boundary.

## Out of scope

This contract-only slice does not include:

- generation of any `core_game_id` values;
- shadow catalog construction or population;
- database, SQLite, FTS, Supabase, migration, index, cache, or projection implementation;
- persona switching or persona-projection implementation;
- changes to a live resolver, lookup, launcher, writer, or action authority;
- source-of-truth replacement, parity testing, canary cutover, or legacy-path deletion;
- clone execution, Factory Seal execution, physical cabinet commands, or hardware validation;
- Natural Fit behavior changes;
- LED Blinky work or planning;
- WO-26 or `gateway/routes/prospects.js`;
- machine-readable schemas or runtime enforcement; or
- commit, push, branch switch, production deployment, or remote synchronization.

## Acceptance checklist

- [ ] This contract exists at `docs/catalog-foundation/session2-field-taxonomy-v1.md`, is version `1.0.0`, and is marked **LOCKED**.
- [ ] Every version 1 identity, provenance, revision, schema-version, and content-hash field has exactly one of the four allowed classifications.
- [ ] The complete `core_game_id` meaning, tuple, ordered normalization, byte-level preimage, SHA-256 digest, lowercase unpadded base32 encoding, prefix, uniqueness, mapping, collision, and fail-closed rules are present.
- [ ] No actual `core_game_id` values or sample values are generated or invented.
- [ ] Sensitive, private, and local fields are excluded from the `core_game_id` preimage.
- [ ] Absolute paths, physical wiring, and device-instance identities are explicitly Cabinet-local.
- [ ] HID identifiers, instance-specific USB identifiers, serial numbers, hardware fingerprints, BIOS details, secrets, and prohibited-derived values are explicitly Prohibited from synchronization.
- [ ] Content hashes cannot cross classification buckets or incorporate prohibited data.
- [ ] Persona projections are read-only and use explicit allowlists with omission as the default.
- [ ] Factory Seal behavior removes all originating owner, tenant/customer, actor/profile, session, cabinet, installation, device-instance, and unique hardware identity.
- [ ] Existing resolvers and persona services remain explicitly authoritative.
- [ ] Unknown future fields default to Prohibited from synchronization.
- [ ] Version 1 immutability and major-version replacement requirements are explicit.
- [ ] Session 1 documentation and all runtime, configuration, schema, migration, test, generated, and log files remain unchanged.
- [ ] Verification requires no runtime code execution, live service test, cabinet action, commit, push, branch switch, or deployment.

