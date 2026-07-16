from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path, PureWindowsPath
from typing import Any, Dict, Iterable, Optional, Tuple

from backend.constants.drive_root import get_runtime_roots


GAME_MEDIA_FIELDS = (
    "box_front_path",
    "screenshot_path",
    "clear_logo_path",
    "video_snap_path",
    "marquee_image_path",
)


@dataclass
class MediaPathRepairStats:
    checked_paths: int = 0
    repaired_path_count: int = 0
    unrecoverable_stale_path_count: int = 0
    repair_persisted: bool = False
    rebuild_required: bool = False
    current_drive_root: str = ""
    current_launchbox_root: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def build_media_path_repair_stats(*, persisted: bool = False, rebuild_required: bool = False) -> Dict[str, Any]:
    roots = get_runtime_roots()
    stats = MediaPathRepairStats(
        repair_persisted=persisted,
        rebuild_required=rebuild_required,
        current_drive_root=str(roots["drive_root"]),
        current_launchbox_root=str(roots["launchbox"]),
    )
    return stats.to_dict()


def repair_image_cache_payload(cache_data: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    stats = build_media_path_repair_stats()
    cache = cache_data.get("cache", {})
    if not isinstance(cache, dict):
        return cache_data, stats

    for platform_map in cache.values():
        if not isinstance(platform_map, dict):
            continue
        for title_map in platform_map.values():
            if not isinstance(title_map, dict):
                continue
            for title, raw_path in list(title_map.items()):
                repaired_path, repaired, unrecoverable = repair_launchbox_media_path(raw_path)
                if _should_track(raw_path):
                    stats["checked_paths"] += 1
                if repaired:
                    title_map[title] = repaired_path
                    stats["repaired_path_count"] += 1
                elif unrecoverable:
                    stats["unrecoverable_stale_path_count"] += 1

    stats["rebuild_required"] = stats["unrecoverable_stale_path_count"] > 0
    return cache_data, stats


def repair_parser_cache_payload(cache_data: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    stats = build_media_path_repair_stats()
    cache = cache_data.get("cache", {})
    if not isinstance(cache, dict):
        return cache_data, stats

    for entry in cache.values():
        if not isinstance(entry, dict):
            continue
        for field in GAME_MEDIA_FIELDS:
            raw_path = entry.get(field)
            repaired_path, repaired, unrecoverable = repair_launchbox_media_path(raw_path)
            if _should_track(raw_path):
                stats["checked_paths"] += 1
            if repaired:
                entry[field] = repaired_path
                stats["repaired_path_count"] += 1
            elif unrecoverable:
                stats["unrecoverable_stale_path_count"] += 1

    stats["rebuild_required"] = stats["unrecoverable_stale_path_count"] > 0
    return cache_data, stats


def repair_launchbox_media_path(raw_path: Optional[str]) -> Tuple[Optional[str], bool, bool]:
    if not _should_track(raw_path):
        return raw_path, False, False

    text = str(raw_path).strip()
    if _path_exists(text):
        return text, False, False

    media_root_name, suffix = _extract_launchbox_media_suffix(text)
    if not media_root_name or not suffix:
        return text, False, False

    roots = get_runtime_roots()
    current_launchbox_root = roots["launchbox"]
    target_root = current_launchbox_root / media_root_name

    if _path_is_under_root(text, target_root):
        return text, False, False

    candidate = (target_root / _suffix_to_path(suffix)).resolve()
    if candidate.exists():
        return str(candidate), True, False

    return text, False, True


def _should_track(raw_path: Optional[str]) -> bool:
    return isinstance(raw_path, str) and bool(raw_path.strip())


def _path_exists(raw_path: str) -> bool:
    try:
        return Path(raw_path).exists()
    except (OSError, ValueError):
        return False


def _extract_launchbox_media_suffix(raw_path: str) -> Tuple[Optional[str], Optional[str]]:
    normalized = raw_path.replace("/", "\\")
    lowered = normalized.lower()
    markers = (
        ("Images", "\\launchbox\\images\\"),
        ("Videos", "\\launchbox\\videos\\"),
    )
    for media_root_name, marker in markers:
        marker_index = lowered.find(marker)
        if marker_index == -1:
            continue
        suffix = normalized[marker_index + len(marker):].lstrip("\\/")
        if suffix:
            return media_root_name, suffix
    return None, None


def _path_is_under_root(raw_path: str, root: Path) -> bool:
    normalized_path = raw_path.replace("/", "\\").rstrip("\\").lower()
    normalized_root = str(root).replace("/", "\\").rstrip("\\").lower()
    return normalized_path == normalized_root or normalized_path.startswith(normalized_root + "\\")


def _suffix_to_path(suffix: str) -> Path:
    parts: Iterable[str] = PureWindowsPath(suffix).parts
    return Path(*parts)
