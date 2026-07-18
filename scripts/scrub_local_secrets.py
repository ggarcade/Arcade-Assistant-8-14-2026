"""Remove cloud provider and elevated Supabase credentials from a dotenv file."""

from __future__ import annotations

import argparse
import os
import tempfile
from pathlib import Path


LOCAL_SECRET_KEYS = {
    "ANTHROPIC_API_KEY",
    "CLAUDE_API_KEY",
    "ELEVENLABS_API_KEY",
    "GEMINI_API_KEY",
    "OPENAI_API_KEY",
    "SUPABASE_SERVICE_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
    "XAI_API_KEY",
}


def scrub(path: Path) -> list[str]:
    original = path.read_text(encoding="utf-8")
    kept: list[str] = []
    removed: list[str] = []
    for line in original.splitlines(keepends=True):
        stripped = line.lstrip()
        key = stripped.split("=", 1)[0].strip() if "=" in stripped else ""
        if key in LOCAL_SECRET_KEYS:
            removed.append(key)
        else:
            kept.append(line)

    handle, temp_name = tempfile.mkstemp(prefix=f"{path.name}.", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as temp_file:
            temp_file.write("".join(kept))
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
    return sorted(set(removed))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    removed = scrub(args.path.resolve())
    print("removed=" + ",".join(removed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
