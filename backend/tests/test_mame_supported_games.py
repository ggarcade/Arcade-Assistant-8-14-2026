import json

from backend.services.mame_supported_games import (
    MATRIX_SOURCE_OF_TRUTH,
    REQUIRED_FIELDS,
    load_mame_supported_games,
)


MATRIX_CANDIDATES = {
    "1942",
    "darius",
    "dkong",
    "galaga",
    "galagao",
    "gallag",
    "dkongjr",
    "pacman",
    "mspacman",
    "invaders",
    "dkong3",
    "asteroid",
    "astdelux",
    "tempest",
}


def test_supported_game_matrix_loads_with_required_fields():
    matrix = load_mame_supported_games()

    assert matrix["errors"] == []
    assert matrix["source_of_truth"] == MATRIX_SOURCE_OF_TRUTH
    assert MATRIX_CANDIDATES.issubset(set(matrix["by_rom"].keys()))

    for row in matrix["rows"]:
        assert REQUIRED_FIELDS.issubset(row.keys())
        assert row["manual_scoring"] is True
        assert row["source_of_truth"] == MATRIX_SOURCE_OF_TRUTH


def test_supported_game_matrix_does_not_mark_seed_rows_proven():
    matrix = load_mame_supported_games()

    for rom in MATRIX_CANDIDATES:
        row = matrix["by_rom"][rom]
        assert row["v1_status"] != "proven"
        assert row["proof_date"] is None
        assert row["proof_method"] == "pending cabinet proof"
        assert row["ui_label"] != "Automatic capture proven"


def test_supported_game_matrix_rejects_proven_without_proof(tmp_path):
    matrix_file = tmp_path / "mame_supported_games.json"
    matrix_file.write_text(
        json.dumps({
            "games": [{
                "game_title": "Proofless Game",
                "rom_name": "proofless",
                "runtime": "mame",
                "manual_scoring": True,
                "hi2txt_post_game_status": "proven",
                "lua_live_status": "unproven",
                "v1_status": "proven",
                "proof_date": None,
                "proof_method": "pending cabinet proof",
                "known_issues": "",
                "ui_label": "Automatic capture proven",
            }]
        }),
        encoding="utf-8",
    )

    matrix = load_mame_supported_games(matrix_file)

    assert matrix["rows"] == []
    assert matrix["by_rom"] == {}
    assert matrix["errors"]
    assert "proven status requires proof_date and proof_method" in matrix["errors"][0]
