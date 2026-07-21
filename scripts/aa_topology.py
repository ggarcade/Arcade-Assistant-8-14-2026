"""Classify and normalize Arcade Assistant's two historical ``.aa`` paths."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path


REPO_DIR_NAME = "Arcade Assistant Local"
CANONICAL = "canonical-root"
SHARED_DRIVE_ALIAS = "shared-drive-alias"
SHARED_REPO_ALIAS = "shared-repo-alias"


@dataclass(frozen=True)
class AATopology:
    kind: str
    drive_path: Path
    repo_path: Path
    detail: str

    @property
    def accepted_seal_input(self) -> bool:
        return self.kind in {CANONICAL, SHARED_DRIVE_ALIAS, SHARED_REPO_ALIAS}

    @property
    def is_canonical(self) -> bool:
        return self.kind == CANONICAL


def _lexists(path: Path) -> bool:
    return os.path.lexists(path)


def _is_reparse(path: Path) -> bool:
    try:
        attributes = getattr(os.lstat(path), "st_file_attributes", 0)
    except OSError:
        return False
    return path.is_symlink() or bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def inspect_aa_topology(drive_root: Path, repo_root: Path | None = None) -> AATopology:
    """Return a deterministic classification without changing either store."""
    root = Path(drive_root).resolve()
    repo = Path(repo_root).resolve() if repo_root is not None else root / REPO_DIR_NAME
    drive_aa = root / ".aa"
    repo_aa = repo / ".aa"
    drive_present = _lexists(drive_aa)
    repo_present = _lexists(repo_aa)

    if not drive_present and not repo_present:
        return AATopology("missing", drive_aa, repo_aa, "neither .aa location exists")
    if not drive_present:
        return AATopology("repo-only", drive_aa, repo_aa, "repository .aa exists without the canonical drive-root store")
    if not repo_present:
        try:
            resolved = drive_aa.resolve(strict=True)
        except OSError:
            return AATopology("dangling", drive_aa, repo_aa, "drive-root .aa link cannot be resolved")
        if _is_reparse(drive_aa):
            kind = "external" if not _inside(resolved, root) else "unexpected-link"
            return AATopology(kind, drive_aa, repo_aa, f"drive-root .aa resolves to {resolved}")
        return AATopology(CANONICAL, drive_aa, repo_aa, "one real drive-root .aa store")

    try:
        drive_resolved = drive_aa.resolve(strict=True)
        repo_resolved = repo_aa.resolve(strict=True)
    except OSError:
        return AATopology("dangling", drive_aa, repo_aa, "one of the two .aa locations cannot be resolved")

    try:
        same_store = os.path.samefile(drive_aa, repo_aa)
    except OSError:
        same_store = False
    if not same_store:
        return AATopology("independent", drive_aa, repo_aa, "drive-root and repository .aa locations are independent stores")
    if not _inside(drive_resolved, root) or not _inside(repo_resolved, root):
        return AATopology("external", drive_aa, repo_aa, f"shared .aa resolves outside the cabinet root: {drive_resolved}")

    drive_reparse = _is_reparse(drive_aa)
    repo_reparse = _is_reparse(repo_aa)
    if drive_reparse and not repo_reparse and drive_resolved == repo_aa.resolve():
        return AATopology(SHARED_DRIVE_ALIAS, drive_aa, repo_aa, "drive-root .aa aliases the repository store")
    if repo_reparse and not drive_reparse and repo_resolved == drive_aa.resolve():
        return AATopology(SHARED_REPO_ALIAS, drive_aa, repo_aa, "repository .aa aliases the drive-root store")
    return AATopology("ambiguous-shared", drive_aa, repo_aa, "the two paths share storage through an unsupported link layout")


def _remove_directory_link(path: Path) -> None:
    if os.name == "nt":
        os.rmdir(path)
    else:
        path.unlink()


def _create_directory_link(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        completed = subprocess.run(
            [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", "mklink", "/J", str(link), str(target)],
            capture_output=True,
            text=True,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if completed.returncode != 0:
            raise RuntimeError(f"could not create .aa junction: {completed.stderr.strip() or completed.stdout.strip()}")
    else:
        link.symlink_to(target, target_is_directory=True)


def normalize_seal_topology(topology: AATopology) -> bool:
    """Normalize an accepted shared layout to one real drive-root store."""
    if topology.kind == CANONICAL:
        return False
    if topology.kind == SHARED_DRIVE_ALIAS:
        alias_removed = False
        store_moved = False
        try:
            _remove_directory_link(topology.drive_path)
            alias_removed = True
            shutil.move(str(topology.repo_path), str(topology.drive_path))
            store_moved = True
            result = inspect_aa_topology(topology.drive_path.parent, topology.repo_path.parent)
            if not result.is_canonical:
                raise RuntimeError(f".aa normalization readback failed: {result.kind} ({result.detail})")
        except Exception:
            if store_moved:
                shutil.move(str(topology.drive_path), str(topology.repo_path))
            if alias_removed:
                _create_directory_link(topology.drive_path, topology.repo_path)
            raise
    elif topology.kind == SHARED_REPO_ALIAS:
        try:
            _remove_directory_link(topology.repo_path)
            result = inspect_aa_topology(topology.drive_path.parent, topology.repo_path.parent)
            if not result.is_canonical:
                raise RuntimeError(f".aa normalization readback failed: {result.kind} ({result.detail})")
        except Exception:
            if not _lexists(topology.repo_path):
                _create_directory_link(topology.repo_path, topology.drive_path)
            raise
    else:
        raise RuntimeError(f"cannot normalize unsupported .aa topology: {topology.kind}")
    return True


def restore_seal_topology(topology: AATopology) -> None:
    """Restore a shared input layout after a later seal failure."""
    if topology.kind == SHARED_DRIVE_ALIAS:
        shutil.move(str(topology.drive_path), str(topology.repo_path))
        _create_directory_link(topology.drive_path, topology.repo_path)
    elif topology.kind == SHARED_REPO_ALIAS:
        _create_directory_link(topology.repo_path, topology.drive_path)
