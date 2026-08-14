#!/usr/bin/env python3
"""Factory-seal a verified Arcade Assistant clone target.

This module intentionally operates on an explicit target drive.  It refuses to
seal the checkout that contains this file and journals mutations so an ordinary
failure can restore the target before returning a non-zero exit code.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Sequence

try:
    from scripts.aa_topology import inspect_aa_topology, normalize_seal_topology, restore_seal_topology
except ModuleNotFoundError:  # Direct ``python scripts/factory_seal.py`` execution.
    from aa_topology import inspect_aa_topology, normalize_seal_topology, restore_seal_topology


REPO_DIR_NAME = "Arcade Assistant Local"
TARGET_MARKER = Path(".aa/factory-seal-target.json")
QUARANTINE_NAME = ".factory-seal-quarantine"
UNPROVISIONED_DEVICE_ID = "generate-a-uuid-on-first-boot"
SCOREKEEPER_CONFIRMATION = "DELETE SCOREKEEPER"
DRIVE_RESIDUE_DIR_NAMES = ("backups", "handoff", "AA-Recovery-Backups", "basement-overlays-backup")
AGENT_SCRATCH_DIR_NAMES = (
    ".agent",
    ".claude",
    ".codex",
    ".kiro",
    ".playwright-mcp",
    ".vscode",
    "AA_DRIVE_ROOT_NOT_SET",
    "agent-tools",
    "agents",
    "bench",
    "claude",
    "cloud_code",
    "codex-tasks",
    "patent",
    "plan",
    "projects",
    "pt",
    "scratch",
    "tasks",
    "tmp",
    "__screenshots",
)
LEGACY_AA_GLOB = ".aa.legacy*"
PROMPT_TRAIL_DIR_NAMES = ("handoffs",)
PROMPT_DATED_COMMENT_RE = re.compile(r"^\s*#{1,6}\s*Last updated:\s*\d{4}-\d{2}-\d{2}.*$", re.IGNORECASE)
PROMPT_DATED_HEADING_RE = re.compile(r"^(#{1,6}\s.*\S)\s*\(\d{4}-\d{2}-\d{2}\)\s*$")
SERVICE_KEY_NAMES = {"SUPABASE_SERVICE_KEY", "SUPABASE_SERVICE_ROLE_KEY"}
TOKEN_KEY_NAMES = {
    "AA_DEVICE_TOKEN",
    "AA_SERVICE_TOKEN",
    "AA_PROVISIONING_TOKEN",
    *SERVICE_KEY_NAMES,
    "GEMINI_API_KEY",
    "CLAUDE_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "ELEVENLABS_API_KEY",
}
PUBLIC_KEY_NAMES = {
    "SUPABASE_ANON_KEY",
    "SUPABASE_PUBLISHABLE_KEY",
    "VITE_SUPABASE_ANON_KEY",
    "VITE_SUPABASE_PUBLISHABLE_KEY",
}
TEXT_EXTENSIONS = {
    "",
    ".bat",
    ".cfg",
    ".conf",
    ".env",
    ".ini",
    ".js",
    ".json",
    ".jsx",
    ".md",
    ".mjs",
    ".ps1",
    ".py",
    ".sh",
    ".toml",
    ".ts",
    ".tsx",
    ".txt",
    ".yaml",
    ".yml",
}
SKIP_SCAN_DIRS = {"node_modules", ".git", ".venv", "dist", "tests", "__tests__", "docs", "Emulators", "Roms", "Console ROMs"}
PERSONAL_LED_LICENSE_RE = re.compile(r".+-.+@.+_\d+\.dat$", re.IGNORECASE)
ENV_LINE_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")


class SealBlocked(RuntimeError):
    """Raised when a target fails a pre-mutation factory-seal gate."""


@dataclass(frozen=True)
class PreserveSpec:
    label: str
    path: Path
    required: bool = True


def _resolve_existing(path: Path | str, label: str) -> Path:
    candidate = Path(path).expanduser()
    if not candidate.exists():
        raise SealBlocked(f"{label} does not exist: {candidate}")
    return candidate.resolve()


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f".{path.name}.{secrets.token_hex(6)}.tmp")
    try:
        temp_path.write_bytes(data)
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def _git_head(repo_root: Path) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.stdout.strip() if completed.returncode == 0 else "unknown"


def mark_target(*, source_root: Path, target_root: Path, verified: bool) -> Path:
    source = _resolve_existing(source_root, "source root")
    target = _resolve_existing(target_root, "target root")
    source_repo = source / REPO_DIR_NAME
    target_repo = target / REPO_DIR_NAME
    executing_repo = Path(__file__).resolve().parents[1]

    if source == target or _is_relative_to(source, target) or _is_relative_to(target, source):
        raise SealBlocked("source and target must be distinct, non-nested roots")
    if source_repo.resolve() != executing_repo:
        raise SealBlocked("mark-target must be run from the declared golden source checkout")
    if not (target_repo / "start-aa.bat").is_file() or not (target / "LaunchBox" / "Data").is_dir():
        raise SealBlocked("target is not a recognized Arcade Assistant clone")
    if not verified:
        raise SealBlocked("Drive Manager verification must be recorded before marking a target")

    marker = target / TARGET_MARKER
    payload = {
        "schema_version": 1,
        "source_root": str(source),
        "target_root": str(target),
        "source_commit": _git_head(source_repo),
        "clone_verified": True,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    _atomic_write(marker, json.dumps(payload, indent=2).encode("utf-8"))
    return marker


def _load_and_validate_marker(*, source: Path, target: Path) -> dict:
    marker_path = target / TARGET_MARKER
    try:
        payload = json.loads(marker_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SealBlocked(f"missing or unreadable factory target marker: {marker_path}") from exc
    if payload.get("schema_version") != 1 or payload.get("clone_verified") is not True:
        raise SealBlocked("factory target marker is not verified")
    if Path(payload.get("source_root", "")).resolve() != source:
        raise SealBlocked("factory target marker source does not match --source-root")
    if Path(payload.get("target_root", "")).resolve() != target:
        raise SealBlocked("factory target marker target does not match --target-root")
    return payload


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_path(path: Path) -> str:
    if path.is_file():
        return _sha256_file(path)
    digest = hashlib.sha256()
    for current, dirs, files in os.walk(path, topdown=True, followlinks=False):
        dirs.sort(key=str.lower)
        files.sort(key=str.lower)
        current_path = Path(current)
        for name in files:
            file_path = current_path / name
            relative = file_path.relative_to(path).as_posix()
            digest.update(relative.encode("utf-8"))
            if file_path.is_symlink():
                digest.update(os.readlink(file_path).encode("utf-8"))
            else:
                digest.update(bytes.fromhex(_sha256_file(file_path)))
    return digest.hexdigest()


def preserve_specs(target: Path) -> list[PreserveSpec]:
    repo = target / REPO_DIR_NAME
    return [
        PreserveSpec("frontend_dist", repo / "frontend" / "dist"),
        PreserveSpec("frontend_dependencies", repo / "frontend" / "node_modules"),
        PreserveSpec("electron_runtime", repo / "frontend" / "node_modules" / "electron" / "dist" / "electron.exe"),
        PreserveSpec("gateway_dependencies", repo / "node_modules"),
        PreserveSpec("gateway_local_dependencies", repo / "gateway" / "node_modules", required=False),
        PreserveSpec("drive_manifest", target / ".aa" / "manifest.json"),
        PreserveSpec("known_encoders", repo / "backend" / "data" / "known_encoders.json"),
        PreserveSpec("encoder_board_registry", repo / "backend" / "configs" / "encoder_boards.json"),
        PreserveSpec("dewey_art_index", repo / "gateway" / "data" / "dewey_art_index.json"),
        PreserveSpec("dewey_library_index", repo / "backend" / "data" / "dewey_library_index_v1.json"),
        PreserveSpec("dewey_nes_index", repo / "backend" / "data" / "dewey_library_index_nes_v1.json"),
        PreserveSpec("runtime_prompts", repo / "prompts"),
        PreserveSpec("operational_sequence_manifest", repo / "docs" / "config" / "operational_sequence_manifest.yaml"),
        PreserveSpec("launchbox_parser_cache", repo / "backend" / "cache" / "launchbox_parser_cache.json"),
        PreserveSpec("offline_python_wheels", repo / "runtime" / "python" / "wheels"),
        PreserveSpec("offline_python_manifest", repo / "runtime" / "python" / "manifest.json"),
    ]


def snapshot_preserved(target: Path) -> dict[str, dict[str, str | bool]]:
    result: dict[str, dict[str, str | bool]] = {}
    missing: list[str] = []
    for spec in preserve_specs(target):
        exists = spec.path.exists()
        if spec.required and not exists:
            missing.append(f"{spec.label}: {spec.path}")
        result[spec.label] = {
            "path": str(spec.path.relative_to(target)).replace("\\", "/"),
            "required": spec.required,
            "present": exists,
            "sha256": _sha256_path(spec.path) if exists else "",
        }
    if missing:
        raise SealBlocked("required shipped runtime assets are missing:\n- " + "\n- ".join(missing))
    return result


def _sensitive_backup(path: Path) -> bool:
    lowered = path.name.lower()
    sensitive = any(token in lowered for token in (".env", "credential", "secret", "service_key", "service-role"))
    backup = any(token in lowered for token in (".bak", ".backup", ".old", ".orig", "~"))
    return sensitive and backup


def _scan_file_for_service_key(path: Path) -> tuple[bool, bool]:
    carry = ""
    found_secret = False
    found_service_assignment = False
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), ""):
                combined = carry + chunk
                found_secret = found_secret or bool(re.search(r"sb_secret_[A-Za-z0-9_-]{16,}", combined, re.IGNORECASE))
                lines = combined.splitlines(keepends=True)
                carry = ""
                if lines and not lines[-1].endswith(("\n", "\r")):
                    carry = lines.pop()
                for line in lines:
                    match = ENV_LINE_RE.match(line.rstrip("\r\n"))
                    if match and match.group(1).upper() in SERVICE_KEY_NAMES and match.group(2).strip().lower() not in {"", "vault_managed", "placeholder-boot-only"}:
                        found_service_assignment = True
            if carry:
                match = ENV_LINE_RE.match(carry)
                if match and match.group(1).upper() in SERVICE_KEY_NAMES and match.group(2).strip().lower() not in {"", "vault_managed", "placeholder-boot-only"}:
                    found_service_assignment = True
    except OSError as exc:
        raise SealBlocked(f"could not inspect potential secret file: {path}") from exc
    return found_secret, found_service_assignment


def _iter_secret_scan_files(target: Path) -> Iterable[Path]:
    for current, dirs, files in os.walk(target, topdown=True, followlinks=False):
        current_path = Path(current)
        relative = current_path.relative_to(target)
        dirs[:] = [
            name
            for name in dirs
            if name not in SKIP_SCAN_DIRS
            and not name.lower().startswith("dist-backup")
            and name != QUARANTINE_NAME
            and not (relative == Path(".") and name in {"LaunchBox", "Emulators", "Roms", "Console ROMs", "Bios"})
        ]
        for name in files:
            path = current_path / name
            if path.name.startswith(".env") or path.suffix.lower() in TEXT_EXTENSIONS or _sensitive_backup(path):
                yield path


def validate_no_service_keys_or_backups(target: Path) -> list[str]:
    blockers: list[str] = []
    for path in _iter_secret_scan_files(target):
        shown = path.relative_to(target).as_posix()
        if _sensitive_backup(path):
            blockers.append(f"credential backup: {shown}")
        found_secret, found_service_assignment = _scan_file_for_service_key(path)
        if found_secret or found_service_assignment:
            blockers.append(f"service-role material: {shown}")

    for vault in (target / ".aa" / "credentials.dat", target / REPO_DIR_NAME / ".aa" / "credentials.dat"):
        if not vault.exists():
            continue
        try:
            payload = json.loads(vault.read_text(encoding="utf-8"))
            secrets_map = payload["secrets"]
            # v1 = original machine vault; v2 = scoped credential set from the
            # golden-drive unbrick (AA_DEVICE_TOKEN + publishable key only).
            if payload.get("version") not in {1, 2} or not isinstance(secrets_map, dict):
                raise ValueError("invalid vault schema")
            for key, value in secrets_map.items():
                bytes.fromhex(value)
                if key.upper() in SERVICE_KEY_NAMES:
                    blockers.append(f"service-role key in vault: {vault.relative_to(target).as_posix()}")
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
            blockers.append(f"unreadable credential vault: {vault.relative_to(target).as_posix()} ({exc.__class__.__name__})")
    if blockers:
        raise SealBlocked("pre-seal security blockers:\n- " + "\n- ".join(sorted(set(blockers))))
    return blockers


def _license_paths(target: Path) -> list[Path]:
    result = [target / "LaunchBox" / "License.xml", target / "LEDBlinky" / "reg.dat"]
    led_root = target / "LEDBlinky"
    if led_root.is_dir():
        result.extend(path for path in led_root.glob("*.dat") if PERSONAL_LED_LICENSE_RE.fullmatch(path.name))
    return [path for path in result if path.exists()]


def sanitize_env_text(text: str) -> tuple[str, dict[str, str]]:
    replacements = {
        "AA_DEVICE_ID": UNPROVISIONED_DEVICE_ID,
        "DEVICE_NAME": "Arcade Cabinet",
        "DEVICE_SERIAL": "UNPROVISIONED",
        "AA_DRIVE_ROOT": "",
        "AA_IDENTITY_ROOT": "",
        "LAUNCHBOX_ROOT": "",
        **{key: "" for key in TOKEN_KEY_NAMES},
    }
    lines: list[str] = []
    seen: set[str] = set()
    audit: dict[str, str] = {}
    for line in text.splitlines():
        match = ENV_LINE_RE.match(line)
        if not match:
            lines.append(line)
            continue
        key = match.group(1)
        seen.add(key)
        if key in replacements:
            lines.append(f"{key}={replacements[key]}")
            audit[key] = "reset" if replacements[key] else "blanked"
        else:
            lines.append(line)
            audit[key] = "preserved-public" if key in PUBLIC_KEY_NAMES else "preserved-config"
    for key, value in replacements.items():
        if key not in seen:
            lines.append(f"{key}={value}")
            audit[key] = "added-reset" if value else "added-blank"
    return "\n".join(lines).rstrip() + "\n", dict(sorted(audit.items()))


class MutationJournal:
    def __init__(self, target: Path):
        self.target = target
        self.quarantine = target / QUARANTINE_NAME
        self.staged: list[tuple[Path, Path]] = []
        self.created: list[Path] = []
        if self.quarantine.exists():
            raise SealBlocked(f"unfinished factory-seal quarantine exists: {self.quarantine}")
        self.quarantine.mkdir()

    def stage_remove(self, path: Path) -> bool:
        path = path.resolve()
        if not path.exists():
            return False
        if not _is_relative_to(path, self.target) or path == self.target:
            raise SealBlocked(f"mutation escaped target root: {path}")
        for original, _backup in self.staged:
            if _is_relative_to(path, original):
                return False
        relative = path.relative_to(self.target)
        backup = self.quarantine / relative
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(backup))
        self.staged.append((path, backup))
        return True

    def replace_bytes(self, path: Path, data: bytes) -> None:
        if path.exists():
            self.stage_remove(path)
        _atomic_write(path, data)
        self.created.append(path)

    def rollback(self) -> None:
        for path in reversed(self.created):
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            else:
                path.unlink(missing_ok=True)
        for original, backup in reversed(self.staged):
            if original.exists():
                if original.is_dir():
                    shutil.rmtree(original)
                else:
                    original.unlink()
            original.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(backup), str(original))
        shutil.rmtree(self.quarantine, ignore_errors=True)

    def commit(self) -> None:
        shutil.rmtree(self.quarantine)


def _iter_repo_cache_paths(repo: Path) -> Iterable[Path]:
    pruned = {"node_modules", "dist", ".git", ".venv", QUARANTINE_NAME}
    for current, dirs, files in os.walk(repo, topdown=True, followlinks=False):
        current_path = Path(current)
        dirs[:] = [name for name in dirs if name not in pruned]
        for name in list(dirs):
            if name == "__pycache__":
                yield current_path / name
                dirs.remove(name)
        for name in files:
            if Path(name).suffix.lower() in {".pyc", ".pyo", ".tmp", ".stackdump"} or name in {"npm-debug.log", "yarn-error.log", "pnpm-debug.log"}:
                yield current_path / name


def _generate_mame_defaults(target: Path, factory_bytes: bytes) -> dict[Path, bytes]:
    try:
        from backend.services.mame_config_generator import generate_mame_config, validate_mame_config
    except ImportError:
        # Direct ``python scripts/factory_seal.py`` execution (clean_for_clone.bat)
        # puts scripts/ on sys.path, not the repo root that owns ``backend``.
        repo_root = str(Path(__file__).resolve().parents[1])
        if repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        try:
            from backend.services.mame_config_generator import generate_mame_config, validate_mame_config
        except ImportError as exc:
            raise SealBlocked("MAME factory renderer is unavailable") from exc
    controls = json.loads(factory_bytes.decode("utf-8"))
    rendered = generate_mame_config(controls)
    errors = validate_mame_config(rendered)
    if errors:
        raise SealBlocked("factory MAME mapping validation failed: " + "; ".join(errors))
    data = rendered.encode("utf-8")
    return {
        target / "Emulators" / "MAME" / "cfg" / "default.cfg": data,
        target / "Emulators" / "MAME Gamepad" / "cfg" / "default.cfg": data,
    }


def _path_size(path: Path) -> int:
    try:
        if path.is_file():
            return path.stat().st_size
    except OSError:
        return 0
    total = 0
    for current, _dirs, files in os.walk(path, topdown=True, followlinks=False):
        current_path = Path(current)
        for name in files:
            try:
                total += (current_path / name).stat().st_size
            except OSError:
                continue
    return total


def _sanitize_prompt_knowledge(text: str) -> tuple[str, list[str]]:
    lines: list[str] = []
    changes: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            lines.append(line)
            continue
        if not in_fence:
            if PROMPT_DATED_COMMENT_RE.match(line):
                changes.append(f"dropped dated line: {line.strip()}")
                continue
            heading = PROMPT_DATED_HEADING_RE.match(line)
            if heading:
                lines.append(heading.group(1))
                changes.append(f"stripped dated suffix: {line.strip()}")
                continue
        lines.append(line)
    if not changes:
        return text, changes
    return "\n".join(lines).rstrip("\n") + "\n", changes


def _seal_prompts(target: Path, journal: MutationJournal) -> tuple[list[tuple[str, int]], dict[str, list[str]]]:
    """Stage prompt trail-note removal and dated-override sanitization."""
    prompts = target / REPO_DIR_NAME / "prompts"
    removed: list[tuple[str, int]] = []
    sanitized: dict[str, list[str]] = {}
    if not prompts.is_dir():
        return removed, sanitized
    for dirname in PROMPT_TRAIL_DIR_NAMES:
        trail = prompts / dirname
        if trail.exists():
            size = _path_size(trail)
            if journal.stage_remove(trail):
                removed.append((trail.relative_to(target).as_posix(), size))
    for knowledge in sorted(prompts.glob("*_knowledge.md")):
        original = knowledge.read_text(encoding="utf-8")
        cleaned, changes = _sanitize_prompt_knowledge(original)
        if changes:
            journal.replace_bytes(knowledge, cleaned.encode("utf-8"))
            sanitized[knowledge.relative_to(target).as_posix()] = changes
    return removed, sanitized


def _iter_stray_log_paths(target: Path) -> list[Path]:
    """Every log-class file the residual gate would flag, as absolute paths.

    _collect_removals stages this exact set so the removal pass and the
    post-seal hard gate can never drift apart again (stray uvicorn/vite logs
    outside owned logs/ dirs blocked the first live sandbox seal).
    """
    repo = target / REPO_DIR_NAME
    pruned = {"node_modules", "dist", ".git", ".venv", QUARANTINE_NAME}
    hits: list[Path] = []
    for base in (target / ".aa", repo):
        if not base.is_dir():
            continue
        for current, dirs, files in os.walk(base, topdown=True, followlinks=False):
            dirs[:] = [name for name in dirs if name not in pruned]
            current_path = Path(current)
            inside_logs = "logs" in {part.lower() for part in current_path.relative_to(target).parts}
            for name in files:
                if name.lower().endswith(".log") or name.lower() == "changes.jsonl" or inside_logs:
                    hits.append(current_path / name)
    return sorted(hits)


def _find_residual_logs(target: Path) -> list[str]:
    return [path.relative_to(target).as_posix() for path in _iter_stray_log_paths(target)]


def _surviving_residue(target: Path) -> list[str]:
    repo = target / REPO_DIR_NAME
    candidates: list[Path] = [target / name for name in DRIVE_RESIDUE_DIR_NAMES]
    candidates.extend([target / "logs", target / "state", target / "prompts", repo / "handoff"])
    for scratch_root in (repo, target):
        candidates.extend(scratch_root / name for name in AGENT_SCRATCH_DIR_NAMES)
    candidates.extend(target.glob(LEGACY_AA_GLOB))
    candidates.extend(repo.glob(LEGACY_AA_GLOB))
    return sorted({path.relative_to(target).as_posix() for path in candidates if path.exists()})


def _render_seal_report_md(report: dict) -> str:
    removed_bytes: dict[str, int] = report.get("removed_bytes", {})
    lines = [
        "# Factory Seal Report",
        "",
        f"- Status: {report['status']}",
        f"- Sealed at: {report['sealed_at']}",
        f"- Source commit: {report.get('source_commit', 'unknown')}",
        f"- Target root: {report['target_root']}",
        f"- Bytes reclaimed: {report.get('bytes_reclaimed', 0):,}",
        "",
        "## Wiped",
        "",
        "| Path | Bytes |",
        "| --- | ---: |",
    ]
    for rel in sorted(removed_bytes, key=lambda item: (-removed_bytes[item], item)):
        lines.append(f"| {rel} | {removed_bytes[rel]:,} |")
    lines.extend(["", "## Reset to factory", ""])
    for key, action in sorted(report.get("env_audit", {}).items()):
        if action in {"reset", "blanked", "added-reset", "added-blank"}:
            lines.append(f"- .env {key}: {action}")
    lines.append("- config/mappings/controls.json: restored from factory-default.json")
    lines.append("- Emulators MAME/MAME Gamepad cfg/default.cfg: regenerated from factory defaults")
    lines.append("- Cabinet binding evidence, applied coordination state, and active LED channel calibration: removed")
    lines.append("- config/mappings/cabinet_layout_intents.json: preserved when present (portable logical intent only)")
    lines.append(
        f"- Receipt-owned LEDBlinky control groups removed: {report.get('managed_led_groups_removed', 0)}"
    )
    prompt_sanitization = report.get("prompt_sanitization", {})
    lines.extend(["", "## Prompt sanitization", ""])
    if prompt_sanitization:
        for rel, changes in sorted(prompt_sanitization.items()):
            for change in changes:
                lines.append(f"- {rel}: {change}")
    else:
        lines.append("- none required")
    residual = report.get("residual", {})
    lines.extend(["", "## Residual", ""])
    for label, size in sorted(residual.get("sizes_bytes", {}).items()):
        lines.append(f"- {label}: {size:,} bytes")
    lines.extend(
        [
            f"- Pre-existing log files remaining: {residual.get('log_files', 'unverified')}",
            f"- Prompt trail notes remaining: {residual.get('prompt_trail_notes', 'unverified')}",
            f"- Named residue dirs remaining: {residual.get('named_residue_dirs', 'unverified')}",
            "",
        ]
    )
    return "\n".join(lines)


def _read_mapping_document(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SealBlocked(f"cabinet mapping state is unreadable: {path}") from exc
    if not isinstance(payload, dict):
        raise SealBlocked(f"cabinet mapping state must be an object: {path}")
    return payload


def _managed_led_groups(target: Path) -> list[str]:
    repo = target / REPO_DIR_NAME
    records: list[dict] = []
    natural_fit = _read_mapping_document(
        target / "config" / "mappings" / "natural_fit.json"
    )
    records.extend(
        record
        for record in (natural_fit.get("applied") or {}).values()
        if isinstance(record, dict)
    )
    for state_path in (
        target / ".aa" / "state" / "cabinet-coordination" / "state.json",
        repo / ".aa" / "state" / "cabinet-coordination" / "state.json",
    ):
        state = _read_mapping_document(state_path)
        records.extend(
            record
            for record in (state.get("active") or {}).values()
            if isinstance(record, dict)
        )
    return list(
        dict.fromkeys(
            group
            for record in records
            if (group := record.get("led_group")) and isinstance(group, str)
        )
    )


def _remove_exact_fragment_line(text: str, fragment: str) -> str:
    if text.count(fragment) != 1:
        raise SealBlocked(
            "receipt-owned LEDBlinky group is missing or ambiguous; "
            "factory seal will not guess at vendor configuration"
        )
    start = text.index(fragment)
    end = start + len(fragment)
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    if line_end < 0:
        line_end = len(text)
    else:
        line_end += 1
    if not text[line_start:start].strip() and not text[end:line_end].strip():
        return text[:line_start] + text[line_end:]
    return text[:start] + text[end:]


def _sanitized_vendor_controls(target: Path) -> tuple[Path | None, bytes | None, int]:
    groups = _managed_led_groups(target)
    if not groups:
        return None, None, 0
    controls_path = target / "LEDBlinky" / "LEDBlinkyControls.xml"
    try:
        text = controls_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise SealBlocked(
            "LEDBlinkyControls.xml is required to remove receipt-owned layout groups"
        ) from exc
    for group in groups:
        text = _remove_exact_fragment_line(text, group)
    return controls_path, text.encode("utf-8"), len(groups)


def _collect_removals(target: Path) -> list[Path]:
    repo = target / REPO_DIR_NAME
    paths: list[Path] = []

    for aa_root in (target / ".aa", repo / ".aa"):
        if aa_root.is_dir():
            paths.extend(child for child in aa_root.iterdir() if child.name not in {"manifest.json", TARGET_MARKER.name})

    paths.extend(
        [
            target / "state",
            target / "logs",
            target / "prompts",
            target / ".git",
            target / "backend",
            target / "frontend",
            target / "templates",
            target / "fleet-console",
            target / "golden-drive",
            target / "launchbox-plugin",
            target / ".vscode",
            target / "config" / "mappings" / "cabinet_bindings.json",
            target / "config" / "mappings" / "natural_fit.json",
            target / "configs" / "ledblinky" / "led_channels.json",
            repo / ".git",
            repo / ".venv",
            repo / ".pytest_cache",
            repo / ".hypothesis",
            repo / ".mypy_cache",
            repo / ".ruff_cache",
            repo / ".uv-cache",
            repo / ".uvcache",
            repo / "frontend" / "coverage",
            repo / "logs",
            repo / "backups",
            repo / "preflight",
            repo / "state" / "profile",
            repo / "state" / "scorekeeper",
            repo / "state" / "controller",
            repo / "state" / "runtime_state.json",
            repo / "state" / "marquee_current.json",
            repo / "state" / "teknoparrot_launch.log",
            repo / "state" / "teknoparrot_missing_roms.json",
            repo / "state" / "teknoparrot_valid_games.json",
        ]
    )
    paths.extend(target / name for name in DRIVE_RESIDUE_DIR_NAMES)
    paths.append(repo / "handoff")
    paths.extend(target.glob(LEGACY_AA_GLOB))
    paths.extend(repo.glob(LEGACY_AA_GLOB))
    for scratch_root in (repo, target):
        for dirname in AGENT_SCRATCH_DIR_NAMES:
            paths.append(scratch_root / dirname)
    paths.extend(repo.glob("*.md"))
    paths.extend(path for path in (repo / "frontend").glob("dist-backup*") if path.exists())
    docs = repo / "docs"
    if docs.is_dir():
        paths.extend(path for path in docs.rglob("*") if path.is_file() and path.suffix.lower() == ".md")
    paths.extend(_iter_repo_cache_paths(repo))
    paths.extend(_license_paths(target))
    paths.extend(_iter_stray_log_paths(target))
    paths.extend(
        path
        for path in (target / "config" / "mappings").glob("controls.json.*")
        if path.is_file()
    )

    for cfg_dir in (target / "Emulators" / "MAME" / "cfg", target / "Emulators" / "MAME Gamepad" / "cfg"):
        if cfg_dir.is_dir():
            paths.extend(path for path in cfg_dir.glob("*.cfg") if path.name.lower() != "default.cfg")
    return sorted({path for path in paths if path.exists()}, key=lambda item: (len(item.parts), str(item).lower()))


def seal_target(
    *,
    source_root: Path,
    target_root: Path,
    report_dir: Path,
    scorekeeper_confirmation: str,
    fail_after_mutations: int | None = None,
) -> Path:
    source = _resolve_existing(source_root, "source root")
    target = _resolve_existing(target_root, "target root")
    report_root = Path(report_dir).expanduser().resolve()
    executing_repo = Path(__file__).resolve().parents[1]
    source_repo = source / REPO_DIR_NAME
    target_repo = target / REPO_DIR_NAME

    if source_repo.resolve() != executing_repo:
        raise SealBlocked("seal must be executed from the declared golden source checkout")
    if source == target or _is_relative_to(source, target) or _is_relative_to(target, source):
        raise SealBlocked("refusing equal or nested source/target roots")
    if _is_relative_to(report_root, target):
        raise SealBlocked("factory-seal report directory must be outside the target")
    if scorekeeper_confirmation != SCOREKEEPER_CONFIRMATION:
        raise SealBlocked(f"ScoreKeeper deletion requires exact confirmation: {SCOREKEEPER_CONFIRMATION}")
    if not (target_repo / "start-aa.bat").is_file() or not (target / "LaunchBox" / "Data").is_dir():
        raise SealBlocked("target is not a recognized Arcade Assistant clone")

    aa_topology = inspect_aa_topology(target, target_repo)
    if not aa_topology.accepted_seal_input:
        raise SealBlocked(f"unsafe .aa topology ({aa_topology.kind}): {aa_topology.detail}")

    marker = _load_and_validate_marker(source=source, target=target)
    validate_no_service_keys_or_backups(target)
    verify_runtime(target_repo)

    env_path = target_repo / ".env"
    if not env_path.is_file():
        raise SealBlocked(f"target .env is missing: {env_path}")
    sanitized_env, env_audit = sanitize_env_text(env_path.read_text(encoding="utf-8"))

    factory_defaults = target / "config" / "mappings" / "factory-default.json"
    if not factory_defaults.is_file():
        raise SealBlocked(f"factory controller defaults are missing: {factory_defaults}")
    factory_bytes = factory_defaults.read_bytes()
    mame_defaults = _generate_mame_defaults(target, factory_bytes)
    license_hashes = {
        path.relative_to(target).as_posix(): _sha256_file(path)
        for path in _license_paths(target)
        if path.is_file()
    }
    vendor_controls_path, vendor_controls_bytes, managed_led_groups_removed = (
        _sanitized_vendor_controls(target)
    )

    removals = _collect_removals(target)
    journal = MutationJournal(target)
    removed: list[str] = []
    removed_bytes: dict[str, int] = {}
    mutation_count = 0
    topology_normalized = False
    try:
        # Prompt residue is staged first so the preserved runtime_prompts hash
        # captures the sanitized tree; any later drift still fails the seal.
        prompt_removed, prompt_sanitized = _seal_prompts(target, journal)
        for relative, size in prompt_removed:
            removed.append(relative)
            removed_bytes[relative] = size
        preserved_before = snapshot_preserved(target)

        for path in removals:
            relative = path.relative_to(target).as_posix()
            size = _path_size(path)
            if journal.stage_remove(path):
                removed.append(relative)
                removed_bytes[relative] = size
                mutation_count += 1
                if fail_after_mutations is not None and mutation_count >= fail_after_mutations:
                    raise RuntimeError("injected factory-seal failure")

        journal.replace_bytes(env_path, sanitized_env.encode("utf-8"))
        journal.replace_bytes(target / "config" / "mappings" / "controls.json", factory_bytes)
        for path, data in mame_defaults.items():
            journal.replace_bytes(path, data)
        if vendor_controls_path is not None and vendor_controls_bytes is not None:
            journal.replace_bytes(vendor_controls_path, vendor_controls_bytes)

        # Marker proves permission to seal but is identity-bearing factory residue.
        marker_size = _path_size(target / TARGET_MARKER)
        journal.stage_remove(target / TARGET_MARKER)
        removed.append(TARGET_MARKER.as_posix())
        removed_bytes[TARGET_MARKER.as_posix()] = marker_size

        topology_normalized = normalize_seal_topology(aa_topology)

        preserved_after = snapshot_preserved(target)
        for label, before in preserved_before.items():
            after = preserved_after[label]
            if before != after:
                raise RuntimeError(f"preserved asset changed during seal: {label}")

        post_env = env_path.read_text(encoding="utf-8")
        if any(re.search(rf"(?mi)^{re.escape(key)}=(?!\s*$).+", post_env) for key in TOKEN_KEY_NAMES):
            raise RuntimeError("credential-bearing .env key survived sanitization")
        if (target / ".aa" / "credentials.dat").exists() or (target_repo / ".aa" / "credentials.dat").exists():
            raise RuntimeError("gateway vault survived seal")

        residual_logs = _find_residual_logs(target)
        if residual_logs:
            raise RuntimeError("pre-existing logs survived seal: " + "; ".join(residual_logs[:8]))
        if (target_repo / "prompts" / "handoffs").exists():
            raise RuntimeError("prompt trail notes survived seal")
        surviving = _surviving_residue(target)
        if surviving:
            raise RuntimeError("named residue survived seal: " + "; ".join(surviving))

        residual_sizes = {
            ".aa": _path_size(target / ".aa"),
            REPO_DIR_NAME: _path_size(target_repo),
        }

        report_root.mkdir(parents=True, exist_ok=True)
        report_path = report_root / f"factory-seal-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"
        report = {
            "schema_version": 1,
            "status": "sealed",
            "source_commit": marker.get("source_commit"),
            "target_root": str(target),
            "sealed_at": datetime.now(timezone.utc).isoformat(),
            "removed": sorted(set(removed)),
            "removed_bytes": {relative: removed_bytes.get(relative, 0) for relative in sorted(set(removed))},
            "bytes_reclaimed": sum(removed_bytes.values()),
            "preserved": preserved_after,
            "env_audit": env_audit,
            "removed_license_sha256": license_hashes,
            "managed_led_groups_removed": managed_led_groups_removed,
            "prompt_sanitization": prompt_sanitized,
            "residual": {
                "sizes_bytes": residual_sizes,
                "log_files": len(residual_logs),
                "prompt_trail_notes": 0,
                "named_residue_dirs": len(surviving),
            },
            "aa_topology": {
                "input": aa_topology.kind,
                "sealed": "canonical-root",
            },
        }
        markdown_path = report_root / "SEAL_REPORT.md"
        report["markdown_report"] = str(markdown_path)
        _atomic_write(markdown_path, _render_seal_report_md(report).encode("utf-8"))
        _atomic_write(report_path, json.dumps(report, indent=2).encode("utf-8"))
        journal.commit()
        return report_path
    except Exception:
        try:
            if topology_normalized:
                restore_seal_topology(aa_topology)
        finally:
            journal.rollback()
        raise


def _wheel_manifest(wheel_dir: Path, requirements: Path) -> dict:
    wheels = {
        path.name: _sha256_file(path)
        for path in sorted(wheel_dir.iterdir(), key=lambda item: item.name.lower())
        if path.is_file()
    }
    if not wheels:
        raise SealBlocked(f"offline wheelhouse is empty: {wheel_dir}")
    return {
        "schema_version": 1,
        "python": f"{sys.version_info.major}.{sys.version_info.minor}",
        # Git may materialize this text file as LF or CRLF on factory Windows
        # hosts. Hash canonical LF bytes so an otherwise identical clone stays
        # verifiable without weakening artifact hashes.
        "requirements_sha256": hashlib.sha256(
            requirements.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest(),
        "wheels": wheels,
    }


def verify_runtime(repo_root: Path) -> dict:
    repo = _resolve_existing(repo_root, "repo root")
    runtime_root = repo / "runtime" / "python"
    wheel_dir = runtime_root / "wheels"
    manifest_path = runtime_root / "manifest.json"
    requirements = repo / "backend" / "requirements.txt"
    try:
        recorded = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SealBlocked(f"offline runtime manifest is missing or unreadable: {manifest_path}") from exc
    actual = _wheel_manifest(wheel_dir, requirements)
    if recorded != actual:
        raise SealBlocked("offline runtime manifest does not match wheelhouse contents")
    return actual


def prepare_runtime(repo_root: Path) -> Path:
    repo = _resolve_existing(repo_root, "repo root")
    if sys.version_info[:2] != (3, 11):
        raise SealBlocked("golden offline runtime must be prepared with Python 3.11")
    requirements = repo / "backend" / "requirements.txt"
    runtime_root = repo / "runtime" / "python"
    wheel_dir = runtime_root / "wheels"
    runtime_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".wheelhouse-", dir=runtime_root) as staging_dir:
        staged_wheels = Path(staging_dir) / "wheels"
        staged_wheels.mkdir()
        subprocess.run(
            [sys.executable, "-m", "pip", "download", "--dest", str(staged_wheels), "setuptools", "wheel"],
            cwd=repo,
            check=True,
        )
        subprocess.run(
            [sys.executable, "-m", "pip", "download", "--dest", str(staged_wheels), "--requirement", str(requirements)],
            cwd=repo,
            check=True,
        )

        with tempfile.TemporaryDirectory(prefix="aa-offline-runtime-") as temp_dir:
            venv_dir = Path(temp_dir) / ".venv"
            subprocess.run([sys.executable, "-m", "venv", str(venv_dir)], check=True)
            python_exe = venv_dir / "Scripts" / "python.exe"
            subprocess.run(
                [
                    str(python_exe),
                    "-m",
                    "pip",
                    "install",
                    "--no-index",
                    "--find-links",
                    str(staged_wheels),
                    "setuptools",
                    "wheel",
                ],
                check=True,
            )
            subprocess.run(
                [
                    str(python_exe),
                    "-m",
                    "pip",
                    "install",
                    "--no-index",
                    "--no-build-isolation",
                    "--find-links",
                    str(staged_wheels),
                    "--requirement",
                    str(requirements),
                ],
                check=True,
            )
            subprocess.run(
                [str(python_exe), "-c", "import fastapi, uvicorn, pydantic, structlog, psutil"],
                check=True,
            )

        if wheel_dir.exists():
            shutil.rmtree(wheel_dir)
        shutil.move(str(staged_wheels), str(wheel_dir))

    manifest = _wheel_manifest(wheel_dir, requirements)
    manifest_path = runtime_root / "manifest.json"
    _atomic_write(manifest_path, json.dumps(manifest, indent=2).encode("utf-8"))
    return manifest_path


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Arcade Assistant factory-seal tooling")
    sub = parser.add_subparsers(dest="command", required=True)

    mark = sub.add_parser("mark-target", help="mark a verified disposable clone target")
    mark.add_argument("--source-root", required=True)
    mark.add_argument("--target-root", required=True)
    mark.add_argument("--clone-verified", action="store_true")

    seal = sub.add_parser("seal", help="seal a previously marked clone target")
    seal.add_argument("--source-root", required=True)
    seal.add_argument("--target-root", required=True)
    seal.add_argument("--report-dir", required=True)
    seal.add_argument("--scorekeeper-confirm", required=True)

    prepare = sub.add_parser("prepare-runtime", help="build and prove the offline Python wheelhouse")
    prepare.add_argument("--repo-root", default=str(Path(__file__).resolve().parents[1]))

    verify = sub.add_parser("verify-runtime", help="verify the offline Python wheelhouse hashes")
    verify.add_argument("--repo-root", default=str(Path(__file__).resolve().parents[1]))
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    try:
        if args.command == "mark-target":
            print(mark_target(source_root=Path(args.source_root), target_root=Path(args.target_root), verified=args.clone_verified))
        elif args.command == "seal":
            print(
                seal_target(
                    source_root=Path(args.source_root),
                    target_root=Path(args.target_root),
                    report_dir=Path(args.report_dir),
                    scorekeeper_confirmation=args.scorekeeper_confirm,
                )
            )
        elif args.command == "prepare-runtime":
            print(prepare_runtime(Path(args.repo_root)))
        elif args.command == "verify-runtime":
            verify_runtime(Path(args.repo_root))
            print("Offline Python runtime verified.")
        return 0
    except (SealBlocked, OSError, subprocess.CalledProcessError, RuntimeError) as exc:
        print(f"[BLOCKED] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
