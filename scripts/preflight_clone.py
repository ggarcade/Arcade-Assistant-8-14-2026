#!/usr/bin/env python3
"""Read-only factory-seal and provisioned-cabinet acceptance gate."""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable, Sequence

try:
    from scripts.aa_topology import inspect_aa_topology
except ModuleNotFoundError:  # Direct ``python scripts/preflight_clone.py`` execution.
    from aa_topology import inspect_aa_topology


SCRIPT_PATH = Path(__file__).resolve()
DEFAULT_MASTER_ROOT = SCRIPT_PATH.parents[2]
REPO_DIR_NAME = "Arcade Assistant Local"
VERDICT_READY = "READY TO CLONE"
VERDICT_BLOCKED = "BLOCKED"
STAGES = {"sealed", "provisioned"}
UNPROVISIONED_DEVICE_ID = "generate-a-uuid-on-first-boot"
PERSONAL_LED_LICENSE_RE = re.compile(r".+-.+@.+_\d+\.dat$", re.IGNORECASE)
ENV_LINE_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$")
JWT_SHAPE_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{20,}\b")
OPENAI_STYLE_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9][A-Za-z0-9_-]{20,}\b")
SERVICE_KEY_LINE_RE = re.compile(
    r"^[ \t]*(SUPABASE_SERVICE_ROLE_KEY|SUPABASE_SERVICE_KEY)[ \t]*=[ \t]*([^\r\n]*)$",
    re.IGNORECASE | re.MULTILINE,
)
PLACEHOLDER_VALUES = {
    "",
    "changeme",
    "example",
    "placeholder",
    "placeholder-boot-only",
    "required",
    "todo",
    "vault_managed",
    "your-key-here",
    "your-service-key",
    "your-service-role-key",
}
PUBLIC_JWT_KEYS = {"SUPABASE_ANON_KEY", "VITE_SUPABASE_ANON_KEY"}
IDENTITY_TOKEN_KEYS = {"AA_DEVICE_TOKEN", "AA_SERVICE_TOKEN", "AA_PROVISIONING_TOKEN"}
TEXT_SCAN_EXTENSIONS = {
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
TOP_LEVEL_SKIP_PATTERNS = (
    "LaunchBox",
    "Emulators",
    "Roms",
    "Console ROMs",
    "Bios",
    "Gun Build",
    "Playnite",
    "RocketBlinky",
    "ThirdScreen*",
    "Tools",
    "_INSTALL",
    "Dewey Images*",
    "$RECYCLE.BIN",
)
SKIP_DIR_NAMES_ANYWHERE = {"node_modules", ".venv", "dist", "__pycache__", "tests", "__tests__", "docs"}
DEV_LEFTOVER_DIR_NAMES = {".venv", ".pytest_cache", ".hypothesis", ".factory-seal-quarantine"}
INTERNAL_DOC_FILES = {"AGENTS.md", "CLAUDE.md", "GEMINI.md", "GROK.md", "OPENAI.md", "ROLLING_LOG.md"}
INTERNAL_DIRS = {".agent", ".claude", ".codex", ".kiro", "codex-tasks", "claude", "cloud_code", "agent-tools"}

REPO_MUST_SHIP = (
    ("start-aa.bat", "file"),
    ("frontend/dist/index.html", "file"),
    ("frontend/node_modules/electron/dist/electron.exe", "file"),
    ("node_modules", "dir"),
    ("gateway/server.js", "file"),
    (".env", "file"),
    ("backend/app.py", "file"),
    ("backend/data/known_encoders.json", "file"),
    ("backend/configs/encoder_boards.json", "file"),
    ("gateway/data/dewey_art_index.json", "file"),
    ("backend/data/dewey_library_index_v1.json", "file"),
    ("backend/data/dewey_library_index_nes_v1.json", "file"),
    ("backend/cache/launchbox_parser_cache.json", "file"),
    ("prompts", "dir"),
    ("docs/config/operational_sequence_manifest.yaml", "file"),
    ("runtime/python/wheels", "dir"),
    ("runtime/python/manifest.json", "file"),
)
DRIVE_MUST_SHIP = (
    ("LaunchBox/LaunchBox.exe", "file"),
    ("LaunchBox/Data/Emulators.xml", "file"),
    ("Emulators", "dir"),
    ("Gun Build/Emulators/RetroArch/retroarch.exe", "file"),
    (".aa/manifest.json", "file"),
)


@dataclass
class ClonePreflightReport:
    root: Path
    repo_root: Path
    timestamp: str
    stage: str
    verdict: str
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    skipped_by_design: list[str] = field(default_factory=list)
    scanned_files: int = 0
    report_path: Path | None = None


def normalize_path(path: Path | str) -> str:
    return str(path).replace("\\", "/")


def display_path(path: Path, *, root: Path) -> str:
    try:
        return normalize_path(path.relative_to(root))
    except ValueError:
        return normalize_path(path)


def is_placeholder_value(value: str) -> bool:
    lowered = value.strip().strip('"').strip("'").lower()
    return lowered in PLACEHOLDER_VALUES or lowered.startswith(("your-", "<", "${")) or "placeholder" in lowered


def is_top_level_skipped(name: str) -> bool:
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in TOP_LEVEL_SKIP_PATTERNS)


