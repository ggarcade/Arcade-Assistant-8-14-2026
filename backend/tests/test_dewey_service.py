import json

import pytest
from pydantic import ValidationError

from backend.services.dewey.service import DeweyService, ProfileCreate, ProfilePreferences, ProfileUpdate


class _Response:
    def __init__(self, data=None):
        self.data = data or []


class _FakeTable:
    def __init__(self, owner):
        self.owner = owner
        self.mode = "select"
        self.user_id = None
        self.payload = None

    def select(self, *_args, **_kwargs):
        self.mode = "select"
        return self

    def eq(self, _field, value):
        self.user_id = value
        return self

    def limit(self, _limit):
        return self

    def upsert(self, payload):
        self.mode = "upsert"
        self.payload = payload
        return self

    def execute(self):
        if self.owner.fail:
            raise RuntimeError("supabase offline")
        if self.mode == "upsert":
            self.owner.store[self.payload["user_id"]] = self.payload
            self.owner.upserts.append(self.payload)
            return _Response([self.payload])
        if self.user_id in self.owner.store:
            return _Response([self.owner.store[self.user_id]])
        return _Response([])


class _FakeSupabase:
    def __init__(self, fail=False):
        self.fail = fail
        self.store = {}
        self.upserts = []

    def table(self, _table_name):
        return _FakeTable(self)


class _FakeBus:
    def __init__(self):
        self.subscribed = []
        self.published = []

    def subscribe(self, event_type, handler):
        self.subscribed.append((event_type, handler))

    async def publish(self, event_type, payload):
        self.published.append((event_type, payload))


def _service(tmp_path, supabase=None, bus=None):
    return DeweyService(
        supabase=supabase or _FakeSupabase(),
        fallback_path=tmp_path / "profiles.json",
        bus=bus or _FakeBus(),
    )


def test_get_profile_returns_default_and_persists_local_fallback(tmp_path):
    service = _service(tmp_path)

    profile = service.get_profile("alex")

    assert profile.user_id == "alex"
    assert profile.display_name == "Alex"
    store = json.loads((tmp_path / "profiles.json").read_text(encoding="utf-8"))
    assert store["alex"]["display_name"] == "Alex"


def test_create_profile_persists_remote_local_and_emits(tmp_path):
    bus = _FakeBus()
    supabase = _FakeSupabase()
    service = _service(tmp_path, supabase=supabase, bus=bus)

    profile = service.create_profile(
        ProfileCreate(
            user_id="sam",
            display_name="Sam",
            preferences=ProfilePreferences(genres=["Fighting"]),
        )
    )

    assert profile.preferences.genres == ["Fighting"]
    assert supabase.upserts[0]["user_id"] == "sam"
    store = json.loads((tmp_path / "profiles.json").read_text(encoding="utf-8"))
    assert store["sam"]["preferences"]["genres"] == ["Fighting"]
    assert bus.published[0][1]["user_id"] == "sam"


def test_update_profile_invalidates_cached_value(tmp_path):
    service = _service(tmp_path)
    service.get_profile("sam")

    service.update_profile("sam", ProfileUpdate(display_name="Sam Updated"))
    profile = service.get_profile("sam")

    assert profile.display_name == "Sam Updated"


def test_profile_preferences_validate_family_rules():
    with pytest.raises(ValidationError):
        ProfilePreferences(shared_users=["a", "a"])


def test_supabase_failure_still_persists_local_profile(tmp_path):
    service = _service(tmp_path, supabase=_FakeSupabase(fail=True))

    profile = service.create_profile(ProfileCreate(user_id="offline", display_name="Offline"))

    assert profile.display_name == "Offline"
    store = json.loads((tmp_path / "profiles.json").read_text(encoding="utf-8"))
    assert store["offline"]["display_name"] == "Offline"
