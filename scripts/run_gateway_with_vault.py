"""Load the machine-bound cabinet vault, then launch the Node gateway."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(repo_root))

    from secrets_loader import load_secrets

    try:
        loaded = load_secrets()
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: Gateway could not resolve the scoped cabinet credential vault: {exc}", file=sys.stderr)
        return 1
    if not loaded:
        print("ERROR: Gateway refused to start without a readable scoped cabinet credential vault.", file=sys.stderr)
        return 1
    gateway_root = repo_root / "gateway"
    return subprocess.call(["node", "server.js"], cwd=gateway_root, env=os.environ.copy())


if __name__ == "__main__":
    raise SystemExit(main())
