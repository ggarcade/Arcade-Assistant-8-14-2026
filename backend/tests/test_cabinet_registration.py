import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

from backend.services import cabinet_registration
from backend.services import heartbeat
from backend.services import supabase_client


def test_ensure_cabinet_row_reuses_legacy_row_with_dependents(monkeypatch):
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
    promote = Mock()

    monkeypatch.setattr(supabase_client, "get_client", lambda: SimpleNamespace(_get_client=lambda admin=False: fake_admin))
    monkeypatch.setattr(cabinet_registration, "_fetch_first_match", fake_fetch)
    monkeypatch.setattr(cabinet_registration, "_related_row_count", lambda _admin, cabinet_id: 87)
    monkeypatch.setattr(cabinet_registration, "_refresh_legacy_row", refresh)
    monkeypatch.setattr(cabinet_registration, "_promote_legacy_row", promote)

    row = cabinet_registration.ensure_cabinet_row(payload_identity)

    assert row == legacy_row
    refresh.assert_called_once()
    promote.assert_not_called()


def test_heartbeat_uses_remote_legacy_cabinet_id(monkeypatch):
    inserts = []
    updates = []

    class FakeTable:
        def __init__(self, name):
            self.name = name
            self._payload = None
            self._filter = None

        def insert(self, payload):
            self._payload = payload
            inserts.append((self.name, payload))
            return self

        def update(self, payload):
            self._payload = payload
            updates.append((self.name, payload, self._filter))
            return self

        def eq(self, column, value):
            self._filter = (column, value)
            if updates:
                updates[-1] = (updates[-1][0], updates[-1][1], self._filter)
            return self

        def execute(self):
            return SimpleNamespace(data=[self._payload])

    class FakeAdmin:
        def table(self, name):
            return FakeTable(name)

    identity = {
        "device_id": "local-device-id",
        "device_name": "Test Cabinet",
        "device_serial": "AA-SERIAL-1",
        "mac_address": "00:11:22:33:44:55",
    }

    monkeypatch.setattr(heartbeat, "load_device_identity", lambda: identity)
    monkeypatch.setattr(heartbeat, "ensure_cabinet_row", lambda _identity: {"id": "legacy-cabinet-id"})
    monkeypatch.setattr(heartbeat, "get_cabinet_ip", lambda: "192.168.1.25")
    async def fake_panel_summary():
        return {"overall_status": "degraded"}

    monkeypatch.setattr(heartbeat, "_build_panel_summary", fake_panel_summary)
    monkeypatch.setattr(heartbeat.shutil, "disk_usage", lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("skip")))
    monkeypatch.setattr(supabase_client, "get_client", lambda: SimpleNamespace(_get_client=lambda admin=False: FakeAdmin()))

    assert asyncio.run(heartbeat.send_heartbeat()) is True

    heartbeat_insert = next(payload for table, payload in inserts if table == "cabinet_heartbeat")
    assert heartbeat_insert["cabinet_id"] == "legacy-cabinet-id"
    assert heartbeat_insert["payload"]["local_device_id"] == "local-device-id"
    assert heartbeat_insert["payload"]["ip_address"] == "192.168.1.25"
    assert heartbeat_insert["payload"]["panel_summary"]["overall_status"] == "degraded"
    assert updates[0][0] == "cabinet"
    assert updates[0][2] == ("id", "legacy-cabinet-id")
    assert updates[0][1]["ip_address"] == "192.168.1.25"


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
