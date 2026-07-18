from scripts.rotate_log import rotate_log


def test_rotate_log_bounds_generations(tmp_path):
    log = tmp_path / "backend.log"
    log.write_text("newest", encoding="utf-8")
    (tmp_path / "backend.log.1").write_text("older", encoding="utf-8")
    (tmp_path / "backend.log.2").write_text("oldest", encoding="utf-8")

    rotated = rotate_log(log, max_bytes=1, backup_count=2)

    assert rotated is True
    assert not log.exists()
    assert (tmp_path / "backend.log.1").read_text(encoding="utf-8") == "newest"
    assert (tmp_path / "backend.log.2").read_text(encoding="utf-8") == "older"


def test_rotate_log_leaves_small_file_untouched(tmp_path):
    log = tmp_path / "backend.log"
    log.write_text("small", encoding="utf-8")

    assert rotate_log(log, max_bytes=100, backup_count=5) is False
    assert log.read_text(encoding="utf-8") == "small"
