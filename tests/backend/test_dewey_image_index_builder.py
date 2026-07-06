import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tools import build_dewey_image_index as builder
from backend.services import dewey_image_index_maintenance as maintenance


def _write_image(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("fixture", encoding="utf-8")


def _write_video(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"fixture-mp4")


def _image_entries(entries):
    return [entry for entry in entries if entry.get("source_tree") != "launchbox_videos"]


def test_builder_scans_dual_trees_and_videos_excludes_cache_dirs_and_writes_manifest(tmp_path):
    _write_image(
        tmp_path
        / builder.IMAGE_LIBRARY_NAME
        / "Arcade MAME"
        / "Arcade - Cabinet"
        / "Robotron 2084-01.png"
    )
    _write_image(
        tmp_path
        / "LaunchBox"
        / "Images"
        / "Arcade MAME"
        / "Screenshot - Gameplay"
        / "Pac-Man_ 25th Anniversary Edition-01.png"
    )
    _write_image(
        tmp_path
        / "LaunchBox"
        / "Images"
        / "Arcade MAME"
        / "Screenshot - Gameplay"
        / "Cache-Bad"
        / "Should Not Appear-01.png"
    )
    _write_video(
        tmp_path
        / "LaunchBox"
        / "Videos"
        / "Arcade MAME"
        / "Robotron_ 2084-01.mp4"
    )
    _write_video(
        tmp_path
        / "LaunchBox"
        / "Videos"
        / "Arcade MAME"
        / "Cache-Bad"
        / "Should Not Appear-01.mp4"
    )
    _write_video(
        tmp_path
        / "LaunchBox"
        / "Videos"
        / "Arcade MAME"
        / "Pac-Man_ 25th Anniversary Edition-01.avi"
    )

    image_roots = builder.default_image_roots(tmp_path)
    image_only_entries = []
    for root_info in image_roots:
        image_only_entries.extend(
            builder.scan_images(Path(root_info["root"]), tmp_path, root_info["source_tree"])
        )
    expected_image_entries = sorted(
        image_only_entries,
        key=lambda item: (
            item["source_tree"],
            item["platform"].lower(),
            item["image_type_key"],
            item["region"].lower(),
            item["title_key"],
            item["filename"].lower(),
        ),
    )

    output_json = tmp_path / "backend" / "data" / "dewey_image_index.json"
    output_summary = tmp_path / "backend" / "data" / "dewey_image_index_summary.md"

    payload = builder.write_index(
        drive_root=tmp_path,
        output_json=output_json,
        output_summary=output_summary,
    )

    persisted = json.loads(output_json.read_text(encoding="utf-8"))
    entries = persisted["entries"]
    assert payload["manifest"]["entry_count"] == 3
    assert persisted["manifest"]["version"] == builder.INDEX_VERSION
    assert persisted["manifest"]["normalization_dialect"] == builder.NORMALIZATION_DIALECT
    assert "DEWEY-7 R1" in persisted["manifest"]["dialect_note"]
    assert {entry["source_tree"] for entry in entries} == {"dewey_artwork", "launchbox_images", "launchbox_videos"}
    assert {entry["title_key"] for entry in entries} == {"robotron 2084", "pacman 25th anniversary edition"}
    assert all("Should Not Appear" not in entry["filename"] for entry in entries)
    assert _image_entries(entries) == expected_image_entries
    video_entry = next(entry for entry in entries if entry["source_tree"] == "launchbox_videos")
    assert video_entry["platform"] == "Arcade MAME"
    assert video_entry["image_type"] == "Video"
    assert video_entry["image_type_key"] == "video"
    assert video_entry["media_kind"] == "video"
    assert video_entry["relative_path"] == "LaunchBox/Videos/Arcade MAME/Robotron_ 2084-01.mp4"
    assert output_summary.exists()


def test_builder_normalized_title_keys_match_launchbox_filename_dialect():
    assert builder.normalize_media_title_key("Pac-Man_ 25th Anniversary Edition-01.png") == "pacman 25th anniversary edition"
    assert builder.normalize_media_title_key("Ghouls_n Ghosts-01.png") == "ghoulsn ghosts"
    assert builder.normalize_media_title_key("Region Fighter (USA)-01.png") == "region fighter"


def test_staleness_detects_legacy_missing_old_and_fresh_indexes(tmp_path):
    index_path = tmp_path / "dewey_image_index.json"
    now = datetime(2026, 6, 10, tzinfo=timezone.utc)

    assert maintenance.check_dewey_image_index_staleness(index_path=index_path, now=now)["reason"] == "missing"

    index_path.write_text("[]", encoding="utf-8")
    legacy = maintenance.check_dewey_image_index_staleness(index_path=index_path, now=now)
    assert legacy["stale"] is True
    assert legacy["reason"] == "missing_or_legacy_manifest"

    old = now - timedelta(hours=25)
    index_path.write_text(json.dumps({"manifest": {"built_at": old.isoformat()}, "entries": []}), encoding="utf-8")
    stale = maintenance.check_dewey_image_index_staleness(index_path=index_path, now=now, max_age_hours=24)
    assert stale["stale"] is True
    assert stale["reason"] == "older_than_threshold"

    fresh = now - timedelta(hours=2)
    index_path.write_text(json.dumps({"manifest": {"built_at": fresh.isoformat()}, "entries": []}), encoding="utf-8")
    ready = maintenance.check_dewey_image_index_staleness(index_path=index_path, now=now, max_age_hours=24)
    assert ready["stale"] is False


def test_staleness_detects_video_root_mtime_change(tmp_path):
    video_path = tmp_path / "LaunchBox" / "Videos" / "Arcade MAME" / "Robotron_ 2084-01.mp4"
    _write_video(video_path)
    output_json = tmp_path / "dewey_image_index.json"
    payload = builder.write_index(
        drive_root=tmp_path,
        output_json=output_json,
        output_summary=tmp_path / "summary.md",
    )
    assert any(
        root["source_tree"] == "launchbox_videos"
        for root in payload["manifest"]["scanned_roots"]
    )

    os.utime(video_path, (video_path.stat().st_atime + 10, video_path.stat().st_mtime + 10))

    result = maintenance.check_dewey_image_index_staleness(
        index_path=output_json,
        now=datetime.now(timezone.utc),
        max_age_hours=24,
    )

    assert result["stale"] is True
    assert result["reason"] == "scanned_root_changed"
    assert result["root"]["source_tree"] == "launchbox_videos"


def test_stale_index_schedules_non_blocking_rebuild(tmp_path):
    index_path = tmp_path / "dewey_image_index.json"
    index_path.write_text("[]", encoding="utf-8")
    scheduled = []
    rebuilds = []

    def fake_rebuild(**kwargs):
        rebuilds.append(kwargs)
        return {"manifest": {"entry_count": 1}, "entries": []}

    result = maintenance.start_dewey_image_index_maintenance(
        index_path=index_path,
        summary_path=tmp_path / "summary.md",
        rebuild_func=fake_rebuild,
        task_factory=lambda run: scheduled.append(run) or "scheduled-task",
    )

    assert result["scheduled"] is True
    assert scheduled
    scheduled[0]()
    assert rebuilds
