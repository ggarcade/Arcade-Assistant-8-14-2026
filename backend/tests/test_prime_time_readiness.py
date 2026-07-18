from backend.services.prime_time_readiness import PrimeTimeProofLedger


def _overview():
    names = ("doc", "chuck", "wiz", "lora", "blinky", "dewey", "sam", "vicky", "gunner")
    return {
        "panels": [
            {
                "id": name,
                "status": "ready",
                "validation_statuses": ["software_verified"],
            }
            for name in names
        ]
    }


def test_release_gate_requires_physical_receipts(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DEVICE_ID", "cabinet-test")
    identity_root = tmp_path / "repo"
    drive_root = tmp_path / "drive"
    identity_root.mkdir()
    drive_root.mkdir()
    ledger = PrimeTimeProofLedger(identity_root, drive_root)

    report = ledger.report(_overview())

    assert report["release_ready"] is False
    assert any("sam: physical proof 'mame_live_score'" in item for item in report["blockers"])
    assert report["panels"][0]["panel"] == "doc"
    assert report["panels"][0]["ready"] is True


def test_current_receipt_passes_and_config_change_makes_it_stale(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DEVICE_ID", "cabinet-test")
    identity_root = tmp_path / "repo"
    drive_root = tmp_path / "drive"
    identity_root.mkdir()
    config_dir = drive_root / "config"
    config_dir.mkdir(parents=True)
    launchers = config_dir / "launchers.json"
    launchers.write_text("{}", encoding="utf-8")
    ledger = PrimeTimeProofLedger(identity_root, drive_root)
    ledger.record(
        panel="chuck",
        test_id="controller_mame_gameplay",
        passed=True,
        performed_by="cabinet owner",
        notes="Played a MAME title with all mapped controls.",
        evidence={"game": "pacman"},
    )

    current = ledger.report(_overview())
    chuck = next(panel for panel in current["panels"] if panel["panel"] == "chuck")
    assert chuck["physical_ready"] is True

    launchers.write_text('{"changed": true}', encoding="utf-8")
    stale = ledger.report(_overview())
    chuck = next(panel for panel in stale["panels"] if panel["panel"] == "chuck")
    assert chuck["physical_ready"] is False
    assert stale["stale_receipt_count"] == 1


def test_ledger_rejects_unknown_panel_proof(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DEVICE_ID", "cabinet-test")
    ledger = PrimeTimeProofLedger(tmp_path / "repo", tmp_path / "drive")

    try:
        ledger.record(
            panel="sam",
            test_id="made_up_test",
            passed=True,
            performed_by="owner",
            notes="not valid",
        )
    except ValueError as exc:
        assert "Unknown physical proof" in str(exc)
    else:
        raise AssertionError("unknown proof should be rejected")
