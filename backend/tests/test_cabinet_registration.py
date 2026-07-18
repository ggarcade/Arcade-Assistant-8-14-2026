import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

from backend.services import cabinet_registration
from backend.services import heartbeat
from backend.services import supabase_client


def test_ensure_cabinet_row_preserves_hardware_match_regardless_of_dependents(monkeypatch):
    fake_admin = object()
    legacy_row = {"id": "legacy-cabinet-id", "status": "online"}
    payload_identity = {
        "device_id": "local-device-id",
        "device_name": "Test Cabinet",
        "device_serial": "AA-SERIAL-1",
        "mac_address": "00:11:22:33:44:55",
    }

    def fake_fetch(_admin, filters):
        filters = tuple(filters)
        if ("serial", "AA-SERIAL-1") in filters:
            return legacy_row
        return None

    refresh = Mock(return_value=legacy_row)

    monkeypatch.setattr(supabase_client, "get_client", lambda: SimpleNamespace(_get_client=lambda admin=False: fake_admin))
    monkeypatch.setattr(cabinet_registration, "_fetch_first_match", fake_fetch)
    monkeypatch.setattr(cabinet_registration, "_related_row_count", lambda _admin, cabinet_id: 87)
    monkeypatch.setattr(cabinet_registration, "_refresh_legacy_row", refresh)

    row = cabinet_registration.ensure_cabinet_row(payload_identity)

    assert row == legacy_row
    refresh.assert_called_once()


def test_ensure_cabinet_row_never_promotes_unreferenced_hardware_match(monkeypatch):
    fake_admin = object()
    legacy_row = {"id": "hardware-match-id", "status": "online"}
    identity = {
        "device_id": "new-local-id",
        "device_name": "Test Cabinet",
        "device_serial": "AA-SERIAL-1",
        "mac_address": "00:11:22:33:44:55",
    }

    def fake_fetch(_admin, filters):
        return legacy_row if ("serial", "AA-SERIAL-1") in tuple(filters) else None

    refresh = Mock(return_value=legacy_row)
    monkeypatch.setattr(supabase_client, "get_client", lambda: SimpleNamespace(_get_client=lambda admin=False: fake_admin))
    monkeypatch.setattr(cabinet_registration, "_fetch_first_match", fake_fetch)
    monkeypatch.setattr(cabinet_registration, "_related_row_count", lambda *_args: 0)
    monkeypatch.setattr(cabinet_registration, "_refresh_legacy_row", refresh)

    assert cabinet_registration.ensure_cabinet_row(identity) == legacy_row
    refresh.assert_called_once()


def test_heartbeat_uses_scoped_cabinet_api(monkeypatch):
    actions = []
    identity = {
        "device_id": "local-device-id",
        "device_name": "Test Cabinet",
        "device_serial": "AA-SERIAL-1",
        "mac_address": "00:11:22:33:44:55",
    }

    monkeypatch.setattr(heartbeat, "load_device_identity", lambda: identity)
    monkeypatch.setattr(heartbeat, "_cached_cabinet_id", None)
    monkeypatch.setattr(heartbeat, "get_cabinet_ip", lambda: "192.168.1.25")
    monkeypatch.setattr(
        heartbeat,
        "post_cabinet_action",
        lambda action, payload: actions.append((action, payload)) or {"accepted": True},
    )
    async def fake_panel_summary():
        return {"overall_status": "degraded"}

    monkeypatch.setattr(heartbeat, "_build_panel_summary", fake_panel_summary)
    monkeypatch.setattr(heartbeat.shutil, "disk_usage", lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("skip")))

    assert asyncio.run(heartbeat.send_heartbeat()) is True

    assert actions[0][0] == "heartbeat"
    heartbeat_payload = actions[0][1]
    assert "cabinet_id" not in heartbeat_payload
    assert heartbeat_payload["ip_address"] == "192.168.1.25"
    assert heartbeat_payload["payload"]["panel_summary"]["overall_status"] == "degraded"


def test_heartbeat_panel_summary_does_not_probe_hardware(monkeypatch):
    monkeypatch.setattr(
        heartbeat,
        "get_drive_root",
        lambda **_kwargs: (_ for _ in ()).throw(AssertionError("hardware scan requested")),
    )

    summary = asyncio.run(heartbeat._build_panel_summary())

    assert summary == {
        "overall_status": "unknown",
        "source": "heartbeat_transport",
        "detail": "Panel readiness is evaluated by the cabinet overview endpoint.",
    }


def test_cabinet_registration_payload_uses_network_ip(monkeypatch):
    monkeypatch.setattr(cabinet_registration, "get_cabinet_ip", lambda: "192.168.1.25")
    payload = cabinet_registration._build_cabinet_payload(
        {
            "device_id": "local-device-id",
            "device_name": "Test Cabinet",
            "device_serial": "AA-SERIAL-1",
            "mac_address": "00:11:22:33:44:55",
        }
    )

    assert payload["ip_address"] == "192.168.1.25"


def test_heartbeat_skips_write_when_remote_identity_is_unresolved(monkeypatch):
    identity = {
        "device_id": "unregistered-local-id",
        "device_name": "Test Cabinet",
        "device_serial": "AA-SERIAL-1",
        "mac_address": "00:11:22:33:44:55",
    }
    monkeypatch.setattr(heartbeat, "load_device_identity", lambda: identity)
    monkeypatch.setattr(heartbeat, "_get_cached_cabinet_id", lambda _identity: None)

    assert asyncio.run(heartbeat.send_heartbeat()) is False
