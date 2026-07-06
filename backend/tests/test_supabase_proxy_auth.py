import pytest

from backend.services.supabase_proxy_auth import build_supabase_proxy_headers


def test_build_supabase_proxy_headers_includes_device_id(monkeypatch):
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "sb_secret_test_key")
    monkeypatch.setenv(
        "SUPABASE_ANON_KEY",
        ".".join(
            [
                "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9",
                "eyJyb2xlIjoiYW5vbiJ9",
                "signature",
            ]
        ),
    )
    monkeypatch.setenv("AA_DEVICE_ID", "cabinet-under-test")

    headers = build_supabase_proxy_headers({"Content-Type": "application/json"})

    assert headers["apikey"] == "sb_secret_test_key"
    assert headers["x-device-id"] == "cabinet-under-test"


def test_build_supabase_proxy_headers_rejects_missing_anon_for_opaque_key(monkeypatch):
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "sb_secret_test_key")
    monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)

    with pytest.raises(RuntimeError, match="Supabase anon JWT is required"):
        build_supabase_proxy_headers()
