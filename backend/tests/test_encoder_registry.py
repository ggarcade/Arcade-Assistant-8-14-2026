import json
import re
from pathlib import Path

from backend.services import encoder_hints
from backend.services.chuck_encoder_catalog import REQUIRED_FIELDS


REGISTRY_PATH = Path(__file__).resolve().parents[1] / "data" / "known_encoders.json"
HEX_ID_RE = re.compile(r"^0x[0-9a-f]{4}$")
FAMILY_RE = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)*$")
CATALOG_REQUIRED_FIELDS = set(REQUIRED_FIELDS) | {"notes"}
HINT_REQUIRED_FIELDS = {"family", "spoof_xinput"}


def _load_entries() -> list[dict]:
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


def test_known_encoder_registry_parses_as_list() -> None:
    entries = _load_entries()

    assert isinstance(entries, list)
    assert len(entries) >= 10


def test_known_encoder_registry_entries_have_catalog_and_hint_fields() -> None:
    for entry in _load_entries():
        missing_fields = (CATALOG_REQUIRED_FIELDS | HINT_REQUIRED_FIELDS) - set(entry)

        assert not missing_fields, f"{entry.get('registry_id')}: {missing_fields}"
        assert isinstance(entry["modes"], dict)
        assert isinstance(entry["recommended_for_chuck"], bool)
        assert isinstance(entry["requires_operator_declaration"], bool)
        assert isinstance(entry["spoof_xinput"], bool)


def test_known_encoder_registry_vid_pid_format_and_uniqueness() -> None:
    seen_vid_pid: set[str] = set()

    for entry in _load_entries():
        assert HEX_ID_RE.fullmatch(entry["vid"])
        assert HEX_ID_RE.fullmatch(entry["pid"])

        vid_pid = f"{entry['vid']}:{entry['pid']}"
        assert vid_pid not in seen_vid_pid
        seen_vid_pid.add(vid_pid)


def test_known_encoder_registry_family_and_confidence_values() -> None:
    for entry in _load_entries():
        assert FAMILY_RE.fullmatch(entry["family"])
        assert 0.0 <= float(entry["confidence"]) <= 1.0


def test_known_encoder_registry_contains_expected_identities() -> None:
    entries_by_vid_pid = {
        f"{entry['vid']}:{entry['pid']}": entry for entry in _load_entries()
    }

    expected_keys = {
        "0xd209:0x0301",
        "0xd209:0x0420",
        "0xd209:0x0501",
        "0x0079:0x0006",
        "0x16c0:0x05e1",
        "0x078b:0x0030",
        "0x0c12:0x0ef8",
        "0x0c12:0x0ef6",
        "0x1209:0x2882",
    }

    assert expected_keys <= set(entries_by_vid_pid)
    assert entries_by_vid_pid["0xd209:0x0420"]["product_name"] == "Ultimarc I-PAC 2"
    assert (
        entries_by_vid_pid["0xd209:0x0501"]["product_name"]
        == "Ultimarc UltraStik Player 1"
    )
    assert entries_by_vid_pid["0xd209:0x0502"]["requires_operator_declaration"] is True


def test_encoder_hint_table_loads_every_unique_vid_pid() -> None:
    entries = _load_entries()
    expected_keys = {f"{entry['vid']}:{entry['pid']}" for entry in entries}

    encoder_hints._load_hint_table.cache_clear()
    hint_table = encoder_hints._load_hint_table()

    assert set(hint_table) == expected_keys
    assert hint_table["0x0c12:0x0ef8"]["family"] == "brook_ufb"
    assert hint_table["0x0c12:0x0ef8"]["spoof_xinput"] is True
    assert hint_table["0x0079:0x0006"]["family"] == "zero_delay"
