import pytest

from backend.services.supabase_proxy_auth import build_supabase_proxy_headers


def test_build_supabase_proxy_headers_includes_device_id(monkeypatch):
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test_key")
    monkeypatch.delenv("AA_SERVICE_TOKEN", raising=False)
    monkeypatch.setenv("AA_DEVICE_TOKEN", "scoped-device-token")
    monkeypatch.setenv("AA_DEVICE_ID", "cabinet-under-test")

    headers = build_supabase_proxy_headers({"Content-Type": "application/json"})

    assert headers["apikey"] == "sb_publishable_test_key"
    assert headers["x-device-id"] == "cabinet-under-test"
    assert headers["x-device-token"] == "scoped-device-token"
    assert "Authorization" not in headers


def test_build_supabase_proxy_headers_rejects_missing_device_token(monkeypatch):
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test_key")
    monkeypatch.setenv("AA_DEVICE_ID", "cabinet-under-test")
    monkeypatch.delenv("AA_SERVICE_TOKEN", raising=False)
    monkeypatch.delenv("AA_DEVICE_TOKEN", raising=False)

    with pytest.raises(RuntimeError, match="Scoped cabinet identity and token"):
        build_supabase_proxy_headers()
