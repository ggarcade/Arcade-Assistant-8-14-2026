from __future__ import annotations

import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.constants.drive_root import get_drive_root, get_project_root


IMAGE_LIBRARY_NAME = "Dewey Images Artwork for Arcade Assistant General Questions"
LAUNCHBOX_IMAGES_RELATIVE = Path("LaunchBox") / "Images"
LAUNCHBOX_VIDEOS_RELATIVE = Path("LaunchBox") / "Videos"
OUTPUT_JSON = get_project_root() / "backend" / "data" / "dewey_image_index.json"
OUTPUT_SUMMARY = get_project_root() / "backend" / "data" / "dewey_image_index_summary.md"
# Not-very-detailed lookup table: small, human-readable registry of platforms
# that exist in the Dewey Images Artwork repository. Generated from the actual
# folder scan. Used by chat layer for fast alias -> canonical folder resolution.
OUTPUT_PLATFORM_REGISTRY = get_project_root() / "backend" / "data" / "dewey_platform_registry.json"
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}
# WHY(DEWEY-MSX-CONTRACT-01): the Dewey archive includes legacy FLV video snaps
# for some MSX titles; they are still source media and must be indexed.
VIDEO_EXTENSIONS = {".mp4", ".flv"}
EXCLUDED_DIR_NAMES = {"cache", "tmp", "temp", "_tmp"}
INDEX_VERSION = 4
NORMALIZATION_DIALECT = "dewey-launchbox-media-v3"
PLATFORM_REGISTRY_VERSION = 1


def resolve_drive_root(drive_root: Optional[Path | str] = None) -> Path:
    if drive_root is not None:
        return Path(drive_root)
    return get_drive_root(context="tools.build_dewey_image_index")


def default_image_roots(drive_root: Path) -> List[Dict[str, Any]]:
    return [
        {
            "source_tree": "dewey_artwork",
            "media_family": "image",
            "root": drive_root / IMAGE_LIBRARY_NAME,
            "library_prefix": f"{IMAGE_LIBRARY_NAME}/",
        },
        {
            "source_tree": "launchbox_images",
            "media_family": "image",
            "root": drive_root / LAUNCHBOX_IMAGES_RELATIVE,
            "library_prefix": "LaunchBox/Images/",
        },
    ]


def default_video_roots(drive_root: Path) -> List[Dict[str, Any]]:
    # WHY(DEWEY-ARTWORK-01): the Dewey artwork archive keeps console video snaps beside box/cart art,
    # so the cached index must include those clips without scanning the tree on every resolver request.
    return [
        {
            "source_tree": "dewey_artwork",
            "media_family": "video",
            "root": drive_root / IMAGE_LIBRARY_NAME,
            "library_prefix": f"{IMAGE_LIBRARY_NAME}/",
        },
        {
            "source_tree": "launchbox_videos",
            "media_family": "video",
            "root": drive_root / LAUNCHBOX_VIDEOS_RELATIVE,
            "library_prefix": "LaunchBox/Videos/",
        },
    ]


def default_media_roots(drive_root: Path) -> List[Dict[str, Any]]:
    return [*default_image_roots(drive_root), *default_video_roots(drive_root)]


def normalize_key(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9\s]", "", str(value or "").lower())
    return re.sub(r"\s+", " ", normalized).strip()


def strip_media_index_and_uuid(value: str) -> str:
    stem = re.sub(r"\.[^.]+$", "", str(value or ""))
    without_index = re.sub(r"([._-]|\s)\d{1,3}$", "", stem, flags=re.IGNORECASE)
    return re.sub(r"\.[0-9a-f-]{8,}$", "", without_index, flags=re.IGNORECASE)


def strip_trailing_parenthetical_variant(value: str) -> str:
    cleaned = str(value or "").strip()
    while True:
        next_value = re.sub(r"\s*\([^)]*\)\s*$", "", cleaned).strip()
        if next_value == cleaned:
            return cleaned
        cleaned = next_value


