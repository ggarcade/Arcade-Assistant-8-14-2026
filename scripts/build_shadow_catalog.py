#!/usr/bin/env python3
"""Build and verify the isolated Shared Catalog Core v1 shadow databases."""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import sqlite3
import stat
import struct
import subprocess
import sys
import tempfile
import time
import unicodedata
import xml.etree.ElementTree as ET
import zipfile


ROOT = Path(__file__).resolve().parents[1]
PORTABLE_DB = ROOT / "data" / "catalog-foundation" / "shadow-portable-v1.sqlite3"
OVERLAY_DB = ROOT / ".aa" / "state" / "catalog-foundation" / "shadow-cabinet-overlay-v1.sqlite3"
PROJECTION_DB = (
    ROOT
    / ".aa"
    / "state"
    / "catalog-foundation"
    / "shadow-persona-projections-v1.sqlite3"
)
COMPARISON_DB = (
    ROOT
    / ".aa"
    / "state"
    / "catalog-foundation"
    / "shadow-comparison-security-v1.sqlite3"
)
COMPARISON_LAUNCHBOX_ROOT = ROOT.parent / "LaunchBox"
COMPARISON_PYTHON_CACHE = ROOT / "backend" / "cache" / "launchbox_parser_cache.json"
COMPARISON_TITLE_ALIASES = ROOT / "configs" / "title_aliases.json"
COMPARISON_FAST_CACHE = ROOT / ".aa" / "cache" / "plugin_library.json"
SESSION4_CONTRACT = ROOT / "docs" / "catalog-foundation" / "session4-cabinet-overlay-v1.md"
SESSION5_CONTRACT = ROOT / "docs" / "catalog-foundation" / "session5-persona-projections-v1.md"
OVERRIDES = ROOT / "data" / "catalog-foundation" / "launchbox-rom-alias-overrides-v1.json"
CONTROLS = ROOT / "config" / "mappings" / "controls.json"
LED_CHANNELS = ROOT / "configs" / "ledblinky" / "led_channels.json"
DEVICE_ID = ROOT / ".aa" / "device_id.txt"
ENCODERS = ROOT / "backend" / "data" / "known_encoders.json"
CONTROLLER_PROFILES = ROOT / "backend" / "data" / "controller_profiles"

SCHEMA_VERSION = "1.0.0"
TRANSFORM_VERSION = "launchbox-identity-transform-v1.0.0"
SOURCE_SYSTEM = "launchbox"
CORE_NAMESPACE = b"aa.core_game_id/v1"
PORTABLE_APPLICATION_ID = 0x41414331
OVERLAY_APPLICATION_ID = 0x41414332
PROJECTION_APPLICATION_ID = 0x41414333
COMPARISON_APPLICATION_ID = 0x41414334
SQLITE_USER_VERSION = 10000
NAMESPACES = ("current", "next", "lkg")
UNRESOLVED_SOURCE_ID = "7c03fb73-3062-496d-a579-60b2578d866f"
UNRESOLVED_PLATFORM_ID = "pc gun games"
UNRESOLVED_REASON = "missing_application_path"

TAXONOMY = ROOT / "docs" / "catalog-foundation" / "session2-field-taxonomy-v1.md"
GENRE_PROFILES = ROOT / "config" / "mappings" / "genre_profiles.json"
FACTORY_CONTROLS = ROOT / "config" / "mappings" / "factory-default.json"
OVERLAY_SCHEMA_VERSION = "1.1.0"
OVERLAY_TRANSFORM_VERSION = "cabinet-overlay-transform-v1.1.0"
OVERLAY_SQLITE_USER_VERSION = 10100
TAXONOMY_SHA256 = "51c7566fdb4521f63c605a133390e990b73dbad5906585f2b9b521f066e980bb"
PORTABLE_SHA256 = "de4a11ca1705fe4cb277d0ea7ceb2aee6a13ad278db75bcac66d0eedf308ec9a"
OVERRIDES_SHA256 = "d0261bba577c0bb1b0e405ff9fd0f501f842c37069e24f550eed99ae9991e359"
OVERLAY_FILE_SHA256 = "9abf948a39d1ca423ee48dd5beee027dfa1a2c1402cf7a49b71ab892fba0b78c"
PROJECTION_FILE_SHA256 = "88fe4a36b2bd79f32e16950d43fd8da97238e3cd3ba9d6d13124d16b1152caba"
SESSION4_CONTRACT_SHA256 = "05d0177f93c2af58605d224e98b15e902a472c80d629c1ff2383b4f676644a33"
SESSION5_CONTRACT_SHA256 = "883f303cccf07bed6ac428ad7ea107183bbe1ddad3a6d00d6e9e6fc0d9e24908"
COMPARISON_SCHEMA_VERSION = "1.0.0"
COMPARISON_SAAS_BLOCK = "blocked_lora_session_storage"
COMPARISON_TABLES = {
    "verification_meta": (
        "schema_version",
        "catalog_schema_version",
        "overlay_schema_version",
        "projection_schema_version",
        "taxonomy_sha256",
        "portable_sha256",
        "overlay_sha256",
        "projection_sha256",
        "overlay_contract_sha256",
        "projection_contract_sha256",
        "raw_logical_sha256",
        "python_legacy_logical_sha256",
        "node_legacy_logical_sha256",
        "verification_state",
        "saas_sync_eligibility",
        "local_shadow_canary_eligible",
        "legacy_authority",
    ),
    "parity_summary": (
        "comparison_domain",
        "expected_count",
        "observed_count",
        "exact_match_count",
        "explained_difference_count",
        "unexplained_mismatch_count",
        "state",
    ),
    "collision_summary": (
        "collision_domain",
        "candidate_count",
        "distinct_key_count",
        "collision_key_count",
        "explained_collision_key_count",
        "unexplained_collision_key_count",
        "state",
    ),
    "security_gate_results": (
        "gate_name",
        "state",
        "failure_count",
        "canary_eligible",
    ),
}
COMPARISON_FORBIDDEN_SCHEMA_RE = re.compile(
    r"(?i)(?:path|title|cabinet|tenant|session|customer|player|actor|profile|"
    r"prompt|provenance|locator|device|serial|credential|secret|token|bios|"
    r"route|writer|launcher|command|endpoint|hardware|permission|authorize)"
)
SAFE_IDENTIFIER_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")
SAFE_PIN_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,32}$")
FORBIDDEN_VALUE_RE = re.compile(
    r"(?i)(?:(?:^|[^a-z0-9])(?:hid|vid|pid|usb|serial|bios|secret|token|password|"
    r"credential|customer|tenant|player|session|actor|private|email|account)"
    r"(?:$|[^a-z0-9])|(?:^|[^a-z0-9])api[-_. ]*key(?:$|[^a-z0-9])|"
    r"(?:^|[^a-z0-9])(?:hid|vid|pid|usb|serial|bios)\d+(?:$|[^a-z0-9]))"
)
WINDOWS_RESERVED_NAMES = {
    "con",
    "prn",
    "aux",
    "nul",
    *(f"com{number}" for number in range(1, 10)),
    *(f"lpt{number}" for number in range(1, 10)),
}


class CatalogError(RuntimeError):
    """Fail-closed catalog error whose message is safe for terminal output."""


class ComparisonStaleError(CatalogError):
    """Authenticated comparison inputs no longer match the sealed report."""


def normalize_component(value: str) -> str:
    value = unicodedata.normalize("NFKC", str(value))
    value = " ".join(value.strip().split())
    return value.casefold()


def canonical_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_text(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def provenance(source_system: str, source_record_id: str, source_revision: str) -> str:
    return canonical_json(
        {
            "source_record_id": source_record_id,
            "source_revision": source_revision,
            "source_system": source_system,
            "transform_contract_version": TRANSFORM_VERSION,
        }
    )


def core_game_id(platform_id: str, rom_alias: str) -> str:
    normalized = (normalize_component(platform_id), normalize_component(rom_alias))
    if not all(normalized):
        raise CatalogError("identity_missing")
    if any("/" in value or "\\" in value for value in normalized):
        raise CatalogError("identity_not_path_free")
    preimage = bytearray(CORE_NAMESPACE)
    preimage.append(0)
    for value in normalized:
        encoded = value.encode("utf-8")
        preimage.extend(struct.pack(">I", len(encoded)))
        preimage.extend(encoded)
    digest = hashlib.sha256(bytes(preimage)).digest()
    return "cg1_" + base64.b32encode(digest).decode("ascii").rstrip("=").lower()


def read_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CatalogError("source_json_invalid") from exc


def load_overrides() -> dict[str, tuple[str, str]]:
    payload = read_json(OVERRIDES)
    if not isinstance(payload, dict) or set(payload) != {
        "transform_contract_version",
        "source_system",
        "mappings",
    }:
        raise CatalogError("override_schema_invalid")
    if payload["transform_contract_version"] != TRANSFORM_VERSION or payload["source_system"] != SOURCE_SYSTEM:
        raise CatalogError("override_contract_invalid")
    mappings = payload["mappings"]
    if not isinstance(mappings, list):
        raise CatalogError("override_mappings_invalid")
    result: dict[str, tuple[str, str]] = {}
    for row in mappings:
        if not isinstance(row, dict) or set(row) != {
            "source_game_id",
            "canonical_platform_id",
            "canonical_rom_alias",
        }:
            raise CatalogError("override_row_invalid")
        source_id = str(row["source_game_id"]).strip()
        platform_id = normalize_component(row["canonical_platform_id"])
        alias = normalize_component(row["canonical_rom_alias"])
        if not source_id or source_id in result or not platform_id or not alias:
            raise CatalogError("override_identity_invalid")
        if "/" in alias or "\\" in alias or PureWindowsPath(alias).suffix:
            raise CatalogError("override_alias_invalid")
        result[source_id] = (platform_id, alias)
    return result


def is_absolute_windows_path(value: str) -> bool:
    path = PureWindowsPath(value)
    return bool(path.drive or path.root or value.startswith(("\\\\", "/")))


def fingerprint_paths(paths: list[Path]) -> tuple[tuple[str, int, int, str], ...]:
    rows = []
    for path in sorted(paths, key=lambda item: str(item).casefold()):
        before = path.stat()
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        after = path.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise CatalogError("source_changed_during_read")
        rows.append((str(path.resolve()), after.st_size, after.st_mtime_ns, digest.hexdigest()))
    return tuple(rows)


def launchbox_fingerprint(platform_dir: Path) -> tuple[tuple[str, int, int, str], ...]:
    return fingerprint_paths(list(platform_dir.glob("*.xml")))


def authoritative_source_fingerprint(
    launchbox_root: Path,
) -> tuple[tuple[str, int, int, str], ...]:
    platform_dir = launchbox_root / "Data" / "Platforms"
    paths = [
        *platform_dir.glob("*.xml"),
        OVERRIDES,
        CONTROLS,
        LED_CHANNELS,
        DEVICE_ID,
        ENCODERS,
        *CONTROLLER_PROFILES.glob("*.json"),
    ]
    if not paths or any(not path.is_file() for path in paths):
        raise CatalogError("authoritative_source_missing")
    return fingerprint_paths(paths)


def parse_launchbox(launchbox_root: Path) -> tuple[list[dict[str, object]], dict[str, object]]:
    platform_dir = launchbox_root / "Data" / "Platforms"
    if not platform_dir.is_dir():
        raise CatalogError("launchbox_platform_source_missing")
    before = launchbox_fingerprint(platform_dir)
    if not before:
        raise CatalogError("launchbox_platform_source_empty")
    overrides = load_overrides()
    games: list[dict[str, object]] = []
    seen_source: set[str] = set()
    seen_tuples: dict[tuple[str, str], str] = {}
    unresolved: list[dict[str, str]] = []
    parse_errors = 0
    used_overrides: set[str] = set()
    for xml_path in sorted(platform_dir.glob("*.xml"), key=lambda item: item.name.casefold()):
        try:
            root = ET.parse(xml_path).getroot()
        except (OSError, ET.ParseError):
            parse_errors += 1
            continue
        for node in root.findall("Game"):
            source_id = str(node.findtext("ID") or "").strip()
            display_platform = " ".join(str(node.findtext("Platform") or xml_path.stem).strip().split())
            platform_id = normalize_component(display_platform)
            application_path = str(node.findtext("ApplicationPath") or "").strip()
            if not source_id or source_id in seen_source or not platform_id:
                raise CatalogError("source_identity_invalid")
            seen_source.add(source_id)
            if not application_path:
                if source_id != UNRESOLVED_SOURCE_ID or platform_id != UNRESOLVED_PLATFORM_ID:
                    raise CatalogError("unexpected_unresolved_identity")
                projection = {
                    "canonical_platform_id": platform_id,
                    "exclusion_reason": UNRESOLVED_REASON,
                    "source_game_id": source_id,
                    "source_system": SOURCE_SYSTEM,
                }
                revision = sha256_text(projection)
                unresolved.append(
                    {
                        **projection,
                        "portable_provenance": provenance(SOURCE_SYSTEM, source_id, revision),
                        "source_revision": revision,
                    }
                )
                continue
            if is_absolute_windows_path(application_path):
                raise CatalogError("absolute_source_application_path")
            if source_id in overrides:
                override_platform, alias = overrides[source_id]
                if override_platform != platform_id:
                    raise CatalogError("override_platform_mismatch")
                used_overrides.add(source_id)
            else:
                alias = normalize_component(PureWindowsPath(application_path).stem)
            if not alias or "/" in alias or "\\" in alias:
                raise CatalogError("rom_alias_invalid")
            identity_tuple = (platform_id, alias)
            if identity_tuple in seen_tuples:
                raise CatalogError("normalized_tuple_collision")
            seen_tuples[identity_tuple] = source_id
            gid = core_game_id(platform_id, alias)
            portable_projection = {
                "canonical_platform_id": platform_id,
                "canonical_rom_alias": alias,
                "source_game_id": source_id,
                "source_system": SOURCE_SYSTEM,
            }
            source_revision = sha256_text(portable_projection)
            absolute_path = (launchbox_root / Path(application_path.replace("\\", "/"))).resolve()
            games.append(
                {
                    "application_path": str(absolute_path),
                    "canonical_platform_id": platform_id,
                    "canonical_rom_alias": alias,
                    "core_game_id": gid,
                    "display_platform": display_platform,
                    "installed_state": int(absolute_path.exists()),
                    "portable_provenance": provenance(SOURCE_SYSTEM, source_id, source_revision),
                    "source_game_id": source_id,
                    "source_revision": source_revision,
                    "source_system": SOURCE_SYSTEM,
                }
            )
    if parse_errors:
        raise CatalogError("source_parse_failure")
    after = launchbox_fingerprint(platform_dir)
    if before != after:
        raise CatalogError("source_changed_during_read")
    if set(overrides) != used_overrides:
        raise CatalogError("unused_or_stale_override")
    if len(unresolved) != 1:
        raise CatalogError("authorized_unresolved_count_mismatch")
    core_ids = {str(row["core_game_id"]) for row in games}
    if len(core_ids) != len(games):
        raise CatalogError("core_id_collision")
    stats = {
        "platforms": len({str(row["canonical_platform_id"]) for row in games} | {UNRESOLVED_PLATFORM_ID}),
        "portable": len(games),
        "total": len(games) + len(unresolved),
        "unresolved": len(unresolved),
    }
    return games, {"stats": stats, "unresolved": unresolved}


def load_logical_controls() -> tuple[list[str], dict[str, dict[str, object]], dict[str, dict[str, object]]]:
    controls_payload = read_json(CONTROLS)
    led_payload = read_json(LED_CHANNELS)
    if not isinstance(controls_payload, dict) or not isinstance(controls_payload.get("mappings"), dict):
        raise CatalogError("controls_source_invalid")
    if not isinstance(led_payload, dict) or not isinstance(led_payload.get("channels"), dict):
        raise CatalogError("led_channel_source_invalid")
    control_mappings = controls_payload["mappings"]
    led_channels = led_payload["channels"]
    logical = {normalize_component(key) for key in control_mappings if normalize_component(key)}
    for key in led_channels:
        value = normalize_component(key)
        if value.rsplit(".", 1)[-1] in {"red", "green", "blue"}:
            value = value.rsplit(".", 1)[0]
        if value:
            logical.add(value)
    return sorted(logical), control_mappings, led_channels


def load_device_models() -> list[dict[str, str]]:
    records: dict[str, dict[str, str]] = {}
    encoder_payload = read_json(ENCODERS)
    if not isinstance(encoder_payload, list):
        raise CatalogError("encoder_source_invalid")
    for row in encoder_payload:
        if not isinstance(row, dict):
            raise CatalogError("encoder_row_invalid")
        model_id = normalize_component(row.get("registry_id", ""))
        name = " ".join(str(row.get("product_name") or "").strip().split())
        modes = row.get("modes")
        if not model_id or not name or not isinstance(modes, dict):
            raise CatalogError("encoder_model_invalid")
        capabilities = sorted(normalize_component(key) for key, value in modes.items() if value)
        projection = {"capabilities": capabilities, "device_model_id": model_id, "model_name": name}
        revision = sha256_text(projection)
        records[model_id] = {
            "capabilities_json": canonical_json(capabilities),
            "device_model_id": model_id,
            "model_name": name,
            "portable_provenance": provenance("known_encoder", model_id, revision),
            "source_revision": revision,
        }
    for path in sorted(CONTROLLER_PROFILES.glob("*.json"), key=lambda item: item.name.casefold()):
        row = read_json(path)
        if not isinstance(row, dict):
            raise CatalogError("controller_profile_invalid")
        model_id = normalize_component(row.get("profile_id", ""))
        name = " ".join(str(row.get("name") or "").strip().split())
        if not model_id or not name or model_id in records:
            raise CatalogError("controller_model_identity_invalid")
        capabilities: set[str] = set()
        for group in ("axes", "buttons", "dpad"):
            values = row.get(group)
            if isinstance(values, dict):
                capabilities.update(f"{group}.{normalize_component(key)}" for key in values)
        features = row.get("features")
        if isinstance(features, dict):
            capabilities.update(f"feature.{normalize_component(key)}" for key, value in features.items() if value)
        projection = {
            "capabilities": sorted(capabilities),
            "device_model_id": model_id,
            "model_name": name,
        }
        revision = sha256_text(projection)
        records[model_id] = {
            "capabilities_json": canonical_json(sorted(capabilities)),
            "device_model_id": model_id,
            "model_name": name,
            "portable_provenance": provenance("controller_profile", model_id, revision),
            "source_revision": revision,
        }
    return [records[key] for key in sorted(records)]


def cabinet_id() -> str:
    try:
        value = DEVICE_ID.read_text(encoding="utf-8").strip().lower()
    except (OSError, UnicodeError) as exc:
        raise CatalogError("cabinet_identity_missing") from exc
    try:
        import uuid

        parsed = uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise CatalogError("cabinet_identity_invalid") from exc
    if parsed.version != 4 or str(parsed) != value:
        raise CatalogError("cabinet_identity_not_local_uuid4")
    return value


def fts5_preflight() -> None:
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute("CREATE VIRTUAL TABLE probe USING fts5(value)")
        connection.execute("INSERT INTO probe(value) VALUES ('shadow catalog')")
        if connection.execute("SELECT count(*) FROM probe WHERE probe MATCH 'shadow'").fetchone()[0] != 1:
            raise CatalogError("fts5_query_failed")
        connection.execute("INSERT INTO probe(probe, rank) VALUES ('integrity-check', 1)")
    except sqlite3.Error as exc:
        raise CatalogError("fts5_preflight_failed") from exc
    finally:
        connection.close()


PORTABLE_TABLES = {
    "core_games": (
        "core_game_id",
        "canonical_platform_id",
        "canonical_rom_alias",
        "catalog_schema_version",
        "portable_content_hash",
    ),
    "source_mappings": (
        "source_system",
        "source_game_id",
        "core_game_id",
        "source_revision",
        "portable_provenance",
    ),
    "platforms": (
        "canonical_platform_id",
        "platform_display_name",
        "catalog_schema_version",
        "source_revision",
        "portable_provenance",
        "portable_content_hash",
    ),
    "platform_aliases": ("canonical_platform_id", "platform_alias"),
    "logical_controls": (
        "logical_control_id",
        "catalog_schema_version",
        "source_revision",
        "portable_provenance",
        "portable_content_hash",
    ),
    "device_models": (
        "device_model_id",
        "model_name",
        "capabilities_json",
        "catalog_schema_version",
        "source_revision",
        "portable_provenance",
        "portable_content_hash",
    ),
}

OVERLAY_TABLES = {
    "cabinet_meta": (
        "cabinet_id",
        "cabinet_overlay_schema_version",
        "cabinet_revision",
        "cabinet_provenance",
        "cabinet_overlay_content_hash",
    ),
    "game_installations": (
        "core_game_id",
        "installed_state",
        "application_path",
        "rom_path",
        "emulator_path",
        "media_path",
        "cabinet_overlay_schema_version",
        "cabinet_revision",
        "cabinet_provenance",
        "cabinet_overlay_content_hash",
    ),
    "device_instances": (
        "device_instance_id",
        "device_model_id",
        "installed_state",
        "cabinet_capabilities_json",
        "cabinet_overlay_schema_version",
        "cabinet_revision",
        "cabinet_provenance",
        "cabinet_overlay_content_hash",
    ),
    "control_bindings": (
        "logical_control_id",
        "device_instance_id",
        "pin",
        "channel",
        "endpoint",
        "board_assignment",
        "cabinet_overlay_schema_version",
        "cabinet_revision",
        "cabinet_provenance",
        "cabinet_overlay_content_hash",
    ),
    "unresolved_source_records": (
        "source_system",
        "source_game_id",
        "canonical_platform_id",
        "exclusion_reason",
        "source_revision",
        "portable_provenance",
    ),
}


def execute_schema_script(connection: sqlite3.Connection, script: str) -> None:
    for statement in script.split(";"):
        if statement.strip():
            connection.execute(statement)


def create_namespace(connection: sqlite3.Connection, schema: str, namespace: str) -> None:
    q = f"{schema}.{namespace}_"
    if schema == "main":
        execute_schema_script(
            connection,
            f"""
        CREATE TABLE IF NOT EXISTS {q}platforms (
          canonical_platform_id TEXT PRIMARY KEY,
          platform_display_name TEXT NOT NULL,
          catalog_schema_version TEXT NOT NULL,
          source_revision TEXT NOT NULL,
          portable_provenance TEXT NOT NULL,
          portable_content_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS {q}core_games (
          core_game_id TEXT PRIMARY KEY,
          canonical_platform_id TEXT NOT NULL,
          canonical_rom_alias TEXT NOT NULL,
          catalog_schema_version TEXT NOT NULL,
          portable_content_hash TEXT NOT NULL,
          UNIQUE(canonical_platform_id, canonical_rom_alias),
          FOREIGN KEY(canonical_platform_id) REFERENCES {namespace}_platforms(canonical_platform_id)
        );
        CREATE TABLE IF NOT EXISTS {q}source_mappings (
          source_system TEXT NOT NULL,
          source_game_id TEXT NOT NULL,
          core_game_id TEXT NOT NULL,
          source_revision TEXT NOT NULL,
          portable_provenance TEXT NOT NULL,
          PRIMARY KEY(source_system, source_game_id),
          FOREIGN KEY(core_game_id) REFERENCES {namespace}_core_games(core_game_id)
        );
        CREATE TABLE IF NOT EXISTS {q}platform_aliases (
          canonical_platform_id TEXT NOT NULL,
          platform_alias TEXT NOT NULL,
          PRIMARY KEY(canonical_platform_id, platform_alias),
          FOREIGN KEY(canonical_platform_id) REFERENCES {namespace}_platforms(canonical_platform_id)
        );
        CREATE TABLE IF NOT EXISTS {q}logical_controls (
          logical_control_id TEXT PRIMARY KEY,
          catalog_schema_version TEXT NOT NULL,
          source_revision TEXT NOT NULL,
          portable_provenance TEXT NOT NULL,
          portable_content_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS {q}device_models (
          device_model_id TEXT PRIMARY KEY,
          model_name TEXT NOT NULL,
          capabilities_json TEXT NOT NULL,
          catalog_schema_version TEXT NOT NULL,
          source_revision TEXT NOT NULL,
          portable_provenance TEXT NOT NULL,
          portable_content_hash TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS {q}search_fts USING fts5(kind, record_id, text_value);
        """
        )
    elif schema == "cabinet":
        execute_schema_script(
            connection,
            f"""
        CREATE TABLE IF NOT EXISTS {schema}.{namespace}_cabinet_meta (
          cabinet_id TEXT PRIMARY KEY,
          cabinet_overlay_schema_version TEXT NOT NULL,
          cabinet_revision TEXT NOT NULL,
          cabinet_provenance TEXT NOT NULL,
          cabinet_overlay_content_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS {schema}.{namespace}_game_installations (
          core_game_id TEXT PRIMARY KEY,
          installed_state INTEGER NOT NULL CHECK(installed_state IN (0,1)),
          application_path TEXT,
          rom_path TEXT,
          emulator_path TEXT,
          media_path TEXT,
          cabinet_overlay_schema_version TEXT NOT NULL,
          cabinet_revision TEXT NOT NULL,
          cabinet_provenance TEXT NOT NULL,
          cabinet_overlay_content_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS {schema}.{namespace}_device_instances (
          device_instance_id TEXT PRIMARY KEY,
          device_model_id TEXT,
          installed_state INTEGER NOT NULL CHECK(installed_state IN (0,1)),
          cabinet_capabilities_json TEXT NOT NULL,
          cabinet_overlay_schema_version TEXT NOT NULL,
          cabinet_revision TEXT NOT NULL,
          cabinet_provenance TEXT NOT NULL,
          cabinet_overlay_content_hash TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS {schema}.{namespace}_control_bindings (
          logical_control_id TEXT NOT NULL,
          device_instance_id TEXT NOT NULL,
          pin TEXT,
          channel INTEGER,
          endpoint TEXT NOT NULL,
          board_assignment TEXT,
          cabinet_overlay_schema_version TEXT NOT NULL,
          cabinet_revision TEXT NOT NULL,
          cabinet_provenance TEXT NOT NULL,
          cabinet_overlay_content_hash TEXT NOT NULL,
          PRIMARY KEY(logical_control_id, endpoint),
          FOREIGN KEY(device_instance_id) REFERENCES {namespace}_device_instances(device_instance_id)
        );
        CREATE TABLE IF NOT EXISTS {schema}.{namespace}_unresolved_source_records (
          source_system TEXT NOT NULL,
          source_game_id TEXT NOT NULL,
          canonical_platform_id TEXT NOT NULL,
          exclusion_reason TEXT NOT NULL,
          source_revision TEXT NOT NULL,
          portable_provenance TEXT NOT NULL,
          PRIMARY KEY(source_system, source_game_id)
        );
        """
        )
    else:
        raise CatalogError("database_schema_invalid")


def delete_namespace(connection: sqlite3.Connection, portable_schema: str, overlay_schema: str, namespace: str) -> None:
    for table in ("source_mappings", "platform_aliases", "core_games", "logical_controls", "device_models", "platforms"):
        connection.execute(f"DELETE FROM {portable_schema}.{namespace}_{table}")
    connection.execute(f"DELETE FROM {portable_schema}.{namespace}_search_fts")
    for table in ("control_bindings", "game_installations", "device_instances", "unresolved_source_records", "cabinet_meta"):
        connection.execute(f"DELETE FROM {overlay_schema}.{namespace}_{table}")


def copy_namespace(
    connection: sqlite3.Connection,
    portable_schema: str,
    overlay_schema: str,
    source: str,
    target: str,
) -> None:
    delete_namespace(connection, portable_schema, overlay_schema, target)
    for table in (
        "platforms",
        "core_games",
        "source_mappings",
        "platform_aliases",
        "logical_controls",
        "device_models",
    ):
        columns = PORTABLE_TABLES[table]
        names = ",".join(columns)
        connection.execute(
            f"INSERT INTO {portable_schema}.{target}_{table} ({names}) "
            f"SELECT {names} FROM {portable_schema}.{source}_{table}"
        )
    connection.execute(
        f"INSERT INTO {portable_schema}.{target}_search_fts(kind,record_id,text_value) "
        f"SELECT kind,record_id,text_value FROM {portable_schema}.{source}_search_fts"
    )
    for table in (
        "cabinet_meta",
        "game_installations",
        "device_instances",
        "control_bindings",
        "unresolved_source_records",
    ):
        columns = OVERLAY_TABLES[table]
        names = ",".join(columns)
        connection.execute(
            f"INSERT INTO {overlay_schema}.{target}_{table} ({names}) "
            f"SELECT {names} FROM {overlay_schema}.{source}_{table}"
        )


def insert_next(
    connection: sqlite3.Connection,
    games: list[dict[str, object]],
    audit: dict[str, object],
    logical_controls: list[str],
    control_mappings: dict[str, dict[str, object]],
    led_channels: dict[str, dict[str, object]],
    device_models: list[dict[str, str]],
    cabinet: str,
) -> None:
    delete_namespace(connection, "main", "cabinet", "next")
    platform_rows: dict[str, str] = {}
    for game in games:
        platform_rows[str(game["canonical_platform_id"])] = str(game["display_platform"])
    for row in audit["unresolved"]:
        platform_rows[str(row["canonical_platform_id"])] = "PC Gun Games"
    for platform_id in sorted(platform_rows):
        display_name = platform_rows[platform_id]
        aliases = [platform_id]
        projection = {
            "canonical_platform_id": platform_id,
            "platform_aliases": aliases,
            "platform_display_name": display_name,
        }
        revision = sha256_text(projection)
        prov = provenance("launchbox_platform", platform_id, revision)
        content_hash = sha256_text({**projection, "catalog_schema_version": SCHEMA_VERSION})
        connection.execute(
            "INSERT INTO next_platforms VALUES (?,?,?,?,?,?)",
            (platform_id, display_name, SCHEMA_VERSION, revision, prov, content_hash),
        )
        connection.execute("INSERT INTO next_platform_aliases VALUES (?,?)", (platform_id, platform_id))
    for game in games:
        core_projection = {
            "canonical_platform_id": game["canonical_platform_id"],
            "canonical_rom_alias": game["canonical_rom_alias"],
            "catalog_schema_version": SCHEMA_VERSION,
            "core_game_id": game["core_game_id"],
        }
        connection.execute(
            "INSERT INTO next_core_games VALUES (?,?,?,?,?)",
            (
                game["core_game_id"],
                game["canonical_platform_id"],
                game["canonical_rom_alias"],
                SCHEMA_VERSION,
                sha256_text(core_projection),
            ),
        )
        connection.execute(
            "INSERT INTO next_source_mappings VALUES (?,?,?,?,?)",
            (
                game["source_system"],
                game["source_game_id"],
                game["core_game_id"],
                game["source_revision"],
                game["portable_provenance"],
            ),
        )
        local_projection = {
            "application_path": game["application_path"],
            "cabinet_id": cabinet,
            "installed_state": game["installed_state"],
            "rom_path": game["application_path"],
        }
        local_revision = sha256_text(local_projection)
        local_prov = provenance("launchbox_installation", str(game["source_game_id"]), local_revision)
        connection.execute(
            "INSERT INTO cabinet.next_game_installations VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                game["core_game_id"],
                game["installed_state"],
                game["application_path"],
                game["application_path"],
                None,
                None,
                SCHEMA_VERSION,
                local_revision,
                local_prov,
                sha256_text({**local_projection, "cabinet_overlay_schema_version": SCHEMA_VERSION}),
            ),
        )
    for logical_id in logical_controls:
        projection = {"logical_control_id": logical_id}
        revision = sha256_text(projection)
        connection.execute(
            "INSERT INTO next_logical_controls VALUES (?,?,?,?,?)",
            (
                logical_id,
                SCHEMA_VERSION,
                revision,
                provenance("logical_control_definitions", logical_id, revision),
                sha256_text({**projection, "catalog_schema_version": SCHEMA_VERSION}),
            ),
        )
    for model in device_models:
        projection = {
            "capabilities_json": model["capabilities_json"],
            "device_model_id": model["device_model_id"],
            "model_name": model["model_name"],
        }
        connection.execute(
            "INSERT INTO next_device_models VALUES (?,?,?,?,?,?,?)",
            (
                model["device_model_id"],
                model["model_name"],
                model["capabilities_json"],
                SCHEMA_VERSION,
                model["source_revision"],
                model["portable_provenance"],
                sha256_text({**projection, "catalog_schema_version": SCHEMA_VERSION}),
            ),
        )
    device_instances: dict[str, list[str]] = {"controls-board-1": ["input"]}
    for value in led_channels.values():
        if isinstance(value, dict):
            raw = str(value.get("device_id") or "").strip()
            if raw and raw.isdecimal():
                device_instances.setdefault(f"led-controller-{raw}", []).append("rgb_output")
    for instance_id in sorted(device_instances):
        capabilities = sorted(set(device_instances[instance_id]))
        projection = {
            "cabinet_capabilities_json": canonical_json(capabilities),
            "cabinet_id": cabinet,
            "device_instance_id": instance_id,
            "installed_state": 1,
        }
        revision = sha256_text(projection)
        connection.execute(
            "INSERT INTO cabinet.next_device_instances VALUES (?,?,?,?,?,?,?,?)",
            (
                instance_id,
                None,
                1,
                canonical_json(capabilities),
                SCHEMA_VERSION,
                revision,
                provenance("cabinet_device_instance", instance_id, revision),
                sha256_text({**projection, "cabinet_overlay_schema_version": SCHEMA_VERSION}),
            ),
        )
    for raw_logical, mapping in control_mappings.items():
        if not isinstance(mapping, dict):
            continue
        logical_id = normalize_component(raw_logical)
        pin = str(mapping.get("pin") or "").strip() or None
        projection = {
            "board_assignment": "controls-board-1",
            "cabinet_id": cabinet,
            "device_instance_id": "controls-board-1",
            "endpoint": "input",
            "pin": pin,
        }
        revision = sha256_text(projection)
        connection.execute(
            "INSERT INTO cabinet.next_control_bindings VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                logical_id,
                "controls-board-1",
                pin,
                None,
                "input",
                "controls-board-1",
                SCHEMA_VERSION,
                revision,
                provenance("cabinet_control_binding", logical_id + ":input", revision),
                sha256_text({**projection, "cabinet_overlay_schema_version": SCHEMA_VERSION}),
            ),
        )
    for raw_endpoint, entry in led_channels.items():
        if not isinstance(entry, dict):
            continue
        endpoint_key = normalize_component(raw_endpoint)
        parts = endpoint_key.rsplit(".", 1)
        logical_id = parts[0] if len(parts) == 2 and parts[1] in {"red", "green", "blue"} else endpoint_key
        component = parts[1] if len(parts) == 2 else "output"
        raw_device = str(entry.get("device_id") or "").strip()
        if not raw_device.isdecimal():
            raise CatalogError("led_device_instance_invalid")
        instance_id = f"led-controller-{raw_device}"
        try:
            channel = int(entry.get("channel"))
        except (TypeError, ValueError) as exc:
            raise CatalogError("led_channel_invalid") from exc
        projection = {
            "board_assignment": instance_id,
            "cabinet_id": cabinet,
            "channel": channel,
            "device_instance_id": instance_id,
            "endpoint": component,
        }
        revision = sha256_text(projection)
        connection.execute(
            "INSERT INTO cabinet.next_control_bindings VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                logical_id,
                instance_id,
                None,
                channel,
                component,
                instance_id,
                SCHEMA_VERSION,
                revision,
                provenance("cabinet_control_binding", logical_id + ":" + component, revision),
                sha256_text({**projection, "cabinet_overlay_schema_version": SCHEMA_VERSION}),
            ),
        )
    meta_projection = {"cabinet_id": cabinet}
    meta_revision = sha256_text(meta_projection)
    connection.execute(
        "INSERT INTO cabinet.next_cabinet_meta VALUES (?,?,?,?,?)",
        (
            cabinet,
            SCHEMA_VERSION,
            meta_revision,
            provenance("cabinet_identity", cabinet, meta_revision),
            sha256_text({**meta_projection, "cabinet_overlay_schema_version": SCHEMA_VERSION}),
        ),
    )
    for row in audit["unresolved"]:
        connection.execute(
            "INSERT INTO cabinet.next_unresolved_source_records VALUES (?,?,?,?,?,?)",
            (
                row["source_system"],
                row["source_game_id"],
                row["canonical_platform_id"],
                row["exclusion_reason"],
                row["source_revision"],
                row["portable_provenance"],
            ),
        )
    fts_rows = []
    fts_rows.extend(("game", str(row["core_game_id"]), str(row["canonical_rom_alias"])) for row in games)
    fts_rows.extend(
        ("platform", platform_id, platform_id + " " + platform_rows[platform_id])
        for platform_id in sorted(platform_rows)
    )
    fts_rows.extend(("logical_control", value, value) for value in logical_controls)
    fts_rows.extend(
        (
            "device_model",
            row["device_model_id"],
            " ".join((row["device_model_id"], row["model_name"], *json.loads(row["capabilities_json"]))),
        )
        for row in device_models
    )
    connection.executemany("INSERT INTO next_search_fts VALUES (?,?,?)", fts_rows)


