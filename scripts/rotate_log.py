"""Rotate a log file by size without requiring a long-running log manager."""

from __future__ import annotations

import argparse
import os
from pathlib import Path


def rotate_log(path: Path, *, max_bytes: int, backup_count: int) -> bool:
    path = Path(path)
    if max_bytes <= 0 or backup_count <= 0:
        raise ValueError("max_bytes and backup_count must be positive")
    try:
        if not path.exists() or path.stat().st_size < max_bytes:
            return False
    except OSError:
        return False

    path.with_name(f"{path.name}.{backup_count}").unlink(missing_ok=True)
    for index in range(backup_count - 1, 0, -1):
        source = path.with_name(f"{path.name}.{index}")
        destination = path.with_name(f"{path.name}.{index + 1}")
        if source.exists():
            os.replace(source, destination)
    os.replace(path, path.with_name(f"{path.name}.1"))
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--max-bytes", type=int, default=10 * 1024 * 1024)
    parser.add_argument("--backups", type=int, default=5)
    args = parser.parse_args()
    rotate_log(args.path, max_bytes=args.max_bytes, backup_count=args.backups)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
