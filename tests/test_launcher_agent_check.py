import importlib.util
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "check_launcher_agent.py"

SPEC = importlib.util.spec_from_file_location("check_launcher_agent", SCRIPT_PATH)
check_launcher_agent = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = check_launcher_agent
SPEC.loader.exec_module(check_launcher_agent)


def test_validate_agent_status_accepts_expected_protocol():
    ok, message = check_launcher_agent.validate_agent_status(
        {
            "ok": True,
            "agent": "arcade_launcher_agent",
            "protocol_version": "detached-v2",
        }
    )

    assert ok is True
    assert "ready" in message


def test_validate_agent_status_rejects_stale_protocol():
    ok, message = check_launcher_agent.validate_agent_status(
        {
            "ok": True,
            "agent": "arcade_launcher_agent",
            "protocol_version": "legacy",
        }
    )

    assert ok is False
    assert "unexpected launcher-agent protocol" in message


def test_parse_agent_response_rejects_empty_payload():
    try:
        check_launcher_agent.parse_agent_response(b"")
    except ValueError as exc:
        assert "empty launcher-agent response" in str(exc)
    else:
        raise AssertionError("empty launcher-agent response should fail")
