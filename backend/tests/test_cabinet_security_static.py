from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def test_backend_cors_allows_gateway_safety_headers():
    source = read("backend/app.py")
    for header in (
        "x-scope",
        "x-turn-mode",
        "x-aa-preview-required",
        "x-device-id",
        "x-panel",
        "x-corr-id",
        "x-user-profile",
        "x-user-name",
        "x-session-owner",
    ):
        assert f'"{header}"' in source


def test_backend_cors_accepts_local_safety_preflight_and_rejects_remote_origin():
    from fastapi.testclient import TestClient

    from backend.app import app

    client = TestClient(app)
    request_headers = {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": (
            "x-turn-mode,x-aa-preview-required,x-session-owner"
        ),
    }

    local_response = client.options(
        "/api/health",
        headers={"Origin": "http://127.0.0.1:8787", **request_headers},
    )
    remote_response = client.options(
        "/api/health",
        headers={"Origin": "https://untrusted.example", **request_headers},
    )

    assert local_response.status_code == 200
    assert local_response.headers["access-control-allow-origin"] == "http://127.0.0.1:8787"
    allowed_headers = local_response.headers["access-control-allow-headers"].lower()
    for header in ("x-turn-mode", "x-aa-preview-required", "x-session-owner"):
        assert header in allowed_headers

    assert remote_response.status_code == 400
    assert "access-control-allow-origin" not in remote_response.headers


def test_each_persona_has_a_constitution_file():
    for filename in (
        "doc_constitution.py",
        "chuck_constitution.py",
        "wiz_constitution.py",
        "lora_constitution.py",
        "blinky_constitution.py",
        "sam_constitution.py",
        "vicky_constitution.py",
        "gunner_constitution.py",
    ):
        source = read(f"backend/services/{filename}")
        assert "capability" in source.lower()


def test_prompts_do_not_advertise_invented_repair_endpoints():
    prompt_dir = REPO_ROOT / "prompts"
    banned_fragments = (
        "/repair-now",
        "/auto-repair",
        '"action": "repair"',
        "doc.repair",
        "vicky.repair",
    )
    for prompt_path in prompt_dir.glob("*.prompt"):
        source = prompt_path.read_text(encoding="utf-8").lower()
        for fragment in banned_fragments:
            assert fragment not in source