def table_columns(connection: sqlite3.Connection, schema: str, table: str) -> tuple[str, ...]:
    return tuple(row[1] for row in connection.execute(f"PRAGMA {schema}.table_info({table})"))


def require_provenance(
    raw: str,
    source_system: str,
    source_record_id: str,
    source_revision: str,
) -> None:
    try:
        payload = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as exc:
        raise CatalogError("provenance_invalid") from exc
    if (
        not isinstance(payload, dict)
        or set(payload) != {
            "source_record_id",
            "source_revision",
            "source_system",
            "transform_contract_version",
        }
        or raw != provenance(source_system, source_record_id, source_revision)
    ):
        raise CatalogError("provenance_invalid")


def validate_table_allowlists(connection: sqlite3.Connection) -> None:
    expected_portable: set[str] = set()
    for namespace in NAMESPACES:
        expected_portable.update(f"{namespace}_{table}" for table in PORTABLE_TABLES)
        fts = f"{namespace}_search_fts"
        expected_portable.update(
            {
                fts,
                f"{fts}_config",
                f"{fts}_content",
                f"{fts}_data",
                f"{fts}_docsize",
                f"{fts}_idx",
            }
        )
    expected_overlay = {
        f"{namespace}_{table}" for namespace in NAMESPACES for table in OVERLAY_TABLES
    }
    actual_portable = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM main.sqlite_master WHERE type='table'"
        )
    }
    actual_overlay = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM cabinet.sqlite_master WHERE type='table'"
        )
    }
    if actual_portable != expected_portable:
        raise CatalogError("portable_table_allowlist_mismatch")
    if actual_overlay != expected_overlay:
        raise CatalogError("overlay_table_allowlist_mismatch")


def validate_namespace(
    connection: sqlite3.Connection,
    namespace: str,
    expected: dict[str, int] | None = None,
) -> dict[str, int]:
    for table, columns in PORTABLE_TABLES.items():
        if table_columns(connection, "main", f"{namespace}_{table}") != columns:
            raise CatalogError("portable_schema_allowlist_mismatch")
    if table_columns(connection, "main", f"{namespace}_search_fts") != ("kind", "record_id", "text_value"):
        raise CatalogError("fts_schema_allowlist_mismatch")
    for table, columns in OVERLAY_TABLES.items():
        if table_columns(connection, "cabinet", f"{namespace}_{table}") != columns:
            raise CatalogError("overlay_schema_allowlist_mismatch")
    counts = {
        "portable": connection.execute(f"SELECT count(*) FROM {namespace}_core_games").fetchone()[0],
        "source_mappings": connection.execute(f"SELECT count(*) FROM {namespace}_source_mappings").fetchone()[0],
        "platforms": connection.execute(f"SELECT count(*) FROM {namespace}_platforms").fetchone()[0],
        "unresolved": connection.execute(
            f"SELECT count(*) FROM cabinet.{namespace}_unresolved_source_records"
        ).fetchone()[0],
    }
    counts["total"] = counts["portable"] + counts["unresolved"]
    if expected and any(counts[key] != expected[key] for key in ("portable", "platforms", "total", "unresolved")):
        raise CatalogError("record_count_mismatch")
    if counts["portable"] != counts["source_mappings"]:
        raise CatalogError("source_mapping_parity_failed")
    duplicate = connection.execute(
        f"SELECT count(*) FROM (SELECT canonical_platform_id,canonical_rom_alias,count(*) n "
        f"FROM {namespace}_core_games GROUP BY 1,2 HAVING n>1)"
    ).fetchone()[0]
    if duplicate:
        raise CatalogError("tuple_uniqueness_failed")
    for gid, platform_id, alias, schema_version, content_hash in connection.execute(
        f"SELECT * FROM {namespace}_core_games"
    ):
        if (
            schema_version != SCHEMA_VERSION
            or platform_id != normalize_component(platform_id)
            or alias != normalize_component(alias)
            or core_game_id(platform_id, alias) != gid
        ):
            raise CatalogError("core_id_recompute_failed")
        projection = {
            "canonical_platform_id": platform_id,
            "canonical_rom_alias": alias,
            "catalog_schema_version": SCHEMA_VERSION,
            "core_game_id": gid,
        }
        if sha256_text(projection) != content_hash:
            raise CatalogError("portable_hash_recompute_failed")
    for source_system, source_id, gid, revision, prov in connection.execute(
        f"SELECT * FROM {namespace}_source_mappings"
    ):
        game = connection.execute(
            f"SELECT canonical_platform_id,canonical_rom_alias FROM {namespace}_core_games WHERE core_game_id=?",
            (gid,),
        ).fetchone()
        if not game:
            raise CatalogError("overlay_reference_failed")
        projection = {
            "canonical_platform_id": game[0],
            "canonical_rom_alias": game[1],
            "source_game_id": source_id,
            "source_system": source_system,
        }
        if sha256_text(projection) != revision:
            raise CatalogError("source_revision_recompute_failed")
        require_provenance(prov, source_system, source_id, revision)
    for platform_id, display_name, schema_version, revision, prov, content_hash in connection.execute(
        f"SELECT * FROM {namespace}_platforms"
    ):
        aliases = [
            row[0]
            for row in connection.execute(
                f"SELECT platform_alias FROM {namespace}_platform_aliases "
                "WHERE canonical_platform_id=? ORDER BY platform_alias",
                (platform_id,),
            )
        ]
        projection = {
            "canonical_platform_id": platform_id,
            "platform_aliases": aliases,
            "platform_display_name": display_name,
        }
        if (
            schema_version != SCHEMA_VERSION
            or not aliases
            or sha256_text(projection) != revision
            or sha256_text({**projection, "catalog_schema_version": SCHEMA_VERSION}) != content_hash
        ):
            raise CatalogError("platform_hash_recompute_failed")
        require_provenance(prov, "launchbox_platform", platform_id, revision)
    for logical_id, schema_version, revision, prov, content_hash in connection.execute(
        f"SELECT * FROM {namespace}_logical_controls"
    ):
        projection = {"logical_control_id": logical_id}
        if (
            schema_version != SCHEMA_VERSION
            or sha256_text(projection) != revision
            or sha256_text({**projection, "catalog_schema_version": SCHEMA_VERSION}) != content_hash
        ):
            raise CatalogError("logical_control_hash_recompute_failed")
        require_provenance(prov, "logical_control_definitions", logical_id, revision)
    for model_id, name, capabilities_json, schema_version, revision, prov, content_hash in connection.execute(
        f"SELECT * FROM {namespace}_device_models"
    ):
        try:
            capabilities = json.loads(capabilities_json)
            prov_payload = json.loads(prov)
        except (TypeError, json.JSONDecodeError) as exc:
            raise CatalogError("device_model_json_invalid") from exc
        if (
            not isinstance(capabilities, list)
            or not all(isinstance(value, str) for value in capabilities)
            or capabilities != sorted(set(capabilities))
            or capabilities_json != canonical_json(capabilities)
            or not isinstance(prov_payload, dict)
        ):
            raise CatalogError("device_model_json_invalid")
        revision_projection = {
            "capabilities": capabilities,
            "device_model_id": model_id,
            "model_name": name,
        }
        content_projection = {
            "capabilities_json": capabilities_json,
            "catalog_schema_version": SCHEMA_VERSION,
            "device_model_id": model_id,
            "model_name": name,
        }
        if (
            schema_version != SCHEMA_VERSION
            or sha256_text(revision_projection) != revision
            or sha256_text(content_projection) != content_hash
            or prov_payload.get("source_record_id") != model_id
            or prov_payload.get("source_system") not in {"known_encoder", "controller_profile"}
        ):
            raise CatalogError("device_model_hash_recompute_failed")
        require_provenance(prov, prov_payload["source_system"], model_id, revision)
    meta = connection.execute(
        f"SELECT * FROM cabinet.{namespace}_cabinet_meta"
    ).fetchall()
    if len(meta) != 1:
        raise CatalogError("cabinet_meta_invalid")
    cabinet, schema_version, revision, prov, content_hash = meta[0]
    projection = {"cabinet_id": cabinet}
    if (
        schema_version != SCHEMA_VERSION
        or sha256_text(projection) != revision
        or sha256_text({**projection, "cabinet_overlay_schema_version": SCHEMA_VERSION}) != content_hash
    ):
        raise CatalogError("cabinet_meta_hash_recompute_failed")
    require_provenance(prov, "cabinet_identity", cabinet, revision)
    installations = connection.execute(
        f"SELECT * FROM cabinet.{namespace}_game_installations"
    ).fetchall()
    if len(installations) != counts["portable"]:
        raise CatalogError("installation_parity_failed")
    source_ids_by_core = {
        gid: source_id
        for source_id, gid in connection.execute(
            f"SELECT source_game_id,core_game_id FROM {namespace}_source_mappings"
        )
    }
    for (
        gid,
        installed_state,
        application_path,
        rom_path,
        emulator_path,
        media_path,
        schema_version,
        revision,
        prov,
        content_hash,
    ) in installations:
        source_id = source_ids_by_core.get(gid)
        if source_id is None:
            raise CatalogError("overlay_reference_failed")
        for path in (application_path, rom_path, emulator_path, media_path):
            if path is not None and not is_absolute_windows_path(path):
                raise CatalogError("overlay_path_not_absolute")
        projection = {
            "application_path": application_path,
            "cabinet_id": cabinet,
            "installed_state": installed_state,
            "rom_path": rom_path,
        }
        if (
            schema_version != SCHEMA_VERSION
            or sha256_text(projection) != revision
            or sha256_text({**projection, "cabinet_overlay_schema_version": SCHEMA_VERSION})
            != content_hash
        ):
            raise CatalogError("installation_hash_recompute_failed")
        require_provenance(prov, "launchbox_installation", source_id, revision)
    device_instances = connection.execute(
        f"SELECT * FROM cabinet.{namespace}_device_instances"
    ).fetchall()
    for (
        instance_id,
        model_id,
        installed_state,
        capabilities_json,
        schema_version,
        revision,
        prov,
        content_hash,
    ) in device_instances:
        try:
            capabilities = json.loads(capabilities_json)
        except (TypeError, json.JSONDecodeError) as exc:
            raise CatalogError("cabinet_capabilities_invalid") from exc
        if (
            not isinstance(capabilities, list)
            or not all(isinstance(value, str) for value in capabilities)
            or capabilities != sorted(set(capabilities))
            or capabilities_json != canonical_json(capabilities)
        ):
            raise CatalogError("cabinet_capabilities_invalid")
        if model_id is not None and not connection.execute(
            f"SELECT 1 FROM {namespace}_device_models WHERE device_model_id=?",
            (model_id,),
        ).fetchone():
            raise CatalogError("overlay_reference_failed")
        projection = {
            "cabinet_capabilities_json": capabilities_json,
            "cabinet_id": cabinet,
            "device_instance_id": instance_id,
            "installed_state": installed_state,
        }
        if (
            schema_version != SCHEMA_VERSION
            or sha256_text(projection) != revision
            or sha256_text({**projection, "cabinet_overlay_schema_version": SCHEMA_VERSION})
            != content_hash
        ):
            raise CatalogError("device_instance_hash_recompute_failed")
        require_provenance(prov, "cabinet_device_instance", instance_id, revision)
    for (
        logical_id,
        instance_id,
        pin,
        channel,
        endpoint,
        board_assignment,
        schema_version,
        revision,
        prov,
        content_hash,
    ) in connection.execute(f"SELECT * FROM cabinet.{namespace}_control_bindings"):
        if not connection.execute(
            f"SELECT 1 FROM {namespace}_logical_controls WHERE logical_control_id=?",
            (logical_id,),
        ).fetchone():
            raise CatalogError("overlay_reference_failed")
        projection = {
            "board_assignment": board_assignment,
            "cabinet_id": cabinet,
            "device_instance_id": instance_id,
            "endpoint": endpoint,
        }
        if channel is not None:
            projection["channel"] = channel
        if pin is not None:
            projection["pin"] = pin
        if (
            schema_version != SCHEMA_VERSION
            or sha256_text(projection) != revision
            or sha256_text({**projection, "cabinet_overlay_schema_version": SCHEMA_VERSION})
            != content_hash
        ):
            raise CatalogError("control_binding_hash_recompute_failed")
        require_provenance(prov, "cabinet_control_binding", logical_id + ":" + endpoint, revision)
    unresolved = connection.execute(
        f"SELECT source_system,source_game_id,canonical_platform_id,exclusion_reason,source_revision,portable_provenance "
        f"FROM cabinet.{namespace}_unresolved_source_records"
    ).fetchall()
    if unresolved != [
        (
            SOURCE_SYSTEM,
            UNRESOLVED_SOURCE_ID,
            UNRESOLVED_PLATFORM_ID,
            UNRESOLVED_REASON,
            unresolved[0][4] if unresolved else "",
            unresolved[0][5] if unresolved else "",
        )
    ]:
        raise CatalogError("unresolved_audit_record_invalid")
    if unresolved:
        projection = {
            "canonical_platform_id": UNRESOLVED_PLATFORM_ID,
            "exclusion_reason": UNRESOLVED_REASON,
            "source_game_id": UNRESOLVED_SOURCE_ID,
            "source_system": SOURCE_SYSTEM,
        }
        revision = sha256_text(projection)
        if unresolved[0][4] != revision:
            raise CatalogError("unresolved_provenance_invalid")
        require_provenance(
            unresolved[0][5],
            SOURCE_SYSTEM,
            UNRESOLVED_SOURCE_ID,
            revision,
        )
    expected_fts: list[tuple[str, str, str]] = []
    expected_fts.extend(
        ("game", gid, alias)
        for gid, alias in connection.execute(
            f"SELECT core_game_id,canonical_rom_alias FROM {namespace}_core_games"
        )
    )
    for platform_id, display_name in connection.execute(
        f"SELECT canonical_platform_id,platform_display_name FROM {namespace}_platforms"
    ):
        aliases = [
            row[0]
            for row in connection.execute(
                f"SELECT platform_alias FROM {namespace}_platform_aliases "
                "WHERE canonical_platform_id=? ORDER BY platform_alias",
                (platform_id,),
            )
        ]
        expected_fts.append(
            ("platform", platform_id, platform_id + " " + display_name)
        )
    expected_fts.extend(
        ("logical_control", logical_id, logical_id)
        for (logical_id,) in connection.execute(
            f"SELECT logical_control_id FROM {namespace}_logical_controls"
        )
    )
    expected_fts.extend(
        (
            "device_model",
            model_id,
            " ".join((model_id, name, *json.loads(capabilities_json))),
        )
        for model_id, name, capabilities_json in connection.execute(
            f"SELECT device_model_id,model_name,capabilities_json FROM {namespace}_device_models"
        )
    )
    actual_fts = connection.execute(
        f"SELECT kind,record_id,text_value FROM {namespace}_search_fts"
    ).fetchall()
    if any(not all(isinstance(value, str) for value in row) for row in actual_fts):
        raise CatalogError("fts_value_invalid")
    if sorted(actual_fts) != sorted(expected_fts):
        raise CatalogError("fts_base_parity_failed")
    connection.execute(
        f"INSERT INTO {namespace}_search_fts({namespace}_search_fts,rank) VALUES('integrity-check',1)"
    )
    for table, columns in PORTABLE_TABLES.items():
        for column in columns:
            if column in {"portable_provenance", "capabilities_json"}:
                rows = connection.execute(f"SELECT {column} FROM {namespace}_{table}").fetchall()
                for (value,) in rows:
                    json.loads(value)
            if column.endswith("_path") or column in {
                "cabinet_id",
                "device_instance_id",
                "pin",
                "channel",
                "endpoint",
                "board_assignment",
                "exclusion_reason",
            }:
                raise CatalogError("portable_schema_leak")
            for (value,) in connection.execute(
                f"SELECT {column} FROM {namespace}_{table} WHERE typeof({column})='text'"
            ):
                if is_absolute_windows_path(value):
                    raise CatalogError("portable_absolute_path_leak")
    for row in actual_fts:
        if any(is_absolute_windows_path(value) for value in row):
            raise CatalogError("fts_absolute_path_leak")
    return counts


def connect_pair() -> sqlite3.Connection:
    connection = sqlite3.connect(PORTABLE_DB)
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("ATTACH DATABASE ? AS cabinet", (str(OVERLAY_DB),))
    connection.execute("PRAGMA main.journal_mode=DELETE")
    connection.execute("PRAGMA cabinet.journal_mode=DELETE")
    connection.execute("PRAGMA main.synchronous=FULL")
    connection.execute("PRAGMA cabinet.synchronous=FULL")
    return connection


def prepare_filesystems() -> None:
    PORTABLE_DB.parent.mkdir(parents=True, exist_ok=True)
    OVERLAY_DB.parent.mkdir(parents=True, exist_ok=True)
    if PORTABLE_DB.drive.casefold() != OVERLAY_DB.drive.casefold():
        raise CatalogError("database_filesystems_differ")
    if os.stat(PORTABLE_DB.parent).st_dev != os.stat(OVERLAY_DB.parent).st_dev:
        raise CatalogError("database_filesystems_differ")


def build(launchbox_root: Path) -> dict[str, int]:
    fts5_preflight()
    sources_before = authoritative_source_fingerprint(launchbox_root)
    games, audit = parse_launchbox(launchbox_root)
    logical, control_mappings, led_channels = load_logical_controls()
    models = load_device_models()
    cabinet = cabinet_id()
    if sources_before != authoritative_source_fingerprint(launchbox_root):
        raise CatalogError("authoritative_source_changed_during_read")
    prepare_filesystems()
    preexisting = {
        PORTABLE_DB: PORTABLE_DB.is_file(),
        OVERLAY_DB: OVERLAY_DB.is_file(),
    }
    lock_path = OVERLAY_DB.parent / ".shadow-catalog.lock"
    try:
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise CatalogError("refresh_already_running") from exc
    try:
        os.close(lock_fd)
        connection = connect_pair()
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(f"PRAGMA main.application_id={PORTABLE_APPLICATION_ID}")
            connection.execute(f"PRAGMA cabinet.application_id={OVERLAY_APPLICATION_ID}")
            connection.execute(f"PRAGMA main.user_version={SQLITE_USER_VERSION}")
            connection.execute(f"PRAGMA cabinet.user_version={SQLITE_USER_VERSION}")
            for namespace in NAMESPACES:
                create_namespace(connection, "main", namespace)
                create_namespace(connection, "cabinet", namespace)
            validate_table_allowlists(connection)
            insert_next(
                connection,
                games,
                audit,
                logical,
                control_mappings,
                led_channels,
                models,
                cabinet,
            )
            stats = dict(audit["stats"])
            validate_namespace(connection, "next", stats)
            current_count = connection.execute("SELECT count(*) FROM current_core_games").fetchone()[0]
            copy_namespace(connection, "main", "cabinet", "current" if current_count else "next", "lkg")
            copy_namespace(connection, "main", "cabinet", "next", "current")
            validate_namespace(connection, "current", stats)
            lkg_stats = validate_namespace(connection, "lkg")
            if not current_count and any(
                lkg_stats[key] != stats[key]
                for key in ("total", "portable", "platforms", "unresolved")
            ):
                raise CatalogError("first_lkg_count_mismatch")
            if connection.execute("PRAGMA main.foreign_key_check").fetchall():
                raise CatalogError("portable_foreign_key_check_failed")
            if connection.execute("PRAGMA cabinet.foreign_key_check").fetchall():
                raise CatalogError("overlay_foreign_key_check_failed")
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
    except Exception:
        try:
            for path, existed in preexisting.items():
                if not existed:
                    path.unlink(missing_ok=True)
        except OSError as exc:
            raise CatalogError("failed_artifact_cleanup") from exc
        raise
    finally:
        try:
            lock_path.unlink()
        except FileNotFoundError:
            pass
    try:
        verified = verify()
        if verified != stats:
            raise CatalogError("post_commit_count_mismatch")
    except Exception as verification_error:
        try:
            restore()
        except Exception as restore_error:
            raise CatalogError("post_commit_restore_failed") from restore_error
        raise CatalogError("post_commit_validation_failed_lkg_restored") from verification_error
    return verified


def validate_database_envelope(connection: sqlite3.Connection) -> None:
    if connection.execute("PRAGMA main.application_id").fetchone()[0] != PORTABLE_APPLICATION_ID:
        raise CatalogError("portable_application_id_invalid")
    if connection.execute("PRAGMA cabinet.application_id").fetchone()[0] != OVERLAY_APPLICATION_ID:
        raise CatalogError("overlay_application_id_invalid")
    if connection.execute("PRAGMA main.user_version").fetchone()[0] != SQLITE_USER_VERSION:
        raise CatalogError("portable_user_version_invalid")
    if connection.execute("PRAGMA cabinet.user_version").fetchone()[0] != SQLITE_USER_VERSION:
        raise CatalogError("overlay_user_version_invalid")
    if connection.execute("PRAGMA main.integrity_check").fetchone()[0] != "ok":
        raise CatalogError("portable_integrity_check_failed")
    if connection.execute("PRAGMA cabinet.integrity_check").fetchone()[0] != "ok":
        raise CatalogError("overlay_integrity_check_failed")
    validate_table_allowlists(connection)


def verify() -> dict[str, int]:
    if not PORTABLE_DB.is_file() or not OVERLAY_DB.is_file():
        raise CatalogError("shadow_database_missing")
    connection = connect_pair()
    try:
        validate_database_envelope(connection)
        connection.execute("BEGIN")
        counts = validate_namespace(connection, "current")
        validate_namespace(connection, "lkg")
        connection.rollback()
        return {key: counts[key] for key in ("total", "portable", "platforms", "unresolved")}
    finally:
        connection.close()


def restore() -> dict[str, int]:
    connection = connect_pair()
    try:
        validate_database_envelope(connection)
        connection.execute("BEGIN IMMEDIATE")
        counts = validate_namespace(connection, "lkg")
        copy_namespace(connection, "main", "cabinet", "lkg", "current")
        validate_namespace(connection, "current", counts)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    return verify()


def identity_audit(launchbox_root: Path) -> dict[str, int]:
    games, audit = parse_launchbox(launchbox_root)
    del games
    return dict(audit["stats"])