def dedupe_preserve_order(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        match = ENV_LINE_RE.match(line)
        if match:
            values[match.group(1)] = match.group(2).strip()
    return values


def iter_scannable_files(root: Path) -> tuple[list[Path], list[str]]:
    files: list[Path] = []
    skipped: list[str] = []
    for current_root, dirs, filenames in os.walk(root, topdown=True):
        current = Path(current_root)
        relative = current.relative_to(root)
        kept_dirs: list[str] = []
        for dirname in dirs:
            if dirname.lower().startswith("dist-backup"):
                skipped.append(display_path(current / dirname, root=root))
                continue
            if relative == Path(".") and is_top_level_skipped(dirname):
                skipped.append(dirname)
                continue
            if dirname in SKIP_DIR_NAMES_ANYWHERE:
                skipped.append(display_path(current / dirname, root=root))
                continue
            if dirname == ".git":
                continue
            kept_dirs.append(dirname)
        dirs[:] = kept_dirs
        for filename in filenames:
            path = current / filename
            if path.name.startswith(".env") or path.suffix.lower() in TEXT_SCAN_EXTENSIONS:
                files.append(path)
    return files, dedupe_preserve_order(skipped)


def scan_text_file(path: Path, *, root: Path) -> list[str]:
    try:
        if path.stat().st_size > 10_000_000:
            return []
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError as exc:
        return [f"{display_path(path, root=root)}: unreadable text file ({exc.__class__.__name__})"]

    findings: list[str] = []
    shown = display_path(path, root=root)
    public_jwt_lines = {
        line for line in text.splitlines() if (match := ENV_LINE_RE.match(line)) and match.group(1) in PUBLIC_JWT_KEYS
    }
    jwt_scan_text = "\n".join(line for line in text.splitlines() if line not in public_jwt_lines)
    if JWT_SHAPE_RE.search(jwt_scan_text):
        findings.append(f"{shown}: contains JWT-shaped private content")
    for match in OPENAI_STYLE_KEY_RE.finditer(text):
        value = match.group(0).lower()
        if "your" not in value and "placeholder" not in value:
            findings.append(f"{shown}: contains sk-style API key content")
            break
    if re.search(r"sb_secret_[A-Za-z0-9_-]{16,}", text, re.IGNORECASE):
        findings.append(f"{shown}: contains Supabase secret-key content")
    for match in SERVICE_KEY_LINE_RE.finditer(text):
        if not is_placeholder_value(match.group(2)):
            findings.append(f"{shown}: contains non-placeholder {match.group(1).upper()}")
    return findings


def _sensitive_backup(path: Path) -> bool:
    lowered = path.name.lower()
    return any(token in lowered for token in (".env", "credential", "secret", "service_key", "service-role")) and any(
        token in lowered for token in (".bak", ".backup", ".old", ".orig", "~")
    )


def collect_secret_and_backup_blockers(root: Path) -> tuple[list[str], list[str], int]:
    blockers: list[str] = []
    files, skipped = iter_scannable_files(root)
    for path in files:
        if _sensitive_backup(path):
            blockers.append(f"{display_path(path, root=root)}: credential backup must not ship")
        blockers.extend(scan_text_file(path, root=root))
    return dedupe_preserve_order(blockers), skipped, len(files)


def collect_dev_leftover_blockers(root: Path) -> list[str]:
    repo = root / REPO_DIR_NAME
    blockers: list[str] = []
    for path in (root / ".git", repo / ".git"):
        if path.is_dir():
            blockers.append(f"{display_path(path, root=root)}: .git directory must not ship")
    for dirname in DEV_LEFTOVER_DIR_NAMES:
        if (repo / dirname).exists():
            blockers.append(f"{REPO_DIR_NAME}/{dirname}: dev leftover directory must not ship")
    for dirname in INTERNAL_DIRS:
        if (repo / dirname).exists():
            blockers.append(f"{REPO_DIR_NAME}/{dirname}: internal agent directory must not ship")
    for path in (repo / "frontend").glob("dist-backup*") if (repo / "frontend").is_dir() else ():
        blockers.append(f"{display_path(path, root=root)}: stale frontend build backup must not ship")
    for filename in INTERNAL_DOC_FILES:
        if (repo / filename).exists():
            blockers.append(f"{REPO_DIR_NAME}/{filename}: internal development document must not ship")
    for path in (repo / "docs").rglob("*.md") if (repo / "docs").is_dir() else ():
        blockers.append(f"{display_path(path, root=root)}: internal Markdown document must not ship")
    return dedupe_preserve_order(blockers)


def collect_missing_item_blockers(root: Path) -> list[str]:
    repo = root / REPO_DIR_NAME
    blockers: list[str] = []
    for relative, kind in REPO_MUST_SHIP:
        path = repo / relative
        if kind == "file" and not path.is_file():
            blockers.append(f"{REPO_DIR_NAME}/{relative}: required repo file missing")
        elif kind == "dir" and not path.is_dir():
            blockers.append(f"{REPO_DIR_NAME}/{relative}: required repo directory missing")
    for relative, kind in DRIVE_MUST_SHIP:
        path = root / relative
        if kind == "file" and not path.is_file():
            blockers.append(f"{relative}: required drive file missing")
        elif kind == "dir" and not path.is_dir():
            blockers.append(f"{relative}: required drive directory missing")
    if not blockers:
        blockers.extend(collect_offline_runtime_blockers(repo))
    return blockers


def collect_offline_runtime_blockers(repo: Path) -> list[str]:
    runtime = repo / "runtime" / "python"
    requirements = repo / "backend" / "requirements.txt"
    try:
        manifest = json.loads((runtime / "manifest.json").read_text(encoding="utf-8"))
        if manifest.get("python") != "3.11":
            raise ValueError("Python runtime is not 3.11")
        canonical_requirements = hashlib.sha256(
            requirements.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
        if manifest.get("requirements_sha256") != canonical_requirements:
            raise ValueError("requirements hash mismatch")
        recorded = manifest.get("wheels")
        if not isinstance(recorded, dict) or not recorded:
            raise ValueError("wheel manifest is empty")
        actual = {
            path.name: _sha256(path)
            for path in sorted((runtime / "wheels").iterdir(), key=lambda item: item.name.lower())
            if path.is_file()
        }
        if actual != recorded:
            raise ValueError("wheelhouse hash mismatch")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return [f"{REPO_DIR_NAME}/runtime/python: offline runtime integrity failed ({exc})"]
    return []


def _license_paths(root: Path) -> tuple[Path, list[Path]]:
    launchbox = root / "LaunchBox" / "License.xml"
    led_root = root / "LEDBlinky"
    led = [] if not led_root.is_dir() else [path for path in led_root.glob("*.dat") if PERSONAL_LED_LICENSE_RE.fullmatch(path.name)]
    if (led_root / "reg.dat").exists():
        led.append(led_root / "reg.dat")
    return launchbox, led


def collect_sealed_identity_blockers(root: Path) -> list[str]:
    repo = root / REPO_DIR_NAME
    blockers: list[str] = []
    for path in (
        root / ".aa" / "device_id.txt",
        root / ".aa" / "cabinet_manifest.json",
        root / ".aa" / "credentials.dat",
        repo / ".aa" / "device_id.txt",
        repo / ".aa" / "cabinet_manifest.json",
        repo / ".aa" / "credentials.dat",
    ):
        if path.exists():
            blockers.append(f"{display_path(path, root=root)}: donor identity/vault leftover")
    env = _read_env(repo / ".env")
    if env.get("AA_DEVICE_ID") != UNPROVISIONED_DEVICE_ID:
        blockers.append(f"{REPO_DIR_NAME}/.env: AA_DEVICE_ID is not the unprovisioned sentinel")
    for key in IDENTITY_TOKEN_KEYS | {"SUPABASE_SERVICE_KEY", "SUPABASE_SERVICE_ROLE_KEY"}:
        if env.get(key, "").strip():
            blockers.append(f"{REPO_DIR_NAME}/.env: {key} must be blank in sealed stage")
    launchbox, led = _license_paths(root)
    if launchbox.exists():
        blockers.append("LaunchBox/License.xml: donor license must not ship")
    for path in led:
        blockers.append(f"{display_path(path, root=root)}: donor LEDBlinky activation must not ship")
    return blockers


def _valid_uuid(value: str) -> bool:
    try:
        return str(uuid.UUID(value)) == value.lower()
    except (ValueError, AttributeError):
        return False


def _load_vault(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("version") not in {1, 2} or payload.get("machine_bound") is not True or not isinstance(payload.get("secrets"), dict):
        raise ValueError("unsupported vault schema")
    for value in payload["secrets"].values():
        bytes.fromhex(value)
    return payload


def _default_vault_decryptor(repo: Path, vault: Path, payload: dict) -> bool:
    module_path = repo / "secrets_loader.py"
    spec = importlib.util.spec_from_file_location("target_secrets_loader", module_path)
    if spec is None or spec.loader is None:
        return False
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for key, value in payload["secrets"].items():
        if key == "AA_DEVICE_TOKEN":
            return bool(module._dpapi_decrypt(bytes.fromhex(value)))
    return False


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect_provisioned_blockers(
    root: Path,
    *,
    seal_report: Path | None,
    vault_decryptor: Callable[[Path, Path, dict], bool] | None,
    check_host_runtime: bool,
) -> list[str]:
    repo = root / REPO_DIR_NAME
    blockers: list[str] = []
    env = _read_env(repo / ".env")
    env_id = env.get("AA_DEVICE_ID", "").lower()
    device_path = root / ".aa" / "device_id.txt"
    manifest_path = root / ".aa" / "cabinet_manifest.json"
    device_id = device_path.read_text(encoding="utf-8-sig").strip().lower() if device_path.is_file() else ""
    try:
        manifest_id = str(json.loads(manifest_path.read_text(encoding="utf-8-sig")).get("device_id", "")).lower()
    except (OSError, json.JSONDecodeError):
        manifest_id = ""
    if not _valid_uuid(env_id) or env_id != device_id or env_id != manifest_id:
        blockers.append("provisioned identity must be one matching UUID in .env, .aa/device_id.txt, and cabinet_manifest.json")
    for key in IDENTITY_TOKEN_KEYS | {"SUPABASE_SERVICE_KEY", "SUPABASE_SERVICE_ROLE_KEY"}:
        if env.get(key, "").strip():
            blockers.append(f"{REPO_DIR_NAME}/.env: {key} must not contain plaintext credentials")

    vault_path = root / ".aa" / "credentials.dat"
    try:
        vault = _load_vault(vault_path)
        if "AA_DEVICE_TOKEN" not in vault["secrets"]:
            blockers.append(".aa/credentials.dat: AA_DEVICE_TOKEN is missing")
        if any(key in vault["secrets"] for key in ("AA_SERVICE_TOKEN", "SUPABASE_SERVICE_KEY", "SUPABASE_SERVICE_ROLE_KEY")):
            blockers.append(".aa/credentials.dat: legacy/service-role credential is forbidden")
        decrypt = vault_decryptor or _default_vault_decryptor
        if "AA_DEVICE_TOKEN" in vault["secrets"] and not decrypt(repo, vault_path, vault):
            blockers.append(".aa/credentials.dat: scoped token cannot be decrypted on this cabinet")
    except (OSError, ValueError, json.JSONDecodeError):
        blockers.append(".aa/credentials.dat: readable DPAPI vault is required")

    receipt_path = root / ".aa" / "provisioning_receipt.json"
    try:
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        if receipt.get("device_id", "").lower() != env_id or receipt.get("registration_verified") is not True:
            raise ValueError
    except (OSError, ValueError, json.JSONDecodeError):
        blockers.append(".aa/provisioning_receipt.json: successful cabinet-api verification receipt is required")

    launchbox, led = _license_paths(root)
    personalized_led = [path for path in led if path.name.lower() != "reg.dat"]
    if not launchbox.is_file():
        blockers.append("LaunchBox/License.xml: per-cabinet activation is required")
    if not personalized_led:
        blockers.append("LEDBlinky: a personalized per-cabinet activation file is required")
    if seal_report is None or not seal_report.is_file():
        blockers.append("--seal-report is required to prove licenses differ from the donor")
    else:
        try:
            donor_hashes = set(json.loads(seal_report.read_text(encoding="utf-8"))["removed_license_sha256"].values())
            for path in [launchbox, *personalized_led]:
                if path.is_file() and _sha256(path) in donor_hashes:
                    blockers.append(f"{display_path(path, root=root)}: license hash matches the removed donor license")
        except (OSError, KeyError, json.JSONDecodeError):
            blockers.append("seal report does not contain donor license hash evidence")

    if check_host_runtime:
        if sys.version_info[:2] != (3, 11):
            blockers.append("factory OS requires Python 3.11")
        if shutil.which("node") is None:
            blockers.append("factory OS requires Node 18 or newer")
    return blockers


def collect_warnings(root: Path) -> list[str]:
    repo = root / REPO_DIR_NAME
    warnings: list[str] = []
    if not (repo / "gateway" / "node_modules").exists():
        warnings.append("gateway/node_modules is absent; gateway currently resolves its shipped dependencies from repo-root node_modules")
    return warnings


def render_report(report: ClonePreflightReport) -> str:
    def rows(values: Sequence[str]) -> list[str]:
        return [f"- {value}" for value in values] if values else ["None."]

    verdict_line = "VERDICT: READY TO CLONE" if report.verdict == VERDICT_READY else f"VERDICT: BLOCKED ({len(report.blockers)} blockers)"
    return "\n".join(
        [
            f"# Arcade Assistant Clone Preflight - {report.timestamp}",
            "",
            f"**Stage:** {report.stage}",
            f"**Verdict:** {report.verdict}",
            f"**Root:** `{normalize_path(report.root)}`",
            f"**Repo:** `{normalize_path(report.repo_root)}`",
            f"**Scanned text files:** {report.scanned_files}",
            "",
            "## Blockers",
            "",
            *rows(report.blockers),
            "",
            "## Warnings",
            "",
            *rows(report.warnings),
            "",
            "## Skipped By Design",
            "",
            *rows(report.skipped_by_design),
            "",
            verdict_line,
            "",
        ]
    )


def run_preflight(
    root: Path,
    *,
    stage: str = "sealed",
    seal_report: Path | None = None,
    report_dir: Path | None = None,
    now: datetime | None = None,
    write_markdown: bool = True,
    vault_decryptor: Callable[[Path, Path, dict], bool] | None = None,
    check_host_runtime: bool = True,
) -> ClonePreflightReport:
    root = root.resolve()
    if stage not in STAGES:
        raise ValueError(f"unsupported preflight stage: {stage}")
    if report_dir is not None and (report_dir.resolve() == root or root in report_dir.resolve().parents):
        raise ValueError("preflight report directory must be outside the target root")
    repo = root / REPO_DIR_NAME
    now = now or datetime.now()
    blockers, skipped, scanned = collect_secret_and_backup_blockers(root)
    aa_topology = inspect_aa_topology(root, repo)
    if not aa_topology.is_canonical:
        blockers.append(
            f".aa topology must be one real drive-root store ({aa_topology.kind}): {aa_topology.detail}"
        )
    blockers.extend(collect_dev_leftover_blockers(root))
    blockers.extend(collect_missing_item_blockers(root))
    if stage == "sealed":
        blockers.extend(collect_sealed_identity_blockers(root))
    else:
        blockers.extend(
            collect_provisioned_blockers(
                root,
                seal_report=seal_report,
                vault_decryptor=vault_decryptor,
                check_host_runtime=check_host_runtime,
            )
        )
    blockers = dedupe_preserve_order(blockers)
    report = ClonePreflightReport(
        root=root,
        repo_root=repo,
        timestamp=now.strftime("%Y-%m-%d %H:%M:%S"),
        stage=stage,
        verdict=VERDICT_BLOCKED if blockers else VERDICT_READY,
        blockers=blockers,
        warnings=collect_warnings(root),
        skipped_by_design=skipped,
        scanned_files=scanned,
    )
    if write_markdown and report_dir is not None:
        report_dir.mkdir(parents=True, exist_ok=True)
        report.report_path = report_dir / f"clone-preflight-{stage}-{now.strftime('%Y%m%d-%H%M%S')}.md"
        report.report_path.write_text(render_report(report), encoding="utf-8", newline="\n")
    return report


def print_terminal_summary(report: ClonePreflightReport) -> None:
    print(f"Arcade Assistant Clone Preflight ({report.stage}): {report.verdict}")
    print(f"Root: {normalize_path(report.root)}")
    if report.report_path:
        print(f"Report: {normalize_path(report.report_path)}")
    print(f"Scanned text files: {report.scanned_files}")
    print(f"Blockers: {len(report.blockers)} | Warnings: {len(report.warnings)}")
    for label, values in (("Blockers", report.blockers), ("Warnings", report.warnings)):
        if values:
            print(f"\n{label}:")
            for value in values[:30]:
                print(f"- {value}")
    print("\n" + ("VERDICT: READY TO CLONE" if report.verdict == VERDICT_READY else f"VERDICT: BLOCKED ({len(report.blockers)} blockers)"))


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the Arcade Assistant clone preflight gate.")
    parser.add_argument("--root", default=str(DEFAULT_MASTER_ROOT))
    parser.add_argument("--stage", choices=sorted(STAGES), default="sealed")
    parser.add_argument("--seal-report")
    parser.add_argument("--report-dir")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    try:
        report = run_preflight(
            Path(args.root),
            stage=args.stage,
            seal_report=Path(args.seal_report) if args.seal_report else None,
            report_dir=Path(args.report_dir) if args.report_dir else None,
        )
    except ValueError as exc:
        print(f"[BLOCKED] {exc}", file=sys.stderr)
        return 1
    print_terminal_summary(report)
    return 0 if report.verdict == VERDICT_READY else 1


if __name__ == "__main__":
    raise SystemExit(main())
