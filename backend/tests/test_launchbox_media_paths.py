import json

from backend.services import launchbox_media_paths as media_paths


def test_repair_parser_cache_payload_rewrites_stale_launchbox_media_path(monkeypatch, tmp_path):
    drive_root = tmp_path / "runtime-root"
    launchbox_root = drive_root / "LaunchBox"
    repaired_file = launchbox_root / "Images" / "Arcade" / "Box - Front" / "Tron.png"
    repaired_file.parent.mkdir(parents=True, exist_ok=True)
    repaired_file.write_text("image", encoding="utf-8")

    monkeypatch.setattr(
        media_paths,
        "get_runtime_roots",
        lambda drive_root_override=None: {
            "drive_root": drive_root,
            "launchbox": launchbox_root,
        },
    )

    payload = {
        "cache": {
            "tron": {
                "box_front_path": r"D:\LaunchBox\Images\Arcade\Box - Front\Tron.png",
                "screenshot_path": None,
                "clear_logo_path": None,
                "video_snap_path": None,
                "marquee_image_path": None,
            }
        }
    }

    repaired_payload, stats = media_paths.repair_parser_cache_payload(payload)

    assert repaired_payload["cache"]["tron"]["box_front_path"] == str(repaired_file)
    assert stats["checked_paths"] == 1
    assert stats["repaired_path_count"] == 1
    assert stats["unrecoverable_stale_path_count"] == 0
    assert stats["rebuild_required"] is False
    assert stats["current_drive_root"] == str(drive_root)
    assert stats["current_launchbox_root"] == str(launchbox_root)


def test_repair_image_cache_payload_flags_unrecoverable_stale_media(monkeypatch, tmp_path):
    drive_root = tmp_path / "runtime-root"
    launchbox_root = drive_root / "LaunchBox"
    (launchbox_root / "Images").mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(
        media_paths,
        "get_runtime_roots",
        lambda drive_root_override=None: {
            "drive_root": drive_root,
            "launchbox": launchbox_root,
        },
    )

    payload = {
        "cache": {
            "Arcade": {
                "box_front": {
                    "Tron": r"D:\LaunchBox\Images\Arcade\Box - Front\Missing.png"
                }
            }
        },
        "scan_stats": json.loads(json.dumps(media_paths.build_media_path_repair_stats())),
    }

    _, stats = media_paths.repair_image_cache_payload(payload)

    assert stats["checked_paths"] == 1
    assert stats["repaired_path_count"] == 0
    assert stats["unrecoverable_stale_path_count"] == 1
    assert stats["rebuild_required"] is True