def normalize_media_title_key(filename_or_title: str) -> str:
    stem = strip_media_index_and_uuid(Path(str(filename_or_title or "")).name)
    return normalize_key(strip_trailing_parenthetical_variant(stem))


def normalize_media_type_key(media_type: str) -> str:
    return normalize_key(media_type)


def display_title_from_filename(filename: str) -> str:
    return strip_media_index_and_uuid(Path(filename).name).strip()


def is_excluded_path(file_path: Path, root: Path) -> bool:
    try:
        parts = file_path.relative_to(root).parts[:-1]
    except ValueError:
        parts = file_path.parts[:-1]

    for part in parts:
        lowered = part.lower()
        if lowered in EXCLUDED_DIR_NAMES or lowered.startswith("cache-"):
            return True
    return False


def build_entry(image_root: Path, file_path: Path, drive_root: Path, source_tree: str) -> Optional[Dict[str, str]]:
    relative_to_library = file_path.relative_to(image_root)
    parts = relative_to_library.parts
    if len(parts) < 3:
        return None

    filename = file_path.name
    platform = parts[0]
    image_type = parts[1]
    region = parts[2] if len(parts) > 3 else ""
    relative_path = file_path.relative_to(drive_root).as_posix()
    game_title = display_title_from_filename(filename)

    return {
        "platform": platform,
        "image_type": image_type,
        "image_type_key": normalize_media_type_key(image_type),
        "region": region,
        "filename": filename,
        "game_title": game_title,
        "title_key": normalize_media_title_key(filename),
        "relative_path": relative_path,
        "source_tree": source_tree,
        "media_kind": "image",
    }


def scan_images(image_root: Path, drive_root: Path, source_tree: str) -> List[Dict[str, str]]:
    entries: List[Dict[str, str]] = []
    if not image_root.exists():
        return entries

    for file_path in image_root.rglob("*"):
        if is_excluded_path(file_path, image_root):
            continue
        if not file_path.is_file():
            continue
        if file_path.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        entry = build_entry(image_root, file_path, drive_root, source_tree)
        if entry is not None:
            entries.append(entry)

    entries.sort(
        key=lambda item: (
            item["platform"].lower(),
            item["image_type_key"],
            item["region"].lower(),
            item["title_key"],
            item["filename"].lower(),
        )
    )
    return entries


def build_video_entry(video_root: Path, file_path: Path, drive_root: Path, source_tree: str) -> Optional[Dict[str, str]]:
    relative_to_library = file_path.relative_to(video_root)
    parts = relative_to_library.parts
    if len(parts) < 2:
        return None

    filename = file_path.name
    platform = parts[0]
    image_type = "Video"
    region = ""
    if len(parts) >= 3 and normalize_media_type_key(parts[1]) in {"video", "video snap"}:
        image_type = parts[1]
        region = parts[2] if len(parts) > 3 else ""
    relative_path = file_path.relative_to(drive_root).as_posix()
    game_title = display_title_from_filename(filename)

    return {
        "platform": platform,
        "image_type": image_type,
        "image_type_key": normalize_media_type_key(image_type),
        "region": region,
        "filename": filename,
        "game_title": game_title,
        "title_key": normalize_media_title_key(filename),
        "relative_path": relative_path,
        "source_tree": source_tree,
        "media_kind": "video",
    }


def scan_videos(video_root: Path, drive_root: Path, source_tree: str) -> List[Dict[str, str]]:
    entries: List[Dict[str, str]] = []
    if not video_root.exists():
        return entries

    for file_path in video_root.rglob("*"):
        if is_excluded_path(file_path, video_root):
            continue
        if not file_path.is_file():
            continue
        if file_path.suffix.lower() not in VIDEO_EXTENSIONS:
            continue
        entry = build_video_entry(video_root, file_path, drive_root, source_tree)
        if entry is not None:
            entries.append(entry)

    entries.sort(
        key=lambda item: (
            item["platform"].lower(),
            item["title_key"],
            item["filename"].lower(),
        )
    )
    return entries


