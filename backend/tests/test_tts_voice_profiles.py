from backend.routers import tts


def test_dewey_voice_profile_uses_original_default(monkeypatch):
    monkeypatch.delenv("DEWEY_VOICE_ID", raising=False)

    profiles = tts._get_voice_profiles()

    assert profiles["dewey"] == "t0A4EWIngExKpUqW6AWI"


def test_dewey_voice_profile_respects_env_override(monkeypatch):
    monkeypatch.setenv("DEWEY_VOICE_ID", "dewey-test-voice-id")

    profiles = tts._get_voice_profiles()

    assert profiles["dewey"] == "dewey-test-voice-id"


def test_voice_profile_defaults_match_demo_personas(monkeypatch):
    for env_name in [
        "DEWEY_VOICE_ID",
        "LORA_VOICE_ID",
        "SAM_VOICE_ID",
        "DOC_VOICE_ID",
        "WIZ_VOICE_ID",
        "CHUCK_VOICE_ID",
        "BLINKY_VOICE_ID",
        "GUNNER_VOICE_ID",
        "VICKY_VOICE_ID",
    ]:
        monkeypatch.delenv(env_name, raising=False)

    profiles = tts._get_voice_profiles()

    assert profiles == {
        "dewey": "t0A4EWIngExKpUqW6AWI",
        "lora": "EXAVITQu4vr4xnSDxMaL",
        "blinky": "DTKMou8ccj1ZaWGBiotd",
        "chuck": "OBLxU3DhFiBOh33EeRvi",
        "wiz": "JBFqnCBsd6RMkjVDRZzb",
        "vicky": "21m00Tcm4TlvDq8ikWAM",
        "gunner": "BaM0BNY0ovEPFiJpeus8",
        "doc": "onwK4e9ZLuTAKqWW03F9",
        "sam": "nPczCjzI2devNBz1zQrb",
    }


def test_tts_proxy_headers_use_scoped_cabinet_auth(monkeypatch):
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")
    monkeypatch.setenv("AA_SERVICE_TOKEN", "scoped-device-token")
    monkeypatch.setenv("AA_DEVICE_ID", "cabinet-under-test")

    headers = tts._supabase_proxy_headers("browser-spoofed-id")

    assert headers["apikey"] == "sb_publishable_test"
    assert headers["x-device-id"] == "cabinet-under-test"
    assert headers["x-device-token"] == "scoped-device-token"
    assert "Authorization" not in headers
