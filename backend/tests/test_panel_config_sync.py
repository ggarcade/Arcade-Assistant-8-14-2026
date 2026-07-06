from types import SimpleNamespace

from backend.services.panel_config_sync import PanelConfigSync


class FakeClient:
    def __init__(self):
        self.invalidations = []

    def invalidate_cache(self, panel, cabinet_id=None):
        self.invalidations.append((panel, cabinet_id))


def test_panel_config_sync_invalidates_override_and_fleet_default_for_cabinet_row():
    client = FakeClient()
    sync = PanelConfigSync(client)

    sync._invalidate_from_payload(
        {"record": {"panel": "doc", "cabinet_id": "cabinet-1"}}
    )

    assert client.invalidations == [("doc", "cabinet-1"), ("doc", None)]


def test_panel_config_sync_invalidates_only_default_for_fleet_row():
    client = FakeClient()
    sync = PanelConfigSync(client)

    sync._invalidate_from_payload({"record": {"panel": "doc", "cabinet_id": None}})

    assert client.invalidations == [("doc", None)]


def test_panel_config_sync_handles_delete_payload_old_record():
    client = FakeClient()
    sync = PanelConfigSync(client)
    payload = SimpleNamespace(
        data={"old_record": {"panel": "dewey", "cabinet_id": "cabinet-2"}}
    )

    sync._invalidate_from_payload(payload)

    assert client.invalidations == [("dewey", "cabinet-2"), ("dewey", None)]