def tree_mtime(root: Path) -> Optional[float]:
    if not root.exists():
        return None
    newest = root.stat().st_mtime
    for file_path in root.rglob("*"):
        try:
            newest = max(newest, file_path.stat().st_mtime)
        except OSError:
            continue
    return newest


def build_manifest(entries: List[Dict[str, str]], roots: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    scanned_roots = []
    for root_info in roots:
        root = Path(root_info["root"])
        mtime = tree_mtime(root)
        scanned_roots.append({
            "source_tree": root_info["source_tree"],
            "media_family": root_info.get("media_family") or "image",
            "path": str(root),
            "exists": root.exists(),
            "mtime": mtime,
        })

    return {
        "version": INDEX_VERSION,
        "built_at": datetime.now(timezone.utc).isoformat(),
        "normalization_dialect": NORMALIZATION_DIALECT,
        "dialect_note": "DEWEY-ARTWORK-01: Dewey artwork is the preferred local media catalog, including Video - Snap clips.",
        "entry_count": len(entries),
        "scanned_roots": scanned_roots,
    }


def build_index_payload(drive_root: Path | str) -> Dict[str, Any]:
    resolved_root = Path(drive_root)
    roots = default_media_roots(resolved_root)
    entries: List[Dict[str, str]] = []
    for root_info in roots:
        root = Path(root_info["root"])
        if root_info.get("media_family") == "video":
            entries.extend(scan_videos(root, resolved_root, root_info["source_tree"]))
        else:
            entries.extend(scan_images(root, resolved_root, root_info["source_tree"]))

    entries.sort(
        key=lambda item: (
            item["source_tree"],
            item["platform"].lower(),
            item["image_type_key"],
            item["region"].lower(),
            item["title_key"],
            item["filename"].lower(),
        )
    )
    return {
        "manifest": build_manifest(entries, roots),
        "entries": entries,
    }


def format_counter(counter: Counter[str], heading: str) -> List[str]:
    lines = [f"## {heading}", ""]
    for key, count in sorted(counter.items(), key=lambda item: (-item[1], item[0].lower())):
        lines.append(f"- {key}: {count}")
    if len(lines) == 2:
        lines.append("- None: 0")
    lines.append("")
    return lines


def build_summary(payload: Dict[str, Any]) -> str:
    entries = payload.get("entries") or []
    manifest = payload.get("manifest") or {}
    platform_counts = Counter(entry["platform"] for entry in entries)
    image_type_counts = Counter(entry["image_type"] for entry in entries)
    source_counts = Counter(entry["source_tree"] for entry in entries)
    unique_titles = len({entry["title_key"] for entry in entries if entry["title_key"]})
    examples = entries[:10]

    lines = [
        "# Dewey Image Index Summary",
        "",
        f"- Index version: {manifest.get('version', '')}",
        f"- Built at: {manifest.get('built_at', '')}",
        f"- Normalization dialect: {manifest.get('normalization_dialect', '')}",
        f"- Dialect note: {manifest.get('dialect_note', '')}",
        f"- Total media count: {len(entries)}",
        f"- Total unique normalized titles found: {unique_titles}",
        "",
    ]
    lines.extend(format_counter(source_counts, "Breakdown by Source Tree"))
    lines.extend(format_counter(platform_counts, "Breakdown by Platform"))
    lines.extend(format_counter(image_type_counts, "Breakdown by Image Type"))
    lines.append("## Example Entries")
    lines.append("")
    lines.append("```json")
    lines.append(json.dumps(examples, indent=2))
    lines.append("```")
    lines.append("")
    return "\n".join(lines)


def _get_platform_aliases(folder: str) -> List[str]:
    """Seeded common user aliases for platforms in the Dewey artwork repo.
    This is intentionally small / not-very-detailed. The full alias table
    lives in the chat layer (_PLATFORM_HINT_ALIASES) and can be merged at runtime.
    WHY: Allows 'nes' or 'Nintendo' to resolve to the exact folder name
    'Nintendo Entertainment System' used in paths.
    """
    seeds = {
        "Nintendo Entertainment System": ["nes", "nintendo entertainment system", "famicom"],
        "Super Nintendo Entertainment System": ["snes", "super nintendo", "super nes"],
        "Nintendo 64": ["n64"],
        "Nintendo Game Boy": ["game boy", "gb"],
        "Nintendo Game Boy Color": ["gbc"],
        "Nintendo Game Boy Advance": ["gba"],
        "Sega Genesis": ["genesis", "mega drive"],
        "Sega Dreamcast": ["dreamcast", "dc", "sega dreamcast"],
        "Sega Saturn": ["saturn", "sega saturn"],
        "Sega 32X": ["32x", "sega 32x"],
        "Sony Playstation": ["playstation", "ps1", "psx", "sony playstation"],
        "Sony Playstation 2": ["playstation 2", "ps2", "sony playstation 2"],
        "Nintendo GameCube": ["gamecube", "gc", "nintendo gamecube"],
        "Atari 2600": ["atari 2600", "2600", "atari vcs"],
        "Arcade": ["arcade"],
        "Arcade MAME": ["mame", "arcade mame"],
    }
    return seeds.get(folder, [])


def build_platform_registry(entries: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Build the not-very-detailed platform lookup table.

    Scans entries that came from the Dewey Images Artwork source tree.
    Produces a small, auditable JSON that a human (or the AI) can read to
    understand exactly which console/platform folders exist and how to
    address them.

    This + the detailed dewey_image_index.json = the two lookup tables
    requested for standardized artwork location.
    """
    from collections import defaultdict

    dewey_entries = [e for e in entries if e.get("source_tree") == "dewey_artwork"]
    by_platform: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for e in dewey_entries:
        by_platform[e["platform"]].append(e)

    platforms: List[Dict[str, Any]] = []
    for folder in sorted(by_platform.keys()):
        items = by_platform[folder]
        media_types = sorted({e["image_type"] for e in items})
        platforms.append({
            "folder": folder,
            "aliases": _get_platform_aliases(folder),
            "item_count": len(items),
            "media_types_sample": media_types[:15],  # keep small
        })

    # Also build a lightweight media type index across the repo (another not-very-detailed table)
    # This helps Dewey know what kinds of things (box art, screenshots, controls, video snaps, etc.)
    # are available without scanning the huge detailed index.
    # WHY: When user asks about "box art" or "how it plays" or "control panel", we can quickly know
    # which media_types are relevant and which platforms have them.
    all_media_types = sorted({e["image_type"] for e in dewey_entries})
    media_type_index = {}
    for mt in all_media_types:
        mt_items = [e for e in dewey_entries if e["image_type"] == mt]
        media_type_index[mt] = {
            "canonical": mt,
            "aliases": [],  # aliases handled in chat layer for now (see _MEDIA_TYPE_ALIASES)
            "count": len(mt_items),
            "sample_platforms": sorted({e["platform"] for e in mt_items[:5]}),
        }

    # Smarter approach: precompute the nested platform catalog here at build time.
    # WHY: Runtime building in chat (from 100k+ flat entries) is wasteful and slow.
    # Precomputing once during index build gives O(1) direct lookup at runtime:
    #   nested_catalog[platform][title_key][media_type_key] = [stripped_paths]
    # Only dewey_artwork entries are included (the authoritative custom repo for consoles).
    # This + the lightweight platforms/media_types tables = efficient, auditable, magical resolution.
    nested_catalog: Dict[str, Dict[str, Dict[str, List[str]]]] = {}
    for e in dewey_entries:
        platform = str(e.get("platform") or "").strip()
        if not platform:
            continue
        title_key = str(e.get("title_key") or "").strip() or normalize_media_title_key(str(e.get("game_title") or ""))
        media_key = str(e.get("image_type_key") or "").strip() or normalize_media_type_key(str(e.get("image_type") or ""))
        rel = str(e.get("relative_path") or "").replace("\\", "/").strip()
        stripped = rel
        for root_prefix in [
            "Dewey Images Artwork for Arcade Assistant General Questions/",
            "LaunchBox/Images/",
            "LaunchBox/Videos/",
        ]:
            if stripped.startswith(root_prefix):
                stripped = stripped[len(root_prefix):]
                break
        if not title_key or not media_key or not stripped:
            continue
        if platform not in nested_catalog:
            nested_catalog[platform] = {}
        if title_key not in nested_catalog[platform]:
            nested_catalog[platform][title_key] = {}
        bucket = nested_catalog[platform][title_key].setdefault(media_key, [])
        if stripped not in bucket:
            bucket.append(stripped)

    return {
        "version": PLATFORM_REGISTRY_VERSION,
        "source": IMAGE_LIBRARY_NAME,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_dewey_artwork_items": len(dewey_entries),
        "platform_count": len(platforms),
        "note": "Lightweight (not-very-detailed) lookup table + precomputed nested_catalog for direct access. 'folder' is exact top-level dir. Use aliases for input. Combine with detailed index. Includes media_types and nested for magical console lookups.",
        "platforms": platforms,
        "media_types": media_type_index,
        "nested_catalog": nested_catalog,
    }


def write_index(
    *,
    drive_root: Optional[Path | str] = None,
    output_json: Path | str = OUTPUT_JSON,
    output_summary: Path | str = OUTPUT_SUMMARY,
    output_platform_registry: Path | str = OUTPUT_PLATFORM_REGISTRY,
) -> Dict[str, Any]:
    resolved_root = resolve_drive_root(drive_root)
    payload = build_index_payload(resolved_root)
    entries = payload.get("entries", [])

    # Write the very detailed per-artwork index (existing)
    output_json = Path(output_json)
    output_summary = Path(output_summary)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_summary.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    output_summary.write_text(build_summary(payload), encoding="utf-8")

    # Write the not-very-detailed platform registry (new standardized table)
    # This is the explicit "what platforms exist in the Dewey artwork folder"
    # table that makes console lookup reliable and human-auditable.
    registry = build_platform_registry(entries)
    output_reg = Path(output_platform_registry)
    output_reg.parent.mkdir(parents=True, exist_ok=True)
    output_reg.write_text(json.dumps(registry, indent=2), encoding="utf-8")

    # Emit dewey_platforms.json as the lightweight manifest (data-driven alias table)
    # Structure as specified: dict keyed by canonical platform folder name.
    # Aliases from the seeds (inverted from _PLATFORM_HINT_ALIASES logic).
    # game_count and media_types from the scan of actual folders.
    platforms_dict = {}
    for p in registry.get("platforms", []):
        folder = p["folder"]
        platforms_dict[folder] = {
            "aliases": p.get("aliases", []),
            "game_count": p.get("item_count", 0),
            "media_types": p.get("media_types_sample", []),  # or full if wanted
        }
    platforms_manifest = {
        "version": PLATFORM_REGISTRY_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "platforms": platforms_dict,
    }
    output_platforms = get_project_root() / "backend" / "data" / "dewey_platforms.json"
    output_platforms.parent.mkdir(parents=True, exist_ok=True)
    output_platforms.write_text(json.dumps(platforms_manifest, indent=2), encoding="utf-8")
    print(f"Wrote dewey_platforms.json: {output_platforms}")

    return payload


def main() -> None:
    payload = write_index()
    manifest = payload["manifest"]
    print(f"Indexed {manifest['entry_count']} media files across {len(manifest['scanned_roots'])} roots")
    print(f"Wrote detailed index: {OUTPUT_JSON}")
    print(f"Wrote summary: {OUTPUT_SUMMARY}")
    print(f"Wrote not-very-detailed platform registry: {OUTPUT_PLATFORM_REGISTRY}")


if __name__ == "__main__":
    main()
