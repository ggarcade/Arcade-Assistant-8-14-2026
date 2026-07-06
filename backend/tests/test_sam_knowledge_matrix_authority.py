from backend.constants.drive_root import get_project_root


def test_sam_knowledge_declares_mame_matrix_authority():
    content = (get_project_root() / "prompts" / "sam_knowledge.md").read_text(encoding="utf-8")

    assert "supported-game matrix" in content
    assert "configs/scorekeeper/mame_supported_games.json" in content
    assert "v1_status: proven" in content
    assert "proof_date" in content
    assert "proof_method" in content
    assert "Manual scoring remains available for every game" in content
    assert "OCR/Vision and non-MAME automatic scoring are cut from V1" in content
    assert "Lua/live scoring is per-ROM proof only" in content
    assert "RetroArch high-score automation is future work" in content
    assert "Tournament history is local cabinet truth" in content
    assert ".aa/state/scorekeeper/tournament_events.jsonl" in content
    assert "voice cannot submit scores" in content
