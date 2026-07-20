import json

import pytest

from backend.services import audit_log
from backend.services.led_game_profiles import LEDGameProfileStore
from backend.services.led_transaction import (
    LEDTransactionError,
    transactional_write_set,
    transactional_write_text,
)


def test_transaction_rolls_back_when_strict_audit_fails(monkeypatch, tmp_path):
    drive_root = tmp_path / "drive"
    target = drive_root / "configs" / "ledblinky" / "fixture.json"
    target.parent.mkdir(parents=True)
    target.write_text("before", encoding="utf-8")

    def fail_audit(_entry, *, drive_root=None):
        raise OSError("audit disk unavailable")

    monkeypatch.setattr(audit_log, "append_strict", fail_audit)

    with pytest.raises(LEDTransactionError, match="rolled back"):
        transactional_write_text(
            drive_root=drive_root,
            target_path=target,
            text="after",
            audit_entry={"scope": "led_test", "action": "write"},
        )

    assert target.read_text(encoding="utf-8") == "before"
    backups = list((drive_root / ".aa" / "backups" / "led").glob("*fixture.json"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == "before"


def test_game_profile_store_writes_readback_and_strict_audit(tmp_path):
    drive_root = tmp_path / "drive"
    drive_root.mkdir()
    store = LEDGameProfileStore(
        drive_root,
        {"sanctioned_paths": ["configs", ".aa"]},
    )

    record = store.set_binding(
        game_id="game-1",
        platform="Arcade",
        title="Fixture Game",
        profile_name="fixture-profile",
        updated_by="cabinet-test",
        audit_action="remember_game_design_binding",
    )

    assert record["profile_name"] == "fixture-profile"
    stored = json.loads((drive_root / store.STORE_RELATIVE).read_text(encoding="utf-8"))
    assert stored["bindings"][0]["game_id"] == "game-1"
    audit_path = drive_root / ".aa" / "logs" / "audit" / "changes.jsonl"
    audit_entry = json.loads(audit_path.read_text(encoding="utf-8").splitlines()[-1])
    assert audit_entry["action"] == "remember_game_design_binding"
    assert audit_entry["readback_verified"] is True
    assert audit_entry["transactional"] is True


def test_write_set_rolls_back_every_target_when_strict_audit_fails(monkeypatch, tmp_path):
    drive_root = tmp_path / "drive"
    first = drive_root / "configs" / "ledblinky" / "first.json"
    second = drive_root / "LEDBlinky" / "LEDBlinkyControls.xml"
    first.parent.mkdir(parents=True)
    second.parent.mkdir(parents=True)
    first.write_bytes(b"first-before")
    second.write_bytes(b"second-before")

    monkeypatch.setattr(
        audit_log,
        "append_strict",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("audit unavailable")),
    )

    with pytest.raises(LEDTransactionError, match="rolled back"):
        transactional_write_set(
            drive_root=drive_root,
            writes=[
                {
                    "target_path": first,
                    "expected_before": b"first-before",
                    "payload": b"first-after",
                },
                {
                    "target_path": second,
                    "expected_before": b"second-before",
                    "payload": b"second-after",
                },
            ],
            audit_entry={"scope": "led_test", "action": "multi_write"},
        )

    assert first.read_bytes() == b"first-before"
    assert second.read_bytes() == b"second-before"
    backups = list((drive_root / ".aa" / "backups" / "led").iterdir())
    assert len(backups) == 2


def test_write_set_rejects_stale_preview_before_any_mutation(tmp_path):
    drive_root = tmp_path / "drive"
    first = drive_root / "configs" / "first.json"
    second = drive_root / "configs" / "second.json"
    first.parent.mkdir(parents=True)
    first.write_bytes(b"current")
    second.write_bytes(b"current")

    with pytest.raises(LEDTransactionError, match="stale"):
        transactional_write_set(
            drive_root=drive_root,
            writes=[
                {"target_path": first, "expected_before": b"current", "payload": b"changed"},
                {"target_path": second, "expected_before": b"old", "payload": b"changed"},
            ],
            audit_entry={"scope": "led_test", "action": "stale"},
        )

    assert first.read_bytes() == b"current"
    assert second.read_bytes() == b"current"
    assert not (drive_root / ".aa").exists()
