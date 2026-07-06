from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def test_backend_cors_allows_gateway_safety_headers():
    source = read("backend/app.py")
    for header in (
        "x-scope",
        "x-turn-mode",
        "x-device-id",
        "x-panel",
        "x-corr-id",
        "x-user-profile",
        "x-user-name",
        "x-session-owner",
    ):
        assert f'"{header}"' in source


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
