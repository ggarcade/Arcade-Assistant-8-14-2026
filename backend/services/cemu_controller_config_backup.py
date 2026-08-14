from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple, Union

from .cemu_controller_config import (
    CEMU_NATIVE_PAIR_SCHEMA,
    resolve_cemu_native_controller_profile_pair,
)
from .cemu_controller_config_preview import (
    PREVIEW_HELPER_ID,
    preview_cemu_controller_config,
)
from .cemu_environmental_proof import build_cemu_environmental_proof


PathValue = Union[str, Path]

BACKUP_HELPER_ID = "cemu_controller_config_backup_v1"
NATIVE_PAIR_BACKUP_HELPER_ID = "cemu_native_controller_profile_pair_backup_v1"
NATIVE_PAIR_BACKUP_SCHEMA = "cemu_native_controller_profile_pair_backup.v1"
CEMU_EMULATOR_ID = "cemu"
BACKUP_ROOT_RELATIVE = Path(".aa") / "backups" / "cemu"
NATIVE_PAIR_BACKUP_ROOT_RELATIVE = BACKUP_ROOT_RELATIVE / "native_controller_profile_pair"
ALLOWED_CONFIG_KINDS = {"controller_profile_xml", "cemu_settings"}
MAX_SUFFIX_ATTEMPTS = 3
WINDOWS_REPARSE_POINT_ATTRIBUTE = 0x400
NATIVE_PAIR_PROFILE_CONTRACT = {
    "controller0.xml": {"player": 1, "controller_index": 0, "profile_type": "Wii U GamePad"},
    "controller1.xml": {"player": 2, "controller_index": 1, "profile_type": "Wii U Pro Controller"},
}