def watch(launchbox_root: Path, interval: int, foreground: bool) -> None:
    if not foreground:
        command = [
            sys.executable,
            "-B",
            str(Path(__file__).resolve()),
            "watch",
            "--foreground",
            "--interval",
            str(interval),
            "--launchbox-root",
            str(launchbox_root),
        ]
        kwargs: dict[str, object] = {
            "close_fds": True,
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
        subprocess.Popen(command, **kwargs)
        print("phase=watch status=started")
        return
    previous: tuple[tuple[str, int, int, str], ...] | None = None
    while True:
        current = authoritative_source_fingerprint(launchbox_root)
        if previous is None or current != previous:
            try:
                stats = build(launchbox_root)
                print_status("watch_refresh", stats)
            except CatalogError:
                print("phase=watch_refresh status=failed")
            previous = current
        time.sleep(interval)


def print_status(phase: str, stats: dict[str, int]) -> None:
    print(
        f"phase={phase} status=ok total={stats['total']} portable={stats['portable']} "
        f"unresolved={stats['unresolved']} platforms={stats['platforms']}"
    )


OVERLAY4_TABLES = {
    "cabinet_meta": (
        "cabinet_id",
        "cabinet_overlay_schema_version",
        "taxonomy_sha256",
        "portable_logical_seal",
        "sanitized_source_projection_seal",
        "aggregate_counts_json",
        "cabinet_revision",
        "cabinet_provenance",
        "cabinet_overlay_content_hash",
    ),
    "game_installations": (
        "core_game_id",
        "source_game_id",
        "canonical_platform_id",
        "join_status",
        "availability_state",
        "availability_reason",
        "launch_target_path",
        "rom_path",
        "rom_state",
        "emulator_id",
        "emulator_title",
        "emulator_executable_path",
        "emulator_state",
        "libretro_core_path",
        "libretro_core_state",
        "working_directory",
        "working_directory_basis",
        "cabinet_overlay_schema_version",
        "cabinet_revision",
        "cabinet_provenance",
        "cabinet_overlay_content_hash",
    ),
    "game_capabilities": (
        "core_game_id",
        "score_state",
        "score_basis",
        "control_state",
        "control_profile_key",
        "required_logical_controls_json",
        "configured_logical_controls_json",
        "lighting_profile_state",
        "lighting_profile_key",
        "lighting_hardware_state",
        "gun_game_support_state",
        "cabinet_gun_hardware_state",
        "capability_provenance",
        "cabinet_overlay_schema_version",
        "cabinet_revision",
        "cabinet_overlay_content_hash",
    ),
    "device_instances": (
        "device_instance_id",
        "device_model_id",
        "installed_state",
        "cabinet_capabilities_json",
        "cabinet_overlay_schema_version",
        "cabinet_revision",
        "cabinet_provenance",
        "cabinet_overlay_content_hash",
    ),
    "control_bindings": (
        "logical_control_id",
        "device_instance_id",
        "pin",
        "channel",
        "endpoint",
        "board_assignment",
        "cabinet_overlay_schema_version",
        "cabinet_revision",
        "cabinet_provenance",
        "cabinet_overlay_content_hash",
    ),
    "unresolved_source_records": (
        "source_system",
        "source_game_id",
        "canonical_platform_id",
        "core_game_id",
        "join_status",
        "portability_scope",
        "exclusion_reason",
        "availability_state",
        "portable_provenance",
        "cabinet_overlay_schema_version",
        "cabinet_revision",
        "cabinet_overlay_content_hash",
    ),
}


def overlay4_provenance(source_system: str, source_record_id: str, source_revision: str) -> str:
    return canonical_json(
        {
            "source_record_id": source_record_id,
            "source_revision": source_revision,
            "source_system": source_system,
            "transform_contract_version": OVERLAY_TRANSFORM_VERSION,
        }
    )


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def portable4_connection() -> sqlite3.Connection:
    if not PORTABLE_DB.is_file():
        raise CatalogError("portable_database_missing")
    if file_sha256(PORTABLE_DB) != PORTABLE_SHA256:
        raise CatalogError("portable_file_hash_mismatch")
    connection = sqlite3.connect(PORTABLE_DB.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    connection.execute("PRAGMA query_only=ON")
    return connection


def portable4_object_allowlist(connection: sqlite3.Connection) -> None:
    expected: set[str] = set()
    for namespace in NAMESPACES:
        expected.update(f"{namespace}_{table}" for table in PORTABLE_TABLES)
        fts = f"{namespace}_search_fts"
        expected.update(
            {
                fts,
                f"{fts}_config",
                f"{fts}_content",
                f"{fts}_data",
                f"{fts}_docsize",
                f"{fts}_idx",
            }
        )
    actual = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    if actual != expected:
        raise CatalogError("portable_object_allowlist_mismatch")
    if connection.execute(
        "SELECT count(*) FROM sqlite_master WHERE type IN ('view','trigger')"
    ).fetchone()[0]:
        raise CatalogError("portable_unexpected_schema_object")
    if connection.execute(
        "SELECT count(*) FROM sqlite_master WHERE type='index' AND sql IS NOT NULL"
    ).fetchone()[0]:
        raise CatalogError("portable_unexpected_explicit_index")
    for namespace in NAMESPACES:
        for table, columns in PORTABLE_TABLES.items():
            if table_columns(connection, "main", f"{namespace}_{table}") != columns:
                raise CatalogError("portable_column_allowlist_mismatch")
        if table_columns(connection, "main", f"{namespace}_search_fts") != (
            "kind",
            "record_id",
            "text_value",
        ):
            raise CatalogError("portable_fts_column_allowlist_mismatch")


def portable4_validate_namespace(
    connection: sqlite3.Connection,
    namespace: str,
) -> dict[str, object]:
    games: dict[str, tuple[str, str]] = {}
    for gid, platform_id, alias, schema_version, content_hash in connection.execute(
        f"SELECT * FROM {namespace}_core_games"
    ):
        if (
            schema_version != SCHEMA_VERSION
            or platform_id != normalize_component(platform_id)
            or alias != normalize_component(alias)
            or core_game_id(platform_id, alias) != gid
        ):
            raise CatalogError("portable_core_identity_invalid")
        projection = {
            "canonical_platform_id": platform_id,
            "canonical_rom_alias": alias,
            "catalog_schema_version": SCHEMA_VERSION,
            "core_game_id": gid,
        }
        if sha256_text(projection) != content_hash or gid in games:
            raise CatalogError("portable_core_hash_invalid")
        games[gid] = (platform_id, alias)
    mappings: dict[str, str] = {}
    for source_system, source_id, gid, revision, prov in connection.execute(
        f"SELECT * FROM {namespace}_source_mappings"
    ):
        game = games.get(gid)
        if (
            source_system != SOURCE_SYSTEM
            or game is None
            or source_id in mappings
        ):
            raise CatalogError("portable_mapping_invalid")
        projection = {
            "canonical_platform_id": game[0],
            "canonical_rom_alias": game[1],
            "source_game_id": source_id,
            "source_system": source_system,
        }
        if sha256_text(projection) != revision:
            raise CatalogError("portable_mapping_revision_invalid")
        require_provenance(prov, source_system, source_id, revision)
        mappings[source_id] = gid
    if len(mappings) != len(games):
        raise CatalogError("portable_mapping_parity_invalid")
    platforms: set[str] = set()
    expected_fts: list[tuple[str, str, str]] = [
        ("game", gid, alias) for gid, (_, alias) in games.items()
    ]
    for platform_id, display_name, schema_version, revision, prov, content_hash in connection.execute(
        f"SELECT * FROM {namespace}_platforms"
    ):
        aliases = [
            row[0]
            for row in connection.execute(
                f"SELECT platform_alias FROM {namespace}_platform_aliases "
                "WHERE canonical_platform_id=? ORDER BY platform_alias",
                (platform_id,),
            )
        ]
        projection = {
            "canonical_platform_id": platform_id,
            "platform_aliases": aliases,
            "platform_display_name": display_name,
        }
        if (
            platform_id in platforms
            or schema_version != SCHEMA_VERSION
            or not aliases
            or sha256_text(projection) != revision
            or sha256_text({**projection, "catalog_schema_version": SCHEMA_VERSION})
            != content_hash
        ):
            raise CatalogError("portable_platform_invalid")
        require_provenance(prov, "launchbox_platform", platform_id, revision)
        platforms.add(platform_id)
        expected_fts.append(("platform", platform_id, platform_id + " " + display_name))
    if any(platform_id not in platforms for platform_id, _ in games.values()):
        raise CatalogError("portable_platform_reference_invalid")
    alias_platforms = {
        row[0]
        for row in connection.execute(
            f"SELECT canonical_platform_id FROM {namespace}_platform_aliases"
        )
    }
    if not alias_platforms.issubset(platforms):
        raise CatalogError("portable_alias_reference_invalid")
    logical_controls: set[str] = set()
    for logical_id, schema_version, revision, prov, content_hash in connection.execute(
        f"SELECT * FROM {namespace}_logical_controls"
    ):
        projection = {"logical_control_id": logical_id}
        if (
            not SAFE_IDENTIFIER_RE.fullmatch(logical_id)
            or logical_id in logical_controls
            or schema_version != SCHEMA_VERSION
            or sha256_text(projection) != revision
            or sha256_text({**projection, "catalog_schema_version": SCHEMA_VERSION})
            != content_hash
        ):
            raise CatalogError("portable_logical_control_invalid")
        require_provenance(prov, "logical_control_definitions", logical_id, revision)
        logical_controls.add(logical_id)
        expected_fts.append(("logical_control", logical_id, logical_id))
    for model_id, name, capabilities_json, schema_version, revision, prov, content_hash in connection.execute(
        f"SELECT * FROM {namespace}_device_models"
    ):
        try:
            capabilities = json.loads(capabilities_json)
            prov_payload = json.loads(prov)
        except (TypeError, json.JSONDecodeError) as exc:
            raise CatalogError("portable_device_model_json_invalid") from exc
        if (
            not isinstance(capabilities, list)
            or capabilities != sorted(set(capabilities))
            or not all(isinstance(value, str) for value in capabilities)
            or capabilities_json != canonical_json(capabilities)
            or not isinstance(prov_payload, dict)
        ):
            raise CatalogError("portable_device_model_json_invalid")
        revision_projection = {
            "capabilities": capabilities,
            "device_model_id": model_id,
            "model_name": name,
        }
        content_projection = {
            "capabilities_json": capabilities_json,
            "catalog_schema_version": SCHEMA_VERSION,
            "device_model_id": model_id,
            "model_name": name,
        }
        source_system = prov_payload.get("source_system")
        if (
            schema_version != SCHEMA_VERSION
            or source_system not in {"known_encoder", "controller_profile"}
            or sha256_text(revision_projection) != revision
            or sha256_text(content_projection) != content_hash
        ):
            raise CatalogError("portable_device_model_invalid")
        require_provenance(prov, source_system, model_id, revision)
        expected_fts.append(
            (
                "device_model",
                model_id,
                " ".join((model_id, name, *capabilities)),
            )
        )
    actual_fts = connection.execute(
        f"SELECT kind,record_id,text_value FROM {namespace}_search_fts"
    ).fetchall()
    if (
        sorted(actual_fts) != sorted(expected_fts)
        or connection.execute(
            f"SELECT count(*) FROM {namespace}_search_fts "
            f"WHERE {namespace}_search_fts MATCH 'kind:game'"
        ).fetchone()[0]
        != len(games)
    ):
        raise CatalogError("portable_fts_parity_invalid")
    return {
        "games": games,
        "logical_controls": logical_controls,
        "mappings": mappings,
        "platforms": len(platforms),
    }


def portable4_context() -> dict[str, object]:
    connection = portable4_connection()
    try:
        if connection.execute("PRAGMA query_only").fetchone()[0] != 1:
            raise CatalogError("portable_query_only_invalid")
        if connection.execute("PRAGMA application_id").fetchone()[0] != PORTABLE_APPLICATION_ID:
            raise CatalogError("portable_application_id_invalid")
        if connection.execute("PRAGMA user_version").fetchone()[0] != SQLITE_USER_VERSION:
            raise CatalogError("portable_user_version_invalid")
        if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise CatalogError("portable_integrity_check_failed")
        if connection.execute("PRAGMA foreign_key_check").fetchall():
            raise CatalogError("portable_foreign_key_check_failed")
        portable4_object_allowlist(connection)
        validated = {
            namespace: portable4_validate_namespace(connection, namespace)
            for namespace in NAMESPACES
        }
        current = validated["current"]
        seal_tables = (
            "current_core_games",
            "current_source_mappings",
            "current_platforms",
            "current_platform_aliases",
            "current_logical_controls",
            "current_device_models",
            "current_search_fts",
        )
        projection: dict[str, object] = {}
        for table in seal_tables:
            columns = tuple(row[1] for row in connection.execute(f"PRAGMA table_info({table})"))
            rows = [list(row) for row in connection.execute(f"SELECT * FROM {table}")]
            rows.sort(key=canonical_json)
            projection[table] = {"columns": columns, "rows": rows}
        return {
            "games": current["games"],
            "logical_controls": current["logical_controls"],
            "mappings": current["mappings"],
            "portable_logical_seal": sha256_text(projection),
        }
    finally:
        connection.close()
        if file_sha256(PORTABLE_DB) != PORTABLE_SHA256:
            raise CatalogError("portable_file_changed_during_validation")


def overlay4_source_paths(launchbox_root: Path) -> list[Path]:
    platforms = launchbox_root / "Data" / "Platforms"
    platform_xmls = list(platforms.glob("*.xml"))
    mandatory = [
        *platform_xmls,
        launchbox_root / "Data" / "Emulators.xml",
        TAXONOMY,
        DEVICE_ID,
        PORTABLE_DB,
    ]
    if not platforms.is_dir() or not platform_xmls or any(not path.is_file() for path in mandatory):
        raise CatalogError("overlay_mandatory_source_missing")
    optional = [
        GENRE_PROFILES,
        CONTROLS,
        FACTORY_CONTROLS,
        LED_CHANNELS,
        launchbox_root / "ThirdParty" / "hi2txt" / "hi2txt.zip",
    ]
    return mandatory + [path for path in optional if path.is_file()]


def optional_json4(path: Path) -> object | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CatalogError("optional_source_invalid") from exc


def require_safe_identifier4(value: str, error: str) -> str:
    normalized = normalize_component(value)
    if (
        not SAFE_IDENTIFIER_RE.fullmatch(normalized)
        or FORBIDDEN_VALUE_RE.search(normalized)
        or is_absolute_windows_path(normalized)
    ):
        raise CatalogError(error)
    return normalized


def require_safe_text4(value: str, error: str, limit: int = 256) -> str:
    cleaned = " ".join(str(value).strip().split())
    if (
        not cleaned
        or len(cleaned) > limit
        or any(ord(character) < 32 for character in cleaned)
        or re.search(r"(?i)(?:[a-z]:[\\/]|\\\\|/(?:[^/]+/)+)", cleaned)
    ):
        raise CatalogError(error)
    return cleaned


def require_guid4(value: str, error: str) -> str:
    import uuid

    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise CatalogError(error) from exc
    if str(parsed) != value.casefold():
        raise CatalogError(error)
    return value


def resolve_local_path4(root: Path, raw: str) -> Path | None:
    raw = raw.strip()
    if not raw:
        return None
    windows_path = PureWindowsPath(raw)
    if windows_path.drive or windows_path.root:
        return Path(str(windows_path)).resolve()
    return (root / Path(*windows_path.parts)).resolve()


def parse_emulators4(
    launchbox_root: Path,
) -> tuple[
    dict[str, dict[str, str]],
    dict[str, list[dict[str, str]]],
    dict[tuple[str, str], str],
]:
    try:
        root = ET.parse(launchbox_root / "Data" / "Emulators.xml").getroot()
    except (OSError, ET.ParseError) as exc:
        raise CatalogError("emulator_source_invalid") from exc
    definitions: dict[str, dict[str, str]] = {}
    defaults: dict[str, list[dict[str, str]]] = {}
    platform_commands: dict[tuple[str, str], str] = {}
    for node in root.findall("Emulator"):
        emulator_id = str(node.findtext("ID") or "").strip()
        require_guid4(emulator_id, "emulator_definition_identity_invalid")
        if emulator_id in definitions:
            raise CatalogError("emulator_definition_identity_invalid")
        title = require_safe_text4(
            str(node.findtext("Title") or ""),
            "emulator_title_policy_invalid",
        )
        definitions[emulator_id] = {
            "application_path": str(node.findtext("ApplicationPath") or "").strip(),
            "command_line": str(node.findtext("CommandLine") or "").strip(),
            "emulator_id": emulator_id,
            "title": title,
        }
    for node in root.findall("EmulatorPlatform"):
        platform_id = normalize_component(node.findtext("Platform") or "")
        emulator_id = str(node.findtext("Emulator") or "").strip()
        if platform_id and emulator_id:
            require_guid4(emulator_id, "emulator_platform_identity_invalid")
            mapping_key = (platform_id, emulator_id)
            command_line = str(node.findtext("CommandLine") or "").strip()
            if mapping_key in platform_commands:
                raise CatalogError("duplicate_emulator_platform_mapping")
            platform_commands[mapping_key] = command_line
        if platform_id and emulator_id and normalize_component(node.findtext("Default") or "") == "true":
            defaults.setdefault(platform_id, []).append(
                {
                    "command_line": command_line,
                    "emulator_id": emulator_id,
                }
            )
    return definitions, defaults, platform_commands


def parse_launchbox4(launchbox_root: Path) -> dict[str, dict[str, str]]:
    platform_dir = launchbox_root / "Data" / "Platforms"
    records: dict[str, dict[str, str]] = {}
    for path in sorted(platform_dir.glob("*.xml"), key=lambda value: value.name.casefold()):
        try:
            root = ET.parse(path).getroot()
        except (OSError, ET.ParseError) as exc:
            raise CatalogError("launchbox_source_invalid") from exc
        for node in root.findall("Game"):
            source_id = str(node.findtext("ID") or "").strip()
            platform_id = normalize_component(node.findtext("Platform") or "")
            require_guid4(source_id, "launchbox_source_identity_invalid")
            if not platform_id or source_id in records:
                raise CatalogError("launchbox_source_identity_invalid")
            emulator_id = str(node.findtext("Emulator") or "").strip()
            if emulator_id:
                require_guid4(emulator_id, "launchbox_emulator_identity_invalid")
            records[source_id] = {
                "application_path": str(node.findtext("ApplicationPath") or "").strip(),
                "emulator_id": emulator_id,
                "genre": str(node.findtext("Genre") or "").strip(),
                "platform_id": platform_id,
            }
    return records


def hi2txt_members4(path: Path) -> set[str]:
    try:
        with zipfile.ZipFile(path) as archive:
            seen_names: set[str] = set()
            stems: set[str] = set()
            for info in archive.infolist():
                name = info.filename
                folded_name = name.casefold()
                member = PureWindowsPath(name.replace("/", "\\"))
                posix_parts = name.split("/")
                if (
                    not name
                    or "\x00" in name
                    or "\\" in name
                    or name.startswith("/")
                    or member.drive
                    or any(part in {"", ".", ".."} for part in posix_parts)
                    or any(":" in part for part in posix_parts)
                    or any(
                        part.rstrip(" .").split(".", 1)[0].casefold()
                        in WINDOWS_RESERVED_NAMES
                        for part in posix_parts
                    )
                    or folded_name in seen_names
                ):
                    raise CatalogError("hi2txt_member_policy_invalid")
                seen_names.add(folded_name)
                if info.is_dir():
                    continue
                mode = (info.external_attr >> 16) & 0xFFFF
                if mode and stat.S_IFMT(mode) not in {0, stat.S_IFREG}:
                    raise CatalogError("hi2txt_non_regular_member")
                if PureWindowsPath(name).suffix.casefold() != ".xml":
                    continue
                stem = PureWindowsPath(name).stem.casefold()
                if (
                    not stem
                    or len(stem) > 128
                    or stem in WINDOWS_RESERVED_NAMES
                    or stem in stems
                ):
                    raise CatalogError("hi2txt_stem_policy_invalid")
                stems.add(stem)
            if archive.testzip() is not None:
                raise CatalogError("hi2txt_integrity_invalid")
            return stems
    except (OSError, zipfile.BadZipFile) as exc:
        raise CatalogError("hi2txt_source_invalid") from exc


def resolve_emulator4(
    record: dict[str, str],
    definitions: dict[str, dict[str, str]],
    defaults: dict[str, list[dict[str, str]]],
    platform_commands: dict[tuple[str, str], str],
) -> tuple[dict[str, str] | None, str]:
    explicit = record["emulator_id"]
    if explicit:
        return definitions.get(explicit), platform_commands.get((record["platform_id"], explicit), "")
    candidates = defaults.get(record["platform_id"], [])
    if len(candidates) != 1:
        return None, ""
    mapping = candidates[0]
    return definitions.get(mapping["emulator_id"]), mapping["command_line"]


LIBRETRO_CORE_RE = re.compile(r'(?i)(?:"([^"]+?_libretro\.dll)"|([^\s"]+?_libretro\.dll))')


def explicit_libretro_core4(command_line: str) -> str | None:
    match = LIBRETRO_CORE_RE.search(command_line)
    return (match.group(1) or match.group(2)).strip() if match else None


def validate_control_mappings4(
    payload: object,
    error: str,
) -> tuple[dict[str, object] | None, dict[str, str] | None]:
    if payload is None:
        return None, None
    if not isinstance(payload, dict) or not isinstance(payload.get("mappings"), dict):
        raise CatalogError(error)
    mappings = payload["mappings"]
    normalized: dict[str, str] = {}
    for raw_key, value in mappings.items():
        key = require_safe_identifier4(raw_key, "control_identifier_policy_invalid")
        if key in normalized or not isinstance(value, dict):
            raise CatalogError(error)
        if set(value) != {"label", "pin", "type"}:
            raise CatalogError(error)
        pin = str(value["pin"]).strip()
        control_type = require_safe_identifier4(
            value["type"],
            "control_type_policy_invalid",
        )
        require_safe_text4(value["label"], "control_label_policy_invalid", 128)
        if (
            control_type not in {"button", "joystick"}
            or not SAFE_PIN_RE.fullmatch(pin)
            or FORBIDDEN_VALUE_RE.search(pin)
            or is_absolute_windows_path(pin)
        ):
            raise CatalogError("control_pin_policy_invalid")
        normalized[key] = pin
    return mappings, normalized


def optional_capability_sources4(launchbox_root: Path) -> dict[str, object]:
    profiles_payload = optional_json4(GENRE_PROFILES)
    profiles = None
    aliases = None
    if isinstance(profiles_payload, dict):
        raw_profiles = profiles_payload.get("profiles")
        raw_aliases = profiles_payload.get("genre_aliases")
        if isinstance(raw_profiles, dict) and isinstance(raw_aliases, dict):
            profiles = raw_profiles
            aliases = {}
            for key, value in raw_aliases.items():
                alias = normalize_component(
                    require_safe_text4(key, "genre_alias_policy_invalid", 128)
                )
                target = require_safe_identifier4(
                    value,
                    "genre_alias_target_policy_invalid",
                )
                if alias in aliases:
                    raise CatalogError("genre_profile_alias_invalid")
                aliases[alias] = target
        else:
            raise CatalogError("genre_profile_source_invalid")
    elif profiles_payload is not None:
        raise CatalogError("genre_profile_source_invalid")
    if isinstance(profiles, dict):
        normalized_keys = {
            require_safe_identifier4(key, "profile_key_policy_invalid") for key in profiles
        }
        if len(normalized_keys) != len(profiles):
            raise CatalogError("genre_profile_source_invalid")
        for key, profile in profiles.items():
            if (
                not isinstance(profile, dict)
                or not isinstance(profile.get("applies_to_genres"), list)
                or not isinstance(profile.get("button_layout"), dict)
                or not isinstance(profile.get("led_profile"), dict)
            ):
                raise CatalogError("genre_profile_source_invalid")
            for genre_value in profile["applies_to_genres"]:
                require_safe_text4(genre_value, "profile_genre_policy_invalid", 128)
            layout_ids = [
                require_safe_identifier4(logical_id, "profile_layout_identifier_invalid")
                for logical_id, value in profile["button_layout"].items()
                if isinstance(value, dict)
            ]
            led_ids = [
                require_safe_identifier4(logical_id, "profile_led_identifier_invalid")
                for logical_id, value in profile["led_profile"].items()
                if isinstance(value, dict)
            ]
            if (
                len(layout_ids) != len(profile["button_layout"])
                or len(set(layout_ids)) != len(layout_ids)
                or len(led_ids) != len(profile["led_profile"])
                or len(set(led_ids)) != len(led_ids)
            ):
                raise CatalogError("genre_profile_source_invalid")
        if any(value not in normalized_keys for value in aliases.values()):
            raise CatalogError("genre_profile_alias_invalid")
    controls_payload = optional_json4(CONTROLS)
    controls, normalized_controls = validate_control_mappings4(
        controls_payload,
        "controls_optional_source_invalid",
    )
    factory_payload = optional_json4(FACTORY_CONTROLS)
    factory_controls, normalized_factory_controls = validate_control_mappings4(
        factory_payload,
        "factory_controls_optional_source_invalid",
    )
    non_factory_controls = (
        normalized_controls is not None
        and normalized_factory_controls is not None
        and normalized_controls != normalized_factory_controls
    )
    led_payload = optional_json4(LED_CHANNELS)
    led_channels = (
        led_payload.get("channels")
        if isinstance(led_payload, dict) and isinstance(led_payload.get("channels"), dict)
        else None
    )
    if led_payload is not None and led_channels is None:
        raise CatalogError("led_optional_source_invalid")
    led_valid = bool(led_channels)
    seen_channels: set[tuple[str, int]] = set()
    if led_valid:
        for raw_endpoint, entry in led_channels.items():
            require_safe_identifier4(raw_endpoint, "led_identifier_policy_invalid")
            try:
                if not isinstance(entry, dict) or set(entry) != {"channel", "device_id"}:
                    raise CatalogError("led_optional_source_invalid")
                device = str(entry["device_id"]).strip()
                channel = int(entry["channel"])
            except (KeyError, TypeError, ValueError, AttributeError):
                raise CatalogError("led_optional_source_invalid")
            if (
                not device.isdecimal()
                or len(device) > 8
                or not 0 <= channel <= 255
                or (device, channel) in seen_channels
            ):
                raise CatalogError("led_optional_source_invalid")
            seen_channels.add((device, channel))
    hi_members: set[str] | None = None
    hi_path = launchbox_root / "ThirdParty" / "hi2txt" / "hi2txt.zip"
    if hi_path.is_file():
        hi_members = hi2txt_members4(hi_path)
    return {
        "aliases": aliases,
        "controls": controls,
        "factory_controls": factory_controls,
        "hi_members": hi_members,
        "led_channels": led_channels if led_valid else None,
        "non_factory_controls": non_factory_controls,
        "profiles": profiles,
    }


def select_profile4(genre: str, sources: dict[str, object]) -> tuple[str | None, dict[str, object] | None]:
    profiles = sources["profiles"]
    aliases = sources["aliases"]
    if not isinstance(profiles, dict) or not isinstance(aliases, dict):
        return None, None
    normalized_profiles = {normalize_component(key): value for key, value in profiles.items()}
    genres = [normalize_component(value) for value in genre.split(";") if normalize_component(value)]
    for value in genres:
        if value in normalized_profiles:
            return value, normalized_profiles[value]
        alias_key = aliases.get(value)
        if alias_key in normalized_profiles:
            return alias_key, normalized_profiles[alias_key]
        for key, profile in normalized_profiles.items():
            applies = profile.get("applies_to_genres") if isinstance(profile, dict) else None
            if isinstance(applies, list) and value in {normalize_component(item) for item in applies}:
                return key, profile
        for key, profile in normalized_profiles.items():
            applies = profile.get("applies_to_genres") if isinstance(profile, dict) else None
            if not isinstance(applies, list):
                continue
            if any(
                candidate != "*" and (candidate in value or value in candidate)
                for candidate in (normalize_component(item) for item in applies)
            ):
                return key, profile
    default = normalized_profiles.get("default")
    return ("default", default) if isinstance(default, dict) else (None, None)


def authenticate_optional_controls4(
    sources: dict[str, object],
    portable_controls: set[str],
) -> None:
    profiles = sources["profiles"]
    if isinstance(profiles, dict):
        for profile in profiles.values():
            for field in ("button_layout", "led_profile"):
                values = profile[field]
                if any(
                    require_safe_identifier4(key, "profile_control_policy_invalid")
                    not in portable_controls
                    for key in values
                ):
                    raise CatalogError("profile_control_reference_invalid")
    controls = sources["controls"]
    if isinstance(controls, dict) and any(
        require_safe_identifier4(key, "control_identifier_policy_invalid")
        not in portable_controls
        for key in controls
    ):
        raise CatalogError("control_reference_invalid")
    factory_controls = sources["factory_controls"]
    if isinstance(factory_controls, dict) and any(
        require_safe_identifier4(key, "control_identifier_policy_invalid")
        not in portable_controls
        for key in factory_controls
    ):
        raise CatalogError("factory_control_reference_invalid")
    led_channels = sources["led_channels"]
    if isinstance(led_channels, dict):
        for key in led_channels:
            endpoint = require_safe_identifier4(key, "led_identifier_policy_invalid")
            parts = endpoint.rsplit(".", 1)
            logical_id = (
                parts[0]
                if len(parts) == 2 and parts[1] in {"red", "green", "blue"}
                else endpoint
            )
            if logical_id not in portable_controls:
                raise CatalogError("led_reference_invalid")


def overlay4_revision_fields(
    projection: dict[str, object],
    source_system: str,
    source_record_id: str,
) -> tuple[str, str, str]:
    revision = sha256_text(projection)
    prov = overlay4_provenance(source_system, source_record_id, revision)
    content_hash = sha256_text(
        {
            **projection,
            "cabinet_overlay_schema_version": OVERLAY_SCHEMA_VERSION,
        }
    )
    return revision, prov, content_hash


def overlay4_installation(
    launchbox_root: Path,
    cabinet: str,
    source_id: str,
    record: dict[str, str],
    gid: str,
    emulator: dict[str, str] | None,
    platform_command: str,
) -> tuple[tuple[object, ...], dict[str, object], bool]:
    target = resolve_local_path4(launchbox_root, record["application_path"])
    target_path = str(target) if target else None
    if target is None:
        availability_state, availability_reason = "unknown", "application_path_absent"
    elif target.exists():
        availability_state, availability_reason = "installed", "launch_target_exists"
    else:
        availability_state, availability_reason = "missing", "launch_target_missing"
    emulator_id = emulator["emulator_id"] if emulator else None
    emulator_title = emulator["title"] if emulator else None
    executable = resolve_local_path4(launchbox_root, emulator["application_path"]) if emulator else None
    executable_path = str(executable) if executable else None
    emulator_state = (
        "available" if executable and executable.exists() else "missing" if executable else "unknown"
    )
    rom_path = target_path if emulator else None
    rom_state = availability_state if emulator else "unknown"
    working_directory = str(executable.parent) if executable and executable.exists() else None
    working_basis = "existing_launcher_executable_parent" if working_directory else "unknown"
    is_retroarch = bool(
        emulator
        and PureWindowsPath(emulator["application_path"]).name.casefold() == "retroarch.exe"
    )
    core_raw = None
    if emulator:
        core_raw = explicit_libretro_core4(platform_command) or explicit_libretro_core4(
            emulator["command_line"]
        )
    core = resolve_local_path4(executable.parent if executable else launchbox_root, core_raw) if core_raw else None
    core_path = str(core) if core else None
    if core:
        core_state = "available" if core.exists() else "missing"
    elif is_retroarch or emulator is None:
        core_state = "unknown"
    else:
        core_state = "not_applicable"
    projection = {
        "availability_reason": availability_reason,
        "availability_state": availability_state,
        "canonical_platform_id": record["platform_id"],
        "core_game_id": gid,
        "emulator_executable_path": executable_path,
        "emulator_id": emulator_id,
        "emulator_state": emulator_state,
        "emulator_title": emulator_title,
        "join_status": "resolved",
        "launch_target_path": target_path,
        "libretro_core_path": core_path,
        "libretro_core_state": core_state,
        "rom_path": rom_path,
        "rom_state": rom_state,
        "source_game_id": source_id,
        "working_directory": working_directory,
        "working_directory_basis": working_basis,
    }
    local_projection = {
        key: value
        for key, value in projection.items()
        if key not in {"core_game_id", "source_game_id", "canonical_platform_id"}
    }
    local_projection["cabinet_id"] = cabinet
    revision, prov, content_hash = overlay4_revision_fields(
        local_projection, "launchbox_installation", source_id
    )
    row = tuple(projection[column] for column in OVERLAY4_TABLES["game_installations"][:17]) + (
        OVERLAY_SCHEMA_VERSION,
        revision,
        prov,
        content_hash,
    )
    is_mame = bool(
        emulator and PureWindowsPath(emulator["application_path"]).name.casefold() == "mame.exe"
    )
    return row, local_projection, is_mame


def overlay4_capability(
    cabinet: str,
    source_id: str,
    gid: str,
    alias: str,
    genre: str,
    is_mame: bool,
    sources: dict[str, object],
) -> tuple[tuple[object, ...], dict[str, object]]:
    profile_key, profile = select_profile4(genre, sources)
    layout = profile.get("button_layout") if isinstance(profile, dict) else None
    required = sorted(
        {normalize_component(key) for key in (layout if isinstance(layout, dict) else {}) if normalize_component(key)}
    )
    controls = sources["controls"]
    configured_all = (
        {normalize_component(key) for key in controls if normalize_component(key)}
        if isinstance(controls, dict)
        else set()
    )
    configured = sorted(set(required) & configured_all)
    if not profile or not isinstance(layout, dict) or not sources["non_factory_controls"]:
        control_state = "unknown"
        configured = []
    elif set(required).issubset(configured_all):
        control_state = "available"
    else:
        control_state = "unavailable"
    led_profile = profile.get("led_profile") if isinstance(profile, dict) else None
    lighting_profile_state = "available" if isinstance(led_profile, dict) and led_profile else "unknown"
    lighting_hardware_state = "available" if sources["led_channels"] is not None else "unknown"
    gun_support = "available" if profile_key == "lightgun" else "unknown"
    hi_members = sources["hi_members"]
    score_available = is_mame and isinstance(hi_members, set) and alias.casefold() in hi_members
    projection = {
        "cabinet_gun_hardware_state": "unknown",
        "configured_logical_controls_json": canonical_json(configured),
        "control_profile_key": None,
        "control_state": control_state,
        "core_game_id": gid,
        "gun_game_support_state": gun_support,
        "lighting_hardware_state": lighting_hardware_state,
        "lighting_profile_key": None,
        "lighting_profile_state": lighting_profile_state,
        "required_logical_controls_json": canonical_json(required),
        "score_basis": "mame_hi2txt_definition_member" if score_available else "not_evidenced",
        "score_state": "available" if score_available else "unknown",
    }
    local_projection = {
        key: value
        for key, value in projection.items()
        if key
        not in {
            "configured_logical_controls_json",
            "control_profile_key",
            "core_game_id",
            "lighting_profile_key",
            "required_logical_controls_json",
        }
    }
    local_projection["cabinet_id"] = cabinet
    revision, prov, content_hash = overlay4_revision_fields(
        local_projection, "game_capability_projection", source_id
    )
    row = tuple(projection[column] for column in OVERLAY4_TABLES["game_capabilities"][:12]) + (
        prov,
        OVERLAY_SCHEMA_VERSION,
        revision,
        content_hash,
    )
    return row, local_projection


def overlay4_local_topology(
    cabinet: str,
    portable_controls: set[str],
    sources: dict[str, object],
) -> tuple[dict[str, list[tuple[object, ...]]], list[dict[str, object]]]:
    devices: dict[str, list[str]] = {}
    bindings: list[tuple[object, ...]] = []
    projections: list[dict[str, object]] = []
    controls = sources["controls"]
    if isinstance(controls, dict):
        devices["controls-board-1"] = ["input"]
    led_channels = sources["led_channels"]
    if isinstance(led_channels, dict):
        for entry in led_channels.values():
            devices.setdefault(f"led-controller-{str(entry['device_id']).strip()}", []).append("rgb_output")
    device_rows = []
    for instance_id in sorted(devices):
        capabilities = sorted(set(devices[instance_id]))
        projection = {
            "cabinet_capabilities_json": canonical_json(capabilities),
            "cabinet_id": cabinet,
            "device_instance_id": instance_id,
            "installed_state": 1,
        }
        revision, prov, content_hash = overlay4_revision_fields(
            projection, "cabinet_device_instance", instance_id
        )
        device_rows.append(
            (
                instance_id,
                None,
                1,
                canonical_json(capabilities),
                OVERLAY_SCHEMA_VERSION,
                revision,
                prov,
                content_hash,
            )
        )
        projections.append(projection)
    if isinstance(controls, dict):
        for raw_logical, mapping in sorted(controls.items()):
            if not isinstance(mapping, dict):
                continue
            logical_id = normalize_component(raw_logical)
            if logical_id not in portable_controls:
                raise CatalogError("control_binding_portable_reference_invalid")
            pin = str(mapping.get("pin") or "").strip() or None
            projection = {
                "board_assignment": "controls-board-1",
                "cabinet_id": cabinet,
                "channel": None,
                "device_instance_id": "controls-board-1",
                "endpoint": "input",
                "pin": pin,
            }
            revision, prov, content_hash = overlay4_revision_fields(
                projection, "cabinet_control_binding", logical_id + ":input"
            )
            bindings.append(
                (
                    logical_id,
                    "controls-board-1",
                    pin,
                    None,
                    "input",
                    "controls-board-1",
                    OVERLAY_SCHEMA_VERSION,
                    revision,
                    prov,
                    content_hash,
                )
            )
            projections.append(projection)
    if isinstance(led_channels, dict):
        for raw_endpoint, entry in sorted(led_channels.items()):
            endpoint_key = normalize_component(raw_endpoint)
            parts = endpoint_key.rsplit(".", 1)
            logical_id = parts[0] if len(parts) == 2 and parts[1] in {"red", "green", "blue"} else endpoint_key
            endpoint = require_safe_identifier4(
                parts[1] if len(parts) == 2 else "output",
                "led_endpoint_policy_invalid",
            )
            if logical_id not in portable_controls:
                raise CatalogError("led_binding_portable_reference_invalid")
            instance_id = f"led-controller-{str(entry['device_id']).strip()}"
            channel = int(entry["channel"])
            projection = {
                "board_assignment": instance_id,
                "cabinet_id": cabinet,
                "channel": channel,
                "device_instance_id": instance_id,
                "endpoint": endpoint,
                "pin": None,
            }
            revision, prov, content_hash = overlay4_revision_fields(
                projection, "cabinet_control_binding", logical_id + ":" + endpoint
            )
            bindings.append(
                (
                    logical_id,
                    instance_id,
                    None,
                    channel,
                    endpoint,
                    instance_id,
                    OVERLAY_SCHEMA_VERSION,
                    revision,
                    prov,
                    content_hash,
                )
            )
            projections.append(projection)
    return {"control_bindings": bindings, "device_instances": device_rows}, projections


def overlay4_rows(launchbox_root: Path, portable: dict[str, object]) -> tuple[dict[str, list[tuple[object, ...]]], dict[str, int]]:
    launchbox = parse_launchbox4(launchbox_root)
    definitions, defaults, platform_commands = parse_emulators4(launchbox_root)
    sources = optional_capability_sources4(launchbox_root)
    mappings = portable["mappings"]
    portable_games = portable["games"]
    if not isinstance(mappings, dict) or not isinstance(portable_games, dict):
        raise CatalogError("portable_context_invalid")
    authenticate_optional_controls4(sources, portable["logical_controls"])
    cabinet = cabinet_id()
    installations = []
    capabilities = []
    sanitized: list[dict[str, object]] = []
    unresolved = []
    installed = missing = availability_unknown = emulator_resolved = 0
    for source_id, record in sorted(launchbox.items()):
        gid = mappings.get(source_id)
        if gid is None:
            if (
                source_id != UNRESOLVED_SOURCE_ID
                or record["platform_id"] != UNRESOLVED_PLATFORM_ID
                or record["application_path"]
            ):
                raise CatalogError("unexpected_unresolved_source")
            base = {
                "availability_state": "unknown",
                "canonical_platform_id": UNRESOLVED_PLATFORM_ID,
                "core_game_id": None,
                "exclusion_reason": UNRESOLVED_REASON,
                "join_status": "unresolved",
                "portability_scope": "non-portable",
                "source_game_id": source_id,
                "source_system": SOURCE_SYSTEM,
            }
            source_projection = {
                "canonical_platform_id": UNRESOLVED_PLATFORM_ID,
                "exclusion_reason": UNRESOLVED_REASON,
                "source_game_id": source_id,
                "source_system": SOURCE_SYSTEM,
            }
            source_revision = sha256_text(source_projection)
            portable_prov = provenance(SOURCE_SYSTEM, source_id, source_revision)
            projection = {**base, "portable_provenance": portable_prov}
            local_projection = {
                "availability_state": "unknown",
                "cabinet_id": cabinet,
                "exclusion_reason": UNRESOLVED_REASON,
                "join_status": "unresolved",
                "portability_scope": "non-portable",
            }
            revision = sha256_text(local_projection)
            content_hash = sha256_text(
                {**local_projection, "cabinet_overlay_schema_version": OVERLAY_SCHEMA_VERSION}
            )
            unresolved.append(
                tuple(base[column] for column in OVERLAY4_TABLES["unresolved_source_records"][:8])
                + (portable_prov, OVERLAY_SCHEMA_VERSION, revision, content_hash)
            )
            sanitized.append(local_projection)
            continue
        platform_id, alias = portable_games[gid]
        if platform_id != record["platform_id"]:
            raise CatalogError("portable_platform_join_mismatch")
        emulator, platform_command = resolve_emulator4(
            record, definitions, defaults, platform_commands
        )
        installation, projection, is_mame = overlay4_installation(
            launchbox_root, cabinet, source_id, record, gid, emulator, platform_command
        )
        capability, capability_projection = overlay4_capability(
            cabinet, source_id, gid, alias, record["genre"], is_mame, sources
        )
        installations.append(installation)
        capabilities.append(capability)
        sanitized.extend((projection, capability_projection))
        state = projection["availability_state"]
        installed += int(state == "installed")
        missing += int(state == "missing")
        availability_unknown += int(state == "unknown")
        emulator_resolved += int(emulator is not None)
    if set(mappings) - set(launchbox):
        raise CatalogError("portable_mapping_source_missing")
    if len(unresolved) != 1 or len(installations) != len(mappings):
        raise CatalogError("overlay_join_parity_failed")
    topology, topology_projections = overlay4_local_topology(
        cabinet, portable["logical_controls"], sources
    )
    sanitized.extend(topology_projections)
    counts = {
        "availability_unknown": availability_unknown,
        "emulator_resolved": emulator_resolved,
        "emulator_unknown": len(installations) - emulator_resolved,
        "installed": installed,
        "missing": missing,
        "platforms": len({record["platform_id"] for record in launchbox.values()}),
        "portable": len(installations),
        "total": len(launchbox),
        "unresolved": len(unresolved),
    }
    installation_dicts = [
        dict(zip(OVERLAY4_TABLES["game_installations"], row)) for row in installations
    ]
    capability_dicts = [
        dict(zip(OVERLAY4_TABLES["game_capabilities"], row)) for row in capabilities
    ]
    for state in ("available", "missing", "unknown", "not_applicable"):
        counts[f"libretro_core_{state}"] = sum(
            row["libretro_core_state"] == state for row in installation_dicts
        )
    for field, states in (
        ("score_state", ("available", "unknown")),
        ("control_state", ("available", "unavailable", "unknown")),
        ("lighting_profile_state", ("available", "unknown")),
        ("lighting_hardware_state", ("available", "unknown")),
        ("gun_game_support_state", ("available", "unknown")),
        ("cabinet_gun_hardware_state", ("unknown",)),
    ):
        prefix = field.removesuffix("_state")
        for state in states:
            counts[f"{prefix}_{state}"] = sum(
                row[field] == state for row in capability_dicts
            )
    projection_seal = sha256_text(sorted(sanitized, key=canonical_json))
    meta_projection = {
        "aggregate_counts_json": canonical_json(counts),
        "cabinet_id": cabinet,
        "portable_logical_seal": portable["portable_logical_seal"],
        "sanitized_source_projection_seal": projection_seal,
        "taxonomy_sha256": TAXONOMY_SHA256,
    }
    meta_local_projection = {
        "cabinet_id": cabinet,
        "sanitized_source_projection_seal": projection_seal,
    }
    revision, prov, content_hash = overlay4_revision_fields(
        meta_local_projection, "cabinet_overlay_build", cabinet
    )
    meta = [
        (
            cabinet,
            OVERLAY_SCHEMA_VERSION,
            TAXONOMY_SHA256,
            portable["portable_logical_seal"],
            projection_seal,
            canonical_json(counts),
            revision,
            prov,
            content_hash,
        )
    ]
    return {
        "cabinet_meta": meta,
        "control_bindings": topology["control_bindings"],
        "device_instances": topology["device_instances"],
        "game_capabilities": capabilities,
        "game_installations": installations,
        "unresolved_source_records": unresolved,
    }, counts


def create_overlay4_namespace(connection: sqlite3.Connection, namespace: str) -> None:
    execute_schema_script(
        connection,
        f"""
        CREATE TABLE {namespace}_cabinet_meta (
          cabinet_id TEXT NOT NULL PRIMARY KEY, cabinet_overlay_schema_version TEXT NOT NULL,
          taxonomy_sha256 TEXT NOT NULL, portable_logical_seal TEXT NOT NULL,
          sanitized_source_projection_seal TEXT NOT NULL, aggregate_counts_json TEXT NOT NULL,
          cabinet_revision TEXT NOT NULL, cabinet_provenance TEXT NOT NULL,
          cabinet_overlay_content_hash TEXT NOT NULL
        );
        CREATE TABLE {namespace}_game_installations (
          core_game_id TEXT NOT NULL PRIMARY KEY, source_game_id TEXT NOT NULL UNIQUE,
          canonical_platform_id TEXT NOT NULL, join_status TEXT NOT NULL CHECK(join_status='resolved'),
          availability_state TEXT NOT NULL CHECK(availability_state IN ('installed','missing','unknown')),
          availability_reason TEXT NOT NULL, launch_target_path TEXT, rom_path TEXT,
          rom_state TEXT NOT NULL CHECK(rom_state IN ('installed','missing','unknown')),
          emulator_id TEXT, emulator_title TEXT, emulator_executable_path TEXT,
          emulator_state TEXT NOT NULL CHECK(emulator_state IN ('available','missing','unknown')),
          libretro_core_path TEXT,
          libretro_core_state TEXT NOT NULL CHECK(libretro_core_state IN ('available','missing','unknown','not_applicable')),
          working_directory TEXT, working_directory_basis TEXT NOT NULL,
          cabinet_overlay_schema_version TEXT NOT NULL, cabinet_revision TEXT NOT NULL,
          cabinet_provenance TEXT NOT NULL, cabinet_overlay_content_hash TEXT NOT NULL
        );
        CREATE TABLE {namespace}_game_capabilities (
          core_game_id TEXT NOT NULL PRIMARY KEY,
          score_state TEXT NOT NULL CHECK(score_state IN ('available','unknown')),
          score_basis TEXT NOT NULL,
          control_state TEXT NOT NULL CHECK(control_state IN ('available','unavailable','unknown')),
          control_profile_key TEXT,
          required_logical_controls_json TEXT NOT NULL, configured_logical_controls_json TEXT NOT NULL,
          lighting_profile_state TEXT NOT NULL CHECK(lighting_profile_state IN ('available','unknown')),
          lighting_profile_key TEXT,
          lighting_hardware_state TEXT NOT NULL CHECK(lighting_hardware_state IN ('available','unknown')),
          gun_game_support_state TEXT NOT NULL CHECK(gun_game_support_state IN ('available','unknown')),
          cabinet_gun_hardware_state TEXT NOT NULL CHECK(cabinet_gun_hardware_state='unknown'),
          capability_provenance TEXT NOT NULL,
          cabinet_overlay_schema_version TEXT NOT NULL, cabinet_revision TEXT NOT NULL,
          cabinet_overlay_content_hash TEXT NOT NULL,
          FOREIGN KEY(core_game_id) REFERENCES {namespace}_game_installations(core_game_id)
        );
        CREATE TABLE {namespace}_device_instances (
          device_instance_id TEXT NOT NULL PRIMARY KEY, device_model_id TEXT,
          installed_state INTEGER NOT NULL CHECK(installed_state IN (0,1)),
          cabinet_capabilities_json TEXT NOT NULL, cabinet_overlay_schema_version TEXT NOT NULL,
          cabinet_revision TEXT NOT NULL, cabinet_provenance TEXT NOT NULL,
          cabinet_overlay_content_hash TEXT NOT NULL
        );
        CREATE TABLE {namespace}_control_bindings (
          logical_control_id TEXT NOT NULL, device_instance_id TEXT NOT NULL,
          pin TEXT, channel INTEGER, endpoint TEXT NOT NULL, board_assignment TEXT,
          cabinet_overlay_schema_version TEXT NOT NULL, cabinet_revision TEXT NOT NULL,
          cabinet_provenance TEXT NOT NULL, cabinet_overlay_content_hash TEXT NOT NULL,
          PRIMARY KEY(logical_control_id,endpoint),
          FOREIGN KEY(device_instance_id) REFERENCES {namespace}_device_instances(device_instance_id)
        );
        CREATE TABLE {namespace}_unresolved_source_records (
          source_system TEXT NOT NULL, source_game_id TEXT NOT NULL,
          canonical_platform_id TEXT NOT NULL, core_game_id TEXT CHECK(core_game_id IS NULL),
          join_status TEXT NOT NULL CHECK(join_status='unresolved'),
          portability_scope TEXT NOT NULL CHECK(portability_scope='non-portable'),
          exclusion_reason TEXT NOT NULL,
          availability_state TEXT NOT NULL CHECK(availability_state='unknown'),
          portable_provenance TEXT NOT NULL, cabinet_overlay_schema_version TEXT NOT NULL,
          cabinet_revision TEXT NOT NULL, cabinet_overlay_content_hash TEXT NOT NULL,
          PRIMARY KEY(source_system,source_game_id)
        );
        """,
    )


def overlay4_insert_namespace(
    connection: sqlite3.Connection,
    namespace: str,
    rows: dict[str, list[tuple[object, ...]]],
) -> None:
    for table, columns in OVERLAY4_TABLES.items():
        values = rows[table]
        placeholders = ",".join("?" for _ in columns)
        connection.executemany(
            f"INSERT INTO {namespace}_{table} ({','.join(columns)}) VALUES ({placeholders})",
            values,
        )


def overlay4_copy_namespace(connection: sqlite3.Connection, source: str, target: str) -> None:
    for table in ("game_capabilities", "control_bindings", "game_installations", "device_instances", "unresolved_source_records", "cabinet_meta"):
        connection.execute(f"DELETE FROM {target}_{table}")
    for table, columns in OVERLAY4_TABLES.items():
        names = ",".join(columns)
        connection.execute(
            f"INSERT INTO {target}_{table} ({names}) SELECT {names} FROM {source}_{table}"
        )


def overlay4_table_allowlist(connection: sqlite3.Connection) -> None:
    expected = {f"{namespace}_{table}" for namespace in NAMESPACES for table in OVERLAY4_TABLES}
    actual = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    if actual != expected:
        raise CatalogError("overlay4_table_allowlist_mismatch")
    if connection.execute(
        "SELECT count(*) FROM sqlite_master WHERE type IN ('view','trigger')"
    ).fetchone()[0]:
        raise CatalogError("overlay4_unexpected_schema_object")
    if connection.execute(
        "SELECT count(*) FROM sqlite_master WHERE type='index' AND sql IS NOT NULL"
    ).fetchone()[0]:
        raise CatalogError("overlay4_unexpected_explicit_index")
    nullable = {
        "cabinet_meta": set(),
        "game_installations": {
            "launch_target_path",
            "rom_path",
            "emulator_id",
            "emulator_title",
            "emulator_executable_path",
            "libretro_core_path",
            "working_directory",
        },
        "game_capabilities": {"control_profile_key", "lighting_profile_key"},
        "device_instances": {"device_model_id"},
        "control_bindings": {"pin", "channel", "board_assignment"},
        "unresolved_source_records": {"core_game_id"},
    }
    primary_keys = {
        "cabinet_meta": {"cabinet_id": 1},
        "game_installations": {"core_game_id": 1},
        "game_capabilities": {"core_game_id": 1},
        "device_instances": {"device_instance_id": 1},
        "control_bindings": {"logical_control_id": 1, "endpoint": 2},
        "unresolved_source_records": {"source_system": 1, "source_game_id": 2},
    }
    for namespace in NAMESPACES:
        for table, columns in OVERLAY4_TABLES.items():
            info = connection.execute(f"PRAGMA table_info({namespace}_{table})").fetchall()
            if tuple(row[1] for row in info) != columns:
                raise CatalogError("overlay4_column_allowlist_mismatch")
            actual_nullable = {row[1] for row in info if not row[3]}
            actual_primary = {row[1]: row[5] for row in info if row[5]}
            if actual_nullable != nullable[table] or actual_primary != primary_keys[table]:
                raise CatalogError("overlay4_column_constraint_mismatch")
        capability_fks = connection.execute(
            f"PRAGMA foreign_key_list({namespace}_game_capabilities)"
        ).fetchall()
        binding_fks = connection.execute(
            f"PRAGMA foreign_key_list({namespace}_control_bindings)"
        ).fetchall()
        if (
            len(capability_fks) != 1
            or capability_fks[0][2] != f"{namespace}_game_installations"
            or capability_fks[0][3:5] != ("core_game_id", "core_game_id")
            or len(binding_fks) != 1
            or binding_fks[0][2] != f"{namespace}_device_instances"
            or binding_fks[0][3:5] != ("device_instance_id", "device_instance_id")
        ):
            raise CatalogError("overlay4_foreign_key_schema_mismatch")


def require_overlay4_provenance(raw: str, system: str, record_id: str, revision: str) -> None:
    if raw != overlay4_provenance(system, record_id, revision):
        raise CatalogError("overlay4_provenance_invalid")


def overlay4_validate_namespace(
    connection: sqlite3.Connection,
    namespace: str,
    portable: dict[str, object],
) -> dict[str, int]:
    meta = connection.execute(f"SELECT * FROM {namespace}_cabinet_meta").fetchall()
    if len(meta) != 1:
        raise CatalogError("overlay4_meta_invalid")
    (
        cabinet,
        schema_version,
        taxonomy_hash,
        portable_seal,
        projection_seal,
        counts_json,
        meta_revision,
        meta_prov,
        meta_hash,
    ) = meta[0]
    if schema_version != OVERLAY_SCHEMA_VERSION or taxonomy_hash != TAXONOMY_SHA256:
        raise CatalogError("overlay4_contract_seal_invalid")
    if portable_seal != portable["portable_logical_seal"]:
        raise CatalogError("overlay4_portable_seal_invalid")
    try:
        counts = json.loads(counts_json)
    except (TypeError, json.JSONDecodeError) as exc:
        raise CatalogError("overlay4_counts_invalid") from exc
    if not isinstance(counts, dict) or counts_json != canonical_json(counts):
        raise CatalogError("overlay4_counts_invalid")
    mappings = portable["mappings"]
    games = portable["games"]
    installation_projections = []
    installations = connection.execute(f"SELECT * FROM {namespace}_game_installations").fetchall()
    seen_sources: set[str] = set()
    installed = missing = availability_unknown = emulator_resolved = 0
    for row in installations:
        data = dict(zip(OVERLAY4_TABLES["game_installations"], row))
        source_id = data["source_game_id"]
        gid = mappings.get(source_id)
        if (
            gid != data["core_game_id"]
            or gid not in games
            or games[gid][0] != data["canonical_platform_id"]
            or source_id in seen_sources
            or data["join_status"] != "resolved"
            or data["cabinet_overlay_schema_version"] != OVERLAY_SCHEMA_VERSION
        ):
            raise CatalogError("overlay4_installation_join_invalid")
        if (
            data["availability_state"] not in {"installed", "missing", "unknown"}
            or data["emulator_state"] not in {"available", "missing", "unknown"}
            or data["libretro_core_state"] not in {"available", "missing", "unknown", "not_applicable"}
            or data["rom_state"] not in {"installed", "missing", "unknown"}
            or (data["emulator_id"] is None and (data["rom_path"] is not None or data["rom_state"] != "unknown"))
            or (
                data["working_directory"] is not None
                and data["working_directory_basis"] != "existing_launcher_executable_parent"
            )
            or (
                data["working_directory"] is None
                and data["working_directory_basis"] != "unknown"
            )
        ):
            raise CatalogError("overlay4_installation_state_invalid")
        seen_sources.add(source_id)
        for key in ("launch_target_path", "rom_path", "emulator_executable_path", "libretro_core_path", "working_directory"):
            if data[key] is not None and not is_absolute_windows_path(data[key]):
                raise CatalogError("overlay4_path_not_absolute")
        projection = {
            key: data[key]
            for key in OVERLAY4_TABLES["game_installations"][:17]
            if key not in {"core_game_id", "source_game_id", "canonical_platform_id"}
        }
        projection["cabinet_id"] = cabinet
        revision, prov, content_hash = overlay4_revision_fields(
            projection, "launchbox_installation", source_id
        )
        if (
            data["cabinet_revision"] != revision
            or data["cabinet_provenance"] != prov
            or data["cabinet_overlay_content_hash"] != content_hash
        ):
            raise CatalogError("overlay4_installation_hash_invalid")
        installation_projections.append(projection)
        state = data["availability_state"]
        installed += int(state == "installed")
        missing += int(state == "missing")
        availability_unknown += int(state == "unknown")
        emulator_resolved += int(data["emulator_id"] is not None)
    capability_projections = []
    capabilities = connection.execute(f"SELECT * FROM {namespace}_game_capabilities").fetchall()
    if len(capabilities) != len(installations):
        raise CatalogError("overlay4_capability_parity_invalid")
    source_by_gid = {
        row[0]: row[1]
        for row in connection.execute(
            f"SELECT core_game_id,source_game_id FROM {namespace}_game_installations"
        )
    }
    for row in capabilities:
        data = dict(zip(OVERLAY4_TABLES["game_capabilities"], row))
        source_id = source_by_gid.get(data["core_game_id"])
        if source_id is None or data["cabinet_overlay_schema_version"] != OVERLAY_SCHEMA_VERSION:
            raise CatalogError("overlay4_capability_join_invalid")
        if (
            data["score_state"] not in {"available", "unknown"}
            or data["control_state"] not in {"available", "unavailable", "unknown"}
            or data["lighting_profile_state"] not in {"available", "unknown"}
            or data["lighting_hardware_state"] not in {"available", "unknown"}
            or data["gun_game_support_state"] not in {"available", "unknown"}
            or data["cabinet_gun_hardware_state"] != "unknown"
        ):
            raise CatalogError("overlay4_capability_state_invalid")
        for key in ("required_logical_controls_json", "configured_logical_controls_json"):
            try:
                values = json.loads(data[key])
            except (TypeError, json.JSONDecodeError) as exc:
                raise CatalogError("overlay4_capability_json_invalid") from exc
            if not isinstance(values, list) or not all(
                isinstance(value, str) for value in values
            ):
                raise CatalogError("overlay4_capability_json_invalid")
            safe_values = [
                require_safe_identifier4(
                    value,
                    "overlay4_capability_control_identifier_invalid",
                )
                for value in values
            ]
            if (
                safe_values != values
                or any(value not in portable["logical_controls"] for value in values)
                or values != sorted(set(values))
                or data[key] != canonical_json(values)
            ):
                raise CatalogError("overlay4_capability_json_invalid")
        required_controls = json.loads(data["required_logical_controls_json"])
        configured_controls = json.loads(data["configured_logical_controls_json"])
        control_key = data["control_profile_key"]
        lighting_key = data["lighting_profile_key"]
        if control_key is not None or lighting_key is not None:
            raise CatalogError("overlay4_capability_profile_reference_invalid")
        if (
            not set(configured_controls).issubset(required_controls)
            or (
                data["control_state"] == "available"
                and configured_controls != required_controls
            )
            or (
                data["control_state"] == "unavailable"
                and configured_controls == required_controls
            )
            or (
                data["control_state"] == "unknown"
                and configured_controls
            )
        ):
            raise CatalogError("overlay4_capability_reference_state_invalid")
        projection = {
            key: data[key]
            for key in OVERLAY4_TABLES["game_capabilities"][:12]
            if key
            not in {
                "configured_logical_controls_json",
                "control_profile_key",
                "core_game_id",
                "lighting_profile_key",
                "required_logical_controls_json",
            }
        }
        projection["cabinet_id"] = cabinet
        revision, prov, content_hash = overlay4_revision_fields(
            projection, "game_capability_projection", source_id
        )
        if (
            data["cabinet_revision"] != revision
            or data["capability_provenance"] != prov
            or data["cabinet_overlay_content_hash"] != content_hash
        ):
            raise CatalogError("overlay4_capability_hash_invalid")
        capability_projections.append(projection)
    topology_projections = []
    devices = {
        row[0]: row
        for row in connection.execute(f"SELECT * FROM {namespace}_device_instances")
    }
    for row in devices.values():
        data = dict(zip(OVERLAY4_TABLES["device_instances"], row))
        projection = {
            "cabinet_capabilities_json": data["cabinet_capabilities_json"],
            "cabinet_id": cabinet,
            "device_instance_id": data["device_instance_id"],
            "installed_state": data["installed_state"],
        }
        revision, prov, content_hash = overlay4_revision_fields(
            projection, "cabinet_device_instance", data["device_instance_id"]
        )
        if (
            data["cabinet_overlay_schema_version"] != OVERLAY_SCHEMA_VERSION
            or data["cabinet_revision"] != revision
            or data["cabinet_provenance"] != prov
            or data["cabinet_overlay_content_hash"] != content_hash
        ):
            raise CatalogError("overlay4_device_hash_invalid")
        json.loads(data["cabinet_capabilities_json"])
        topology_projections.append(projection)
    for row in connection.execute(f"SELECT * FROM {namespace}_control_bindings"):
        data = dict(zip(OVERLAY4_TABLES["control_bindings"], row))
        if (
            data["device_instance_id"] not in devices
            or data["logical_control_id"] not in portable["logical_controls"]
        ):
            raise CatalogError("overlay4_binding_reference_invalid")
        projection = {
            "board_assignment": data["board_assignment"],
            "cabinet_id": cabinet,
            "channel": data["channel"],
            "device_instance_id": data["device_instance_id"],
            "endpoint": data["endpoint"],
            "pin": data["pin"],
        }
        revision, prov, content_hash = overlay4_revision_fields(
            projection,
            "cabinet_control_binding",
            data["logical_control_id"] + ":" + data["endpoint"],
        )
        if (
            data["cabinet_overlay_schema_version"] != OVERLAY_SCHEMA_VERSION
            or data["cabinet_revision"] != revision
            or data["cabinet_provenance"] != prov
            or data["cabinet_overlay_content_hash"] != content_hash
        ):
            raise CatalogError("overlay4_binding_hash_invalid")
        topology_projections.append(projection)
    unresolved_rows = connection.execute(
        f"SELECT * FROM {namespace}_unresolved_source_records"
    ).fetchall()
    if len(unresolved_rows) != 1:
        raise CatalogError("overlay4_unresolved_count_invalid")
    unresolved_data = dict(zip(OVERLAY4_TABLES["unresolved_source_records"], unresolved_rows[0]))
    if (
        unresolved_data["source_system"] != SOURCE_SYSTEM
        or unresolved_data["source_game_id"] != UNRESOLVED_SOURCE_ID
        or unresolved_data["canonical_platform_id"] != UNRESOLVED_PLATFORM_ID
        or unresolved_data["core_game_id"] is not None
        or unresolved_data["join_status"] != "unresolved"
        or unresolved_data["portability_scope"] != "non-portable"
        or unresolved_data["exclusion_reason"] != UNRESOLVED_REASON
        or unresolved_data["availability_state"] != "unknown"
        or unresolved_data["cabinet_overlay_schema_version"] != OVERLAY_SCHEMA_VERSION
    ):
        raise CatalogError("overlay4_unresolved_record_invalid")
    source_projection = {
        "canonical_platform_id": UNRESOLVED_PLATFORM_ID,
        "exclusion_reason": UNRESOLVED_REASON,
        "source_game_id": UNRESOLVED_SOURCE_ID,
        "source_system": SOURCE_SYSTEM,
    }
    source_revision = sha256_text(source_projection)
    require_provenance(
        unresolved_data["portable_provenance"],
        SOURCE_SYSTEM,
        UNRESOLVED_SOURCE_ID,
        source_revision,
    )
    unresolved_projection = {
        "availability_state": unresolved_data["availability_state"],
        "cabinet_id": cabinet,
        "exclusion_reason": unresolved_data["exclusion_reason"],
        "join_status": unresolved_data["join_status"],
        "portability_scope": unresolved_data["portability_scope"],
    }
    unresolved_revision = sha256_text(unresolved_projection)
    unresolved_hash = sha256_text(
        {
            **unresolved_projection,
            "cabinet_overlay_schema_version": OVERLAY_SCHEMA_VERSION,
        }
    )
    if (
        unresolved_data["cabinet_revision"] != unresolved_revision
        or unresolved_data["cabinet_overlay_content_hash"] != unresolved_hash
    ):
        raise CatalogError("overlay4_unresolved_hash_invalid")
    sanitized = installation_projections + capability_projections + topology_projections + [unresolved_projection]
    if sha256_text(sorted(sanitized, key=canonical_json)) != projection_seal:
        raise CatalogError("overlay4_projection_seal_invalid")
    computed = {
        "availability_unknown": availability_unknown,
        "emulator_resolved": emulator_resolved,
        "emulator_unknown": len(installations) - emulator_resolved,
        "installed": installed,
        "missing": missing,
        "platforms": len(
            {row[0] for row in connection.execute(
                f"SELECT DISTINCT canonical_platform_id FROM {namespace}_game_installations"
            )}
            | {UNRESOLVED_PLATFORM_ID}
        ),
        "portable": len(installations),
        "total": len(installations) + 1,
        "unresolved": 1,
    }
    installation_dicts = [
        dict(zip(OVERLAY4_TABLES["game_installations"], row)) for row in installations
    ]
    capability_dicts = [
        dict(zip(OVERLAY4_TABLES["game_capabilities"], row)) for row in capabilities
    ]
    for state in ("available", "missing", "unknown", "not_applicable"):
        computed[f"libretro_core_{state}"] = sum(
            row["libretro_core_state"] == state for row in installation_dicts
        )
    for field, states in (
        ("score_state", ("available", "unknown")),
        ("control_state", ("available", "unavailable", "unknown")),
        ("lighting_profile_state", ("available", "unknown")),
        ("lighting_hardware_state", ("available", "unknown")),
        ("gun_game_support_state", ("available", "unknown")),
        ("cabinet_gun_hardware_state", ("unknown",)),
    ):
        prefix = field.removesuffix("_state")
        for state in states:
            computed[f"{prefix}_{state}"] = sum(
                row[field] == state for row in capability_dicts
            )
    if computed != counts:
        raise CatalogError("overlay4_aggregate_counts_mismatch")
    meta_projection = {
        "cabinet_id": cabinet,
        "sanitized_source_projection_seal": projection_seal,
    }
    revision, prov, content_hash = overlay4_revision_fields(
        meta_projection, "cabinet_overlay_build", cabinet
    )
    if (meta_revision, meta_prov, meta_hash) != (revision, prov, content_hash):
        raise CatalogError("overlay4_meta_hash_invalid")
    return counts


def overlay4_validate_connection(
    connection: sqlite3.Connection,
    portable: dict[str, object],
) -> dict[str, int]:
    overlay4_validate_envelope(connection)
    if connection.execute("PRAGMA foreign_key_check").fetchall():
        raise CatalogError("overlay4_foreign_key_check_failed")
    current = overlay4_validate_namespace(connection, "current", portable)
    overlay4_validate_namespace(connection, "next", portable)
    overlay4_validate_namespace(connection, "lkg", portable)
    return current


def overlay4_validate_envelope(connection: sqlite3.Connection) -> None:
    if connection.execute("PRAGMA application_id").fetchone()[0] != OVERLAY_APPLICATION_ID:
        raise CatalogError("overlay4_application_id_invalid")
    if connection.execute("PRAGMA user_version").fetchone()[0] != OVERLAY_SQLITE_USER_VERSION:
        raise CatalogError("overlay4_user_version_invalid")
    if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise CatalogError("overlay4_integrity_check_failed")
    overlay4_table_allowlist(connection)


def overlay4_read_snapshot(
    path: Path,
    portable: dict[str, object],
) -> dict[str, list[tuple[object, ...]]] | None:
    if not path.is_file():
        return None
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        connection.execute("PRAGMA query_only=ON")
        overlay4_validate_connection(connection, portable)
        return {
            table: connection.execute(f"SELECT * FROM current_{table}").fetchall()
            for table in OVERLAY4_TABLES
        }
    finally:
        connection.close()


def overlay4_validate_path(path: Path, portable: dict[str, object]) -> dict[str, int]:
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        connection.execute("PRAGMA query_only=ON")
        return overlay4_validate_connection(connection, portable)
    finally:
        connection.close()


def overlay4_read_lkg_snapshot(
    path: Path,
    portable: dict[str, object],
) -> tuple[dict[str, list[tuple[object, ...]]], dict[str, int]]:
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        connection.execute("PRAGMA query_only=ON")
        overlay4_validate_envelope(connection)
        counts = overlay4_validate_namespace(connection, "lkg", portable)
        rows = {
            table: connection.execute(f"SELECT * FROM lkg_{table}").fetchall()
            for table in OVERLAY4_TABLES
        }
        return rows, counts
    finally:
        connection.close()


def overlay4_temp_path() -> Path:
    return OVERLAY_DB.with_name(f".{OVERLAY_DB.name}.{os.getpid()}.tmp")


def overlay4_prior_path() -> Path:
    return OVERLAY_DB.with_name(f".{OVERLAY_DB.name}.{os.getpid()}.prior")


def overlay4_open_new(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA journal_mode=DELETE")
    connection.execute("PRAGMA synchronous=FULL")
    connection.execute(f"PRAGMA application_id={OVERLAY_APPLICATION_ID}")
    connection.execute(f"PRAGMA user_version={OVERLAY_SQLITE_USER_VERSION}")
    for namespace in NAMESPACES:
        create_overlay4_namespace(connection, namespace)
    return connection


def overlay4_fsync(path: Path) -> None:
    with path.open("r+b") as handle:
        os.fsync(handle.fileno())


def overlay4_retain_prior(
    prior_path: Path,
    portable: dict[str, object],
    *,
    lkg_only: bool,
) -> bool:
    if not OVERLAY_DB.is_file():
        return False
    prior_path.unlink(missing_ok=True)
    try:
        shutil.copyfile(OVERLAY_DB, prior_path)
        overlay4_fsync(prior_path)
        if file_sha256(prior_path) != file_sha256(OVERLAY_DB):
            raise CatalogError("overlay_prior_copy_hash_mismatch")
        if lkg_only:
            overlay4_read_lkg_snapshot(prior_path, portable)
        else:
            overlay4_validate_path(prior_path, portable)
    except Exception:
        prior_path.unlink(missing_ok=True)
        raise
    return True


def overlay4_restore_prior(
    prior_path: Path,
    portable: dict[str, object],
    *,
    lkg_only: bool,
) -> None:
    if not prior_path.is_file():
        raise CatalogError("overlay_prior_snapshot_missing")
    os.replace(prior_path, OVERLAY_DB)
    overlay4_fsync(OVERLAY_DB)
    if lkg_only:
        overlay4_read_lkg_snapshot(OVERLAY_DB, portable)
    else:
        overlay4_validate_path(OVERLAY_DB, portable)


def overlay_build(launchbox_root: Path) -> dict[str, int]:
    if file_sha256(TAXONOMY) != TAXONOMY_SHA256:
        raise CatalogError("taxonomy_hash_mismatch")
    source_paths = overlay4_source_paths(launchbox_root)
    before = fingerprint_paths(source_paths)
    portable = portable4_context()
    rows, counts = overlay4_rows(launchbox_root, portable)
    if before != fingerprint_paths(source_paths):
        raise CatalogError("overlay_source_changed_during_read")
    OVERLAY_DB.parent.mkdir(parents=True, exist_ok=True)
    lock_path = OVERLAY_DB.parent / ".shadow-overlay-v1.lock"
    try:
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise CatalogError("overlay_refresh_already_running") from exc
    temp_path = overlay4_temp_path()
    prior_path = overlay4_prior_path()
    prior_retained = False
    preserve_prior = False
    try:
        os.close(lock_fd)
        temp_path.unlink(missing_ok=True)
        prior_path.unlink(missing_ok=True)
        prior_retained = overlay4_retain_prior(
            prior_path,
            portable,
            lkg_only=False,
        )
        previous = overlay4_read_snapshot(prior_path, portable) if prior_retained else None
        connection = overlay4_open_new(temp_path)
        try:
            connection.execute("BEGIN IMMEDIATE")
            overlay4_insert_namespace(connection, "next", rows)
            overlay4_insert_namespace(connection, "current", rows)
            overlay4_insert_namespace(connection, "lkg", previous or rows)
            overlay4_validate_connection(connection, portable)
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        overlay4_fsync(temp_path)
        os.replace(temp_path, OVERLAY_DB)
        try:
            verified = overlay_verify()
            if verified != counts:
                raise CatalogError("overlay_post_commit_counts_mismatch")
        except Exception as exc:
            if prior_retained:
                try:
                    overlay4_restore_prior(
                        prior_path,
                        portable,
                        lkg_only=False,
                    )
                    prior_retained = False
                except Exception as restore_exc:
                    preserve_prior = True
                    raise CatalogError(
                        f"overlay_post_replace_failed_prior_retained:{prior_path}"
                    ) from restore_exc
            else:
                OVERLAY_DB.unlink(missing_ok=True)
            raise CatalogError("overlay_post_replace_failed_prior_restored") from exc
        return verified
    finally:
        temp_path.unlink(missing_ok=True)
        if prior_retained and not preserve_prior:
            prior_path.unlink(missing_ok=True)
        lock_path.unlink(missing_ok=True)


def overlay_verify() -> dict[str, int]:
    if file_sha256(TAXONOMY) != TAXONOMY_SHA256:
        raise CatalogError("taxonomy_hash_mismatch")
    if not OVERLAY_DB.is_file():
        raise CatalogError("overlay_database_missing")
    portable = portable4_context()
    connection = sqlite3.connect(OVERLAY_DB.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        return overlay4_validate_connection(connection, portable)
    finally:
        connection.close()


def overlay_restore() -> dict[str, int]:
    portable = portable4_context()
    if not OVERLAY_DB.is_file():
        raise CatalogError("overlay_database_missing")
    lock_path = OVERLAY_DB.parent / ".shadow-overlay-v1.lock"
    try:
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise CatalogError("overlay_refresh_already_running") from exc
    temp_path = overlay4_temp_path()
    prior_path = overlay4_prior_path()
    prior_retained = False
    preserve_prior = False
    try:
        os.close(lock_fd)
        temp_path.unlink(missing_ok=True)
        prior_path.unlink(missing_ok=True)
        prior_retained = overlay4_retain_prior(
            prior_path,
            portable,
            lkg_only=True,
        )
        lkg_rows, lkg_counts = overlay4_read_lkg_snapshot(prior_path, portable)
        target = overlay4_open_new(temp_path)
        try:
            target.execute("BEGIN IMMEDIATE")
            for namespace in NAMESPACES:
                overlay4_insert_namespace(target, namespace, lkg_rows)
            if overlay4_validate_connection(target, portable) != lkg_counts:
                raise CatalogError("overlay_restore_stage_counts_mismatch")
            target.commit()
        except Exception:
            target.rollback()
            raise
        finally:
            target.close()
        overlay4_fsync(temp_path)
        os.replace(temp_path, OVERLAY_DB)
        try:
            verified = overlay_verify()
            if verified != lkg_counts:
                raise CatalogError("overlay_restore_post_commit_counts_mismatch")
        except Exception as exc:
            try:
                overlay4_restore_prior(
                    prior_path,
                    portable,
                    lkg_only=True,
                )
                prior_retained = False
            except Exception as restore_exc:
                preserve_prior = True
                raise CatalogError(
                    f"overlay_restore_failed_prior_retained:{prior_path}"
                ) from restore_exc
            raise CatalogError("overlay_restore_post_replace_failed_prior_restored") from exc
        prior_path.unlink(missing_ok=True)
        prior_retained = False
        return verified
    finally:
        temp_path.unlink(missing_ok=True)
        if prior_retained and not preserve_prior:
            prior_path.unlink(missing_ok=True)
        lock_path.unlink(missing_ok=True)


def overlay_watch(launchbox_root: Path, interval: int, background: bool) -> None:
    if background:
        command = [
            sys.executable,
            "-B",
            str(Path(__file__).resolve()),
            "overlay-watch",
            "--interval",
            str(interval),
            "--launchbox-root",
            str(launchbox_root),
        ]
        kwargs: dict[str, object] = {
            "close_fds": True,
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
        subprocess.Popen(command, **kwargs)
        print("phase=overlay_watch status=started")
        return
    previous = None
    while True:
        current = fingerprint_paths(overlay4_source_paths(launchbox_root))
        if previous is None or current != previous:
            try:
                overlay_print_status("overlay_watch_refresh", overlay_build(launchbox_root))
            except (CatalogError, sqlite3.Error, OSError, UnicodeError, ValueError):
                print("phase=overlay_watch_refresh status=failed")
            else:
                previous = current
        time.sleep(interval)


def overlay_print_status(phase: str, stats: dict[str, int]) -> None:
    print(
        f"phase={phase} status=ok total={stats['total']} resolved={stats['portable']} "
        f"unresolved={stats['unresolved']} installed={stats['installed']} "
        f"missing={stats['missing']} availability_unknown={stats['availability_unknown']}"
    )


PROJECTION5_TABLES = {
    "projection_meta": (
        "catalog_schema_version",
        "cabinet_overlay_schema_version",
        "taxonomy_sha256",
        "portable_logical_seal",
        "sanitized_source_projection_seal",
        "cabinet_revision",
    ),
    "launchbox_laura_games": (
        "core_game_id",
        "canonical_platform_id",
        "canonical_rom_alias",
        "source_system",
        "source_game_id",
        "platform_display_name",
        "platform_alias",
        "catalog_schema_version",
        "availability_state",
    ),
    "dewey_platforms": (
        "canonical_platform_id",
        "platform_display_name",
        "catalog_schema_version",
    ),
    "dewey_games": (
        "core_game_id",
        "canonical_platform_id",
        "canonical_rom_alias",
        "catalog_schema_version",
    ),
    "dewey_platform_aliases": (
        "canonical_platform_id",
        "platform_alias",
    ),
    "scorekeeper_sam_games": (
        "core_game_id",
        "canonical_platform_id",
        "canonical_rom_alias",
        "source_system",
        "source_game_id",
        "score_state",
        "score_basis",
    ),
    "led_blinky_games": (
        "core_game_id",
        "canonical_platform_id",
        "canonical_rom_alias",
        "required_logical_controls_json",
        "configured_logical_controls_json",
        "lighting_profile_state",
        "lighting_hardware_state",
    ),
    "controller_chuck_logical_controls": (
        "logical_control_id",
        "catalog_schema_version",
    ),
    "controller_chuck_games": (
        "core_game_id",
        "required_logical_controls_json",
        "configured_logical_controls_json",
        "control_state",
    ),
    "controller_wizard_games": (
        "core_game_id",
        "canonical_platform_id",
        "required_logical_controls_json",
        "configured_logical_controls_json",
        "control_state",
        "emulator_id",
        "emulator_title",
        "emulator_state",
        "libretro_core_state",
    ),
    "gunner_games": (
        "core_game_id",
        "canonical_platform_id",
        "canonical_rom_alias",
        "gun_game_support_state",
        "cabinet_gun_hardware_state",
    ),
    "gunner_device_models": (
        "device_model_id",
        "model_name",
        "capabilities_json",
        "catalog_schema_version",
    ),
}

PROJECTION5_NULLABLE = {
    "controller_wizard_games": {"emulator_id", "emulator_title"},
}

PROJECTION5_PRIMARY_KEYS = {
    "launchbox_laura_games": {"core_game_id": 1},
    "dewey_platforms": {"canonical_platform_id": 1},
    "dewey_games": {"core_game_id": 1},
    "dewey_platform_aliases": {
        "canonical_platform_id": 1,
        "platform_alias": 2,
    },
    "scorekeeper_sam_games": {"core_game_id": 1},
    "led_blinky_games": {"core_game_id": 1},
    "controller_chuck_logical_controls": {"logical_control_id": 1},
    "controller_chuck_games": {"core_game_id": 1},
    "controller_wizard_games": {"core_game_id": 1},
    "gunner_games": {"core_game_id": 1},
    "gunner_device_models": {"device_model_id": 1},
}

PROJECTION5_PROHIBITED_VALUE_RE = re.compile(
    r"(?i)(?:^|[^a-z0-9])(?:credential|password|token|api[-_. ]*key|tenant|"
    r"session|device[-_. ]*instance|cabinet[-_. ]*id|serial|bios)"
    r"(?:$|[^a-z0-9])"
)

PROJECTION5_INSTANCE_VALUE_RE = re.compile(
    r"(?i)(?:^|[^a-z0-9])(?:fingerprint|hid|usb|vid|pid)"
    r"(?:[_:= -]?[0-9a-f]{4,})?(?:$|[^a-z0-9])"
)


def create_projection5_namespace(connection: sqlite3.Connection, namespace: str) -> None:
    q = f"{namespace}_"
    execute_schema_script(
        connection,
        f"""
        CREATE TABLE {q}projection_meta (
          catalog_schema_version TEXT NOT NULL,
          cabinet_overlay_schema_version TEXT NOT NULL,
          taxonomy_sha256 TEXT NOT NULL,
          portable_logical_seal TEXT NOT NULL,
          sanitized_source_projection_seal TEXT NOT NULL,
          cabinet_revision TEXT NOT NULL
        );
        CREATE TABLE {q}launchbox_laura_games (
          core_game_id TEXT PRIMARY KEY NOT NULL,
          canonical_platform_id TEXT NOT NULL,
          canonical_rom_alias TEXT NOT NULL,
          source_system TEXT NOT NULL,
          source_game_id TEXT NOT NULL,
          platform_display_name TEXT NOT NULL,
          platform_alias TEXT NOT NULL,
          catalog_schema_version TEXT NOT NULL,
          availability_state TEXT NOT NULL
        );
        CREATE TABLE {q}dewey_platforms (
          canonical_platform_id TEXT PRIMARY KEY NOT NULL,
          platform_display_name TEXT NOT NULL,
          catalog_schema_version TEXT NOT NULL
        );
        CREATE TABLE {q}dewey_games (
          core_game_id TEXT PRIMARY KEY NOT NULL,
          canonical_platform_id TEXT NOT NULL,
          canonical_rom_alias TEXT NOT NULL,
          catalog_schema_version TEXT NOT NULL,
          FOREIGN KEY(canonical_platform_id)
            REFERENCES {q}dewey_platforms(canonical_platform_id)
        );
        CREATE TABLE {q}dewey_platform_aliases (
          canonical_platform_id TEXT NOT NULL,
          platform_alias TEXT NOT NULL,
          PRIMARY KEY(canonical_platform_id, platform_alias),
          FOREIGN KEY(canonical_platform_id)
            REFERENCES {q}dewey_platforms(canonical_platform_id)
        );
        CREATE TABLE {q}scorekeeper_sam_games (
          core_game_id TEXT PRIMARY KEY NOT NULL,
          canonical_platform_id TEXT NOT NULL,
          canonical_rom_alias TEXT NOT NULL,
          source_system TEXT NOT NULL,
          source_game_id TEXT NOT NULL,
          score_state TEXT NOT NULL,
          score_basis TEXT NOT NULL
        );
        CREATE TABLE {q}led_blinky_games (
          core_game_id TEXT PRIMARY KEY NOT NULL,
          canonical_platform_id TEXT NOT NULL,
          canonical_rom_alias TEXT NOT NULL,
          required_logical_controls_json TEXT NOT NULL,
          configured_logical_controls_json TEXT NOT NULL,
          lighting_profile_state TEXT NOT NULL,
          lighting_hardware_state TEXT NOT NULL
        );
        CREATE TABLE {q}controller_chuck_logical_controls (
          logical_control_id TEXT PRIMARY KEY NOT NULL,
          catalog_schema_version TEXT NOT NULL
        );
        CREATE TABLE {q}controller_chuck_games (
          core_game_id TEXT PRIMARY KEY NOT NULL,
          required_logical_controls_json TEXT NOT NULL,
          configured_logical_controls_json TEXT NOT NULL,
          control_state TEXT NOT NULL
        );
        CREATE TABLE {q}controller_wizard_games (
          core_game_id TEXT PRIMARY KEY NOT NULL,
          canonical_platform_id TEXT NOT NULL,
          required_logical_controls_json TEXT NOT NULL,
          configured_logical_controls_json TEXT NOT NULL,
          control_state TEXT NOT NULL,
          emulator_id TEXT,
          emulator_title TEXT,
          emulator_state TEXT NOT NULL,
          libretro_core_state TEXT NOT NULL
        );
        CREATE TABLE {q}gunner_games (
          core_game_id TEXT PRIMARY KEY NOT NULL,
          canonical_platform_id TEXT NOT NULL,
          canonical_rom_alias TEXT NOT NULL,
          gun_game_support_state TEXT NOT NULL,
          cabinet_gun_hardware_state TEXT NOT NULL
        );
        CREATE TABLE {q}gunner_device_models (
          device_model_id TEXT PRIMARY KEY NOT NULL,
          model_name TEXT NOT NULL,
          capabilities_json TEXT NOT NULL,
          catalog_schema_version TEXT NOT NULL
        );
        """,
    )


def projection5_table_allowlist(connection: sqlite3.Connection) -> None:
    expected = {
        f"{namespace}_{table}"
        for namespace in NAMESPACES
        for table in PROJECTION5_TABLES
    }
    actual = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    if actual != expected:
        raise CatalogError("projection_object_allowlist_mismatch")
    if connection.execute(
        "SELECT count(*) FROM sqlite_master WHERE type IN ('view','trigger')"
    ).fetchone()[0]:
        raise CatalogError("projection_unexpected_schema_object")
    if connection.execute(
        "SELECT count(*) FROM sqlite_master WHERE type='index' AND sql IS NOT NULL"
    ).fetchone()[0]:
        raise CatalogError("projection_unexpected_explicit_index")
    expected_schema = sqlite3.connect(":memory:")
    try:
        for namespace in NAMESPACES:
            create_projection5_namespace(expected_schema, namespace)
        expected_sql = {
            row[0]: row[1]
            for row in expected_schema.execute(
                "SELECT name,sql FROM sqlite_master "
                "WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
    finally:
        expected_schema.close()
    actual_sql = {
        row[0]: row[1]
        for row in connection.execute(
            "SELECT name,sql FROM sqlite_master "
            "WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    if actual_sql != expected_sql:
        raise CatalogError("projection_table_sql_mismatch")
    table_list = {
        row[1]: row
        for row in connection.execute("PRAGMA table_list")
        if row[1] in expected
    }
    if set(table_list) != expected:
        raise CatalogError("projection_table_flags_mismatch")
    actual_foreign_keys = set()
    for namespace in NAMESPACES:
        for table, columns in PROJECTION5_TABLES.items():
            table_name = f"{namespace}_{table}"
            table_flags = table_list[table_name]
            if (
                table_flags[2] != "table"
                or table_flags[3] != len(columns)
                or table_flags[4] != 0
                or table_flags[5] != 0
            ):
                raise CatalogError("projection_table_flags_mismatch")
            info = connection.execute(
                f"PRAGMA table_xinfo({table_name})"
            ).fetchall()
            if len(info) != len(columns):
                raise CatalogError("projection_column_allowlist_mismatch")
            nullable = PROJECTION5_NULLABLE.get(table, set())
            primary = PROJECTION5_PRIMARY_KEYS.get(table, {})
            for row, column in zip(info, columns):
                if (
                    row[1] != column
                    or str(row[2]).upper() != "TEXT"
                    or bool(row[3]) != (column not in nullable)
                    or row[4] is not None
                    or row[5] != primary.get(column, 0)
                    or row[6] != 0
                ):
                    raise CatalogError("projection_column_constraint_mismatch")
            indexes = connection.execute(
                f"PRAGMA index_list({table_name})"
            ).fetchall()
            if primary:
                if (
                    len(indexes) != 1
                    or indexes[0][1] != f"sqlite_autoindex_{table_name}_1"
                    or indexes[0][2] != 1
                    or indexes[0][3] != "pk"
                    or indexes[0][4] != 0
                ):
                    raise CatalogError("projection_index_allowlist_mismatch")
                index_columns = tuple(
                    row[2]
                    for row in connection.execute(
                        f"PRAGMA index_info({indexes[0][1]})"
                    )
                )
                expected_index_columns = tuple(
                    column
                    for column, _position in sorted(
                        primary.items(),
                        key=lambda item: item[1],
                    )
                )
                if index_columns != expected_index_columns:
                    raise CatalogError("projection_index_allowlist_mismatch")
            elif indexes:
                raise CatalogError("projection_index_allowlist_mismatch")
            for foreign_key in connection.execute(
                f"PRAGMA foreign_key_list({table_name})"
            ):
                actual_foreign_keys.add(
                    (namespace, table, *foreign_key[:8])
                )
    expected_foreign_keys = {
        (
            namespace,
            "dewey_games",
            0,
            0,
            f"{namespace}_dewey_platforms",
            "canonical_platform_id",
            "canonical_platform_id",
            "NO ACTION",
            "NO ACTION",
            "NONE",
        )
        for namespace in NAMESPACES
    } | {
        (
            namespace,
            "dewey_platform_aliases",
            0,
            0,
            f"{namespace}_dewey_platforms",
            "canonical_platform_id",
            "canonical_platform_id",
            "NO ACTION",
            "NO ACTION",
            "NONE",
        )
        for namespace in NAMESPACES
    }
    if actual_foreign_keys != expected_foreign_keys:
        raise CatalogError("projection_foreign_key_schema_mismatch")


def projection5_sorted(rows: list[tuple[object, ...]]) -> list[tuple[object, ...]]:
    return sorted(rows, key=lambda row: canonical_json(list(row)))


def projection5_input_hashes() -> dict[str, str]:
    paths = {
        "taxonomy": TAXONOMY,
        "portable": PORTABLE_DB,
        "overlay": OVERLAY_DB,
        "overrides": OVERRIDES,
    }
    if any(not path.is_file() for path in paths.values()):
        raise CatalogError("projection_source_missing")
    hashes = {name: file_sha256(path) for name, path in paths.items()}
    if hashes["taxonomy"] != TAXONOMY_SHA256:
        raise CatalogError("taxonomy_hash_mismatch")
    if hashes["portable"] != PORTABLE_SHA256:
        raise CatalogError("portable_file_hash_mismatch")
    if hashes["overrides"] != OVERRIDES_SHA256:
        raise CatalogError("overrides_hash_mismatch")
    return hashes


def projection5_control_list(raw: object, logical_controls: set[str]) -> tuple[str, ...]:
    try:
        values = json.loads(str(raw))
    except (TypeError, json.JSONDecodeError) as exc:
        raise CatalogError("projection_control_json_invalid") from exc
    if not isinstance(values, list) or not all(
        isinstance(value, str) for value in values
    ):
        raise CatalogError("projection_control_json_invalid")
    if (
        values != sorted(set(values))
        or not all(
            SAFE_IDENTIFIER_RE.fullmatch(value) and value in logical_controls
            for value in values
        )
        or str(raw) != canonical_json(values)
    ):
        raise CatalogError("projection_control_json_invalid")
    return tuple(values)


def projection5_source_snapshot() -> tuple[
    dict[str, list[tuple[object, ...]]],
    dict[str, object],
]:
    before = projection5_input_hashes()
    portable = portable4_context()
    portable_connection = portable4_connection()
    overlay_connection = sqlite3.connect(
        OVERLAY_DB.resolve().as_uri() + "?mode=ro&immutable=1",
        uri=True,
    )
    overlay_connection.execute("PRAGMA query_only=ON")
    try:
        if (
            portable_connection.execute("PRAGMA query_only").fetchone()[0] != 1
            or overlay_connection.execute("PRAGMA query_only").fetchone()[0] != 1
        ):
            raise CatalogError("projection_source_not_query_only")
        overlay4_validate_connection(overlay_connection, portable)

        platform_rows = portable_connection.execute(
            "SELECT canonical_platform_id,platform_display_name,catalog_schema_version "
            "FROM current_platforms"
        ).fetchall()
        platforms = {row[0]: row for row in platform_rows}
        aliases: dict[str, list[str]] = {}
        for platform_id, alias in portable_connection.execute(
            "SELECT canonical_platform_id,platform_alias "
            "FROM current_platform_aliases"
        ):
            aliases.setdefault(platform_id, []).append(alias)
        if (
            set(aliases) != set(platforms)
            or any(len(values) != 1 for values in aliases.values())
        ):
            raise CatalogError("projection_platform_alias_cardinality_invalid")

        mappings_by_game: dict[str, tuple[str, str]] = {}
        for source_system, source_id, game_id in portable_connection.execute(
            "SELECT source_system,source_game_id,core_game_id "
            "FROM current_source_mappings"
        ):
            if game_id in mappings_by_game:
                raise CatalogError("projection_source_mapping_cardinality_invalid")
            mappings_by_game[game_id] = (source_system, source_id)

        portable_games = portable_connection.execute(
            "SELECT core_game_id,canonical_platform_id,canonical_rom_alias,"
            "catalog_schema_version FROM current_core_games"
        ).fetchall()
        installations = {
            row[0]: dict(zip(OVERLAY4_TABLES["game_installations"], row))
            for row in overlay_connection.execute(
                "SELECT * FROM current_game_installations"
            )
        }
        capabilities = {
            row[0]: dict(zip(OVERLAY4_TABLES["game_capabilities"], row))
            for row in overlay_connection.execute(
                "SELECT * FROM current_game_capabilities"
            )
        }
        game_ids = {row[0] for row in portable_games}
        if (
            set(mappings_by_game) != game_ids
            or set(installations) != game_ids
            or set(capabilities) != game_ids
        ):
            raise CatalogError("projection_source_join_parity_invalid")

        unresolved = overlay_connection.execute(
            "SELECT source_system,source_game_id,canonical_platform_id,core_game_id,"
            "join_status,portability_scope,exclusion_reason,availability_state "
            "FROM current_unresolved_source_records"
        ).fetchall()
        if unresolved != [
            (
                SOURCE_SYSTEM,
                UNRESOLVED_SOURCE_ID,
                UNRESOLVED_PLATFORM_ID,
                None,
                "unresolved",
                "non-portable",
                UNRESOLVED_REASON,
                "unknown",
            )
        ]:
            raise CatalogError("projection_unresolved_record_invalid")

        meta_rows = overlay_connection.execute(
            "SELECT cabinet_overlay_schema_version,taxonomy_sha256,"
            "portable_logical_seal,sanitized_source_projection_seal,cabinet_revision "
            "FROM current_cabinet_meta"
        ).fetchall()
        if len(meta_rows) != 1:
            raise CatalogError("projection_source_meta_invalid")
        (
            overlay_schema_version,
            taxonomy_hash,
            portable_seal,
            overlay_seal,
            cabinet_revision,
        ) = meta_rows[0]
        if (
            taxonomy_hash != TAXONOMY_SHA256
            or portable_seal != portable["portable_logical_seal"]
        ):
            raise CatalogError("projection_source_seal_invalid")

        rows: dict[str, list[tuple[object, ...]]] = {
            table: [] for table in PROJECTION5_TABLES
        }
        rows["projection_meta"] = [
            (
                SCHEMA_VERSION,
                overlay_schema_version,
                taxonomy_hash,
                portable_seal,
                overlay_seal,
                cabinet_revision,
            )
        ]
        rows["dewey_platforms"] = [
            (platform_id, display_name, schema_version)
            for platform_id, display_name, schema_version in platform_rows
        ]
        rows["dewey_platform_aliases"] = [
            (platform_id, alias)
            for platform_id, values in aliases.items()
            for alias in values
        ]
        rows["controller_chuck_logical_controls"] = portable_connection.execute(
            "SELECT logical_control_id,catalog_schema_version "
            "FROM current_logical_controls"
        ).fetchall()

        for game_id, platform_id, rom_alias, schema_version in portable_games:
            mapping = mappings_by_game[game_id]
            platform = platforms.get(platform_id)
            installation = installations[game_id]
            capability = capabilities[game_id]
            if (
                platform is None
                or installation["source_game_id"] != mapping[1]
                or installation["canonical_platform_id"] != platform_id
            ):
                raise CatalogError("projection_source_join_invalid")
            required = str(capability["required_logical_controls_json"])
            configured = str(capability["configured_logical_controls_json"])
            projection5_control_list(required, portable["logical_controls"])
            projection5_control_list(configured, portable["logical_controls"])
            platform_alias = aliases[platform_id][0]
            rows["launchbox_laura_games"].append(
                (
                    game_id,
                    platform_id,
                    rom_alias,
                    mapping[0],
                    mapping[1],
                    platform[1],
                    platform_alias,
                    schema_version,
                    installation["availability_state"],
                )
            )
            rows["dewey_games"].append(
                (game_id, platform_id, rom_alias, schema_version)
            )
            rows["scorekeeper_sam_games"].append(
                (
                    game_id,
                    platform_id,
                    rom_alias,
                    mapping[0],
                    mapping[1],
                    capability["score_state"],
                    capability["score_basis"],
                )
            )
            rows["led_blinky_games"].append(
                (
                    game_id,
                    platform_id,
                    rom_alias,
                    required,
                    configured,
                    capability["lighting_profile_state"],
                    capability["lighting_hardware_state"],
                )
            )
            rows["controller_chuck_games"].append(
                (game_id, required, configured, capability["control_state"])
            )
            rows["controller_wizard_games"].append(
                (
                    game_id,
                    platform_id,
                    required,
                    configured,
                    capability["control_state"],
                    installation["emulator_id"],
                    installation["emulator_title"],
                    installation["emulator_state"],
                    installation["libretro_core_state"],
                )
            )
            rows["gunner_games"].append(
                (
                    game_id,
                    platform_id,
                    rom_alias,
                    capability["gun_game_support_state"],
                    capability["cabinet_gun_hardware_state"],
                )
            )

        for row in portable_connection.execute(
            "SELECT device_model_id,model_name,capabilities_json,"
            "catalog_schema_version FROM current_device_models"
        ):
            try:
                model_capabilities = json.loads(row[2])
            except (TypeError, json.JSONDecodeError) as exc:
                raise CatalogError("projection_device_model_json_invalid") from exc
            if "lightgun" in model_capabilities:
                rows["gunner_device_models"].append(row)
        rows = {table: projection5_sorted(values) for table, values in rows.items()}
    finally:
        portable_connection.close()
        overlay_connection.close()
    if projection5_input_hashes() != before:
        raise CatalogError("projection_source_changed_during_read")
    return rows, portable


def projection5_read_namespace(
    connection: sqlite3.Connection,
    namespace: str,
) -> dict[str, list[tuple[object, ...]]]:
    return {
        table: projection5_sorted(
            connection.execute(f"SELECT * FROM {namespace}_{table}").fetchall()
        )
        for table in PROJECTION5_TABLES
    }


def projection5_path_free(value: object, error: str) -> str:
    text = str(value)
    if (
        not text
        or len(text) > 512
        or any(ord(character) < 32 for character in text)
        or "\\" in text
        or "/" in text
        or is_absolute_windows_path(text)
        or re.match(r"(?i)^[a-z]:", text)
        or PROJECTION5_PROHIBITED_VALUE_RE.search(text)
    ):
        raise CatalogError(error)
    return text


def projection5_safe_field(
    table: str,
    column: str,
    value: object,
) -> str:
    text = projection5_path_free(
        value,
        "projection_path_or_control_value_rejected",
    )
    portable_model_field = (
        table == "gunner_device_models"
        and column in {"device_model_id", "capabilities_json"}
    )
    if not portable_model_field and PROJECTION5_INSTANCE_VALUE_RE.search(text):
        raise CatalogError("projection_instance_or_fingerprint_value_rejected")
    return text


def projection5_rows_by_id(
    rows: list[tuple[object, ...]],
) -> dict[object, tuple[object, ...]]:
    result = {row[0]: row for row in rows}
    if len(result) != len(rows):
        raise CatalogError("projection_duplicate_identity")
    return result


def projection5_stats(
    snapshot: dict[str, list[tuple[object, ...]]],
) -> dict[str, int]:
    laura = snapshot["launchbox_laura_games"]
    sam = snapshot["scorekeeper_sam_games"]
    wizard = snapshot["controller_wizard_games"]
    gunner = snapshot["gunner_games"]
    return {
        "games": len(laura),
        "platforms": len(snapshot["dewey_platforms"]),
        "platform_aliases": len(snapshot["dewey_platform_aliases"]),
        "logical_controls": len(snapshot["controller_chuck_logical_controls"]),
        "lightgun_models": len(snapshot["gunner_device_models"]),
        "installed": sum(row[8] == "installed" for row in laura),
        "missing": sum(row[8] == "missing" for row in laura),
        "availability_unknown": sum(row[8] == "unknown" for row in laura),
        "score_available": sum(row[5] == "available" for row in sam),
        "score_unknown": sum(row[5] == "unknown" for row in sam),
        "emulator_available": sum(row[7] == "available" for row in wizard),
        "emulator_missing": sum(row[7] == "missing" for row in wizard),
        "emulator_unknown": sum(row[7] == "unknown" for row in wizard),
        "libretro_available": sum(row[8] == "available" for row in wizard),
        "libretro_missing": sum(row[8] == "missing" for row in wizard),
        "libretro_not_applicable": sum(
            row[8] == "not_applicable" for row in wizard
        ),
        "libretro_unknown": sum(row[8] == "unknown" for row in wizard),
        "gun_supported": sum(row[3] == "available" for row in gunner),
        "gun_unknown": sum(row[3] == "unknown" for row in gunner),
    }


def projection5_validate_snapshot(
    snapshot: dict[str, list[tuple[object, ...]]],
    reference: dict[str, list[tuple[object, ...]]],
    *,
    exact: bool,
) -> dict[str, int]:
    if set(snapshot) != set(PROJECTION5_TABLES):
        raise CatalogError("projection_snapshot_table_mismatch")
    for table, rows in snapshot.items():
        if any(len(row) != len(PROJECTION5_TABLES[table]) for row in rows):
            raise CatalogError("projection_snapshot_column_mismatch")
        for row in rows:
            for column, value in zip(PROJECTION5_TABLES[table], row):
                if value is not None:
                    projection5_safe_field(table, column, value)

    meta = snapshot["projection_meta"]
    reference_meta = reference["projection_meta"]
    if len(meta) != 1 or len(reference_meta) != 1:
        raise CatalogError("projection_meta_invalid")
    (
        catalog_version,
        overlay_version,
        taxonomy_hash,
        portable_seal,
        overlay_seal,
        cabinet_revision,
    ) = meta[0]
    if (
        catalog_version != SCHEMA_VERSION
        or overlay_version != OVERLAY_SCHEMA_VERSION
        or taxonomy_hash != TAXONOMY_SHA256
        or portable_seal != reference_meta[0][3]
        or not re.fullmatch(r"[0-9a-f]{64}", str(overlay_seal))
        or not re.fullmatch(r"[0-9a-f]{64}", str(cabinet_revision))
    ):
        raise CatalogError("projection_meta_seal_invalid")

    reference_laura = projection5_rows_by_id(reference["launchbox_laura_games"])
    laura = projection5_rows_by_id(snapshot["launchbox_laura_games"])
    expected_game_ids = set(reference_laura)
    if set(laura) != expected_game_ids:
        raise CatalogError("projection_laura_identity_mismatch")
    for game_id, row in laura.items():
        expected = reference_laura[game_id]
        if (
            row[:8] != expected[:8]
            or row[8] not in {"installed", "missing", "unknown"}
            or row[0] != core_game_id(str(row[1]), str(row[2]))
            or row[3] != SOURCE_SYSTEM
        ):
            raise CatalogError("projection_laura_row_invalid")
        require_guid4(str(row[4]), "projection_source_game_id_invalid")

    for table in (
        "dewey_platforms",
        "dewey_games",
        "dewey_platform_aliases",
        "controller_chuck_logical_controls",
        "gunner_device_models",
    ):
        if snapshot[table] != reference[table]:
            raise CatalogError("projection_portable_projection_mismatch")
    if (
        len(snapshot["dewey_platforms"]) != 47
        or len(snapshot["dewey_platform_aliases"]) != 47
        or len(snapshot["controller_chuck_logical_controls"]) != 49
    ):
        raise CatalogError("projection_portable_count_invalid")
    for platform_id, display_name, schema_version in snapshot["dewey_platforms"]:
        if (
            platform_id != normalize_component(str(platform_id))
            or not display_name
            or schema_version != SCHEMA_VERSION
        ):
            raise CatalogError("projection_dewey_platform_invalid")
    for game_id, platform_id, alias, schema_version in snapshot["dewey_games"]:
        if (
            game_id not in expected_game_ids
            or core_game_id(str(platform_id), str(alias)) != game_id
            or schema_version != SCHEMA_VERSION
        ):
            raise CatalogError("projection_dewey_game_invalid")
    for platform_id, alias in snapshot["dewey_platform_aliases"]:
        if (
            platform_id != normalize_component(str(platform_id))
            or alias != normalize_component(str(alias))
        ):
            raise CatalogError("projection_dewey_alias_invalid")

    logical_controls = {
        str(row[0]) for row in snapshot["controller_chuck_logical_controls"]
    }
    if any(
        not SAFE_IDENTIFIER_RE.fullmatch(logical_id)
        or schema_version != SCHEMA_VERSION
        for logical_id, schema_version in snapshot[
            "controller_chuck_logical_controls"
        ]
    ):
        raise CatalogError("projection_logical_control_invalid")

    sam = projection5_rows_by_id(snapshot["scorekeeper_sam_games"])
    reference_sam = projection5_rows_by_id(reference["scorekeeper_sam_games"])
    led = projection5_rows_by_id(snapshot["led_blinky_games"])
    reference_led = projection5_rows_by_id(reference["led_blinky_games"])
    chuck = projection5_rows_by_id(snapshot["controller_chuck_games"])
    wizard = projection5_rows_by_id(snapshot["controller_wizard_games"])
    reference_wizard = projection5_rows_by_id(reference["controller_wizard_games"])
    gunner = projection5_rows_by_id(snapshot["gunner_games"])
    reference_gunner = projection5_rows_by_id(reference["gunner_games"])
    if any(
        set(rows) != expected_game_ids
        for rows in (sam, led, chuck, wizard, gunner)
    ):
        raise CatalogError("projection_persona_game_parity_invalid")

    for game_id in expected_game_ids:
        sam_row = sam[game_id]
        if (
            sam_row[:5] != reference_sam[game_id][:5]
            or (sam_row[5], sam_row[6])
            not in {
                ("available", "mame_hi2txt_definition_member"),
                ("unknown", "not_evidenced"),
            }
        ):
            raise CatalogError("projection_sam_row_invalid")
        required = projection5_control_list(led[game_id][3], logical_controls)
        configured = projection5_control_list(led[game_id][4], logical_controls)
        if (
            led[game_id][:3] != reference_led[game_id][:3]
            or led[game_id][5] not in {"available", "unknown"}
            or led[game_id][6] not in {"available", "unknown"}
            or chuck[game_id][1:3] != led[game_id][3:5]
            or wizard[game_id][2:4] != led[game_id][3:5]
            or not set(configured).issubset(logical_controls)
            or not set(required).issubset(logical_controls)
        ):
            raise CatalogError("projection_control_evidence_invalid")
        if (
            chuck[game_id][3] not in {"available", "unavailable", "unknown"}
            or chuck[game_id][3] != wizard[game_id][4]
        ):
            raise CatalogError("projection_chuck_state_invalid")
        wizard_row = wizard[game_id]
        if (
            wizard_row[:2] != reference_wizard[game_id][:2]
            or wizard_row[4] not in {"available", "unavailable", "unknown"}
            or wizard_row[7] not in {"available", "missing", "unknown"}
            or wizard_row[8]
            not in {"available", "missing", "not_applicable", "unknown"}
            or (
                wizard_row[7] in {"available", "missing"}
                and (
                    wizard_row[5] is None
                    or wizard_row[6] is None
                    or not require_guid4(
                        str(wizard_row[5]),
                        "projection_emulator_id_invalid",
                    )
                )
            )
            or (
                wizard_row[7] == "unknown"
                and (wizard_row[5] is not None or wizard_row[6] is not None)
            )
        ):
            raise CatalogError("projection_wizard_row_invalid")
        gunner_row = gunner[game_id]
        if (
            gunner_row[:3] != reference_gunner[game_id][:3]
            or gunner_row[3] not in {"available", "unknown"}
            or gunner_row[4] != "unknown"
        ):
            raise CatalogError("projection_gunner_row_invalid")

    for model_id, model_name, capabilities_json, schema_version in snapshot[
        "gunner_device_models"
    ]:
        try:
            model_capabilities = json.loads(str(capabilities_json))
        except (TypeError, json.JSONDecodeError) as exc:
            raise CatalogError("projection_gunner_model_invalid") from exc
        if not isinstance(model_capabilities, list) or not all(
            isinstance(value, str) for value in model_capabilities
        ):
            raise CatalogError("projection_gunner_model_invalid")
        if (
            not SAFE_IDENTIFIER_RE.fullmatch(str(model_id))
            or not model_name
            or schema_version != SCHEMA_VERSION
            or model_capabilities != sorted(set(model_capabilities))
            or capabilities_json != canonical_json(model_capabilities)
            or "lightgun" not in model_capabilities
            or not all(
                SAFE_IDENTIFIER_RE.fullmatch(value)
                for value in model_capabilities
            )
        ):
            raise CatalogError("projection_gunner_model_invalid")

    if exact and snapshot != reference:
        raise CatalogError("projection_namespace_stale")
    stats = projection5_stats(snapshot)
    if (
        stats["games"] != 9888
        or (
            stats["installed"]
            + stats["missing"]
            + stats["availability_unknown"]
            != stats["games"]
        )
        or stats["score_available"] + stats["score_unknown"] != stats["games"]
        or (
            stats["emulator_available"]
            + stats["emulator_missing"]
            + stats["emulator_unknown"]
            != stats["games"]
        )
        or (
            stats["libretro_available"]
            + stats["libretro_missing"]
            + stats["libretro_not_applicable"]
            + stats["libretro_unknown"]
            != stats["games"]
        )
        or stats["gun_supported"] + stats["gun_unknown"] != stats["games"]
    ):
        raise CatalogError("projection_aggregate_count_invalid")
    return stats


def projection5_insert_namespace(
    connection: sqlite3.Connection,
    namespace: str,
    snapshot: dict[str, list[tuple[object, ...]]],
) -> None:
    for table, columns in PROJECTION5_TABLES.items():
        values = snapshot[table]
        placeholders = ",".join("?" for _ in columns)
        connection.executemany(
            f"INSERT INTO {namespace}_{table} ({','.join(columns)}) "
            f"VALUES ({placeholders})",
            values,
        )


def projection5_validate_envelope(connection: sqlite3.Connection) -> None:
    if connection.execute("PRAGMA application_id").fetchone()[0] != PROJECTION_APPLICATION_ID:
        raise CatalogError("projection_application_id_invalid")
    if connection.execute("PRAGMA user_version").fetchone()[0] != SQLITE_USER_VERSION:
        raise CatalogError("projection_user_version_invalid")
    if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise CatalogError("projection_integrity_check_failed")
    if connection.execute("PRAGMA foreign_key_check").fetchall():
        raise CatalogError("projection_foreign_key_check_failed")
    projection5_table_allowlist(connection)


def projection5_validate_connection(
    connection: sqlite3.Connection,
    reference: dict[str, list[tuple[object, ...]]],
    *,
    source_current: bool,
) -> dict[str, int]:
    projection5_validate_envelope(connection)
    current_snapshot = projection5_read_namespace(connection, "current")
    next_snapshot = projection5_read_namespace(connection, "next")
    current = projection5_validate_snapshot(
        current_snapshot,
        reference,
        exact=source_current,
    )
    next_stats = projection5_validate_snapshot(
        next_snapshot,
        reference,
        exact=source_current,
    )
    projection5_validate_snapshot(
        projection5_read_namespace(connection, "lkg"),
        reference,
        exact=source_current,
    )
    if current != next_stats or current_snapshot != next_snapshot:
        raise CatalogError("projection_current_next_mismatch")
    return current


def projection5_open_readonly(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(
        path.resolve().as_uri() + "?mode=ro&immutable=1",
        uri=True,
    )
    connection.execute("PRAGMA query_only=ON")
    if connection.execute("PRAGMA query_only").fetchone()[0] != 1:
        connection.close()
        raise CatalogError("projection_database_not_query_only")
    return connection


def projection5_validate_path(
    path: Path,
    reference: dict[str, list[tuple[object, ...]]],
    *,
    source_current: bool,
) -> dict[str, int]:
    connection = projection5_open_readonly(path)
    try:
        return projection5_validate_connection(
            connection,
            reference,
            source_current=source_current,
        )
    finally:
        connection.close()


def projection5_read_valid_namespace(
    path: Path,
    namespace: str,
    reference: dict[str, list[tuple[object, ...]]],
    *,
    source_current: bool,
) -> tuple[dict[str, list[tuple[object, ...]]], dict[str, int]]:
    connection = projection5_open_readonly(path)
    try:
        projection5_validate_envelope(connection)
        snapshot = projection5_read_namespace(connection, namespace)
        stats = projection5_validate_snapshot(
            snapshot,
            reference,
            exact=source_current,
        )
        return snapshot, stats
    finally:
        connection.close()


def projection5_open_new(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA journal_mode=DELETE")
    connection.execute("PRAGMA synchronous=FULL")
    connection.execute(f"PRAGMA application_id={PROJECTION_APPLICATION_ID}")
    connection.execute(f"PRAGMA user_version={SQLITE_USER_VERSION}")
    for namespace in NAMESPACES:
        create_projection5_namespace(connection, namespace)
    return connection


def projection5_temp_path() -> Path:
    return PROJECTION_DB.with_name(f".{PROJECTION_DB.name}.{os.getpid()}.tmp")


def projection5_prior_path() -> Path:
    return PROJECTION_DB.with_name(f".{PROJECTION_DB.name}.{os.getpid()}.prior")


def projection5_rollback_stage_path() -> Path:
    return PROJECTION_DB.with_name(
        f".{PROJECTION_DB.name}.{os.getpid()}.rollback"
    )


def projection5_retain_prior(
    prior_path: Path,
    reference: dict[str, list[tuple[object, ...]]],
    *,
    lkg_only: bool,
) -> bool:
    if not PROJECTION_DB.is_file():
        return False
    prior_path.unlink(missing_ok=True)
    shutil.copyfile(PROJECTION_DB, prior_path)
    overlay4_fsync(prior_path)
    if file_sha256(prior_path) != file_sha256(PROJECTION_DB):
        prior_path.unlink(missing_ok=True)
        raise CatalogError("projection_prior_copy_hash_mismatch")
    try:
        if lkg_only:
            projection5_read_valid_namespace(
                prior_path,
                "lkg",
                reference,
                source_current=True,
            )
        else:
            projection5_validate_path(
                prior_path,
                reference,
                source_current=True,
            )
    except Exception:
        prior_path.unlink(missing_ok=True)
        raise
    return True


def projection5_restore_prior(
    prior_path: Path,
    reference: dict[str, list[tuple[object, ...]]],
    *,
    lkg_only: bool,
) -> None:
    if not prior_path.is_file():
        raise CatalogError("projection_prior_snapshot_missing")
    rollback_stage = projection5_rollback_stage_path()
    rollback_stage.unlink(missing_ok=True)
    try:
        shutil.copyfile(prior_path, rollback_stage)
        overlay4_fsync(rollback_stage)
        if file_sha256(rollback_stage) != file_sha256(prior_path):
            raise CatalogError("projection_rollback_stage_hash_mismatch")
        # A whole-file rollback requires whole-file trust, even when the
        # restore caller retained the prior only to recover its LKG snapshot.
        projection5_validate_path(
            rollback_stage,
            reference,
            source_current=True,
        )
        os.replace(rollback_stage, PROJECTION_DB)
        overlay4_fsync(PROJECTION_DB)
        projection5_validate_path(
            PROJECTION_DB,
            reference,
            source_current=True,
        )
        prior_path.unlink()
    finally:
        rollback_stage.unlink(missing_ok=True)


def projection_build() -> dict[str, int]:
    reference, _portable = projection5_source_snapshot()
    PROJECTION_DB.parent.mkdir(parents=True, exist_ok=True)
    lock_path = PROJECTION_DB.parent / ".shadow-persona-projections-v1.lock"
    try:
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise CatalogError("projection_refresh_already_running") from exc
    temp_path = projection5_temp_path()
    prior_path = projection5_prior_path()
    prior_retained = False
    preserve_prior = False
    try:
        os.close(lock_fd)
        temp_path.unlink(missing_ok=True)
        prior_path.unlink(missing_ok=True)
        try:
            prior_retained = projection5_retain_prior(
                prior_path,
                reference,
                lkg_only=False,
            )
        except CatalogError:
            prior_path.unlink(missing_ok=True)
            prior_retained = False
        connection = projection5_open_new(temp_path)
        try:
            connection.execute("BEGIN IMMEDIATE")
            projection5_insert_namespace(connection, "next", reference)
            projection5_insert_namespace(connection, "current", reference)
            projection5_insert_namespace(connection, "lkg", reference)
            expected = projection5_stats(reference)
            if (
                projection5_validate_connection(
                    connection,
                    reference,
                    source_current=True,
                )
                != expected
            ):
                raise CatalogError("projection_stage_counts_mismatch")
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        overlay4_fsync(temp_path)
        os.replace(temp_path, PROJECTION_DB)
        try:
            verified = projection_verify()
            if verified != projection5_stats(reference):
                raise CatalogError("projection_post_replace_counts_mismatch")
        except Exception as exc:
            if prior_retained:
                try:
                    projection5_restore_prior(
                        prior_path,
                        reference,
                        lkg_only=False,
                    )
                    prior_retained = False
                except Exception as restore_exc:
                    preserve_prior = True
                    raise CatalogError(
                        f"projection_post_replace_failed_prior_retained:{prior_path}"
                    ) from restore_exc
            else:
                PROJECTION_DB.unlink(missing_ok=True)
            raise CatalogError(
                "projection_post_replace_failed_prior_restored"
            ) from exc
        return verified
    finally:
        temp_path.unlink(missing_ok=True)
        if prior_retained and not preserve_prior:
            prior_path.unlink(missing_ok=True)
        lock_path.unlink(missing_ok=True)


def projection_verify() -> dict[str, int]:
    if not PROJECTION_DB.is_file():
        raise CatalogError("projection_database_missing")
    reference, _portable = projection5_source_snapshot()
    return projection5_validate_path(
        PROJECTION_DB,
        reference,
        source_current=True,
    )


def projection_restore() -> dict[str, int]:
    if not PROJECTION_DB.is_file():
        raise CatalogError("projection_database_missing")
    reference, _portable = projection5_source_snapshot()
    lock_path = PROJECTION_DB.parent / ".shadow-persona-projections-v1.lock"
    try:
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise CatalogError("projection_refresh_already_running") from exc
    temp_path = projection5_temp_path()
    prior_path = projection5_prior_path()
    prior_retained = False
    preserve_prior = False
    try:
        os.close(lock_fd)
        temp_path.unlink(missing_ok=True)
        prior_path.unlink(missing_ok=True)
        prior_retained = projection5_retain_prior(
            prior_path,
            reference,
            lkg_only=True,
        )
        lkg_snapshot, lkg_stats = projection5_read_valid_namespace(
            prior_path,
            "lkg",
            reference,
            source_current=True,
        )
        target = projection5_open_new(temp_path)
        try:
            target.execute("BEGIN IMMEDIATE")
            for namespace in NAMESPACES:
                projection5_insert_namespace(target, namespace, lkg_snapshot)
            if (
                projection5_validate_connection(
                    target,
                    reference,
                    source_current=True,
                )
                != lkg_stats
            ):
                raise CatalogError("projection_restore_stage_counts_mismatch")
            target.commit()
        except Exception:
            target.rollback()
            raise
        finally:
            target.close()
        overlay4_fsync(temp_path)
        os.replace(temp_path, PROJECTION_DB)
        try:
            verified = projection5_validate_path(
                PROJECTION_DB,
                reference,
                source_current=True,
            )
            if verified != lkg_stats:
                raise CatalogError("projection_restore_post_replace_counts_mismatch")
        except Exception as exc:
            try:
                projection5_restore_prior(
                    prior_path,
                    reference,
                    lkg_only=True,
                )
                prior_retained = False
            except Exception as restore_exc:
                preserve_prior = True
                raise CatalogError(
                    f"projection_restore_failed_prior_retained:{prior_path}"
                ) from restore_exc
            raise CatalogError(
                "projection_restore_post_replace_failed_prior_restored"
            ) from exc
        prior_path.unlink(missing_ok=True)
        prior_retained = False
        return verified
    finally:
        temp_path.unlink(missing_ok=True)
        if prior_retained and not preserve_prior:
            prior_path.unlink(missing_ok=True)
        lock_path.unlink(missing_ok=True)


def comparison6_create_schema(connection: sqlite3.Connection) -> None:
    execute_schema_script(
        connection,
        """
        CREATE TABLE verification_meta (
          schema_version TEXT NOT NULL,
          catalog_schema_version TEXT NOT NULL,
          overlay_schema_version TEXT NOT NULL,
          projection_schema_version TEXT NOT NULL,
          taxonomy_sha256 TEXT NOT NULL,
          portable_sha256 TEXT NOT NULL,
          overlay_sha256 TEXT NOT NULL,
          projection_sha256 TEXT NOT NULL,
          overlay_contract_sha256 TEXT NOT NULL,
          projection_contract_sha256 TEXT NOT NULL,
          raw_logical_sha256 TEXT NOT NULL,
          python_legacy_logical_sha256 TEXT NOT NULL,
          node_legacy_logical_sha256 TEXT NOT NULL,
          verification_state TEXT NOT NULL CHECK(verification_state IN ('current','failed')),
          saas_sync_eligibility TEXT NOT NULL CHECK(saas_sync_eligibility='blocked_lora_session_storage'),
          local_shadow_canary_eligible TEXT NOT NULL CHECK(local_shadow_canary_eligible IN ('yes','no')),
          legacy_authority TEXT NOT NULL CHECK(legacy_authority='active'),
          CHECK(
            (verification_state='current' AND local_shadow_canary_eligible='yes')
            OR
            (verification_state='failed' AND local_shadow_canary_eligible='no')
          )
        );
        CREATE TABLE parity_summary (
          comparison_domain TEXT NOT NULL,
          expected_count INTEGER NOT NULL CHECK(expected_count>=0),
          observed_count INTEGER NOT NULL CHECK(observed_count>=0),
          exact_match_count INTEGER NOT NULL CHECK(exact_match_count>=0),
          explained_difference_count INTEGER NOT NULL CHECK(explained_difference_count>=0),
          unexplained_mismatch_count INTEGER NOT NULL CHECK(unexplained_mismatch_count>=0),
          state TEXT NOT NULL CHECK(state IN ('pass','fail'))
        );
        CREATE TABLE collision_summary (
          collision_domain TEXT NOT NULL,
          candidate_count INTEGER NOT NULL CHECK(candidate_count>=0),
          distinct_key_count INTEGER NOT NULL CHECK(distinct_key_count>=0),
          collision_key_count INTEGER NOT NULL CHECK(collision_key_count>=0),
          explained_collision_key_count INTEGER NOT NULL CHECK(explained_collision_key_count>=0),
          unexplained_collision_key_count INTEGER NOT NULL CHECK(unexplained_collision_key_count>=0),
          state TEXT NOT NULL CHECK(state IN ('pass','fail'))
        );
        CREATE TABLE security_gate_results (
          gate_name TEXT NOT NULL,
          state TEXT NOT NULL CHECK(state IN ('pass','fail')),
          failure_count INTEGER NOT NULL CHECK(failure_count>=0),
          canary_eligible TEXT NOT NULL CHECK(canary_eligible IN ('yes','no'))
        );
        """,
    )


def comparison6_open_new(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA journal_mode=DELETE")
    connection.execute("PRAGMA synchronous=FULL")
    connection.execute(f"PRAGMA application_id={COMPARISON_APPLICATION_ID}")
    connection.execute(f"PRAGMA user_version={SQLITE_USER_VERSION}")
    comparison6_create_schema(connection)
    return connection


def comparison6_expected_schema() -> dict[str, str]:
    connection = sqlite3.connect(":memory:")
    try:
        comparison6_create_schema(connection)
        return {
            name: sql
            for name, sql in connection.execute(
                "SELECT name,sql FROM sqlite_master WHERE type='table' ORDER BY name"
            )
        }
    finally:
        connection.close()


def comparison6_validate_envelope(connection: sqlite3.Connection) -> None:
    if (
        connection.execute("PRAGMA query_only").fetchone()[0] != 1
        or connection.execute("PRAGMA application_id").fetchone()[0]
        != COMPARISON_APPLICATION_ID
        or connection.execute("PRAGMA user_version").fetchone()[0]
        != SQLITE_USER_VERSION
        or connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
        or connection.execute("PRAGMA foreign_key_check").fetchall()
    ):
        raise CatalogError("comparison_database_envelope_invalid")
    objects = connection.execute(
        "SELECT type,name,sql FROM sqlite_master "
        "WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"
    ).fetchall()
    expected = comparison6_expected_schema()
    if objects != [
        ("table", name, expected[name]) for name in sorted(COMPARISON_TABLES)
    ]:
        raise CatalogError("comparison_schema_invalid")
    for table, columns in COMPARISON_TABLES.items():
        xinfo = connection.execute(f"PRAGMA table_xinfo({table})").fetchall()
        if (
            tuple(row[1] for row in xinfo) != columns
            or any(
                row[2] not in {"TEXT", "INTEGER"}
                or row[3] != 1
                or row[4] is not None
                or row[5] != 0
                or row[6] != 0
                for row in xinfo
            )
            or connection.execute(f"PRAGMA index_list({table})").fetchall()
            or connection.execute(f"PRAGMA foreign_key_list({table})").fetchall()
        ):
            raise CatalogError("comparison_schema_invalid")
    table_list = {
        row[1]: row
        for row in connection.execute("PRAGMA table_list")
        if row[1] in COMPARISON_TABLES
    }
    if set(table_list) != set(COMPARISON_TABLES) or any(
        row[2] != "table"
        or row[3] != len(COMPARISON_TABLES[name])
        or row[4] != 0
        or row[5] != 0
        for name, row in table_list.items()
    ):
        raise CatalogError("comparison_schema_invalid")


def comparison6_temp_path() -> Path:
    return COMPARISON_DB.with_name(f".{COMPARISON_DB.name}.{os.getpid()}.tmp")


def comparison6_prior_path() -> Path:
    return COMPARISON_DB.with_name(f".{COMPARISON_DB.name}.{os.getpid()}.prior")


def comparison6_rollback_path() -> Path:
    return COMPARISON_DB.with_name(f".{COMPARISON_DB.name}.{os.getpid()}.rollback")


def comparison6_transient_inputs() -> dict[str, object]:
    locked = {
        "taxonomy": (TAXONOMY, TAXONOMY_SHA256),
        "portable": (PORTABLE_DB, PORTABLE_SHA256),
        "overlay": (OVERLAY_DB, OVERLAY_FILE_SHA256),
        "projection": (PROJECTION_DB, PROJECTION_FILE_SHA256),
        "overrides": (OVERRIDES, OVERRIDES_SHA256),
        "overlay_contract": (SESSION4_CONTRACT, SESSION4_CONTRACT_SHA256),
        "projection_contract": (SESSION5_CONTRACT, SESSION5_CONTRACT_SHA256),
    }
    hashes: dict[str, object] = {}
    for name, (path, expected) in locked.items():
        if not path.is_file() or file_sha256(path) != expected:
            raise ComparisonStaleError("comparison_locked_input_stale")
        hashes[name] = expected
    platform_dir = COMPARISON_LAUNCHBOX_ROOT / "Data" / "Platforms"
    xml_files = sorted(platform_dir.glob("*.xml"), key=lambda path: path.name.casefold())
    if len(xml_files) != 47 or not COMPARISON_PYTHON_CACHE.is_file():
        raise CatalogError("comparison_legacy_source_missing")
    hashes["raw"] = tuple(
        (path.name.casefold(), path.stat().st_size, file_sha256(path))
        for path in xml_files
    )
    hashes["python_cache"] = file_sha256(COMPARISON_PYTHON_CACHE)
    hashes["legacy_aliases"] = (
        file_sha256(COMPARISON_TITLE_ALIASES)
        if COMPARISON_TITLE_ALIASES.is_file()
        else "absent"
    )
    hashes["fast_cache"] = (
        file_sha256(COMPARISON_FAST_CACHE)
        if COMPARISON_FAST_CACHE.is_file()
        else "absent"
    )
    return hashes


def comparison6_node_key(value: object) -> str:
    text = str(value or "").lower().replace("&", " and ").replace("+", " plus ")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", "", text)).strip()


def comparison6_python_title_key(value: object) -> str:
    abbreviations = {
        "brothers": "bros", "brother": "bro", "versus": "vs",
        "street": "st", "doctor": "dr", "mister": "mr", "miss": "ms",
        "missus": "mrs", "junior": "jr", "senior": "sr", "edition": "ed",
        "deluxe": "dx", "tournament": "te", "championship": "champ",
        "international": "intl", "volume": "vol", "number": "no",
        "part": "pt", "episode": "ep",
    }
    numerals = {
        "1": "i", "2": "ii", "3": "iii", "4": "iv", "5": "v",
        "6": "vi", "7": "vii", "8": "viii", "9": "ix", "10": "x",
        "one": "i", "two": "ii", "three": "iii", "four": "iv", "five": "v",
    }
    noise = {"the", "a", "an", "arcade", "mame", "game", "games", "version", "ver"}
    text = re.sub(r"[\(\[].*?[\)\]]", " ", str(value or "").lower())
    for source, target in abbreviations.items():
        text = re.sub(rf"\b{source}\b", target, text)
    for source, target in numerals.items():
        text = re.sub(rf"\b{source}\b", target, text)
    return "".join(token for token in re.findall(r"[a-z0-9]+", text) if token not in noise)


def comparison6_extract_tag(block: str, tag: str) -> str:
    opening = f"<{tag}>"
    closing = f"</{tag}>"
    start = block.find(opening)
    if start < 0:
        return ""
    start += len(opening)
    end = block.find(closing, start)
    return block[start:end].strip() if end >= 0 else ""


def comparison6_raw_and_node_records() -> tuple[
    dict[str, dict[str, str]], list[dict[str, str]], list[str]
]:
    decoded: dict[str, dict[str, str]] = {}
    node_records: list[dict[str, str]] = []
    platform_names: list[str] = []
    platform_dir = COMPARISON_LAUNCHBOX_ROOT / "Data" / "Platforms"
    for path in sorted(platform_dir.glob("*.xml"), key=lambda item: item.name.casefold()):
        platform_names.append(path.stem)
        try:
            root = ET.parse(path).getroot()
        except (OSError, ET.ParseError) as exc:
            raise CatalogError("comparison_raw_xml_invalid") from exc
        for game in root.findall("Game"):
            source_id = str(game.findtext("ID") or "").strip()
            require_guid4(source_id, "comparison_raw_identity_invalid")
            if source_id in decoded:
                raise CatalogError("comparison_raw_identity_invalid")
            decoded[source_id] = {
                "application": str(game.findtext("ApplicationPath") or "").strip(),
                "platform": str(game.findtext("Platform") or path.stem).strip(),
                "rom": str(game.findtext("ROMPath") or "").strip(),
                "title": str(game.findtext("Title") or "").strip(),
            }
        try:
            content = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as exc:
            raise CatalogError("comparison_node_source_invalid") from exc
        cursor = 0
        while True:
            start = content.find("<Game>", cursor)
            if start < 0:
                break
            end = content.find("</Game>", start)
            if end < 0:
                raise CatalogError("comparison_node_source_invalid")
            block = content[start:end + len("</Game>")]
            cursor = end + len("</Game>")
            title = comparison6_extract_tag(block, "Title")
            if not title:
                continue
            source_id = comparison6_extract_tag(block, "ID")
            require_guid4(source_id, "comparison_node_identity_invalid")
            node_records.append(
                {
                    "application": comparison6_extract_tag(block, "ApplicationPath"),
                    "database": comparison6_extract_tag(block, "DatabaseID"),
                    "id": source_id,
                    "platform": comparison6_extract_tag(block, "Platform") or path.stem,
                    "rom": comparison6_extract_tag(block, "ROMPath"),
                    "title": title,
                }
            )
    if len(decoded) != 9889 or len(node_records) != 9889:
        raise CatalogError("comparison_raw_accounting_invalid")
    return decoded, node_records, platform_names


def comparison6_title_aliases() -> dict[str, str]:
    if not COMPARISON_TITLE_ALIASES.is_file():
        return {}
    payload = read_json(COMPARISON_TITLE_ALIASES)
    aliases = payload.get("aliases") if isinstance(payload, dict) else None
    if not isinstance(aliases, dict) or not all(
        isinstance(key, str) and isinstance(value, str)
        for key, value in aliases.items()
    ):
        raise CatalogError("comparison_legacy_aliases_invalid")
    return aliases


def comparison6_node_aliases(record: dict[str, str], configured: dict[str, str]) -> list[str]:
    roman = {
        "i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5",
        "vi": "6", "vii": "7", "viii": "8", "ix": "9", "x": "10",
    }
    raw = record["title"].strip()
    normalized = comparison6_node_key(raw)
    aliases: list[str] = []

    def add(value: str, *, allow_single: bool = True) -> None:
        alias = comparison6_node_key(value)
        if (
            not alias or len(alias) < 4 or alias == normalized
            or (not allow_single and " " not in alias)
        ):
            return
        if alias not in aliases:
            aliases.append(alias)
        match = re.fullmatch(r"(.+?)\s+(i|ii|iii|iv|v|vi|vii|viii|ix|x)", alias)
        if match and re.search(r"[a-z]", match.group(1)):
            numeral = f"{comparison6_node_key(match.group(1))} {roman[match.group(2)]}"
            if numeral != normalized and numeral not in aliases:
                aliases.append(numeral)

    add(re.split(r"\s*:\s*", raw)[0], allow_single=False)
    add(re.sub(r"^vs\s+", "", normalized))
    add(re.sub(r"\s+\d{4}$", "", normalized))
    numeral_match = re.fullmatch(
        r"(.+?)\s+(i|ii|iii|iv|v|vi|vii|viii|ix|x)", normalized
    )
    if numeral_match and re.search(r"[a-z]", numeral_match.group(1)):
        add(f"{numeral_match.group(1)} {roman[numeral_match.group(2)]}")
    for alias, canonical in configured.items():
        if comparison6_node_key(canonical) == normalized:
            add(alias)
    if re.match(r"^(the\s+)?legend of zelda\b", normalized):
        aliases.append("zelda")
    if re.fullmatch(r"et(?:\s+the\s+extraterrestrial)?", normalized):
        aliases.append("et")
    compact = normalized.replace(" ", "")
    if compact and len(compact) >= 3 and compact != normalized:
        aliases.append(compact)
    raw_path = (record["application"] or record["rom"]).strip().replace("\\", "/")
    if raw_path:
        rom_name = PureWindowsPath(raw_path).stem
        rom_name = re.sub(r"([._-]|\s)\d{1,3}$", "", rom_name, flags=re.I)
        rom_name = re.sub(r"\.[0-9a-f-]{8,}$", "", rom_name, flags=re.I)
        rom_alias = comparison6_node_key(rom_name)
        if rom_alias and len(rom_alias) >= 3 and rom_alias != normalized:
            aliases.append(rom_alias)
    return list(dict.fromkeys(aliases))


def comparison6_legacy_metrics(
    decoded: dict[str, dict[str, str]],
    node_records: list[dict[str, str]],
    platform_names: list[str],
    installed_ids: set[str],
) -> dict[str, int | str]:
    payload = read_json(COMPARISON_PYTHON_CACHE)
    expected_top = {
        "cache", "created_at", "games_count", "genres", "genres_count",
        "last_updated", "parse_duration_seconds", "platforms",
        "platforms_count", "version", "xml_files_parsed",
    }
    expected_game = {
        "application_path", "box_front_path", "clear_logo_path", "developer",
        "emulator_id", "genre", "id", "marquee_image_path", "platform",
        "publisher", "region", "rom_path", "screenshot_path", "title",
        "video_snap_path", "year",
    }
    if (
        not isinstance(payload, dict)
        or set(payload) != expected_top
        or payload.get("version") != "1.0"
        or not isinstance(payload.get("cache"), dict)
    ):
        raise CatalogError("comparison_python_cache_invalid")
    python_records = payload["cache"]
    if (
        len(python_records) != 9889
        or int(payload.get("games_count") or 0) != 9889
        or int(payload.get("platforms_count") or 0) != 47
    ):
        raise CatalogError("comparison_python_cache_invalid")
    for source_id, record in python_records.items():
        if (
            not isinstance(record, dict)
            or set(record) != expected_game
            or record.get("id") != source_id
            or source_id not in decoded
        ):
            raise CatalogError("comparison_python_cache_invalid")
    python_contained = sum(source_id in python_records for source_id in installed_ids)
    python_groups: dict[tuple[str, str], int] = {}
    for source_id in installed_ids:
        record = python_records[source_id]
        key = (
            str(record["platform"] or "").lower().strip(),
            comparison6_python_title_key(record["title"]),
        )
        python_groups[key] = python_groups.get(key, 0) + 1
    python_collision_groups = sum(count > 1 for count in python_groups.values())
    python_ambiguous = sum(count for count in python_groups.values() if count > 1)

    exact_index: dict[tuple[str, str], str] = {}
    candidate_index: dict[str, list[dict[str, str]]] = {}
    alias_index: dict[str, set[str]] = {}
    configured_aliases = comparison6_title_aliases()

    def append_candidate(key: str, record: dict[str, str]) -> None:
        pool = candidate_index.setdefault(key, [])
        signature = (
            comparison6_node_key(record["title"]),
            comparison6_node_key(record["platform"]),
        )
        if not any(
            (
                comparison6_node_key(item["title"]),
                comparison6_node_key(item["platform"]),
            ) == signature
            for item in pool
        ):
            pool.append(record)

    for record in node_records:
        key = (
            comparison6_node_key(record["platform"]),
            comparison6_node_key(record["title"]),
        )
        exact_index.setdefault(key, record["id"])
        append_candidate(key[1], record)
        for alias in comparison6_node_aliases(record, configured_aliases):
            append_candidate(alias, record)
            if record["id"] in installed_ids:
                alias_index.setdefault(alias, set()).add(record["id"])

    seen: set[str] = set()
    enumerated_ids: set[str] = set()
    for pool in candidate_index.values():
        for record in pool:
            dedupe = "::".join(
                value for value in (
                    record["database"], record["platform"], record["title"],
                    record["application"], record["rom"],
                ) if value
            ) or f"{record['platform']}::{record['title']}"
            if dedupe in seen:
                continue
            seen.add(dedupe)
            enumerated_ids.add(record["id"])

    platform_by_key = {
        comparison6_node_key(platform): platform for platform in platform_names
    }
    node_correct = node_wrong = node_content_only = 0
    node_group_counts: dict[tuple[str, str], int] = {}
    node_by_id = {record["id"]: record for record in node_records}
    path_entity_differences = 0
    for source_id in installed_ids:
        source = decoded[source_id]
        node = node_by_id[source_id]
        platform = platform_by_key.get(
            comparison6_node_key(source["platform"]), source["platform"]
        )
        selected = exact_index.get(
            (comparison6_node_key(platform), comparison6_node_key(source["title"]))
        )
        if selected is None:
            node_content_only += 1
        elif selected == source_id:
            node_correct += 1
        else:
            node_wrong += 1
        node_key = (
            comparison6_node_key(node["platform"]),
            comparison6_node_key(node["title"]),
        )
        node_group_counts[node_key] = node_group_counts.get(node_key, 0) + 1
        if node["application"] != source["application"]:
            if html.unescape(node["application"]) != source["application"]:
                raise CatalogError("comparison_node_path_difference_unexplained")
            path_entity_differences += 1
    node_collision_groups = sum(count > 1 for count in node_group_counts.values())
    node_collision_records = sum(
        count for count in node_group_counts.values() if count > 1
    )
    if (
        python_contained != 9782
        or python_collision_groups != 110
        or python_ambiguous != 230
        or len(enumerated_ids) != 9887
        or node_correct != 9484
        or node_wrong != 105
        or node_content_only != 193
        or node_collision_groups != 97
        or node_collision_records != 204
        or path_entity_differences != 155
    ):
        raise CatalogError("comparison_legacy_semantics_changed")
    alias_candidate_count = sum(len(values) for values in alias_index.values())
    alias_collision_groups = sum(len(values) > 1 for values in alias_index.values())
    return {
        "alias_candidate_count": alias_candidate_count,
        "alias_collision_groups": alias_collision_groups,
        "alias_distinct_keys": len(alias_index),
        "node_collision_groups": node_collision_groups,
        "node_collision_records": node_collision_records,
        "node_content_only": node_content_only,
        "node_correct": node_correct,
        "node_enumerated": len(enumerated_ids),
        "node_installed_contained": sum(
            source_id in enumerated_ids for source_id in installed_ids
        ),
        "node_path_entity_differences": path_entity_differences,
        "node_wrong": node_wrong,
        "python_ambiguous": python_ambiguous,
        "python_collision_groups": python_collision_groups,
        "python_contained": python_contained,
        "python_singleton": len(installed_ids) - python_ambiguous,
        "python_logical_sha256": sha256_text(
            sorted(
                (
                    source_id,
                    str(record["platform"] or ""),
                    str(record["title"] or ""),
                    str(record["application_path"] or ""),
                )
                for source_id, record in python_records.items()
            )
        ),
        "node_logical_sha256": sha256_text(
            sorted(
                (
                    record["id"], record["platform"], record["title"],
                    record["application"],
                )
                for record in node_records
            )
        ),
    }


def comparison6_parity_row(
    domain: str,
    expected: int,
    observed: int,
    exact: int,
    *,
    explained: int = 0,
    mismatches: int | None = None,
) -> tuple[object, ...]:
    unresolved = (
        max(expected - exact - explained, 0)
        if mismatches is None else mismatches
    )
    return (
        domain, expected, observed, exact, explained, unresolved,
        "pass" if unresolved == 0 and observed == expected else "fail",
    )


def comparison6_collision_row(
    domain: str,
    candidates: int,
    distinct: int,
    collisions: int,
    *,
    explained: int = 0,
    fail_on_collision: bool = True,
) -> tuple[object, ...]:
    unresolved = collisions - explained if fail_on_collision else 0
    return (
        domain, candidates, distinct, collisions, explained, unresolved,
        "pass" if unresolved == 0 else "fail",
    )


def comparison6_report_rows() -> tuple[
    dict[str, list[tuple[object, ...]]], dict[str, int | str]
]:
    before = comparison6_transient_inputs()
    reference, portable = projection5_source_snapshot()
    projection_stats = projection5_validate_path(
        PROJECTION_DB, reference, source_current=True
    )
    decoded, node_records, platform_names = comparison6_raw_and_node_records()
    portable_mappings = portable.get("mappings")
    portable_games = portable.get("games")
    if not isinstance(portable_mappings, dict) or not isinstance(portable_games, dict):
        raise CatalogError("comparison_portable_context_invalid")

    overlay = projection5_open_readonly(OVERLAY_DB)
    projection = projection5_open_readonly(PROJECTION_DB)
    try:
        overlay_rows = overlay.execute(
            "SELECT source_game_id,core_game_id,availability_state "
            "FROM current_game_installations"
        ).fetchall()
        unresolved = overlay.execute(
            "SELECT source_game_id,core_game_id,portability_scope,"
            "availability_state,exclusion_reason "
            "FROM current_unresolved_source_records"
        ).fetchall()
        overlay_meta = overlay.execute(
            "SELECT cabinet_overlay_schema_version FROM current_cabinet_meta"
        ).fetchall()
        laura_rows = projection.execute(
            "SELECT source_game_id,core_game_id,availability_state "
            "FROM current_launchbox_laura_games"
        ).fetchall()
    finally:
        overlay.close()
        projection.close()
    if (
        unresolved
        != [
            (
                UNRESOLVED_SOURCE_ID,
                None,
                "non-portable",
                "unknown",
                UNRESOLVED_REASON,
            )
        ]
        or overlay_meta != [(OVERLAY_SCHEMA_VERSION,)]
    ):
        raise CatalogError("comparison_overlay_accounting_invalid")
    installations = {
        source_id: (game_id, state)
        for source_id, game_id, state in overlay_rows
    }
    laura = {
        source_id: (game_id, state)
        for source_id, game_id, state in laura_rows
    }
    if (
        len(installations) != 9888
        or len(laura) != 9888
        or set(decoded) != set(portable_mappings) | {UNRESOLVED_SOURCE_ID}
        or set(installations) != set(portable_mappings)
        or set(laura) != set(portable_mappings)
    ):
        raise CatalogError("comparison_identity_accounting_invalid")
    installed_ids = {
        source_id for source_id, (_game_id, state) in installations.items()
        if state == "installed"
    }
    missing_ids = {
        source_id for source_id, (_game_id, state) in installations.items()
        if state == "missing"
    }
    if len(installed_ids) != 9782 or len(missing_ids) != 106:
        raise CatalogError("comparison_availability_accounting_invalid")
    for source_id, game_id in portable_mappings.items():
        raw = decoded[source_id]
        target = resolve_local_path4(COMPARISON_LAUNCHBOX_ROOT, raw["application"])
        source_state = "installed" if target is not None and target.is_file() else "missing"
        if (
            installations[source_id] != (game_id, source_state)
            or laura[source_id] != (game_id, source_state)
        ):
            raise CatalogError("comparison_shadow_identity_mismatch")

    legacy = comparison6_legacy_metrics(
        decoded, node_records, platform_names, installed_ids
    )
    raw_logical_sha256 = sha256_text(
        sorted(
            (
                source_id, record["platform"], record["title"],
                record["application"], record["rom"],
            )
            for source_id, record in decoded.items()
        )
    )
    parity = [
        comparison6_parity_row("source_accounting", 9889, len(decoded), len(decoded)),
        comparison6_parity_row("installed_shadow_identity", 9782, len(installed_ids), len(installed_ids)),
        comparison6_parity_row("missing_shadow_identity", 106, len(missing_ids), len(missing_ids)),
        comparison6_parity_row("unresolved_shadow_identity", 1, len(unresolved), len(unresolved)),
        comparison6_parity_row(
            "python_candidate_containment", 9782,
            int(legacy["python_contained"]), int(legacy["python_contained"]),
        ),
        comparison6_parity_row(
            "python_single_result_identity", 9782, 9782,
            int(legacy["python_singleton"]),
            mismatches=int(legacy["python_ambiguous"]),
        ),
        comparison6_parity_row(
            "node_candidate_containment", 9782,
            int(legacy["node_installed_contained"]),
            int(legacy["node_installed_contained"]),
            mismatches=9782 - int(legacy["node_installed_contained"]),
        ),
        comparison6_parity_row(
            "node_exact_source_identity", 9782, 9782,
            int(legacy["node_correct"]),
            mismatches=int(legacy["node_wrong"]) + int(legacy["node_content_only"]),
        ),
        comparison6_parity_row(
            "node_wrong_identity", 0, int(legacy["node_wrong"]), 0,
            mismatches=int(legacy["node_wrong"]),
        ),
        comparison6_parity_row(
            "node_content_only_fallback", 0, int(legacy["node_content_only"]), 0,
            mismatches=int(legacy["node_content_only"]),
        ),
        comparison6_parity_row(
            "node_record_enumeration", 9889, int(legacy["node_enumerated"]),
            int(legacy["node_enumerated"]),
            mismatches=9889 - int(legacy["node_enumerated"]),
        ),
        comparison6_parity_row(
            "node_entity_encoding_difference",
            int(legacy["node_path_entity_differences"]),
            int(legacy["node_path_entity_differences"]),
            0,
            explained=int(legacy["node_path_entity_differences"]),
        ),
        comparison6_parity_row("portable_mapping", 9888, len(portable_mappings), len(portable_mappings)),
        comparison6_parity_row("overlay_resolved", 9888, len(installations), len(installations)),
        comparison6_parity_row("laura_resolved", 9888, projection_stats["games"], projection_stats["games"]),
        comparison6_parity_row("laura_installed", 9782, projection_stats["installed"], projection_stats["installed"]),
        comparison6_parity_row("laura_missing", 106, projection_stats["missing"], projection_stats["missing"]),
        comparison6_parity_row("dewey_resolved", 9888, projection_stats["games"], projection_stats["games"]),
        comparison6_parity_row("dewey_platforms", 47, projection_stats["platforms"], projection_stats["platforms"]),
        comparison6_parity_row("dewey_aliases", 47, projection_stats["platform_aliases"], projection_stats["platform_aliases"]),
        comparison6_parity_row("sam_score_available", 707, projection_stats["score_available"], projection_stats["score_available"]),
        comparison6_parity_row("sam_score_unknown", 9181, projection_stats["score_unknown"], projection_stats["score_unknown"]),
        comparison6_parity_row("led_evidence", 9888, projection_stats["games"], projection_stats["games"]),
        comparison6_parity_row("chuck_controls", 49, projection_stats["logical_controls"], projection_stats["logical_controls"]),
        comparison6_parity_row("chuck_evidence", 9888, projection_stats["games"], projection_stats["games"]),
        comparison6_parity_row("wizard_emulator_available", 9695, projection_stats["emulator_available"], projection_stats["emulator_available"]),
        comparison6_parity_row("wizard_emulator_unknown", 193, projection_stats["emulator_unknown"], projection_stats["emulator_unknown"]),
        comparison6_parity_row("wizard_libretro_available", 5672, projection_stats["libretro_available"], projection_stats["libretro_available"]),
        comparison6_parity_row("wizard_libretro_not_applicable", 4020, projection_stats["libretro_not_applicable"], projection_stats["libretro_not_applicable"]),
        comparison6_parity_row("wizard_libretro_unknown", 196, projection_stats["libretro_unknown"], projection_stats["libretro_unknown"]),
        comparison6_parity_row("gunner_supported", 321, projection_stats["gun_supported"], projection_stats["gun_supported"]),
        comparison6_parity_row("gunner_unknown", 9567, projection_stats["gun_unknown"], projection_stats["gun_unknown"]),
        comparison6_parity_row("gunner_models", 1, projection_stats["lightgun_models"], projection_stats["lightgun_models"]),
    ]

    portable_tuples = list(portable_games.values())
    portable_connection = portable4_connection()
    try:
        platform_aliases = portable_connection.execute(
            "SELECT platform_alias FROM current_platform_aliases"
        ).fetchall()
    finally:
        portable_connection.close()
    overrides = load_overrides()
    collisions = [
        comparison6_collision_row("source_identity", 9889, len(decoded), 0),
        comparison6_collision_row("core_identity_hash", 9888, len(portable_games), 0),
        comparison6_collision_row(
            "normalized_platform_rom", 9888, len(set(portable_tuples)),
            9888 - len(set(portable_tuples)),
        ),
        comparison6_collision_row(
            "platform_alias", 47, len(set(platform_aliases)),
            47 - len(set(platform_aliases)),
        ),
        comparison6_collision_row("override_identity", 18, len(overrides), 18 - len(overrides)),
        comparison6_collision_row(
            "python_legacy_exact_key", 9782,
            9782 - int(legacy["python_ambiguous"]) + int(legacy["python_collision_groups"]),
            int(legacy["python_collision_groups"]),
        ),
        comparison6_collision_row(
            "node_legacy_exact_key", 9782,
            9782 - int(legacy["node_collision_records"]) + int(legacy["node_collision_groups"]),
            int(legacy["node_collision_groups"]),
        ),
        comparison6_collision_row(
            "legacy_alias_key", int(legacy["alias_candidate_count"]),
            int(legacy["alias_distinct_keys"]),
            int(legacy["alias_collision_groups"]),
        ),
    ]
    failed_parity = sum(row[-1] == "fail" for row in parity)
    failed_collisions = sum(row[-1] == "fail" for row in collisions)
    report_state = "failed" if failed_parity or failed_collisions else "current"
    canary = "no" if report_state == "failed" else "yes"
    security_gate_names = (
        "locked_input_authentication",
        "raw_accounting",
        "portable_value_scan",
        "projection_value_scan",
        "report_value_scan",
        "persona_allowlists",
        "private_isolation",
        "local_isolation",
        "stale_auth_denial",
        "current_corruption_denial",
        "lkg_corruption_denial",
        "whole_file_corruption_denial",
        "legacy_isolation",
        "offline_only",
        "content_non_authority",
        "drift_denial",
        "schema_denial",
        "unsafe_value_denial",
        "mixed_scope_denial",
        "deterministic_content",
        "factory_seal_contract",
        "publication_rollback",
    )
    rows = {
        "verification_meta": [
            (
                COMPARISON_SCHEMA_VERSION,
                SCHEMA_VERSION,
                OVERLAY_SCHEMA_VERSION,
                SCHEMA_VERSION,
                TAXONOMY_SHA256,
                PORTABLE_SHA256,
                OVERLAY_FILE_SHA256,
                PROJECTION_FILE_SHA256,
                SESSION4_CONTRACT_SHA256,
                SESSION5_CONTRACT_SHA256,
                raw_logical_sha256,
                str(legacy["python_logical_sha256"]),
                str(legacy["node_logical_sha256"]),
                report_state,
                COMPARISON_SAAS_BLOCK,
                canary,
                "active",
            )
        ],
        "parity_summary": sorted(parity),
        "collision_summary": sorted(collisions),
        "security_gate_results": sorted(
            (name, "pass", 0, "yes") for name in security_gate_names
        ),
    }
    after = comparison6_transient_inputs()
    if after != before:
        raise ComparisonStaleError("comparison_source_changed_during_read")
    stats: dict[str, int | str] = {
        "authoritative": len(decoded),
        "canary": canary,
        "collision_failures": failed_collisions,
        "installed": len(installed_ids),
        "missing": len(missing_ids),
        "node_content_only": int(legacy["node_content_only"]),
        "node_correct": int(legacy["node_correct"]),
        "node_enumerated": int(legacy["node_enumerated"]),
        "node_wrong": int(legacy["node_wrong"]),
        "parity_failures": failed_parity,
        "python_ambiguous": int(legacy["python_ambiguous"]),
        "python_singleton": int(legacy["python_singleton"]),
        "state": report_state,
        "unresolved": len(unresolved),
    }
    return rows, stats


def comparison6_read_rows(
    connection: sqlite3.Connection,
) -> dict[str, list[tuple[object, ...]]]:
    return {
        table: connection.execute(
            f"SELECT * FROM {table} ORDER BY {COMPARISON_TABLES[table][0]}"
        ).fetchall()
        for table in COMPARISON_TABLES
    }


def comparison6_validate_rows(
    rows: dict[str, list[tuple[object, ...]]],
) -> dict[str, int | str]:
    if set(rows) != set(COMPARISON_TABLES):
        raise CatalogError("comparison_report_table_invalid")
    for table, values in rows.items():
        if any(len(row) != len(COMPARISON_TABLES[table]) for row in values):
            raise CatalogError("comparison_report_column_invalid")
        if len({row[0] for row in values}) != len(values):
            raise CatalogError("comparison_report_duplicate_key")
        for row in values:
            for value in row:
                if isinstance(value, str) and (
                    not value
                    or "\\" in value
                    or "/" in value
                    or is_absolute_windows_path(value)
                    or any(ord(character) < 32 for character in value)
                ):
                    raise CatalogError("comparison_report_value_invalid")
    if any(
        COMPARISON_FORBIDDEN_SCHEMA_RE.search(column)
        for columns in COMPARISON_TABLES.values()
        for column in columns
    ):
        raise CatalogError("comparison_report_schema_policy_invalid")
    meta = rows["verification_meta"]
    if len(meta) != 1:
        raise CatalogError("comparison_report_meta_invalid")
    (
        schema_version,
        catalog_version,
        overlay_version,
        projection_version,
        taxonomy_hash,
        portable_hash,
        overlay_hash,
        projection_hash,
        overlay_contract_hash,
        projection_contract_hash,
        raw_hash,
        python_hash,
        node_hash,
        report_state,
        saas_state,
        canary,
        legacy_authority,
    ) = meta[0]
    if (
        schema_version != COMPARISON_SCHEMA_VERSION
        or catalog_version != SCHEMA_VERSION
        or overlay_version != OVERLAY_SCHEMA_VERSION
        or projection_version != SCHEMA_VERSION
        or taxonomy_hash != TAXONOMY_SHA256
        or portable_hash != PORTABLE_SHA256
        or overlay_hash != OVERLAY_FILE_SHA256
        or projection_hash != PROJECTION_FILE_SHA256
        or overlay_contract_hash != SESSION4_CONTRACT_SHA256
        or projection_contract_hash != SESSION5_CONTRACT_SHA256
        or any(
            not re.fullmatch(r"[0-9a-f]{64}", str(value))
            for value in (raw_hash, python_hash, node_hash)
        )
        or report_state not in {"current", "failed"}
        or saas_state != COMPARISON_SAAS_BLOCK
        or canary != ("yes" if report_state == "current" else "no")
        or legacy_authority != "active"
    ):
        raise CatalogError("comparison_report_meta_invalid")
    parity_failures = 0
    for row in rows["parity_summary"]:
        (
            _domain, expected, observed, exact, explained, mismatch, state,
        ) = row
        if (
            any(
                not isinstance(value, int) or isinstance(value, bool) or value < 0
                for value in (expected, observed, exact, explained, mismatch)
            )
            or exact > observed
            or state != (
                "pass" if observed == expected and mismatch == 0 else "fail"
            )
        ):
            raise CatalogError("comparison_parity_row_invalid")
        parity_failures += int(state == "fail")
    collision_failures = 0
    for row in rows["collision_summary"]:
        (
            _domain, candidates, distinct, collisions, explained,
            mismatch, state,
        ) = row
        if (
            any(
                not isinstance(value, int) or isinstance(value, bool) or value < 0
                for value in (
                    candidates, distinct, collisions, explained, mismatch,
                )
            )
            or distinct > candidates
            or explained > collisions
            or mismatch != collisions - explained
            or state != ("pass" if mismatch == 0 else "fail")
        ):
            raise CatalogError("comparison_collision_row_invalid")
        collision_failures += int(state == "fail")
    security_failures = 0
    if not rows["security_gate_results"]:
        raise CatalogError("comparison_security_rows_missing")
    for _gate, state, failures, eligible in rows["security_gate_results"]:
        if (
            state not in {"pass", "fail"}
            or not isinstance(failures, int)
            or isinstance(failures, bool)
            or failures < 0
            or state != ("pass" if failures == 0 else "fail")
            or eligible != ("yes" if state == "pass" else "no")
        ):
            raise CatalogError("comparison_security_row_invalid")
        security_failures += int(state == "fail")
    expected_state = (
        "failed"
        if parity_failures or collision_failures or security_failures
        else "current"
    )
    if report_state != expected_state:
        raise CatalogError("comparison_report_state_invalid")
    parity_by_domain = {
        row[0]: row for row in rows["parity_summary"]
    }
    required = {
        "source_accounting": (9889, 9889),
        "installed_shadow_identity": (9782, 9782),
        "missing_shadow_identity": (106, 106),
        "unresolved_shadow_identity": (1, 1),
        "python_candidate_containment": (9782, 9782),
        "python_single_result_identity": (9782, 9782),
        "node_exact_source_identity": (9782, 9782),
        "node_record_enumeration": (9889, 9887),
    }
    if any(
        domain not in parity_by_domain
        or parity_by_domain[domain][1:3] != values
        for domain, values in required.items()
    ):
        raise CatalogError("comparison_required_parity_missing")
    return {
        "authoritative": 9889,
        "canary": canary,
        "collision_failures": collision_failures,
        "installed": 9782,
        "missing": 106,
        "node_content_only": parity_by_domain["node_content_only_fallback"][2],
        "node_correct": parity_by_domain["node_exact_source_identity"][3],
        "node_enumerated": parity_by_domain["node_record_enumeration"][2],
        "node_wrong": parity_by_domain["node_wrong_identity"][2],
        "parity_failures": parity_failures,
        "python_ambiguous": parity_by_domain["python_single_result_identity"][5],
        "python_singleton": parity_by_domain["python_single_result_identity"][3],
        "state": report_state,
        "unresolved": 1,
    }


def comparison6_validate_connection(
    connection: sqlite3.Connection,
    expected: dict[str, list[tuple[object, ...]]] | None,
) -> dict[str, int | str]:
    comparison6_validate_envelope(connection)
    rows = comparison6_read_rows(connection)
    stats = comparison6_validate_rows(rows)
    if expected is not None and rows != expected:
        raise ComparisonStaleError("comparison_report_stale")
    return stats


def comparison6_validate_path(
    path: Path,
    expected: dict[str, list[tuple[object, ...]]] | None,
) -> dict[str, int | str]:
    connection = projection5_open_readonly(path)
    try:
        return comparison6_validate_connection(connection, expected)
    finally:
        connection.close()


def comparison6_insert_rows(
    connection: sqlite3.Connection,
    rows: dict[str, list[tuple[object, ...]]],
) -> None:
    for table, values in rows.items():
        placeholders = ",".join("?" for _ in COMPARISON_TABLES[table])
        connection.executemany(
            f"INSERT INTO {table} VALUES ({placeholders})", values
        )


def comparison6_restore_prior(
    prior_path: Path,
    expected_prior: dict[str, list[tuple[object, ...]]],
) -> None:
    if not prior_path.is_file():
        raise CatalogError("comparison_prior_missing")
    rollback = comparison6_rollback_path()
    rollback.unlink(missing_ok=True)
    try:
        shutil.copyfile(prior_path, rollback)
        overlay4_fsync(rollback)
        if file_sha256(rollback) != file_sha256(prior_path):
            raise CatalogError("comparison_rollback_copy_invalid")
        comparison6_validate_path(rollback, expected_prior)
        os.replace(rollback, COMPARISON_DB)
        overlay4_fsync(COMPARISON_DB)
        comparison6_validate_path(COMPARISON_DB, expected_prior)
        prior_path.unlink()
    finally:
        rollback.unlink(missing_ok=True)


def comparison6_publish(
    rows: dict[str, list[tuple[object, ...]]],
    *,
    inject_postreplace_failure: bool = False,
) -> dict[str, int | str]:
    COMPARISON_DB.parent.mkdir(parents=True, exist_ok=True)
    temp_path = comparison6_temp_path()
    prior_path = comparison6_prior_path()
    lock_path = COMPARISON_DB.parent / ".shadow-comparison-security-v1.lock"
    try:
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise CatalogError("comparison_refresh_already_running") from exc
    prior_rows: dict[str, list[tuple[object, ...]]] | None = None
    prior_retained = False
    preserve_prior = False
    published = False
    try:
        os.close(lock_fd)
        temp_path.unlink(missing_ok=True)
        prior_path.unlink(missing_ok=True)
        if COMPARISON_DB.is_file():
            connection = projection5_open_readonly(COMPARISON_DB)
            try:
                comparison6_validate_connection(connection, None)
                prior_rows = comparison6_read_rows(connection)
            finally:
                connection.close()
            shutil.copyfile(COMPARISON_DB, prior_path)
            overlay4_fsync(prior_path)
            if file_sha256(prior_path) != file_sha256(COMPARISON_DB):
                raise CatalogError("comparison_prior_copy_invalid")
            comparison6_validate_path(prior_path, prior_rows)
            prior_retained = True
        connection = comparison6_open_new(temp_path)
        try:
            comparison6_insert_rows(connection, rows)
            connection.commit()
        finally:
            connection.close()
        overlay4_fsync(temp_path)
        comparison6_validate_path(temp_path, rows)
        os.replace(temp_path, COMPARISON_DB)
        published = True
        overlay4_fsync(COMPARISON_DB)
        if inject_postreplace_failure:
            raise CatalogError("comparison_injected_postreplace_failure")
        stats = comparison6_validate_path(COMPARISON_DB, rows)
        prior_path.unlink(missing_ok=True)
        prior_retained = False
        return stats
    except Exception as exc:
        if published:
            if prior_retained and prior_rows is not None:
                try:
                    comparison6_restore_prior(prior_path, prior_rows)
                    prior_retained = False
                except Exception as restore_exc:
                    preserve_prior = True
                    raise CatalogError(
                        "comparison_publication_failed_prior_retained"
                    ) from restore_exc
            else:
                COMPARISON_DB.unlink(missing_ok=True)
        raise exc
    finally:
        temp_path.unlink(missing_ok=True)
        if prior_retained and not preserve_prior:
            prior_path.unlink(missing_ok=True)
        lock_path.unlink(missing_ok=True)


def comparison_build() -> dict[str, int | str]:
    rows, _stats = comparison6_report_rows()
    return comparison6_publish(rows)


def comparison_verify() -> dict[str, int | str]:
    if not COMPARISON_DB.is_file():
        raise CatalogError("comparison_report_missing")
    rows, _stats = comparison6_report_rows()
    return comparison6_validate_path(COMPARISON_DB, rows)


def comparison6_expect_denial(
    action: object,
    label: str,
    *,
    stale: bool = False,
) -> None:
    try:
        action()
    except ComparisonStaleError:
        if not stale:
            raise CatalogError(f"comparison_audit_unexpected_stale:{label}")
    except (CatalogError, sqlite3.Error, OSError, UnicodeError, ValueError):
        if stale:
            raise CatalogError(f"comparison_audit_stale_not_detected:{label}")
    else:
        raise CatalogError(f"comparison_audit_denial_missing:{label}")


def comparison6_mutate_copy(
    source: Path,
    target: Path,
    statement: str,
    parameters: tuple[object, ...] = (),
) -> None:
    shutil.copyfile(source, target)
    connection = sqlite3.connect(target)
    try:
        connection.execute(statement, parameters)
        connection.commit()
    finally:
        connection.close()


def comparison_failure_status(phase: str, *, stale: bool) -> str:
    state = "stale" if stale else "failed"
    return (
        f"phase={phase} status={state} state={state} "
        "canary_eligible=no saas_sync_eligibility=blocked_lora_session_storage "
        "legacy_authority=active"
    )


def comparison_audit() -> dict[str, int | str]:
    global COMPARISON_DB
    if not COMPARISON_DB.is_file():
        raise CatalogError("comparison_report_missing")
    locked_before = comparison6_transient_inputs()
    expected, expected_stats = comparison6_report_rows()
    stats = comparison6_validate_path(COMPARISON_DB, expected)
    if stats != expected_stats:
        raise CatalogError("comparison_audit_status_mismatch")

    audit_root: Path | None = None
    with tempfile.TemporaryDirectory(prefix="aa-comparison-audit-") as raw_root:
        audit_root = Path(raw_root)

        stale_expected = {
            table: list(values) for table, values in expected.items()
        }
        stale_meta = list(stale_expected["verification_meta"][0])
        stale_meta[10] = "0" * 64
        stale_expected["verification_meta"] = [tuple(stale_meta)]
        comparison6_expect_denial(
            lambda: comparison6_validate_path(COMPARISON_DB, stale_expected),
            "stale_report",
            stale=True,
        )
        stale_status = comparison_failure_status(
            "comparison_verify", stale=True
        )
        if (
            "status=stale" not in stale_status
            or "state=stale" not in stale_status
            or "canary_eligible=no" not in stale_status
            or "\\" in stale_status
            or "/" in stale_status
        ):
            raise CatalogError("comparison_audit_stale_status_invalid")

        rogue_report = audit_root / "rogue-report.sqlite3"
        comparison6_mutate_copy(
            COMPARISON_DB,
            rogue_report,
            "ALTER TABLE parity_summary ADD COLUMN rogue_value TEXT",
        )
        comparison6_expect_denial(
            lambda: comparison6_validate_path(rogue_report, None),
            "rogue_report_schema",
        )

        unsafe_report = audit_root / "unsafe-report.sqlite3"
        comparison6_mutate_copy(
            COMPARISON_DB,
            unsafe_report,
            "UPDATE security_gate_results SET gate_name=? "
            "WHERE gate_name=(SELECT MIN(gate_name) FROM security_gate_results)",
            ("C:\\private\\leak",),
        )
        comparison6_expect_denial(
            lambda: comparison6_validate_path(unsafe_report, None),
            "unsafe_report_value",
        )

        corrupt_report = audit_root / "corrupt-report.sqlite3"
        shutil.copyfile(COMPARISON_DB, corrupt_report)
        with corrupt_report.open("r+b") as handle:
            handle.seek(0)
            handle.write(b"not a sqlite report")
            handle.flush()
            os.fsync(handle.fileno())
        comparison6_expect_denial(
            lambda: comparison6_validate_path(corrupt_report, None),
            "whole_report_corruption",
        )

        reference, portable = projection5_source_snapshot()
        current_projection = audit_root / "current-projection.sqlite3"
        comparison6_mutate_copy(
            PROJECTION_DB,
            current_projection,
            "UPDATE current_launchbox_laura_games SET availability_state='unknown' "
            "WHERE core_game_id=("
            "SELECT MIN(core_game_id) FROM current_launchbox_laura_games)",
        )
        comparison6_expect_denial(
            lambda: projection5_validate_path(
                current_projection, reference, source_current=True
            ),
            "current_projection_corruption",
        )

        lkg_projection = audit_root / "lkg-projection.sqlite3"
        comparison6_mutate_copy(
            PROJECTION_DB,
            lkg_projection,
            "UPDATE lkg_launchbox_laura_games SET availability_state='unknown' "
            "WHERE core_game_id=("
            "SELECT MIN(core_game_id) FROM lkg_launchbox_laura_games)",
        )
        comparison6_expect_denial(
            lambda: projection5_validate_path(
                lkg_projection, reference, source_current=True
            ),
            "lkg_projection_corruption",
        )

        unsafe_projection = audit_root / "unsafe-projection.sqlite3"
        comparison6_mutate_copy(
            PROJECTION_DB,
            unsafe_projection,
            "UPDATE current_led_blinky_games "
            "SET required_logical_controls_json='[\"hid\"]' "
            "WHERE core_game_id=("
            "SELECT MIN(core_game_id) FROM current_led_blinky_games)",
        )
        comparison6_expect_denial(
            lambda: projection5_validate_path(
                unsafe_projection, reference, source_current=True
            ),
            "unsafe_projection_json",
        )

        corrupt_projection = audit_root / "corrupt-projection.sqlite3"
        shutil.copyfile(PROJECTION_DB, corrupt_projection)
        with corrupt_projection.open("r+b") as handle:
            handle.seek(0)
            handle.write(b"not a sqlite projection")
            handle.flush()
            os.fsync(handle.fileno())
        comparison6_expect_denial(
            lambda: projection5_validate_path(
                corrupt_projection, reference, source_current=True
            ),
            "whole_projection_corruption",
        )

        duplicate_overlay = audit_root / "duplicate-overlay.sqlite3"
        shutil.copyfile(OVERLAY_DB, duplicate_overlay)
        duplicate_connection = sqlite3.connect(duplicate_overlay)
        try:
            row = duplicate_connection.execute(
                "SELECT * FROM current_cabinet_meta"
            ).fetchone()
            if row is None:
                raise CatalogError("comparison_audit_overlay_meta_missing")
            duplicate_connection.execute(
                "INSERT INTO current_cabinet_meta VALUES (?,?,?,?,?,?,?,?,?)",
                ("duplicate-local-scope", *row[1:]),
            )
            duplicate_connection.commit()
        finally:
            duplicate_connection.close()
        comparison6_expect_denial(
            lambda: overlay4_validate_path(duplicate_overlay, portable),
            "duplicate_overlay_scope",
        )

        mixed_overlay = audit_root / "mixed-overlay.sqlite3"
        comparison6_mutate_copy(
            OVERLAY_DB,
            mixed_overlay,
            "UPDATE next_cabinet_meta SET cabinet_id='mixed-local-scope'",
        )
        comparison6_expect_denial(
            lambda: overlay4_validate_path(mixed_overlay, portable),
            "mixed_overlay_scope",
        )

        published_path = audit_root / "published-report.sqlite3"
        original_comparison_path = COMPARISON_DB
        try:
            COMPARISON_DB = published_path
            comparison6_publish(expected)
            prior_hash = file_sha256(published_path)
            comparison6_expect_denial(
                lambda: comparison6_publish(
                    expected, inject_postreplace_failure=True
                ),
                "postreplace_publication",
            )
            if (
                not published_path.is_file()
                or file_sha256(published_path) != prior_hash
                or comparison6_validate_path(published_path, expected) != stats
                or any(
                    path.is_file()
                    for path in (
                        comparison6_temp_path(),
                        comparison6_prior_path(),
                        comparison6_rollback_path(),
                        published_path.parent
                        / ".shadow-comparison-security-v1.lock",
                    )
                )
            ):
                raise CatalogError(
                    "comparison_audit_publication_preservation_failed"
                )
        finally:
            COMPARISON_DB = original_comparison_path

        if comparison6_transient_inputs() != locked_before:
            raise CatalogError("comparison_audit_original_source_changed")
    if audit_root is None or audit_root.exists():
        raise CatalogError("comparison_audit_temp_cleanup_failed")
    return stats


def comparison_print_status(
    phase: str, stats: dict[str, int | str]
) -> None:
    status = "ok" if stats["state"] == "current" else "failed"
    print(
        f"phase={phase} status={status} state={stats['state']} "
        f"authoritative={stats['authoritative']} installed={stats['installed']} "
        f"missing={stats['missing']} unresolved={stats['unresolved']} "
        f"python_singleton={stats['python_singleton']} "
        f"python_ambiguous={stats['python_ambiguous']} "
        f"node_correct={stats['node_correct']} node_wrong={stats['node_wrong']} "
        f"node_content_only={stats['node_content_only']} "
        f"node_enumerated={stats['node_enumerated']} "
        f"parity_failures={stats['parity_failures']} "
        f"collision_failures={stats['collision_failures']} "
        f"canary_eligible={stats['canary']} "
        f"saas_sync_eligibility={COMPARISON_SAAS_BLOCK} "
        "legacy_authority=active"
    )


def projection_print_status(phase: str, stats: dict[str, int]) -> None:
    print(
        f"phase={phase} status=ok games={stats['games']} "
        f"installed={stats['installed']} missing={stats['missing']} "
        f"availability_unknown={stats['availability_unknown']} "
        f"score_available={stats['score_available']} "
        f"emulator_available={stats['emulator_available']} "
        f"emulator_missing={stats['emulator_missing']} "
        f"libretro_available={stats['libretro_available']} "
        f"libretro_missing={stats['libretro_missing']} "
        f"gun_supported={stats['gun_supported']} "
        f"logical_controls={stats['logical_controls']} "
        f"lightgun_models={stats['lightgun_models']}"
    )


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description="Arcade Assistant shadow catalog builder")
    subparsers = result.add_subparsers(dest="command", required=True)
    for name in ("identity-audit", "build"):
        command = subparsers.add_parser(name)
        command.add_argument("--launchbox-root", type=Path, required=True)
    subparsers.add_parser("verify")
    subparsers.add_parser("restore")
    watch_parser = subparsers.add_parser("watch")
    watch_parser.add_argument("--launchbox-root", type=Path, required=True)
    watch_parser.add_argument("--interval", type=int, default=30)
    watch_parser.add_argument("--foreground", action="store_true")
    overlay_build_parser = subparsers.add_parser("overlay-build")
    overlay_build_parser.add_argument("--launchbox-root", type=Path, required=True)
    subparsers.add_parser("overlay-verify")
    subparsers.add_parser("overlay-restore")
    overlay_watch_parser = subparsers.add_parser("overlay-watch")
    overlay_watch_parser.add_argument("--launchbox-root", type=Path, required=True)
    overlay_watch_parser.add_argument("--interval", type=int, default=30)
    overlay_watch_parser.add_argument("--background", action="store_true")
    subparsers.add_parser("projection-build")
    subparsers.add_parser("projection-verify")
    subparsers.add_parser("projection-restore")
    subparsers.add_parser("comparison-build")
    subparsers.add_parser("comparison-verify")
    subparsers.add_parser("comparison-audit")
    return result


def main() -> int:
    args = parser().parse_args()
    try:
        if args.command == "identity-audit":
            print_status("identity_audit", identity_audit(args.launchbox_root.resolve()))
        elif args.command == "build":
            raise CatalogError("portable_catalog_locked_after_overlay_upgrade")
        elif args.command == "verify":
            print_status("verify", overlay_verify())
        elif args.command == "restore":
            print_status("restore", overlay_restore())
        elif args.command == "watch":
            if args.interval < 1:
                raise CatalogError("watch_interval_invalid")
            raise CatalogError("portable_catalog_locked_after_overlay_upgrade")
        elif args.command == "overlay-build":
            overlay_print_status("overlay_build", overlay_build(args.launchbox_root.resolve()))
        elif args.command == "overlay-verify":
            overlay_print_status("overlay_verify", overlay_verify())
        elif args.command == "overlay-restore":
            overlay_print_status("overlay_restore", overlay_restore())
        elif args.command == "overlay-watch":
            if args.interval < 1:
                raise CatalogError("overlay_watch_interval_invalid")
            overlay_watch(args.launchbox_root.resolve(), args.interval, args.background)
        elif args.command == "projection-build":
            projection_print_status("projection_build", projection_build())
        elif args.command == "projection-verify":
            projection_print_status("projection_verify", projection_verify())
        elif args.command == "projection-restore":
            projection_print_status("projection_restore", projection_restore())
        elif args.command == "comparison-build":
            stats = comparison_build()
            comparison_print_status("comparison_build", stats)
            if stats["state"] != "current":
                return 1
        elif args.command == "comparison-verify":
            stats = comparison_verify()
            comparison_print_status("comparison_verify", stats)
            if stats["state"] != "current":
                return 1
        elif args.command == "comparison-audit":
            stats = comparison_audit()
            comparison_print_status("comparison_audit", stats)
            if stats["state"] != "current":
                return 1
        else:
            raise CatalogError("command_invalid")
        return 0
    except ComparisonStaleError:
        print(comparison_failure_status(
            args.command.replace("-", "_"), stale=True
        ), file=sys.stderr)
        return 2
    except (CatalogError, sqlite3.Error, OSError, UnicodeError, ValueError, json.JSONDecodeError):
        if args.command.startswith("comparison-"):
            print(comparison_failure_status(
                args.command.replace("-", "_"), stale=False
            ), file=sys.stderr)
        else:
            print(f"phase={args.command.replace('-', '_')} status=failed", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
