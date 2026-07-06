from types import SimpleNamespace

from backend.services.supabase_client import SupabaseClient


class FakeCommandTable:
    def __init__(self):
        self.payload = None
        self.filters = []

    def update(self, payload):
        self.payload = payload
        return self

    def eq(self, column, value):
        self.filters.append((column, value))
        return self

    def execute(self):
        return SimpleNamespace(data=[self.payload])


class FakeSupabase:
    def __init__(self):
        self.command_table = FakeCommandTable()

    def table(self, name):
        assert name == "command_queue"
        return self.command_table


def test_update_command_status_writes_lowercase_canonical_status(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_DRIVE_ROOT", str(tmp_path))
    client = SupabaseClient(url="https://example.supabase.co", anon_key="anon")
    fake = FakeSupabase()
    monkeypatch.setattr(client, "_get_client", lambda: fake)

    assert client.update_command_status("cmd-1", "COMPLETED", {"ok": True}) is True

    assert fake.command_table.payload["status"] == "done"
    assert fake.command_table.payload["result"] == {"ok": True}
    assert ("id", "cmd-1") in fake.command_table.filters
