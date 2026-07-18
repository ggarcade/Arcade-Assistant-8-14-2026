from pathlib import Path

from backend.constants import drive_root


def test_configured_drive_maps_to_identity_root(monkeypatch, tmp_path):
    cabinet_drive = tmp_path / "cabinet"
    identity_root = cabinet_drive / "Arcade Assistant Local"
    monkeypatch.setenv("AA_DRIVE_ROOT", str(cabinet_drive))
    monkeypatch.setenv("AA_IDENTITY_ROOT", str(identity_root))

    assert drive_root.get_aa_root(cabinet_drive) == identity_root / ".aa"
    assert drive_root.get_aa_state(cabinet_drive) == identity_root / ".aa" / "state"


def test_explicit_test_root_stays_isolated(monkeypatch, tmp_path):
    cabinet_drive = tmp_path / "cabinet"
    identity_root = cabinet_drive / "Arcade Assistant Local"
    isolated = tmp_path / "isolated"
    monkeypatch.setenv("AA_DRIVE_ROOT", str(cabinet_drive))
    monkeypatch.setenv("AA_IDENTITY_ROOT", str(identity_root))

    assert drive_root.get_aa_root(isolated) == isolated / ".aa"


def test_legacy_root_is_reported_only_when_split(monkeypatch, tmp_path):
    cabinet_drive = tmp_path / "cabinet"
    monkeypatch.setenv("AA_DRIVE_ROOT", str(cabinet_drive))
    monkeypatch.setenv("AA_IDENTITY_ROOT", str(cabinet_drive / "Arcade Assistant Local"))

    assert drive_root.get_legacy_aa_root() == cabinet_drive / ".aa"