def backup_cemu_native_controller_profile_pair(
    drive_root: PathValue,
    *,
    expected_sha256_by_profile: Mapping[str, str],
    running_process_names: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Durably back up the exact server-resolved Cemu P1/P2 profile pair.

    Target paths never come from the caller. Both backup artifacts are written,
    flushed, fsynced, and hash-read back before the manifest is written last.
    The legacy single-profile backup API and schema remain unchanged.
    """

    root = Path(drive_root).resolve()
    expected_hashes, expected_warning = _validated_expected_pair_hashes(
        expected_sha256_by_profile
    )
    if expected_warning is not None:
        return _native_pair_result(
            status="expected_hashes_invalid",
            root=root,
            warnings=[expected_warning],
        )

    try:
        environmental_proof = build_cemu_environmental_proof(
            root,
            running_process_names=running_process_names,
        )
    except Exception as exc:
        return _native_pair_result(
            status="environmental_proof_failed",
            root=root,
            warnings=[
                _warning(
                    "environmental_proof",
                    "environmental_proof_failed",
                    f"Could not collect Cemu environmental proof ({type(exc).__name__}).",
                )
            ],
        )
    process_refusal = _process_state_refusal(environmental_proof)
    if process_refusal is not None:
        status, warning = process_refusal
        return _native_pair_result(
            status=status,
            root=root,
            environmental_proof=environmental_proof,
            warnings=[warning],
        )

    try:
        pair_resolution = resolve_cemu_native_controller_profile_pair(root)
    except Exception as exc:
        return _native_pair_result(
            status="pair_resolution_failed",
            root=root,
            environmental_proof=environmental_proof,
            warnings=[
                _warning(
                    "pair_resolution",
                    "pair_resolution_failed",
                    f"Could not resolve the Cemu native profile pair ({type(exc).__name__}).",
                )
            ],
        )

    targets, target_warning = _native_pair_targets(root, pair_resolution)
    if target_warning is not None:
        return _native_pair_result(
            status="pair_not_ready",
            root=root,
            environmental_proof=environmental_proof,
            pair_resolution=pair_resolution,
            warnings=[target_warning],
        )

    source_rows: List[Dict[str, Any]] = []
    for target in targets:
        target_path = target["path"]
        try:
            source_bytes = target_path.read_bytes()
        except Exception as exc:
            return _native_pair_result(
                status="source_read_failed",
                root=root,
                environmental_proof=environmental_proof,
                pair_resolution=pair_resolution,
                warnings=[
                    _warning(
                        "source_read",
                        "source_read_failed",
                        f"Could not read {target['profile_id']} ({type(exc).__name__}).",
                    )
                ],
            )
        sha256_before = hashlib.sha256(source_bytes).hexdigest()
        if sha256_before != expected_hashes[target["profile_id"]]:
            return _native_pair_result(
                status="source_hash_mismatch",
                root=root,
                environmental_proof=environmental_proof,
                pair_resolution=pair_resolution,
                warnings=[
                    _warning(
                        "source_hash",
                        "source_hash_mismatch",
                        f"{target['profile_id']} changed after preview; no backup artifacts were created.",
                    )
                ],
            )
        source_rows.append(
            {
                **target,
                "source_bytes": source_bytes,
                "sha256_before": sha256_before,
                "bytes_copied": len(source_bytes),
            }
        )

    created_at, timestamp, date_part = _timestamp_values()
    pair_digest = _native_pair_digest(
        environmental_proof_hash=str(environmental_proof.get("proof_hash") or ""),
        source_rows=source_rows,
    )
    transaction_dir, directory_warning = _create_native_pair_transaction_directory(
        root=root,
        timestamp=timestamp,
        date_part=date_part,
        pair_digest=pair_digest,
    )
    if directory_warning is not None or transaction_dir is None:
        return _native_pair_result(
            status=(directory_warning or {}).get("code", "backup_conflict"),
            root=root,
            environmental_proof=environmental_proof,
            pair_resolution=pair_resolution,
            pair_digest=pair_digest,
            warnings=[directory_warning or _warning("backup", "backup_conflict", "No backup directory was available.")],
        )

    artifact_paths: List[Path] = []
    manifest_path = transaction_dir / "manifest.json"
    failure_status = "backup_write_failed"
    failure_reason = "Cemu pair backup failed."
    public_targets: List[Dict[str, Any]] = []
    try:
        for row in source_rows:
            backup_path = transaction_dir / f"{row['profile_id']}.bak"
            artifact_paths.append(backup_path)
            reparse_warning = _native_pair_reparse_path_warning(
                root,
                backup_path,
                source=f"{row['profile_id']}_backup_artifact",
                allow_missing_components=True,
            )
            if reparse_warning is not None:
                failure_status = str(reparse_warning["code"])
                failure_reason = str(reparse_warning["reason"])
                raise OSError("pair backup artifact path rejected")
            failure_status = "backup_write_failed"
            failure_reason = f"Could not durably write {row['profile_id']} backup."
            _write_bytes_exclusive_durable(backup_path, row["source_bytes"])
            reparse_warning = _native_pair_reparse_path_warning(
                root,
                backup_path,
                source=f"{row['profile_id']}_backup_artifact",
                allow_missing_components=False,
            )
            if reparse_warning is not None:
                failure_status = str(reparse_warning["code"])
                failure_reason = str(reparse_warning["reason"])
                raise OSError("pair backup artifact path changed")

            failure_status = "backup_readback_failed"
            failure_reason = f"{row['profile_id']} backup readback did not match its source bytes."
            backup_sha256 = _sha256_for_existing_file(backup_path)
            if backup_sha256 != row["sha256_before"]:
                raise OSError(failure_reason)

            public_targets.append(
                {
                    "player": row["player"],
                    "controller_index": row["controller_index"],
                    "profile_id": row["profile_id"],
                    "profile_type": row["profile_type"],
                    "config_kind": "controller_profile_xml",
                    "original_relative_path": row["relative_path"],
                    "before_exists": True,
                    "sha256_before": row["sha256_before"],
                    "bytes_copied": row["bytes_copied"],
                    "backup_relative_path": _relative_path_text(root, backup_path),
                    "backup_sha256": backup_sha256,
                }
            )

        manifest = _native_pair_manifest(
            root=root,
            transaction_dir=transaction_dir,
            manifest_path=manifest_path,
            transaction_id=transaction_dir.name,
            created_at=created_at,
            pair_digest=pair_digest,
            targets=public_targets,
            environmental_proof=environmental_proof,
        )
        manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
        artifact_paths.append(manifest_path)
        reparse_warning = _native_pair_reparse_path_warning(
            root,
            manifest_path,
            source="pair_backup_manifest",
            allow_missing_components=True,
        )
        if reparse_warning is not None:
            failure_status = str(reparse_warning["code"])
            failure_reason = str(reparse_warning["reason"])
            raise OSError("pair backup manifest path rejected")
        failure_status = "manifest_write_failed"
        failure_reason = "Could not durably write the Cemu pair backup manifest."
        _write_bytes_exclusive_durable(manifest_path, manifest_bytes)
        reparse_warning = _native_pair_reparse_path_warning(
            root,
            manifest_path,
            source="pair_backup_manifest",
            allow_missing_components=False,
        )
        if reparse_warning is not None:
            failure_status = str(reparse_warning["code"])
            failure_reason = str(reparse_warning["reason"])
            raise OSError("pair backup manifest path changed")

        failure_status = "manifest_readback_failed"
        failure_reason = "Cemu pair backup manifest readback did not match the written bytes."
        if manifest_path.read_bytes() != manifest_bytes:
            raise OSError(failure_reason)
    except Exception as exc:
        cleanup_succeeded = _cleanup_native_pair_artifacts(
            transaction_dir,
            artifact_paths,
        )
        status = failure_status if cleanup_succeeded else "backup_cleanup_failed"
        warnings = [
            _warning(
                "pair_backup",
                failure_status,
                f"{failure_reason} ({type(exc).__name__}).",
            )
        ]
        if not cleanup_succeeded:
            warnings.append(
                _warning(
                    "pair_backup",
                    "backup_cleanup_failed",
                    "Incomplete Cemu pair backup artifacts could not be fully removed; Apply must remain blocked.",
                )
            )
        return _native_pair_result(
            status=status,
            root=root,
            environmental_proof=environmental_proof,
            pair_resolution=pair_resolution,
            pair_digest=pair_digest,
            transaction_relative_path=_relative_path_or_none(root, transaction_dir),
            manifest_relative_path=_relative_path_or_none(root, manifest_path),
            targets=public_targets,
            cleanup_attempted=True,
            cleanup_succeeded=cleanup_succeeded,
            warnings=warnings,
        )

    manifest_sha256 = hashlib.sha256(manifest_bytes).hexdigest()
    return _native_pair_result(
        status="backed_up",
        root=root,
        environmental_proof=environmental_proof,
        pair_resolution=pair_resolution,
        pair_digest=pair_digest,
        transaction_relative_path=_relative_path_text(root, transaction_dir),
        manifest_relative_path=_relative_path_text(root, manifest_path),
        manifest_sha256=manifest_sha256,
        targets=public_targets,
        backup_written=True,
        manifest_written=True,
    )


def _validated_expected_pair_hashes(
    raw_hashes: Any,
) -> Tuple[Dict[str, str], Optional[Dict[str, str]]]:
    if not isinstance(raw_hashes, Mapping) or set(raw_hashes) != set(NATIVE_PAIR_PROFILE_CONTRACT):
        return {}, _warning(
            "expected_hashes",
            "expected_hashes_invalid",
            "Cemu pair backup requires exact expected hashes for controller0.xml and controller1.xml.",
        )

    normalized: Dict[str, str] = {}
    for profile_id in NATIVE_PAIR_PROFILE_CONTRACT:
        value = raw_hashes.get(profile_id)
        if not isinstance(value, str):
            return {}, _warning(
                "expected_hashes",
                "expected_hashes_invalid",
                f"Expected hash for {profile_id} must be a SHA-256 string.",
            )
        cleaned = value.strip().lower()
        if len(cleaned) != 64 or any(character not in "0123456789abcdef" for character in cleaned):
            return {}, _warning(
                "expected_hashes",
                "expected_hashes_invalid",
                f"Expected hash for {profile_id} must be exactly 64 hexadecimal characters.",
            )
        normalized[profile_id] = cleaned
    return normalized, None


def _native_pair_reparse_path_warning(
    root: Path,
    path: Path,
    *,
    source: str,
    allow_missing_components: bool,
) -> Optional[Dict[str, str]]:
    root_absolute = Path(os.path.abspath(str(root)))
    path_absolute = Path(os.path.abspath(str(path)))
    try:
        relative = path_absolute.relative_to(root_absolute)
    except ValueError:
        return _warning(
            source,
            "path_outside_drive_root",
            f"The {source} path resolved outside drive_root.",
        )
    components = [root_absolute]
    current = root_absolute
    for part in relative.parts:
        current = current / part
        components.append(current)
    for component in components:
        try:
            if component.is_symlink():
                return _warning(
                    source,
                    "reparse_point_forbidden",
                    f"The {source} path contains a symbolic link or reparse point.",
                )
            attributes = int(getattr(os.lstat(component), "st_file_attributes", 0) or 0)
        except FileNotFoundError:
            if allow_missing_components:
                continue
            return _warning(
                source,
                "path_inspection_failed",
                f"The {source} path disappeared during safety inspection.",
            )
        except Exception as exc:
            return _warning(
                source,
                "path_inspection_failed",
                f"The {source} path could not be inspected ({type(exc).__name__}).",
            )
        if attributes & WINDOWS_REPARSE_POINT_ATTRIBUTE:
            return _warning(
                source,
                "reparse_point_forbidden",
                f"The {source} path contains a symbolic link or reparse point.",
            )
    return None


def _native_pair_targets(
    root: Path,
    pair_resolution: Mapping[str, Any],
) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, str]]]:
    if pair_resolution.get("status") != "ready":
        return [], _warning(
            "pair_resolution",
            "pair_not_ready",
            f"Cemu native pair resolver returned {pair_resolution.get('status') or 'unknown'}.",
        )
    if pair_resolution.get("schema") != CEMU_NATIVE_PAIR_SCHEMA:
        return [], _warning(
            "pair_resolution",
            "pair_not_ready",
            "Cemu native pair resolver schema did not match the locked contract.",
        )
    if pair_resolution.get("settings_xml_targeted") is not False:
        return [], _warning(
            "pair_resolution",
            "settings_xml_forbidden",
            "Cemu native pair backup must never target settings.xml.",
        )

    profiles = pair_resolution.get("profiles")
    if not isinstance(profiles, list) or len(profiles) != 2:
        return [], _warning(
            "pair_resolution",
            "pair_not_ready",
            "Cemu native pair resolver must return exactly two profiles.",
        )
    rows_by_id = {
        str(profile.get("profile_id")): profile
        for profile in profiles
        if isinstance(profile, Mapping)
    }
    if set(rows_by_id) != set(NATIVE_PAIR_PROFILE_CONTRACT):
        return [], _warning(
            "pair_resolution",
            "pair_not_ready",
            "Cemu native pair must be exactly controller0.xml and controller1.xml.",
        )

    targets: List[Dict[str, Any]] = []
    parents: set[Path] = set()
    for profile_id, contract in NATIVE_PAIR_PROFILE_CONTRACT.items():
        profile = rows_by_id[profile_id]
        if any(profile.get(field) != expected for field, expected in contract.items()):
            return [], _warning(
                "pair_resolution",
                "pair_not_ready",
                f"{profile_id} did not match its locked player/type contract.",
            )
        raw_path = profile.get("path")
        if not raw_path:
            return [], _warning(
                "pair_resolution",
                "pair_not_ready",
                f"{profile_id} did not include a server-resolved path.",
            )
        raw_target = Path(str(raw_path))
        reparse_warning = _native_pair_reparse_path_warning(
            root,
            raw_target,
            source=profile_id,
            allow_missing_components=False,
        )
        if reparse_warning is not None:
            return [], reparse_warning
        path = raw_target.resolve()
        relative_path = _relative_path_or_none(root, path)
        if (
            relative_path is None
            or relative_path != profile.get("relative_path")
            or path.name != profile_id
            or path.parent.name.casefold() != "controllerprofiles"
            or not path.is_file()
        ):
            return [], _warning(
                "pair_resolution",
                "pair_target_invalid",
                f"{profile_id} did not resolve to its exact root-gated controllerProfiles target.",
            )
        parents.add(path.parent.resolve())
        targets.append(
            {
                **contract,
                "profile_id": profile_id,
                "path": path,
                "relative_path": relative_path,
            }
        )
    if len(parents) != 1:
        return [], _warning(
            "pair_resolution",
            "pair_target_invalid",
            "Cemu controller0.xml and controller1.xml must share one controllerProfiles directory.",
        )
    return targets, None


def _native_pair_digest(
    *,
    environmental_proof_hash: str,
    source_rows: Iterable[Mapping[str, Any]],
) -> str:
    digest_payload = {
        "resolver_schema": CEMU_NATIVE_PAIR_SCHEMA,
        "environmental_proof_hash": environmental_proof_hash,
        "targets": [
            {
                "player": row["player"],
                "controller_index": row["controller_index"],
                "profile_id": row["profile_id"],
                "profile_type": row["profile_type"],
                "original_relative_path": row["relative_path"],
                "before_exists": True,
                "sha256_before": row["sha256_before"],
                "bytes_copied": row["bytes_copied"],
            }
            for row in source_rows
        ],
    }
    canonical = json.dumps(digest_payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _create_native_pair_transaction_directory(
    *,
    root: Path,
    timestamp: str,
    date_part: str,
    pair_digest: str,
) -> Tuple[Optional[Path], Optional[Dict[str, str]]]:
    backup_root_candidate = root / NATIVE_PAIR_BACKUP_ROOT_RELATIVE
    date_candidate = backup_root_candidate / date_part
    for source, candidate in (
        ("pair_backup_root", backup_root_candidate),
        ("pair_backup_date", date_candidate),
    ):
        reparse_warning = _native_pair_reparse_path_warning(
            root,
            candidate,
            source=source,
            allow_missing_components=True,
        )
        if reparse_warning is not None:
            if (
                source == "pair_backup_root"
                and reparse_warning.get("code") == "path_outside_drive_root"
            ):
                return None, _warning(
                    "backup",
                    "outside_backup_root",
                    "Rejected Cemu pair backup root because it resolves outside drive_root.",
                )
            return None, reparse_warning
    backup_root = backup_root_candidate.resolve()
    date_directory = date_candidate.resolve()
    try:
        backup_root.relative_to(root)
        date_directory.relative_to(backup_root)
        date_directory.mkdir(parents=True, exist_ok=True)
        for source, candidate in (
            ("pair_backup_root", backup_root_candidate),
            ("pair_backup_date", date_candidate),
        ):
            reparse_warning = _native_pair_reparse_path_warning(
                root,
                candidate,
                source=source,
                allow_missing_components=False,
            )
            if reparse_warning is not None:
                return None, reparse_warning
    except ValueError:
        return None, _warning(
            "backup",
            "outside_backup_root",
            "Rejected Cemu pair backup root because it resolves outside drive_root.",
        )
    except Exception as exc:
        return None, _warning(
            "backup",
            "backup_write_failed",
            f"Could not create the Cemu pair backup root ({type(exc).__name__}).",
        )

    base_name = f"{timestamp}-{pair_digest[:12]}"
    suffixes = [""] + [f"-{number:02d}" for number in range(1, MAX_SUFFIX_ATTEMPTS + 1)]
    for suffix in suffixes:
        transaction_dir = date_directory / f"{base_name}{suffix}"
        reparse_warning = _native_pair_reparse_path_warning(
            root,
            transaction_dir,
            source="pair_backup_transaction",
            allow_missing_components=True,
        )
        if reparse_warning is not None:
            return None, reparse_warning
        try:
            transaction_dir.mkdir(exist_ok=False)
            reparse_warning = _native_pair_reparse_path_warning(
                root,
                transaction_dir,
                source="pair_backup_transaction",
                allow_missing_components=False,
            )
            if reparse_warning is not None:
                try:
                    transaction_dir.rmdir()
                except Exception:
                    pass
                return None, reparse_warning
            return transaction_dir, None
        except FileExistsError:
            continue
        except Exception as exc:
            return None, _warning(
                "backup",
                "backup_write_failed",
                f"Could not create the Cemu pair transaction directory ({type(exc).__name__}).",
            )
    return None, _warning(
        "backup",
        "backup_conflict",
        "All Cemu pair backup transaction names already exist; refusing to overwrite.",
    )


def _write_bytes_exclusive_durable(path: Path, value: bytes) -> None:
    with path.open("xb") as output_file:
        output_file.write(value)
        output_file.flush()
        os.fsync(output_file.fileno())


def _sha256_for_existing_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cleanup_native_pair_artifacts(transaction_dir: Path, artifact_paths: Iterable[Path]) -> bool:
    cleanup_succeeded = True
    for path in reversed(list(artifact_paths)):
        try:
            if path.exists():
                path.unlink()
        except Exception:
            cleanup_succeeded = False
        if path.exists():
            cleanup_succeeded = False
    try:
        if transaction_dir.exists():
            transaction_dir.rmdir()
    except Exception:
        cleanup_succeeded = False
    return cleanup_succeeded and not transaction_dir.exists()


def _native_pair_manifest(
    *,
    root: Path,
    transaction_dir: Path,
    manifest_path: Path,
    transaction_id: str,
    created_at: str,
    pair_digest: str,
    targets: List[Dict[str, Any]],
    environmental_proof: Mapping[str, Any],
) -> Dict[str, Any]:
    discovery_summary = environmental_proof.get("discovery_summary") or {}
    cemu_process = discovery_summary.get("cemu_process") or {}
    return {
        "backup_schema": NATIVE_PAIR_BACKUP_SCHEMA,
        "emulator": CEMU_EMULATOR_ID,
        "config_kind": "controller_profile_pair_xml",
        "resolver_schema": CEMU_NATIVE_PAIR_SCHEMA,
        "created_at": created_at,
        "transaction_id": transaction_id,
        "transaction_relative_path": _relative_path_text(root, transaction_dir),
        "manifest_relative_path": _relative_path_text(root, manifest_path),
        "generated_by": NATIVE_PAIR_BACKUP_HELPER_ID,
        "restore_eligible": True,
        "live_write_authority": "none",
        "settings_xml_targeted": False,
        "environmental_proof_hash": environmental_proof.get("proof_hash"),
        "environmental_proof_schema_version": environmental_proof.get("proof_schema_version"),
        "proof_hash_algorithm": environmental_proof.get("proof_hash_algorithm"),
        "cemu_process_running": cemu_process.get("running"),
        "pair_digest": pair_digest,
        "targets": targets,
        "operator_rules": _operator_rules(),
        "safety": _native_pair_safety_metadata(),
    }


def _public_native_pair_resolution(pair_resolution: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "status": pair_resolution.get("status"),
        "schema": pair_resolution.get("schema"),
        "target_files": list(pair_resolution.get("target_files") or []),
        "settings_xml_targeted": pair_resolution.get("settings_xml_targeted"),
        "current_binding_collision": pair_resolution.get("current_binding_collision"),
        "blockers": list(pair_resolution.get("blockers") or []),
        "warnings": list(pair_resolution.get("warnings") or []),
    }


def _native_pair_environmental_proof_block(
    environmental_proof: Optional[Mapping[str, Any]],
) -> Dict[str, Any]:
    proof = environmental_proof or {}
    discovery_summary = proof.get("discovery_summary") or {}
    cemu_process = discovery_summary.get("cemu_process") or {}
    return {
        "proof_schema_version": proof.get("proof_schema_version"),
        "proof_hash_algorithm": proof.get("proof_hash_algorithm"),
        "proof_hash": proof.get("proof_hash"),
        "cemu_process_running": cemu_process.get("running"),
    }


def _native_pair_safety_metadata() -> Dict[str, Any]:
    return {
        "read_only": False,
        "reads_files": True,
        "writes_files": True,
        "creates_directories": True,
        "creates_backups": True,
        "mutates_xml": False,
        "writes_live_config": False,
        "applies_config": False,
        "restores_config": False,
        "settings_xml_targeted": False,
        "live_write_authority": "none",
    }


def _native_pair_result(
    *,
    status: str,
    root: Path,
    environmental_proof: Optional[Mapping[str, Any]] = None,
    pair_resolution: Optional[Mapping[str, Any]] = None,
    pair_digest: Optional[str] = None,
    transaction_relative_path: Optional[str] = None,
    manifest_relative_path: Optional[str] = None,
    manifest_sha256: Optional[str] = None,
    targets: Optional[List[Dict[str, Any]]] = None,
    backup_written: bool = False,
    manifest_written: bool = False,
    cleanup_attempted: bool = False,
    cleanup_succeeded: Optional[bool] = None,
    warnings: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    del root  # Pair results and manifests intentionally expose relative paths only.
    return {
        "status": status,
        "emulator": CEMU_EMULATOR_ID,
        "backup_schema": NATIVE_PAIR_BACKUP_SCHEMA,
        "pair_resolution": _public_native_pair_resolution(pair_resolution or {}),
        "environmental_proof": _native_pair_environmental_proof_block(environmental_proof),
        "pair_digest": pair_digest,
        "transaction_relative_path": transaction_relative_path,
        "manifest_relative_path": manifest_relative_path,
        "manifest_sha256": manifest_sha256,
        "targets": list(targets or []),
        "backup_written": backup_written,
        "manifest_written": manifest_written,
        "cleanup_attempted": cleanup_attempted,
        "cleanup_succeeded": cleanup_succeeded,
        "settings_xml_targeted": False,
        "warnings": [_normalize_warning(warning, "pair_backup") for warning in warnings or []],
        "operator_rules": _operator_rules(),
        "safety": _native_pair_safety_metadata(),
        "provenance": {
            "generated_by": NATIVE_PAIR_BACKUP_HELPER_ID,
            "resolver_source": CEMU_NATIVE_PAIR_SCHEMA,
            "backup_scope": "native_controller_profile_pair_backup_only",
            "live_write_authority": "none",
        },
    }


def backup_cemu_controller_config(
    drive_root: PathValue,
    *,
    additional_candidates: Optional[List[PathValue]] = None,
    running_process_names: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Back up the chosen Cemu controller/config file.

    The flow is intentionally direct: run preview, validate the chosen
    candidate, read bytes from that exact file, write a backup under
    .aa/backups/cemu, then write a metadata sidecar. This helper does not write
    to Cemu config files and does not apply or restore anything.
    """

    root = Path(drive_root).resolve()
    environmental_proof = build_cemu_environmental_proof(
        root,
        additional_candidates=additional_candidates,
        running_process_names=running_process_names,
    )
    process_refusal = _process_state_refusal(environmental_proof)
    if process_refusal is not None:
        status, warning = process_refusal
        return _result(
            status=status,
            root=root,
            preview={},
            environmental_proof=environmental_proof,
            chosen_candidate=None,
            warnings=[warning],
        )

    preview = preview_cemu_controller_config(
        root,
        additional_candidates=additional_candidates,
    )
    chosen_candidate = preview.get("chosen_candidate")

    if chosen_candidate is None:
        return _result(
            status="no_candidate",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=None,
            warnings=[
                _warning("candidate", "no_candidate", "Cemu backup requires a chosen preview candidate.")
            ],
        )

    if preview.get("status") != "preview_ready":
        return _result(
            status="preview_not_ready",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            warnings=[
                _warning(
                    "preview",
                    "preview_not_ready",
                    f"Cemu preview status must be preview_ready; got {preview.get('status')}.",
                )
            ],
        )

    validation_warning = _candidate_validation_warning(chosen_candidate)
    if validation_warning is not None:
        return _result(
            status="ineligible_candidate",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            warnings=[validation_warning],
        )

    target_path = _target_path_from_candidate(root, chosen_candidate)
    target_relative_path = _relative_path_or_none(root, target_path)
    if target_relative_path is None:
        return _result(
            status="outside_drive_root",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            original_path=target_path,
            warnings=[
                _warning(
                    "safety",
                    "outside_drive_root",
                    "Rejected Cemu backup target because it resolves outside drive_root.",
                )
            ],
        )

    try:
        source_bytes = target_path.read_bytes()
    except Exception as exc:
        return _result(
            status="read_error",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            original_path=target_path,
            original_relative_path=target_relative_path,
            warnings=[
                _warning(
                    "file_read",
                    "read_error",
                    f"Could not read chosen Cemu target bytes: {type(exc).__name__}: {exc}",
                )
            ],
        )

    sha256_before = hashlib.sha256(source_bytes).hexdigest()
    created_at, timestamp, date_part = _timestamp_values()
    backup_pair, backup_warning = _first_available_backup_pair(
        root=root,
        config_kind=str(chosen_candidate["config_kind"]),
        original_filename=target_path.name,
        timestamp=timestamp,
        date_part=date_part,
        short_sha256=sha256_before[:12],
    )
    if backup_warning is not None:
        return _result(
            status="backup_conflict",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            original_path=target_path,
            original_relative_path=target_relative_path,
            sha256_before=sha256_before,
            bytes_copied=len(source_bytes),
            warnings=[backup_warning],
        )

    backup_path, metadata_path = backup_pair
    backup_relative_path = _relative_path_or_none(root, backup_path)
    metadata_relative_path = _relative_path_or_none(root, metadata_path)
    if backup_relative_path is None or metadata_relative_path is None:
        return _result(
            status="outside_drive_root",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            original_path=target_path,
            original_relative_path=target_relative_path,
            sha256_before=sha256_before,
            bytes_copied=len(source_bytes),
            warnings=[
                _warning(
                    "safety",
                    "outside_backup_root",
                    "Rejected Cemu backup destination because it resolves outside drive_root.",
                )
            ],
        )

    metadata = _metadata_sidecar(
        config_kind=str(chosen_candidate["config_kind"]),
        target_path=target_path,
        target_relative_path=target_relative_path,
        backup_path=backup_path,
        backup_relative_path=backup_relative_path,
        metadata_path=metadata_path,
        metadata_relative_path=metadata_relative_path,
        sha256_before=sha256_before,
        bytes_copied=len(source_bytes),
        created_at=created_at,
        preview=preview,
        environmental_proof=environmental_proof,
    )

    try:
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        _write_bytes_exclusive(backup_path, source_bytes)
    except FileExistsError:
        return _result(
            status="backup_conflict",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            original_path=target_path,
            original_relative_path=target_relative_path,
            backup_path=backup_path,
            backup_relative_path=backup_relative_path,
            metadata_path=metadata_path,
            metadata_relative_path=metadata_relative_path,
            sha256_before=sha256_before,
            bytes_copied=len(source_bytes),
            warnings=[_warning("backup", "backup_conflict", "Backup file already exists.")],
        )
    except Exception as exc:
        return _result(
            status="backup_write_error",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            original_path=target_path,
            original_relative_path=target_relative_path,
            backup_path=backup_path,
            backup_relative_path=backup_relative_path,
            metadata_path=metadata_path,
            metadata_relative_path=metadata_relative_path,
            sha256_before=sha256_before,
            bytes_copied=len(source_bytes),
            warnings=[
                _warning(
                    "backup",
                    "backup_write_error",
                    f"Could not write Cemu backup bytes: {type(exc).__name__}: {exc}",
                )
            ],
        )

    try:
        _write_text_exclusive(
            metadata_path,
            json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        )
    except Exception as exc:
        cleanup_succeeded = _unlink_if_present(backup_path)
        return _result(
            status="metadata_write_error",
            root=root,
            preview=preview,
            environmental_proof=environmental_proof,
            chosen_candidate=chosen_candidate,
            original_path=target_path,
            original_relative_path=target_relative_path,
            backup_path=backup_path,
            backup_relative_path=backup_relative_path,
            metadata_path=metadata_path,
            metadata_relative_path=metadata_relative_path,
            sha256_before=sha256_before,
            bytes_copied=len(source_bytes),
            backup_written=False,
            metadata_written=False,
            warnings=[
                _warning(
                    "metadata",
                    "metadata_write_error",
                    (
                        "Backup metadata sidecar failed; the incomplete backup pair was "
                        f"{'removed' if cleanup_succeeded else 'not removable'}: "
                        f"{type(exc).__name__}: {exc}"
                    ),
                )
            ],
        )

    return _result(
        status="backed_up",
        root=root,
        preview=preview,
        environmental_proof=environmental_proof,
        chosen_candidate=chosen_candidate,
        original_path=target_path,
        original_relative_path=target_relative_path,
        backup_path=backup_path,
        backup_relative_path=backup_relative_path,
        metadata_path=metadata_path,
        metadata_relative_path=metadata_relative_path,
        sha256_before=sha256_before,
        bytes_copied=len(source_bytes),
        backup_written=True,
        metadata_written=True,
    )


def _process_state_refusal(
    environmental_proof: Mapping[str, Any],
) -> Optional[Tuple[str, Dict[str, str]]]:
    discovery_summary = environmental_proof.get("discovery_summary") or {}
    cemu_process = discovery_summary.get("cemu_process") or {}
    running_state = cemu_process.get("running")

    if running_state is True:
        return (
            "cemu_process_running",
            _warning(
                "cemu_process",
                "cemu_process_running",
                "Cemu.exe is running; backup refused until the PID is fully dead.",
            ),
        )
    if running_state is None:
        return (
            "cemu_process_unknown",
            _warning(
                "cemu_process",
                "cemu_process_unknown",
                "Cemu.exe running state could not be verified; backup refused conservatively.",
            ),
        )
    return None


def _candidate_validation_warning(candidate: Any) -> Optional[Dict[str, str]]:
    if not isinstance(candidate, Mapping):
        return _warning("candidate", "Chosen Cemu candidate must be a mapping.")
    if candidate.get("eligible") is not True:
        return _warning("candidate", "Chosen Cemu candidate must be eligible.")
    if candidate.get("exists") is not True:
        return _warning("candidate", "Chosen Cemu candidate must exist.")
    if candidate.get("is_file") is not True:
        return _warning("candidate", "Chosen Cemu candidate must be a file.")
    if not candidate.get("path"):
        return _warning("candidate", "Chosen Cemu candidate must include a path.")
    if candidate.get("config_kind") not in ALLOWED_CONFIG_KINDS:
        return _warning(
            "candidate",
            "Chosen Cemu candidate config_kind is not allowed for backup.",
        )
    return None


def _target_path_from_candidate(root: Path, candidate: Mapping[str, Any]) -> Path:
    raw_path = Path(str(candidate["path"]))
    if raw_path.is_absolute():
        return raw_path.resolve()
    return (root / raw_path).resolve()


def _first_available_backup_pair(
    *,
    root: Path,
    config_kind: str,
    original_filename: str,
    timestamp: str,
    date_part: str,
    short_sha256: str,
) -> Tuple[Optional[Tuple[Path, Path]], Optional[Dict[str, str]]]:
    backup_root = (root / BACKUP_ROOT_RELATIVE).resolve()
    backup_dir = (backup_root / config_kind / date_part).resolve()
    try:
        backup_dir.relative_to(backup_root)
    except ValueError:
        return None, _warning(
            "safety",
            "Rejected Cemu backup directory because it resolves outside the Cemu backup root.",
        )

    # Keep the descriptive target name in metadata, not in both artifact names.
    # The former name exceeded MAX_PATH on ordinary Windows test/workspace roots.
    base_name = f"{timestamp}-{short_sha256}"
    suffixes = [""] + [f"-{suffix_number:02d}" for suffix_number in range(1, MAX_SUFFIX_ATTEMPTS + 1)]

    for suffix in suffixes:
        backup_path = backup_dir / f"{base_name}{suffix}.bak"
        metadata_path = backup_dir / f"{base_name}{suffix}.metadata.json"
        if not backup_path.exists() and not metadata_path.exists():
            return (backup_path, metadata_path), None

    return None, _warning(
        "backup",
        "All Cemu backup filename attempts already exist; refusing to overwrite.",
    )


def _metadata_sidecar(
    *,
    config_kind: str,
    target_path: Path,
    target_relative_path: str,
    backup_path: Path,
    backup_relative_path: str,
    metadata_path: Path,
    metadata_relative_path: str,
    sha256_before: str,
    bytes_copied: int,
    created_at: str,
    preview: Mapping[str, Any],
    environmental_proof: Mapping[str, Any],
) -> Dict[str, Any]:
    proof_discovery_summary = environmental_proof.get("discovery_summary") or {}
    return {
        "backup_schema": BACKUP_HELPER_ID,
        "emulator": CEMU_EMULATOR_ID,
        "config_kind": config_kind,
        "original_path": str(target_path),
        "original_relative_path": target_relative_path,
        "backup_path": str(backup_path),
        "backup_relative_path": backup_relative_path,
        "metadata_path": str(metadata_path),
        "metadata_relative_path": metadata_relative_path,
        "sha256_before": sha256_before,
        "bytes_copied": bytes_copied,
        "created_at": created_at,
        "generated_by": BACKUP_HELPER_ID,
        "live_write_authority": "none",
        "restore_eligible": True,
        "preview_status": preview.get("status"),
        "preview_provenance": dict(preview.get("provenance") or {}),
        "environmental_proof_hash": environmental_proof.get("proof_hash"),
        "environmental_proof_schema_version": environmental_proof.get("proof_schema_version"),
        "proof_hash_algorithm": environmental_proof.get("proof_hash_algorithm"),
        "environmental_proof_preflight": environmental_proof.get("preflight"),
        "environmental_discovery_summary": proof_discovery_summary,
        "conflict_vectors": proof_discovery_summary.get("conflict_vectors") or [],
        "operator_rules": _operator_rules(),
        "safety": _safety_metadata(),
    }


def _result(
    *,
    status: str,
    root: Path,
    preview: Mapping[str, Any],
    environmental_proof: Mapping[str, Any],
    chosen_candidate: Optional[Mapping[str, Any]],
    original_path: Optional[Path] = None,
    original_relative_path: Optional[str] = None,
    backup_path: Optional[Path] = None,
    backup_relative_path: Optional[str] = None,
    metadata_path: Optional[Path] = None,
    metadata_relative_path: Optional[str] = None,
    sha256_before: Optional[str] = None,
    bytes_copied: int = 0,
    backup_written: bool = False,
    metadata_written: bool = False,
    warnings: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    return {
        "status": status,
        "emulator": CEMU_EMULATOR_ID,
        "chosen_candidate": dict(chosen_candidate) if chosen_candidate else None,
        "preview": dict(preview),
        "environmental_proof": _environmental_proof_result_block(environmental_proof),
        "original_path": str(original_path) if original_path else None,
        "original_relative_path": original_relative_path,
        "backup_path": str(backup_path) if backup_path else None,
        "backup_relative_path": backup_relative_path,
        "metadata_path": str(metadata_path) if metadata_path else None,
        "metadata_relative_path": metadata_relative_path,
        "sha256_before": sha256_before,
        "bytes_copied": bytes_copied,
        "backup_written": backup_written,
        "metadata_written": metadata_written,
        "warnings": [_normalize_warning(warning, "backup") for warning in warnings or []],
        "operator_rules": _operator_rules(),
        "safety": _safety_metadata(),
        "provenance": _provenance_metadata(),
        "backup_root_relative": _relative_path_text(root, root / BACKUP_ROOT_RELATIVE),
    }


def _environmental_proof_result_block(environmental_proof: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "proof_schema_version": environmental_proof.get("proof_schema_version"),
        "proof_hash_algorithm": environmental_proof.get("proof_hash_algorithm"),
        "proof_hash": environmental_proof.get("proof_hash"),
        "discovery_summary": environmental_proof.get("discovery_summary"),
        "preflight": environmental_proof.get("preflight"),
        "operator_rules": environmental_proof.get("operator_rules"),
    }


def _timestamp_values() -> Tuple[str, str, str]:
    value = _utc_now()
    created_at = value.isoformat().replace("+00:00", "Z")
    timestamp = value.strftime("%Y%m%dT%H%M%S%fZ")
    date_part = value.strftime("%Y%m%d")
    return created_at, timestamp, date_part


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _safe_filename(filename: str) -> str:
    cleaned = []
    for character in filename:
        if character.isalnum() or character in {".", "-", "_"}:
            cleaned.append(character)
        else:
            cleaned.append("-")
    safe = "".join(cleaned).strip(".-_")
    return safe or "cemu-config.xml"


def _write_bytes_exclusive(path: Path, value: bytes) -> None:
    with path.open("xb") as backup_file:
        backup_file.write(value)


def _write_text_exclusive(path: Path, value: str) -> None:
    with path.open("x", encoding="utf-8") as metadata_file:
        metadata_file.write(value)


def _unlink_if_present(path: Path) -> bool:
    try:
        if path.exists():
            path.unlink()
        return not path.exists()
    except OSError:
        return False


def _relative_path_or_none(root: Path, path: Path) -> Optional[str]:
    try:
        return _relative_path_text(root, path)
    except ValueError:
        return None


def _relative_path_text(root: Path, path: Path) -> str:
    return str(path.resolve().relative_to(root)).replace("\\", "/")


def _normalize_warning(raw_warning: Any, fallback_source: str) -> Dict[str, str]:
    if isinstance(raw_warning, Mapping):
        return {
            "source": str(raw_warning.get("source") or fallback_source),
            "code": str(raw_warning.get("code") or "legacy"),
            "reason": str(raw_warning.get("reason") or raw_warning),
        }

    return _warning(fallback_source, "legacy", str(raw_warning))


def _warning(source: str, code: str, reason: Optional[str] = None) -> Dict[str, str]:
    if reason is None:
        return {
            "source": source,
            "code": "legacy",
            "reason": code,
        }
    return {
        "source": source,
        "code": code,
        "reason": reason,
    }


def _operator_rules() -> Dict[str, bool]:
    return {
        "future_apply_requires_cemu_exe_dead": True,
        "future_restore_requires_cemu_exe_dead": True,
        "launchbox_or_bigbox_may_remain_open_if_idle": True,
        "no_visible_game_session_is_not_sufficient": True,
    }


def _safety_metadata() -> Dict[str, Any]:
    return {
        "read_only": False,
        "reads_files": True,
        "writes_files": True,
        "creates_directories": True,
        "creates_backups": True,
        "mutates_xml": False,
        "writes_live_config": False,
        "applies_config": False,
        "restores_config": False,
        "live_write_authority": "none",
    }


def _provenance_metadata() -> Dict[str, str]:
    return {
        "generated_by": BACKUP_HELPER_ID,
        "preview_source": PREVIEW_HELPER_ID,
        "backup_scope": "backup_only",
        "live_write_authority": "none",
    }
