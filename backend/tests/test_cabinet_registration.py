import asyncio
from pathlib import Path

from backend.services import cabinet_registration, heartbeat
from backend.services.cabinet_identity import CabinetProvisioningResult


DEVICE_ID = "7fa379e3-f093-4874-9638-fc9db9e9d3c5"


def _identity() -> dict[str, str]:
    return {
        "device_id": DEVICE_ID,
        "device_name": "Test Cabinet",
        "device_serial": "AA-SERIAL-1",
        "mac_address": "00:11:22:33:44:55",
    }


def test_registration_verifies_scoped_status_without_admin_client(monkeypatch):
    monkeypatch.setattr(cabinet_registration, "load_device_identity", _identity)
    calls = []
    monkeypatch.setattr(
        cabinet_registration,
        "post_cabinet_action",
        lambda action, timeout: calls.append((action, timeout))
        or {"cabinet": {"id": DEVICE_ID, "status": "online"}},
    )

    result = cabinet_registration.auto_register_cabinet()

    assert result["success"] is True
    assert result["status"] == "online"
    assert calls == [("status", 15)]
    source = Path(cabinet_registration.__file__).read_text(encoding="utf-8")
    assert "_get_client(admin=True)" not in source
    assert "supabase_client" not in source


def test_registration_fails_loudly_when_scoped_identity_mismatches(monkeypatch):
    monkeypatch.setattr(cabinet_registration, "load_device_identity", _identity)
    monkeypatch.setattr(
        cabinet_registration,
        "post_cabinet_action",
        lambda *_args, **_kwargs: {"cabinet": {"id": "60b8c7ef-565e-4c78-874b-7cc19dc246da"}},
    )

    result = cabinet_registration.auto_register_cabinet()

    assert result["success"] is False
    assert result["status"] == "check_failed"
    assert "identity mismatch" in result["error"]


def test_production_registration_requires_consistent_local_identity(monkeypatch):
    expected = CabinetProvisioningResult(
        device_id=DEVICE_ID,
        device_name="Test Cabinet",
        device_serial="AA-SERIAL-1",
        mac_address="00:11:22:33:44:55",
        source="bench_provisioned",
        auto_generated=False,
        device_id_file_present=True,
        cabinet_manifest_present=True,
        controls_file_present=True,
        device_id_path=None,
        cabinet_manifest_path=None,
        controls_path=None,
    )
    monkeypatch.setenv("AA_REQUIRE_PROVISIONED_IDENTITY", "1")
    monkeypatch.setattr(cabinet_registration, "get_drive_root", lambda: Path("W:/"))
    required = []
    monkeypatch.setattr(
        cabinet_registration,
        "require_local_identity",
        lambda root: required.append(root) or expected,
    )

    assert cabinet_registration.load_device_identity()["device_id"] == DEVICE_ID
    assert required == [Path("W:/")]


def test_heartbeat_uses_scoped_cabinet_api(monkeypatch):
    actions = []
    monkeypatch.setattr(heartbeat, "load_device_identity", _identity)
    monkeypatch.setattr(heartbeat, "get_cabinet_ip", lambda: "192.168.1.25")
    monkeypatch.setattr(
        heartbeat,
        "post_cabinet_action",
        lambda action, payload: actions.append((action, payload)) or {"accepted": True},
    )
    monkeypatch.setattr(heartbeat, "_ensure_local_ai_activated", lambda _device_id: None)
    monkeypatch.setattr(
        heartbeat.shutil,
        "disk_usage",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("skip")),
    )

    assert asyncio.run(heartbeat.send_heartbeat()) is True
    assert actions[0][0] == "heartbeat"
    assert "cabinet_id" not in actions[0][1]
    assert actions[0][1]["ip_address"] == "192.168.1.25"


def test_heartbeat_failure_is_explicit_and_does_not_use_admin(monkeypatch):
    monkeypatch.setattr(heartbeat, "load_device_identity", _identity)
    monkeypatch.setattr(heartbeat, "get_cabinet_ip", lambda: "127.0.0.1")
    monkeypatch.setattr(heartbeat, "post_cabinet_action", lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("revoked")))
    monkeypatch.setattr(heartbeat.shutil, "disk_usage", lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("skip")))

    assert asyncio.run(heartbeat.send_heartbeat()) is False
    source = Path(heartbeat.__file__).read_text(encoding="utf-8")
    assert "_get_client(admin=True)" not in source
    assert "SUPABASE_SERVICE_ROLE_KEY" not in source
