"""
Comprehensive pytest tests for ScoreKeeper Sam Router Endpoints

Test Coverage:
- GET /api/scores/highscores/{game_id} - local ScoreKeeper scores.jsonl parsing
- POST /api/scores/autosubmit - Auto-submit on game end
- POST /api/scores/tournament/generate - Streaming bracket generation
- Model validation (PlayerData, TournamentConfig, BracketData)
- Edge cases: missing files, invalid data, concurrent requests
- Performance: timeout handling, file I/O optimization

Target: >85% code coverage
"""

import pytest
import json
import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, AsyncMock, patch, MagicMock, mock_open
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from fastapi.testclient import TestClient

# Test imports
from backend.routers.scorekeeper import (
    ADVANCED_TOURNAMENT_DISABLED_STATUS,
    get_game_highscores,
    get_top_score,
    preview_score_submit,
    apply_score_submit,
    review_score_attempt,
    ScoreAttemptReviewRequest,
    ScoreSubmit,
    game_autosubmit,
    GameAutoSubmit,
    TournamentCreate,
    TournamentReport,
    apply_tournament_create,
    apply_tournament_report,
    archive_local_tournament,
    get_tournament,
    list_tournaments_route,
    get_current_game_context,
    get_high_scores_index_file,
    get_scorekeeper_dir,
    get_scores_file,
    router as scorekeeper_router,
)
from backend.services.score_tracking import CanonicalGameEvent, get_score_tracking_service

from backend.services.scorekeeper.models import (
    PlayerData,
    TournamentConfig,
    BracketData,
    TournamentState,
    Match,
    BracketRound,
    SeedingMode,
)


# ==================== Fixtures ====================

@pytest.fixture
def mock_request(tmp_path):
    """Mock FastAPI request object."""
    request = Mock()
    request.headers = {
        "x-device-id": "cabinet-test",
        "x-panel": "scorekeeper",
        "x-scope": "state",
    }
    request.state = SimpleNamespace(device_id="cabinet-test")
    request.app = SimpleNamespace()
    request.app.state = SimpleNamespace(
        drive_root=tmp_path,
        manifest={"sanctioned_paths": [".aa/state"]},
        backup_on_write=False,
    )
    return request


@pytest.fixture
def scorekeeper_test_client(tmp_path):
    """FastAPI client for mounted ScoreKeeper routes."""
    from fastapi import FastAPI

    app = FastAPI()
    app.state.drive_root = tmp_path
    app.state.manifest = {"sanctioned_paths": [".aa/state"]}
    app.state.backup_on_write = False
    app.include_router(scorekeeper_router, prefix="/api/local/scorekeeper")
    return TestClient(app)


@pytest.fixture
def mock_score_rows():
    """Mock ScoreKeeper scores.jsonl rows."""
    return [
        {
            "game_id": "game-123",
            "game_title": "Pac-Man",
            "game": "Pac-Man",
            "player": "Alice",
            "score": 50000,
            "timestamp": "2025-10-01T12:00:00",
        },
        {
            "game_id": "game-123",
            "game_title": "Pac-Man",
            "game": "Pac-Man",
            "player": "Bob",
            "score": 45000,
            "timestamp": "2025-10-02T14:00:00",
        },
        {
            "game_id": "game-123",
            "game_title": "Pac-Man",
            "game": "Pac-Man",
            "player": "Charlie",
            "score": 40000,
            "timestamp": "2025-10-03T16:00:00",
        },
        {
            "game_id": "game-456",
            "game_title": "Donkey Kong",
            "game": "Donkey Kong",
            "player": "Dave",
            "score": 75000,
            "timestamp": "2025-10-05T10:00:00",
        },
    ]


@pytest.fixture
def temp_scores_dir(tmp_path):
    """Create temporary scores directory."""
    scores_dir = tmp_path / ".aa" / "state" / "scorekeeper"
    scores_dir.mkdir(parents=True, exist_ok=True)
    return scores_dir


def write_scores_jsonl(drive_root: Path, rows, extra_lines=None) -> Path:
    scores_file = get_scores_file(drive_root)
    scores_file.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(row) for row in rows]
    if extra_lines:
        lines.extend(extra_lines)
    scores_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return scores_file


def write_runtime_state(drive_root: Path, payload: dict) -> Path:
    runtime_file = drive_root / ".aa" / "state" / "runtime_state.json"
    runtime_file.parent.mkdir(parents=True, exist_ok=True)
    runtime_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return runtime_file


def write_high_scores_index(drive_root: Path, games) -> Path:
    index_file = get_high_scores_index_file(drive_root)
    index_file.parent.mkdir(parents=True, exist_ok=True)
    index_file.write_text(
        json.dumps({
            "version": 1,
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "games": games,
        }, indent=2),
        encoding="utf-8",
    )
    return index_file


def write_profile_consent(drive_root: Path, scopes=None) -> Path:
    consent_file = drive_root / ".aa" / "state" / "profile" / "consent.json"
    consent_file.parent.mkdir(parents=True, exist_ok=True)
    consent_file.write_text(
        json.dumps({
            "accepted": True,
            "scopes": scopes or ["activity_tracking", "leaderboard_public"],
        }),
        encoding="utf-8",
    )
    return consent_file


# ==================== Model Validation Tests ====================

class TestModelValidation:
    """Test Pydantic model validators."""

    def test_player_data_kid_detection(self):
        """Test automatic kid detection from age < 13."""
        # Kid player
        kid = PlayerData(id="1", name="Tim", age=10, skill_level=60)
        assert kid.is_kid is True

        # Adult player
        adult = PlayerData(id="2", name="Dad", age=35, skill_level=80)
        assert adult.is_kid is False

        # Age 12 is still < 13, so detected as kid
        teen = PlayerData(id="3", name="Sarah", age=12, skill_level=70)
        assert teen.is_kid is True

        # Age 13+ is not a kid
        older_teen = PlayerData(id="4", name="Jake", age=13, skill_level=75)
        assert older_teen.is_kid is False

    def test_tournament_config_bracket_size_auto_calc(self):
        """Test automatic bracket size calculation from player count."""
        # 5 players -> bracket size 8
        config = TournamentConfig(
            name="Test Tournament",
            players=["P1", "P2", "P3", "P4", "P5"],
            bracket_size=0  # Will be auto-calculated
        )
        assert config.bracket_size == 8

        # 17 players -> bracket size 32
        config_large = TournamentConfig(
            name="Large Tournament",
            players=[f"P{i}" for i in range(17)],
            bracket_size=0
        )
        assert config_large.bracket_size == 32

    def test_tournament_config_duplicate_players(self):
        """Test duplicate player removal with warning."""
        if True:  # Should log warning but not fail
            config = TournamentConfig(
                name="Duplicate Test",
                players=["Alice", "Bob", "Alice", "Charlie", "Bob"],
                bracket_size=0
            )
            # Duplicates removed, order preserved
            assert len(config.players) == 3
            assert config.players == ["Alice", "Bob", "Charlie"]

    def test_seeding_mode_validation(self):
        """Test seeding mode validation with fallback."""
        valid = SeedingMode(mode="casual")
        assert valid.mode == "casual"

        # Invalid mode defaults to casual
        if True:
            invalid = SeedingMode(mode="invalid_mode")
            assert invalid.mode == "casual"

    def test_match_winner_validation(self):
        """Test match winner must be one of the players."""
        # Valid winner
        match = Match(
            round_number=1,
            match_number=1,
            player1="Alice",
            player2="Bob",
            winner="Alice"
        )
        assert match.winner == "Alice"

        # Invalid winner raises error
        with pytest.raises(ValueError, match="Winner .* must be one of the players"):
            Match(
                round_number=1,
                match_number=1,
                player1="Alice",
                player2="Bob",
                winner="Charlie"  # Not in match
            )


# ==================== Local Tournament JSON Tests ====================

class TestScoreSubmitApply:
    """Test live local JSON score submit/apply behavior."""

    def _stub_write_side_effects(self, monkeypatch):
        monkeypatch.setattr("backend.routers.scorekeeper.sb_insert_score", lambda *args, **kwargs: None)
        monkeypatch.setattr("backend.routers.scorekeeper._broadcast_score_update", lambda *args, **kwargs: None)

    def _write_fresh_1942_runtime(self, drive_root):
        write_runtime_state(
            drive_root,
            {
                "version": 1,
                "frontend": "launchbox",
                "mode": "in_game",
                "system_id": "Arcade MAME",
                "platform": "Arcade MAME",
                "game_title": "1942",
                "game_id": "e384d6a9-5d03-4074-be52-e189359ef2cd",
                "launchbox_game_id": "e384d6a9-5d03-4074-be52-e189359ef2cd",
                "game_rom": "1942",
                "rom_name": "1942",
                "last_updated": datetime.now(timezone.utc).isoformat(),
            },
        )

    @pytest.mark.asyncio
    async def test_apply_preserves_identity_and_uses_keyword_supabase_mirror(
        self,
        mock_request,
        monkeypatch,
    ):
        write_profile_consent(mock_request.app.state.drive_root)
        mirror_calls = []
        broadcast_calls = []

        def fake_insert_score(*args, **kwargs):
            mirror_calls.append({"args": args, "kwargs": kwargs})
            raise RuntimeError("supabase offline")

        def fake_broadcast_score_update(*args, **kwargs):
            broadcast_calls.append({"args": args, "kwargs": kwargs})
            raise RuntimeError("gateway offline")

        monkeypatch.setattr("backend.routers.scorekeeper.sb_insert_score", fake_insert_score)
        monkeypatch.setattr("backend.routers.scorekeeper._broadcast_score_update", fake_broadcast_score_update)

        result = await apply_score_submit(
            mock_request,
            ScoreSubmit(
                game="Ms. Pac-Man",
                game_id="launchbox-ms-pacman",
                system="Arcade",
                player="Alice",
                score=123456,
                player_userId="profile-alice",
                player_source="profile",
                publicLeaderboardEligible=True,
            ),
        )

        assert result["status"] == "applied"
        entry = result["entry"]
        assert entry["game"] == "Ms. Pac-Man"
        assert entry["game_id"] == "launchbox-ms-pacman"
        assert entry["player"] == "Alice"
        assert entry["score"] == 123456
        assert entry["source"] == "manual"
        assert entry["player_userId"] == "profile-alice"
        assert entry["player_source"] == "profile"
        assert entry["publicLeaderboardEligible"] is True

        scores_file = get_scores_file(Path(mock_request.app.state.drive_root))
        persisted_rows = [
            json.loads(line)
            for line in scores_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        assert len(persisted_rows) == 1
        assert persisted_rows[0]["game"] == "Ms. Pac-Man"
        assert persisted_rows[0]["game_id"] == "launchbox-ms-pacman"
        assert persisted_rows[0]["player"] == "Alice"
        assert persisted_rows[0]["score"] == 123456
        assert persisted_rows[0]["source"] == "manual"
        assert persisted_rows[0]["player_userId"] == "profile-alice"
        assert persisted_rows[0]["player_source"] == "profile"
        assert persisted_rows[0]["publicLeaderboardEligible"] is True

        assert len(mirror_calls) == 1
        assert mirror_calls[0]["args"] == ()
        assert mirror_calls[0]["kwargs"]["device_id"] == "cabinet-test"
        assert mirror_calls[0]["kwargs"]["game_id"] == "launchbox-ms-pacman"
        assert mirror_calls[0]["kwargs"]["player"] == "Alice"
        assert mirror_calls[0]["kwargs"]["score"] == 123456
        assert mirror_calls[0]["kwargs"]["game_title"] == "Ms. Pac-Man"
        assert mirror_calls[0]["kwargs"]["source"] == "manual"
        assert mirror_calls[0]["kwargs"]["metadata"] == {
            "frontend_source": "scorekeeper",
            "game_id": "launchbox-ms-pacman",
            "system": "Arcade",
            "player_userId": "profile-alice",
            "player_source": "profile",
            "public_leaderboard_eligible": True,
            "source": "manual",
        }

        assert len(broadcast_calls) == 1

    @pytest.mark.asyncio
    async def test_apply_score_uses_snapshot_file_backup_changelog_and_source(self, mock_request, monkeypatch):
        self._stub_write_side_effects(monkeypatch)
        mock_request.app.state.backup_on_write = True
        write_scores_jsonl(
            mock_request.app.state.drive_root,
            [{
                "timestamp": "2026-01-01T00:00:00",
                "game": "Existing",
                "player": "AAA",
                "score": 1,
                "source": "manual",
            }],
        )

        result = await apply_score_submit(
            mock_request,
            ScoreSubmit(game="Galaga", game_id="galaga-guid", player="Dad", score=9000),
        )

        assert result["status"] == "applied"
        assert result["entry"]["source"] == "manual"
        assert result["backup_path"]
        assert Path(result["backup_path"]).exists()
        assert result["file_backup_path"]
        assert Path(result["file_backup_path"]).exists()

        log_file = mock_request.app.state.drive_root / ".aa" / "logs" / "scorekeeper_changes.jsonl"
        entries = [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines()]
        assert entries[-1]["action"] == "score_submit"
        assert entries[-1]["backup_path"] == result["backup_path"]
        assert entries[-1]["details"]["source"] == "manual"
        assert entries[-1]["details"]["file_backup_path"] == result["file_backup_path"]

    @pytest.mark.asyncio
    async def test_apply_score_dedup_prevents_obvious_retry(self, mock_request, monkeypatch):
        self._stub_write_side_effects(monkeypatch)

        payload = ScoreSubmit(game="Galaga", game_id="galaga-guid", player="Dad", score=9000)
        first = await apply_score_submit(mock_request, payload)
        second = await apply_score_submit(mock_request, payload)

        assert first["status"] == "applied"
        assert second["status"] == "duplicate_ignored"
        assert second["duplicate"] is True
        rows = [
            json.loads(line)
            for line in get_scores_file(Path(mock_request.app.state.drive_root)).read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        assert len(rows) == 1
        assert rows[0]["source"] == "manual"

    @pytest.mark.asyncio
    async def test_review_approval_writes_review_source_identity_and_is_idempotent(self, mock_request, monkeypatch):
        self._stub_write_side_effects(monkeypatch)
        write_profile_consent(mock_request.app.state.drive_root)
        service = get_score_tracking_service(mock_request.app.state.drive_root)
        session = service.record_launch(
            CanonicalGameEvent(
                source="launchbox_plugin",
                game_id="wiiu-nintendo-land",
                title="Nintendo Land",
                platform="Nintendo Wii U",
            )
        )
        attempt = service.record_pending_review(
            session,
            strategy_name="vision",
            confidence=0.5,
            raw_score=1500,
            reason="vision_low_confidence",
            metadata={
                "player_userId": "profile-dad",
                "player_source": "profile",
            },
        )

        first = await review_score_attempt(
            mock_request,
            attempt.attempt_id,
            ScoreAttemptReviewRequest(action="approve", player="Dad"),
        )
        second = await review_score_attempt(
            mock_request,
            attempt.attempt_id,
            ScoreAttemptReviewRequest(action="approve", player="Dad"),
        )

        assert first["score_result"]["status"] == "applied"
        assert first["score_result"]["entry"]["source"] == "review_approved"
        assert first["score_result"]["entry"]["player_userId"] == "profile-dad"
        assert first["score_result"]["entry"]["player_source"] == "profile"
        assert second["score_result"]["status"] == "duplicate_ignored"
        rows = [
            json.loads(line)
            for line in get_scores_file(Path(mock_request.app.state.drive_root)).read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        assert len(rows) == 1
        assert rows[0]["score_attempt_id"] == attempt.attempt_id

    @pytest.mark.asyncio
    async def test_preview_and_apply_share_current_game_identity(self, mock_request, monkeypatch):
        self._stub_write_side_effects(monkeypatch)
        self._write_fresh_1942_runtime(mock_request.app.state.drive_root)

        payload = ScoreSubmit(game="1942", player="Dad", score=41000)

        preview = await preview_score_submit(mock_request, payload)
        applied = await apply_score_submit(mock_request, payload)

        preview_entry = preview["entry"]
        applied_entry = applied["entry"]
        for key in ("device_id", "frontend_source", "game", "game_id", "system", "player", "score", "game_rom", "rom_name"):
            assert preview_entry[key] == applied_entry[key]

        assert preview_entry["game_id"] == "e384d6a9-5d03-4074-be52-e189359ef2cd"
        assert preview_entry["game_rom"] == "1942"
        assert preview_entry["rom_name"] == "1942"
        assert preview_entry["game_id"] != "mame_1942"
        assert preview["submission"]["game_id"] == preview_entry["game_id"]

    @pytest.mark.asyncio
    async def test_apply_rejects_current_game_title_mismatch_without_explicit_game_id(self, mock_request, monkeypatch):
        self._stub_write_side_effects(monkeypatch)
        self._write_fresh_1942_runtime(mock_request.app.state.drive_root)
        payload = ScoreSubmit(game="Galaga", player="Dad", score=1000)

        with pytest.raises(HTTPException) as preview_error:
            await preview_score_submit(mock_request, payload)
        assert preview_error.value.status_code == 409
        assert preview_error.value.detail["error"] == "score_submit_identity_mismatch"

        with pytest.raises(HTTPException) as apply_error:
            await apply_score_submit(mock_request, payload)
        assert apply_error.value.status_code == 409
        assert apply_error.value.detail["error"] == "score_submit_identity_mismatch"
        assert not get_scores_file(Path(mock_request.app.state.drive_root)).exists()

    @pytest.mark.asyncio
    async def test_explicit_launchbox_game_id_wins_over_current_runtime(self, mock_request, monkeypatch):
        self._stub_write_side_effects(monkeypatch)
        self._write_fresh_1942_runtime(mock_request.app.state.drive_root)

        result = await apply_score_submit(
            mock_request,
            ScoreSubmit(game="Galaga", game_id="launchbox-galaga", player="Dad", score=5000),
        )

        entry = result["entry"]
        assert entry["game"] == "Galaga"
        assert entry["game_id"] == "launchbox-galaga"
        assert entry["game_id"] != "e384d6a9-5d03-4074-be52-e189359ef2cd"
        assert entry["game_id"] != "mame_1942"

    @pytest.mark.asyncio
    async def test_mame_alias_game_id_becomes_metadata_not_authoritative(self, mock_request, monkeypatch):
        self._stub_write_side_effects(monkeypatch)
        self._write_fresh_1942_runtime(mock_request.app.state.drive_root)

        result = await apply_score_submit(
            mock_request,
            ScoreSubmit(game="mame_1942", game_id="mame_1942", player="Dad", score=42000),
        )

        entry = result["entry"]
        assert entry["game"] == "1942"
        assert entry["game_id"] == "e384d6a9-5d03-4074-be52-e189359ef2cd"
        assert entry["game_rom"] == "1942"
        assert entry["rom_name"] == "1942"

        rows = [
            json.loads(line)
            for line in get_scores_file(Path(mock_request.app.state.drive_root)).read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        assert rows[0]["game_id"] == "e384d6a9-5d03-4074-be52-e189359ef2cd"
        assert rows[0]["game_id"] != "mame_1942"


class TestLocalTournamentRoutes:
    """Test live local JSON tournament create/report/reload behavior."""

    @pytest.mark.asyncio
    async def test_create_persists_custom_players_and_reports_winner(self, mock_request):
        create_result = await apply_tournament_create(
            mock_request,
            TournamentCreate(
                name="Custom Player Persistence Test",
                game="General",
                player_count=4,
                players=["Alice", "Bob", "Carol", "Dave"],
            ),
        )
        tournament = create_result["tournament"]
        tournament_id = tournament["id"]

        assert tournament["players"] == ["Alice", "Bob", "Carol", "Dave"]
        assert tournament["matches"][0]["player1"] == "Alice"
        assert tournament["matches"][0]["player2"] == "Bob"
        assert tournament["matches"][1]["player1"] == "Carol"
        assert tournament["matches"][1]["player2"] == "Dave"

        tournament_file = (
            Path(mock_request.app.state.drive_root)
            / ".aa"
            / "state"
            / "scorekeeper"
            / "tournaments"
            / f"{tournament_id}.json"
        )
        persisted = json.loads(tournament_file.read_text(encoding="utf-8"))
        assert persisted["players"] == ["Alice", "Bob", "Carol", "Dave"]
        assert persisted["player_records"][0]["displayName"] == "Alice"
        assert persisted["player_records"][0]["source"] == "manual"
        assert persisted["matches"][0]["player1"] == "Alice"
        assert persisted["matches"][0]["player1_record"]["displayName"] == "Alice"
        assert persisted["matches"][1]["player2"] == "Dave"

        reloaded = await get_tournament(mock_request, tournament_id)
        assert reloaded["players"] == ["Alice", "Bob", "Carol", "Dave"]
        assert reloaded["matches"][0]["player1"] == "Alice"
        assert reloaded["matches"][1]["player2"] == "Dave"

        listed = await list_tournaments_route(mock_request)
        assert listed["tournaments"][0]["id"] == tournament_id
        resumed_latest = await get_tournament(mock_request, listed["tournaments"][0]["id"])
        assert resumed_latest["players"] == ["Alice", "Bob", "Carol", "Dave"]

        report_result = await apply_tournament_report(
            mock_request,
            TournamentReport(
                tournament_id=tournament_id,
                match_index=0,
                winner_player="Alice",
            ),
        )
        updated = report_result["tournament"]
        assert updated["matches"][0]["winner"] == "Alice"
        assert updated["matches"][0]["winner_record"]["displayName"] == "Alice"
        assert updated["matches"][0]["reported_at"]
        assert updated["matches"][0]["reported_by"]["displayName"] == "Guest"
        assert updated["matches"][2]["player1"] == "Alice"
        assert updated["matches"][2]["player1_record"]["displayName"] == "Alice"

        event_file = (
            Path(mock_request.app.state.drive_root)
            / ".aa"
            / "state"
            / "scorekeeper"
            / "tournament_events.jsonl"
        )
        events = [
            json.loads(line)
            for line in event_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        assert [event["event_type"] for event in events[:2]] == [
            "tournament_created",
            "match_reported",
        ]

    @pytest.mark.asyncio
    async def test_non_final_report_stays_active_and_populates_next_match(self, mock_request):
        create_result = await apply_tournament_create(
            mock_request,
            TournamentCreate(
                name="Local Semifinal Test",
                game="General",
                player_count=4,
            ),
        )
        tournament_id = create_result["tournament"]["id"]

        report_result = await apply_tournament_report(
            mock_request,
            TournamentReport(
                tournament_id=tournament_id,
                match_index=0,
                winner_player="Player 1",
            ),
        )

        tournament = report_result["tournament"]
        final_match = tournament["matches"][2]
        assert tournament["status"] == "active"
        assert tournament["current_round"] == 1
        assert "winner" not in tournament
        assert "champion" not in tournament
        assert tournament["matches"][0]["winner"] == "Player 1"
        assert tournament["matches"][0]["status"] == "completed"
        assert final_match["player1"] == "Player 1"
        assert final_match["player2"] == "TBD"
        assert final_match["status"] == "locked"

        reloaded = await get_tournament(mock_request, tournament_id)
        assert reloaded["status"] == "active"
        assert reloaded["matches"][2]["player1"] == "Player 1"
        assert "winner" not in reloaded

    @pytest.mark.asyncio
    async def test_final_report_persists_completed_status_and_list_truth(self, mock_request):
        create_result = await apply_tournament_create(
            mock_request,
            TournamentCreate(
                name="Local Championship Test",
                game="General",
                player_count=4,
            ),
        )
        tournament_id = create_result["tournament"]["id"]

        await apply_tournament_report(
            mock_request,
            TournamentReport(
                tournament_id=tournament_id,
                match_index=0,
                winner_player="Player 1",
            ),
        )
        await apply_tournament_report(
            mock_request,
            TournamentReport(
                tournament_id=tournament_id,
                match_index=1,
                winner_player="Player 3",
            ),
        )
        final_result = await apply_tournament_report(
            mock_request,
            TournamentReport(
                tournament_id=tournament_id,
                match_index=2,
                winner_player="Player 1",
            ),
        )

        tournament = final_result["tournament"]
        final_match = tournament["matches"][2]
        assert final_match["winner"] == "Player 1"
        assert final_match["status"] == "completed"
        assert tournament["status"] == "completed"
        assert tournament["winner"] == "Player 1"
        assert tournament["champion"] == "Player 1"
        assert tournament["champion_record"]["displayName"] == "Player 1"
        assert tournament["completed_at"]
        assert tournament["current_round"] == 2
        assert tournament["current_match"] is None

        reloaded = await get_tournament(mock_request, tournament_id)
        assert reloaded["status"] == "completed"
        assert reloaded["winner"] == "Player 1"
        assert reloaded["matches"][2]["winner"] == "Player 1"

        listed = await list_tournaments_route(mock_request)
        saved = next(item for item in listed["tournaments"] if item["id"] == tournament_id)
        assert saved["status"] == "completed"

    @pytest.mark.asyncio
    async def test_eight_player_final_report_persists_completed_status_and_list_truth(self, mock_request):
        create_result = await apply_tournament_create(
            mock_request,
            TournamentCreate(
                name="Local 8-Player Championship Test",
                game="General",
                player_count=8,
            ),
        )
        tournament_id = create_result["tournament"]["id"]

        quarterfinals = [
            (0, "Player 1"),
            (1, "Player 3"),
            (2, "Player 5"),
            (3, "Player 7"),
        ]
        for match_index, winner in quarterfinals:
            await apply_tournament_report(
                mock_request,
                TournamentReport(
                    tournament_id=tournament_id,
                    match_index=match_index,
                    winner_player=winner,
                ),
            )

        semifinals = [
            (4, "Player 1"),
            (5, "Player 5"),
        ]
        for match_index, winner in semifinals:
            await apply_tournament_report(
                mock_request,
                TournamentReport(
                    tournament_id=tournament_id,
                    match_index=match_index,
                    winner_player=winner,
                ),
            )

        final_result = await apply_tournament_report(
            mock_request,
            TournamentReport(
                tournament_id=tournament_id,
                match_index=6,
                winner_player="Player 5",
            ),
        )

        tournament = final_result["tournament"]
        final_match = tournament["matches"][6]
        assert final_match["player1"] == "Player 1"
        assert final_match["player2"] == "Player 5"
        assert final_match["winner"] == "Player 5"
        assert final_match["status"] == "completed"
        assert tournament["status"] == "completed"
        assert tournament["winner"] == "Player 5"
        assert tournament["champion"] == "Player 5"
        assert tournament["current_round"] == 3
        assert tournament["current_match"] is None

        reloaded = await get_tournament(mock_request, tournament_id)
        assert reloaded["status"] == "completed"
        assert reloaded["winner"] == "Player 5"
        assert reloaded["champion"] == "Player 5"
        assert reloaded["matches"][6]["winner"] == "Player 5"

        listed = await list_tournaments_route(mock_request)
        saved = next(item for item in listed["tournaments"] if item["id"] == tournament_id)
        assert saved["status"] == "completed"

    @pytest.mark.asyncio
    async def test_archive_completed_local_tournament_preserves_champion_and_logs(self, mock_request):
        create_result = await apply_tournament_create(
            mock_request,
            TournamentCreate(
                name="Local Archive Test",
                game="General",
                player_count=4,
            ),
        )
        tournament_id = create_result["tournament"]["id"]

        await apply_tournament_report(
            mock_request,
            TournamentReport(
                tournament_id=tournament_id,
                match_index=0,
                winner_player="Player 1",
            ),
        )
        await apply_tournament_report(
            mock_request,
            TournamentReport(
                tournament_id=tournament_id,
                match_index=1,
                winner_player="Player 3",
            ),
        )
        await apply_tournament_report(
            mock_request,
            TournamentReport(
                tournament_id=tournament_id,
                match_index=2,
                winner_player="Player 1",
            ),
        )

        mock_request.app.state.backup_on_write = True
        archive_result = await archive_local_tournament(mock_request, tournament_id)

        assert archive_result["status"] == "archived"
        assert archive_result["backup_path"]
        assert archive_result["file_backup_path"]
        assert Path(archive_result["backup_path"]).exists()
        assert Path(archive_result["file_backup_path"]).exists()

        archived = archive_result["tournament"]
        assert archived["status"] == "archived"
        assert archived["previous_status"] == "completed"
        assert archived["winner"] == "Player 1"
        assert archived["champion"] == "Player 1"
        assert archived["current_round"] == 2
        assert archived["current_match"] is None
        assert archived["matches"][2]["winner"] == "Player 1"
        assert archived["archived_at"]

        reloaded = await get_tournament(mock_request, tournament_id)
        assert reloaded["status"] == "archived"
        assert reloaded["champion"] == "Player 1"
        assert reloaded["matches"][2]["winner"] == "Player 1"

        archived_list = await list_tournaments_route(mock_request, status="archived")
        assert archived_list["count"] == 1
        assert archived_list["tournaments"][0]["id"] == tournament_id
        assert archived_list["tournaments"][0]["status"] == "archived"
        assert archived_list["tournaments"][0]["champion"] == "Player 1"

        active_list = await list_tournaments_route(mock_request, status="active")
        assert all(item["id"] != tournament_id for item in active_list["tournaments"])

        changes_file = Path(mock_request.app.state.drive_root) / ".aa" / "logs" / "scorekeeper_changes.jsonl"
        changes = [
            json.loads(line)
            for line in changes_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        archive_changes = [row for row in changes if row.get("action") == "tournament_archive"]
        assert archive_changes
        assert archive_changes[-1]["details"]["tournament_id"] == tournament_id
        assert archive_changes[-1]["details"]["previous_status"] == "completed"

        event_file = Path(mock_request.app.state.drive_root) / ".aa" / "state" / "scorekeeper" / "tournament_events.jsonl"
        event_types = [
            json.loads(line)["event_type"]
            for line in event_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        assert "champion_declared" in event_types
        assert event_types[-1] == "tournament_archived"

    def test_history_route_reads_new_and_old_tournament_files(self, scorekeeper_test_client, tmp_path):
        headers = {"x-scope": "state", "x-panel": "scorekeeper"}
        create_response = scorekeeper_test_client.post(
            "/api/local/scorekeeper/tournaments/create/apply",
            headers=headers,
            json={
                "name": "Street Fighter II Friday",
                "game": "Street Fighter II",
                "player_count": 4,
                "players": ["Dad", "Mike", "Ava", "Sam"],
            },
        )
        assert create_response.status_code == 200
        tournament_id = create_response.json()["tournament"]["id"]

        for match_index, winner in [(0, "Dad"), (1, "Ava"), (2, "Dad")]:
            response = scorekeeper_test_client.post(
                "/api/local/scorekeeper/tournaments/report/apply",
                headers=headers,
                json={
                    "tournament_id": tournament_id,
                    "match_index": match_index,
                    "winner_player": winner,
                    "score_text": "best of 3" if match_index == 2 else None,
                },
            )
            assert response.status_code == 200

        old_tournament_dir = tmp_path / ".aa" / "state" / "scorekeeper" / "tournaments"
        old_tournament_dir.mkdir(parents=True, exist_ok=True)
        old_tournament_dir.joinpath("old-mk.json").write_text(
            json.dumps({
                "id": "old-mk",
                "name": "Old Mortal Kombat Night",
                "game": "Mortal Kombat",
                "players": ["Liu", "Sonya"],
                "created_at": "2026-06-01T20:00:00",
                "status": "completed",
                "winner": "Sonya",
                "champion": "Sonya",
                "matches": [
                    {
                        "match_index": 0,
                        "round": 1,
                        "player1": "Liu",
                        "player2": "Sonya",
                        "winner": "Sonya",
                        "status": "completed",
                    }
                ],
            }, indent=2),
            encoding="utf-8",
        )

        sf_response = scorekeeper_test_client.get(
            "/api/local/scorekeeper/tournaments/history?query=Who won the Street Fighter tournament&player=Dad",
            headers={"x-scope": "state"},
        )
        assert sf_response.status_code == 200
        sf_history = sf_response.json()
        assert sf_history["count"] == 1
        assert sf_history["tournaments"][0]["champion"] == "Dad"
        assert sf_history["tournaments"][0]["matches"][-1]["score_text"] == "best of 3"

        old_response = scorekeeper_test_client.get(
            "/api/local/scorekeeper/tournaments/history?game=Mortal%20Kombat&player=Sonya",
            headers={"x-scope": "state"},
        )
        assert old_response.status_code == 200
        old_history = old_response.json()
        assert old_history["count"] == 1
        assert old_history["tournaments"][0]["champion_record"]["displayName"] == "Sonya"

        miss_response = scorekeeper_test_client.get(
            "/api/local/scorekeeper/tournaments/history?query=Killer Instinct",
            headers={"x-scope": "state"},
        )
        assert miss_response.status_code == 200
        assert miss_response.json()["count"] == 0

    def test_winner_candidate_routes_are_guarded_and_apply_local_tournament(self, scorekeeper_test_client, tmp_path):
        headers = {"x-scope": "state", "x-panel": "scorekeeper"}
        create_response = scorekeeper_test_client.post(
            "/api/local/scorekeeper/tournaments/create/apply",
            headers=headers,
            json={
                "name": "Street Fighter II Auto Review",
                "game": "Street Fighter II",
                "player_count": 4,
                "players": ["Mom", "Dad", "Ava", "Mike"],
            },
        )
        assert create_response.status_code == 200
        tournament_id = create_response.json()["tournament"]["id"]
        candidate_id = "candidate-1"
        pending_file = tmp_path / ".aa" / "state" / "scorekeeper" / "pending_winner_candidates.jsonl"
        pending_file.parent.mkdir(parents=True, exist_ok=True)
        pending_file.write_text(
            json.dumps({
                "candidate_id": candidate_id,
                "status": "pending",
                "confidence": "low",
                "winner_player": "Dad",
                "tournament_id": tournament_id,
                "match_index": 0,
                "tournament_binding": {
                    "tournament_id": tournament_id,
                    "match_index": 0,
                    "player1": "Mom",
                    "player2": "Dad",
                    "game": "Street Fighter II",
                },
                "reason": "operator_review_test",
            }) + "\n",
            encoding="utf-8",
        )

        read_response = scorekeeper_test_client.get(
            "/api/local/scorekeeper/tournaments/winner-candidates",
            headers={"x-scope": "state"},
        )
        assert read_response.status_code == 200
        assert read_response.json()["count"] == 1

        voice_response = scorekeeper_test_client.post(
            f"/api/local/scorekeeper/tournaments/winner-candidates/{candidate_id}/apply",
            headers={**headers, "x-turn-mode": "voice"},
        )
        assert voice_response.status_code == 403

        apply_response = scorekeeper_test_client.post(
            f"/api/local/scorekeeper/tournaments/winner-candidates/{candidate_id}/apply",
            headers={**headers, "x-turn-mode": "chat"},
        )
        assert apply_response.status_code == 200
        body = apply_response.json()
        assert body["status"] == "applied"
        assert body["tournament"]["matches"][0]["winner"] == "Dad"

    def test_local_tournament_convenience_routes_and_ratings(self, scorekeeper_test_client, tmp_path):
        headers = {"x-scope": "state", "x-panel": "scorekeeper"}
        create_response = scorekeeper_test_client.post(
            "/api/local/scorekeeper/tournaments",
            headers=headers,
            json={
                "name": "Friday Fight",
                "game": "Street Fighter II",
                "player_count": 4,
                "players": ["Dad", "Mom", "Ava", "Mike"],
            },
        )
        assert create_response.status_code == 200
        tournament_id = create_response.json()["tournament"]["id"]

        match_response = scorekeeper_test_client.post(
            f"/api/local/scorekeeper/tournaments/{tournament_id}/matches",
            headers=headers,
            json={
                "match_index": 0,
                "winner_player": "Dad",
                "score_text": "2-1",
            },
        )
        assert match_response.status_code == 200
        assert match_response.json()["tournament"]["matches"][0]["winner"] == "Dad"

        bracket_response = scorekeeper_test_client.get(
            f"/api/local/scorekeeper/tournaments/{tournament_id}/bracket",
            headers={"x-scope": "state"},
        )
        assert bracket_response.status_code == 200
        bracket = bracket_response.json()
        assert bracket["tournament_id"] == tournament_id
        assert bracket["rounds"][0]["matches"][0]["winner"] == "Dad"

        ratings_file = tmp_path / ".aa" / "state" / "scorekeeper" / "ratings.json"
        ratings_file.parent.mkdir(parents=True, exist_ok=True)
        ratings_file.write_text(
            json.dumps({
                "Dad": {
                    "player_id": "Dad",
                    "rating": 1512.5,
                    "deviation": 300.0,
                    "volatility": 0.06,
                    "games": 3,
                    "updated_at": "2026-06-06T12:00:00+00:00",
                }
            }),
            encoding="utf-8",
        )

        ratings_response = scorekeeper_test_client.get("/api/local/scorekeeper/ratings")
        assert ratings_response.status_code == 200
        assert ratings_response.json()["ratings"]["Dad"]["games"] == 3

        dad_response = scorekeeper_test_client.get("/api/local/scorekeeper/ratings/Dad")
        assert dad_response.status_code == 200
        assert dad_response.json()["exists"] is True
        assert dad_response.json()["rating"] == 1512.5

        unknown_response = scorekeeper_test_client.get("/api/local/scorekeeper/ratings/NewPlayer")
        assert unknown_response.status_code == 200
        assert unknown_response.json()["exists"] is False
        assert unknown_response.json()["rating"] == 1500.0

        cancel_response = scorekeeper_test_client.delete(
            f"/api/local/scorekeeper/tournaments/{tournament_id}",
            headers=headers,
        )
        assert cancel_response.status_code == 200
        cancelled = cancel_response.json()["tournament"]
        assert cancelled["status"] == "cancelled"
        assert cancelled["previous_status"] == "active"
        assert cancelled["cancelled_at"]

    def test_advanced_tournament_routes_are_feature_disabled(self, scorekeeper_test_client, monkeypatch):
        """V1 must keep the mounted surface on local JSON tournament routes."""
        def fail_if_advanced_service_is_loaded():
            raise AssertionError("advanced tournament service should not be loaded")

        monkeypatch.setattr(
            "backend.routers.scorekeeper.get_tournament_service",
            fail_if_advanced_service_is_loaded,
        )
        monkeypatch.setattr(
            "backend.routers.scorekeeper.get_tournament_config",
            fail_if_advanced_service_is_loaded,
        )

        requests = [
            (
                "post",
                "/api/local/scorekeeper/tournament/generate",
                {
                    "name": "Advanced",
                    "players": ["A", "B", "C", "D"],
                    "mode": "random",
                },
            ),
            ("get", "/api/local/scorekeeper/resume/tournament-1", None),
            (
                "put",
                "/api/local/scorekeeper/submit",
                {
                    "tournament_id": "tournament-1",
                    "match_id": "match-1",
                    "round_number": 1,
                    "winner": "A",
                },
            ),
            ("get", "/api/local/scorekeeper/plugin/health", None),
            ("get", "/api/local/scorekeeper/tournaments/active", None),
            ("delete", "/api/local/scorekeeper/tournaments/tournament-1/archive", None),
        ]

        for method, path, payload in requests:
            response = getattr(scorekeeper_test_client, method)(path, json=payload) if payload is not None else getattr(scorekeeper_test_client, method)(path)
            body = response.json()
            assert response.status_code == ADVANCED_TOURNAMENT_DISABLED_STATUS
            assert body == {
                "success": False,
                "feature_disabled": True,
                "feature": "advanced_tournament_service",
                "message": "Advanced Supabase tournament routes are disabled for V1. Use local JSON tournament routes.",
            }


class TestSamRouteSafety:
    """Route-level write safety for SAM-owned ScoreKeeper endpoints."""

    def test_voice_mode_rejects_scorekeeper_write_routes(self, scorekeeper_test_client):
        headers = {
            "x-scope": "state",
            "x-turn-mode": "voice",
            "x-panel": "scorekeeper",
        }
        requests = [
            (
                "post",
                "/api/local/scorekeeper/submit/apply",
                {"game": "Pac-Man", "player": "Dad", "score": 1234},
            ),
            (
                "post",
                "/api/local/scorekeeper/tournaments/create/apply",
                {"name": "Voice Block", "game": "Pac-Man", "player_count": 4},
            ),
            (
                "post",
                "/api/local/scorekeeper/tournaments",
                {"name": "Voice Block", "game": "Pac-Man", "player_count": 4},
            ),
            (
                "post",
                "/api/local/scorekeeper/tournaments/report/apply",
                {"tournament_id": "missing", "match_index": 0, "winner_player": "Dad"},
            ),
            (
                "post",
                "/api/local/scorekeeper/tournaments/missing/matches",
                {"match_index": 0, "winner_player": "Dad"},
            ),
            ("post", "/api/local/scorekeeper/tournaments/missing/archive", None),
            ("delete", "/api/local/scorekeeper/tournaments/missing", None),
            (
                "post",
                "/api/local/scorekeeper/attempts/missing/review",
                {"action": "approve", "score": 1234},
            ),
            ("post", "/api/local/scorekeeper/undo", {}),
            ("post", "/api/local/scorekeeper/restore", {"strategy": "last"}),
            (
                "post",
                "/api/local/scorekeeper/sam/initials",
                {"initials": "DAD", "profile_id": "dad", "profile_name": "Dad"},
            ),
            ("delete", "/api/local/scorekeeper/sam/initials/mapping-1", None),
            (
                "post",
                "/api/local/scorekeeper/sam/hidden-scores",
                {"score_id": "score-1", "reason": "test"},
            ),
            ("delete", "/api/local/scorekeeper/sam/hidden-scores/score-1", None),
            (
                "post",
                "/api/local/scorekeeper/sam/households",
                {"name": "Family"},
            ),
            (
                "post",
                "/api/local/scorekeeper/sam/households/home/members",
                {"profile_id": "dad", "profile_name": "Dad"},
            ),
            ("delete", "/api/local/scorekeeper/sam/households/home/members/dad", None),
            ("post", "/api/local/scorekeeper/mame/sync", None),
        ]

        for method, path, payload in requests:
            client_method = getattr(scorekeeper_test_client, method)
            response = client_method(path, headers=headers, json=payload) if payload is not None else client_method(path, headers=headers)
            assert response.status_code == 403, path
            assert "Voice mode cannot perform" in response.json()["detail"]

    def test_session_start_and_end_require_state_scope_but_allow_voice(
        self,
        scorekeeper_test_client,
        monkeypatch,
    ):
        monkeypatch.setattr(
            "backend.routers.scorekeeper.set_active_player",
            lambda **_kwargs: {
                "player_name": "Dad",
                "player_id": "dad",
                "players": [],
                "expires_at": "2026-06-03T22:00:00",
            },
        )
        monkeypatch.setattr(
            "backend.routers.scorekeeper.get_active_session",
            lambda: {"player_name": "Dad", "player_id": "dad"},
        )
        monkeypatch.setattr("backend.routers.scorekeeper.end_session", lambda: None)

        missing_scope = scorekeeper_test_client.post(
            "/api/local/scorekeeper/session/start",
            json={"player_name": "Dad", "player_id": "dad"},
        )
        assert missing_scope.status_code == 400

        voice_start = scorekeeper_test_client.post(
            "/api/local/scorekeeper/session/start",
            headers={"x-scope": "state", "x-turn-mode": "voice"},
            json={"player_name": "Dad", "player_id": "dad"},
        )
        assert voice_start.status_code == 200
        assert voice_start.json()["status"] == "session_started"

        missing_end_scope = scorekeeper_test_client.post("/api/local/scorekeeper/session/end")
        assert missing_end_scope.status_code == 400

        voice_end = scorekeeper_test_client.post(
            "/api/local/scorekeeper/session/end",
            headers={"x-scope": "state", "x-turn-mode": "voice"},
        )
        assert voice_end.status_code == 200
        assert voice_end.json()["status"] == "session_ended"


# ==================== Highscores Endpoint Tests ====================

class TestCurrentGameContextEndpoint:
    """Test GET /api/local/scorekeeper/current-game/context."""

    @pytest.mark.asyncio
    async def test_current_game_context_no_runtime_state(self, mock_request):
        result = await get_current_game_context(mock_request)

        assert result["has_current_game"] is False
        assert result["fresh"] is False
        assert result["current_game"] is None
        assert result["top_score"] is None
        assert result["points_to_beat"] is None
        assert result["recent_scores"] == []
        assert result["source"] == "none"
        assert result["fallback_reason"] == "runtime_state_missing"

    @pytest.mark.asyncio
    async def test_current_game_context_fresh_game_returns_top_score_and_points_to_beat(self, mock_request, tmp_path):
        launched_at = datetime.now(timezone.utc).isoformat()
        write_runtime_state(tmp_path, {
            "mode": "in_game",
            "game_id": "lb-pacman",
            "launchbox_game_id": "lb-pacman",
            "game_title": "Pac-Man",
            "platform": "Arcade",
            "system_id": "Arcade",
            "frontend": "launchbox",
            "launched_at": launched_at,
            "last_updated": launched_at,
        })
        write_high_scores_index(tmp_path, [{
            "game_id": "lb-pacman",
            "game_title": "Pac-Man",
            "system": "Arcade",
            "top_scores": [
                {"player": "DAD", "score": 50000, "timestamp": "2026-05-01T12:00:00Z"},
                {"player": "MOM", "score": 45000, "timestamp": "2026-05-01T11:00:00Z"},
            ],
        }])

        result = await get_current_game_context(mock_request)

        assert result["has_current_game"] is True
        assert result["fresh"] is True
        assert result["current_game"]["game_id"] == "lb-pacman"
        assert result["current_game"]["launchbox_game_id"] == "lb-pacman"
        assert result["current_game"]["title"] == "Pac-Man"
        assert result["current_game"]["platform"] == "Arcade"
        assert result["current_game"]["frontend"] == "launchbox"
        assert result["top_score"] == {
            "player": "DAD",
            "score": 50000,
            "achieved_at": "2026-05-01T12:00:00Z",
            "source": "local_high_scores_index",
        }
        assert result["points_to_beat"] == 50001
        assert len(result["recent_scores"]) == 2
        assert result["source"] == "local_high_scores_index"
        assert result["fallback_reason"] is None
        assert result["score_match_type"] == "launchbox_game_id"
        assert result["score_lookup_key"] == "lb-pacman"
        assert result["authoritative_game_id"] == "lb-pacman"

    @pytest.mark.asyncio
    async def test_current_game_context_fresh_game_without_scores_returns_null_top_score(self, mock_request, tmp_path):
        now = datetime.now(timezone.utc).isoformat()
        write_runtime_state(tmp_path, {
            "mode": "in_game",
            "game_id": "lb-galaga",
            "launchbox_game_id": "lb-galaga",
            "game_title": "Galaga",
            "platform": "Arcade",
            "system_id": "Arcade",
            "frontend": "launchbox",
            "launched_at": now,
            "last_updated": now,
        })

        result = await get_current_game_context(mock_request)

        assert result["has_current_game"] is True
        assert result["fresh"] is True
        assert result["current_game"]["game_id"] == "lb-galaga"
        assert result["top_score"] is None
        assert result["points_to_beat"] is None
        assert result["recent_scores"] == []
        assert result["source"] == "none"
        assert result["fallback_reason"] == "no_local_scores_for_current_game"
        assert result["score_match_type"] == "none"
        assert result["score_lookup_key"] is None
        assert result["authoritative_game_id"] == "lb-galaga"

    @pytest.mark.asyncio
    async def test_current_game_context_stale_game_returns_fresh_false(self, mock_request, tmp_path):
        stale_time = (datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat()
        write_runtime_state(tmp_path, {
            "mode": "in_game",
            "game_id": "lb-stale",
            "launchbox_game_id": "lb-stale",
            "game_title": "Stale Game",
            "platform": "Arcade",
            "system_id": "Arcade",
            "frontend": "launchbox",
            "launched_at": stale_time,
            "last_updated": stale_time,
        })

        result = await get_current_game_context(mock_request)

        assert result["has_current_game"] is True
        assert result["fresh"] is False
        assert result["current_game"]["game_id"] == "lb-stale"
        assert result["top_score"] is None
        assert result["source"] == "none"
        assert result["fallback_reason"] == "runtime_state_stale"
        assert result["score_match_type"] == "none"
        assert result["score_lookup_key"] is None
        assert result["authoritative_game_id"] == "lb-stale"

    @pytest.mark.asyncio
    async def test_current_game_context_mame_rom_alias_matches_index_without_overriding_launchbox_id(self, mock_request, tmp_path):
        now = datetime.now(timezone.utc).isoformat()
        write_runtime_state(tmp_path, {
            "mode": "in_game",
            "game_id": "e384d6a9-5d03-4074-be52-e189359ef2cd",
            "launchbox_game_id": "e384d6a9-5d03-4074-be52-e189359ef2cd",
            "game_title": "1942",
            "platform": "Arcade MAME",
            "system_id": "Arcade MAME",
            "frontend": "launchbox",
            "game_rom": "1942",
            "rom_name": "1942",
            "last_updated": now,
        })
        write_high_scores_index(tmp_path, [{
            "game_id": "mame_1942",
            "game_title": "1942",
            "system": "MAME",
            "top_scores": [
                {"player": "CAP", "score": 40000, "timestamp": "2026-05-01T12:00:00Z"},
            ],
        }])

        result = await get_current_game_context(mock_request)

        assert result["has_current_game"] is True
        assert result["fresh"] is True
        assert result["current_game"]["game_id"] == "e384d6a9-5d03-4074-be52-e189359ef2cd"
        assert result["current_game"]["launchbox_game_id"] == "e384d6a9-5d03-4074-be52-e189359ef2cd"
        assert result["current_game"]["game_rom"] == "1942"
        assert result["current_game"]["rom_name"] == "1942"
        assert result["top_score"]["player"] == "CAP"
        assert result["top_score"]["score"] == 40000
        assert result["points_to_beat"] == 40001
        assert result["source"] == "local_high_scores_index"
        assert result["fallback_reason"] is None
        assert result["score_match_type"] == "mame_rom_alias"
        assert result["score_lookup_key"] == "mame_1942"
        assert result["authoritative_game_id"] == "e384d6a9-5d03-4074-be52-e189359ef2cd"

    @pytest.mark.asyncio
    async def test_current_game_context_launchbox_id_match_wins_over_mame_alias(self, mock_request, tmp_path):
        now = datetime.now(timezone.utc).isoformat()
        write_runtime_state(tmp_path, {
            "mode": "in_game",
            "game_id": "lb-1942",
            "launchbox_game_id": "lb-1942",
            "game_title": "1942",
            "platform": "Arcade MAME",
            "system_id": "Arcade MAME",
            "frontend": "launchbox",
            "game_rom": "1942",
            "rom_name": "1942",
            "last_updated": now,
        })
        write_high_scores_index(tmp_path, [
            {
                "game_id": "mame_1942",
                "game_title": "1942",
                "system": "MAME",
                "top_scores": [
                    {"player": "ROM", "score": 40000, "timestamp": "2026-05-01T12:00:00Z"},
                ],
            },
            {
                "game_id": "lb-1942",
                "game_title": "1942",
                "system": "MAME",
                "top_scores": [
                    {"player": "GUID", "score": 1234, "timestamp": "2026-05-01T13:00:00Z"},
                ],
            },
        ])

        result = await get_current_game_context(mock_request)

        assert result["current_game"]["game_id"] == "lb-1942"
        assert result["top_score"]["player"] == "GUID"
        assert result["top_score"]["score"] == 1234
        assert result["points_to_beat"] == 1235
        assert result["score_match_type"] == "launchbox_game_id"
        assert result["score_lookup_key"] == "lb-1942"
        assert result["authoritative_game_id"] == "lb-1942"

    @pytest.mark.asyncio
    async def test_current_game_context_launchbox_id_without_alias_match_does_not_title_fallback(self, mock_request, tmp_path):
        now = datetime.now(timezone.utc).isoformat()
        write_runtime_state(tmp_path, {
            "mode": "in_game",
            "game_id": "lb-1942",
            "launchbox_game_id": "lb-1942",
            "game_title": "1942",
            "platform": "Arcade MAME",
            "system_id": "Arcade MAME",
            "frontend": "launchbox",
            "game_rom": "not1942",
            "rom_name": "not1942",
            "last_updated": now,
        })
        write_scores_jsonl(tmp_path, [{
            "game_id": "wrong-game-id",
            "game_title": "1942",
            "game": "1942",
            "player": "TITLE",
            "score": 999999,
            "timestamp": "2026-05-01T12:00:00Z",
        }])

        result = await get_current_game_context(mock_request)

        assert result["has_current_game"] is True
        assert result["fresh"] is True
        assert result["current_game"]["game_id"] == "lb-1942"
        assert result["top_score"] is None
        assert result["points_to_beat"] is None
        assert result["source"] == "none"
        assert result["fallback_reason"] == "no_local_scores_for_current_game"
        assert result["score_match_type"] == "none"
        assert result["score_lookup_key"] is None
        assert result["authoritative_game_id"] == "lb-1942"

    @pytest.mark.asyncio
    async def test_current_game_context_non_mame_platform_does_not_use_mame_alias(self, mock_request, tmp_path):
        now = datetime.now(timezone.utc).isoformat()
        write_runtime_state(tmp_path, {
            "mode": "in_game",
            "game_id": "lb-non-mame-1942",
            "launchbox_game_id": "lb-non-mame-1942",
            "game_title": "1942",
            "platform": "Nintendo Wii U",
            "system_id": "Nintendo Wii U",
            "frontend": "launchbox",
            "game_rom": "1942",
            "rom_name": "1942",
            "last_updated": now,
        })
        write_high_scores_index(tmp_path, [{
            "game_id": "mame_1942",
            "game_title": "1942",
            "system": "MAME",
            "top_scores": [
                {"player": "ROM", "score": 40000, "timestamp": "2026-05-01T12:00:00Z"},
            ],
        }])

        result = await get_current_game_context(mock_request)

        assert result["has_current_game"] is True
        assert result["fresh"] is True
        assert result["current_game"]["game_id"] == "lb-non-mame-1942"
        assert result["top_score"] is None
        assert result["points_to_beat"] is None
        assert result["source"] == "none"
        assert result["fallback_reason"] == "no_local_scores_for_current_game"
        assert result["score_match_type"] == "none"
        assert result["score_lookup_key"] is None
        assert result["authoritative_game_id"] == "lb-non-mame-1942"

    @pytest.mark.asyncio
    async def test_current_game_context_title_fallback_does_not_override_launchbox_game_id(self, mock_request, tmp_path):
        now = datetime.now(timezone.utc).isoformat()
        write_runtime_state(tmp_path, {
            "mode": "in_game",
            "game_id": "lb-authoritative",
            "launchbox_game_id": "lb-authoritative",
            "game_title": "Pac-Man",
            "platform": "Arcade",
            "system_id": "Arcade",
            "frontend": "launchbox",
            "last_updated": now,
        })
        write_scores_jsonl(tmp_path, [{
            "game_id": "wrong-game-id",
            "game_title": "Pac-Man",
            "game": "Pac-Man",
            "player": "TITLE",
            "score": 999999,
            "timestamp": "2026-05-01T12:00:00Z",
        }])

        result = await get_current_game_context(mock_request)

        assert result["has_current_game"] is True
        assert result["fresh"] is True
        assert result["current_game"]["game_id"] == "lb-authoritative"
        assert result["current_game"]["launchbox_game_id"] == "lb-authoritative"
        assert result["top_score"] is None
        assert result["points_to_beat"] is None
        assert result["recent_scores"] == []
        assert result["source"] == "none"
        assert result["fallback_reason"] == "no_local_scores_for_current_game"
        assert result["score_match_type"] == "none"
        assert result["score_lookup_key"] is None
        assert result["authoritative_game_id"] == "lb-authoritative"


class TestHighscoresEndpoint:
    """Test GET /api/scores/highscores/{game_id}."""
    # Current ScoreKeeper highscores source is .aa/state/scorekeeper/scores.jsonl.
    # Legacy LaunchBox/Data/HighScores.json parsing is not covered here unless
    # product requirements restore it.

    @pytest.mark.asyncio
    async def test_get_highscores_success(self, mock_request, mock_score_rows, tmp_path):
        """Test successful highscores retrieval."""
        write_scores_jsonl(tmp_path, mock_score_rows)

        result = await get_game_highscores(mock_request, "game-123", limit=10)

        assert result["game_id"] == "game-123"
        assert result["game_title"] == "Pac-Man"
        assert len(result["scores"]) == 3
        assert result["scores"][0]["player"] == "Alice"
        assert result["scores"][0]["score"] == 50000
        assert result["scores"][0]["rank"] == 1
        assert result["total_count"] == 3

    @pytest.mark.asyncio
    async def test_get_highscores_limit(self, mock_request, mock_score_rows, tmp_path):
        """Test limit parameter restricts results."""
        write_scores_jsonl(tmp_path, mock_score_rows)

        result = await get_game_highscores(mock_request, "game-123", limit=2)

        assert len(result["scores"]) == 2
        assert result["total_count"] == 3  # Total still shows all scores

    @pytest.mark.asyncio
    async def test_get_highscores_file_not_found(self, mock_request, tmp_path):
        """Test graceful handling when scores.jsonl missing."""
        result = await get_game_highscores(mock_request, "game-999", limit=10)

        assert result["game_id"] == "game-999"
        assert result["game_title"] == "game-999"
        assert result["scores"] == []
        assert result["total_count"] == 0


class TestTopScoreEndpoint:
    """Test GET /api/local/scorekeeper/top-score."""

    @pytest.mark.asyncio
    async def test_get_top_score_uses_supabase_only_when_local_empty(self, mock_request, tmp_path):
        mock_request.headers = {"x-device-id": "cabinet-123"}
        mock_request.state = Mock()
        mock_request.state.device_id = "cabinet-123"
        mock_request.app.state.drive_root = tmp_path

        mock_query = MagicMock()
        mock_query.eq.return_value = mock_query
        mock_query.order.return_value = mock_query
        mock_query.limit.return_value = mock_query
        mock_query.execute.return_value = Mock(data=[{
            "player": "DAD",
            "score": 600000,
            "game_title": "Pac-Man",
            "achieved_at": "2026-03-15T12:34:56Z",
        }])

        mock_client = MagicMock()
        mock_client.table.return_value.select.return_value = mock_query
        mock_supabase = Mock()
        mock_supabase._get_client.return_value = mock_client
        mock_supabase.service_key = "service-key"

        with patch("backend.routers.scorekeeper.get_supabase_client", return_value=mock_supabase):
            result = await get_top_score(mock_request)

        assert result == {
            "score": 600000,
            "player": "DAD",
            "game": "Pac-Man",
            "date": "2026-03-15",
            "source": "supabase_fallback",
        }

    @pytest.mark.asyncio
    async def test_get_top_score_prefers_local_over_supabase(self, mock_request, tmp_path):
        mock_request.headers = {"x-device-id": "cabinet-123"}
        mock_request.state = Mock()
        mock_request.state.device_id = "cabinet-123"
        mock_request.app.state.drive_root = tmp_path

        scores_dir = tmp_path / ".aa" / "state" / "scorekeeper"
        scores_dir.mkdir(parents=True, exist_ok=True)
        (scores_dir / "scores.jsonl").write_text(
            json.dumps({"player": "LOCAL", "score": 700000, "game": "Galaga", "timestamp": "2026-03-16T10:00:00"}) + "\n",
            encoding="utf-8",
        )

        mock_query = MagicMock()
        mock_query.eq.return_value = mock_query
        mock_query.order.return_value = mock_query
        mock_query.limit.return_value = mock_query
        mock_query.execute.return_value = Mock(data=[{
            "player": "CLOUD",
            "score": 999999,
            "game_title": "Pac-Man",
            "achieved_at": "2026-03-15T12:34:56Z",
        }])

        mock_client = MagicMock()
        mock_client.table.return_value.select.return_value = mock_query
        mock_supabase = Mock()
        mock_supabase._get_client.return_value = mock_client
        mock_supabase.service_key = "service-key"

        with patch("backend.routers.scorekeeper.get_supabase_client", return_value=mock_supabase):
            result = await get_top_score(mock_request)

        assert result == {
            "score": 700000,
            "player": "LOCAL",
            "game": "Galaga",
            "date": "2026-03-16",
            "source": "local",
        }
        mock_client.table.assert_not_called()

    @pytest.mark.asyncio
    async def test_get_top_score_falls_back_to_local(self, mock_request, tmp_path):
        mock_request.headers = {"x-device-id": "cabinet-123"}
        mock_request.state = Mock()
        mock_request.state.device_id = "cabinet-123"
        mock_request.app.state.drive_root = tmp_path

        scores_dir = tmp_path / ".aa" / "state" / "scorekeeper"
        scores_dir.mkdir(parents=True, exist_ok=True)
        scores_file = scores_dir / "scores.jsonl"
        scores_file.write_text(
            "\n".join([
                json.dumps({"player": "MOM", "score": 125000, "game": "Galaga", "timestamp": "2026-03-14T10:00:00"}),
                json.dumps({"player": "DAD", "score": 600000, "game": "Pac-Man", "timestamp": "2026-03-15T11:00:00"}),
            ]) + "\n",
            encoding="utf-8",
        )

        with patch("backend.routers.scorekeeper.get_supabase_client", side_effect=RuntimeError("offline")):
            result = await get_top_score(mock_request)

        assert result == {
            "score": 600000,
            "player": "DAD",
            "game": "Pac-Man",
            "date": "2026-03-15",
            "source": "local",
        }

    @pytest.mark.asyncio
    async def test_get_highscores_invalid_json(self, mock_request, tmp_path):
        """Test malformed JSONL rows are skipped."""
        write_scores_jsonl(
            tmp_path,
            [{
                "game_id": "game-123",
                "game_title": "Pac-Man",
                "game": "Pac-Man",
                "player": "Alice",
                "score": 50000,
                "timestamp": "2025-10-01T12:00:00",
            }],
            extra_lines=["{ invalid json }"],
        )

        result = await get_game_highscores(mock_request, "game-123", limit=10)

        assert result["game_id"] == "game-123"
        assert result["game_title"] == "Pac-Man"
        assert len(result["scores"]) == 1
        assert result["scores"][0]["player"] == "Alice"

    @pytest.mark.asyncio
    async def test_get_highscores_game_not_found(self, mock_request, mock_score_rows, tmp_path):
        """Test game ID not in scores.jsonl."""
        write_scores_jsonl(tmp_path, mock_score_rows)

        result = await get_game_highscores(mock_request, "game-999", limit=10)

        assert result["game_id"] == "game-999"
        assert result["game_title"] == "game-999"
        assert result["scores"] == []
        assert result["total_count"] == 0


# ==================== Auto-Submit Endpoint Tests ====================

class TestAutoSubmitEndpoint:
    """Test POST /api/scores/autosubmit."""

    @pytest.mark.asyncio
    async def test_autosubmit_success(self, mock_request, temp_scores_dir):
        """Test successful score auto-submission."""
        submit_data = GameAutoSubmit(
            game_id="game-123",
            game_title="Pac-Man",
            player="Alice",
            score=75000,
            session_id="session-abc",
            tournament_id=None
        )

        result = await game_autosubmit(mock_request, submit_data)

        assert result["status"] == "submitted"
        assert result["game_id"] == "game-123"
        assert result["player"] == "Alice"
        assert result["score"] == 75000
        assert result["leaderboard_rank"] == 1  # First score
        assert "timestamp" in result

        # Verify JSONL entry created
        scores_file = temp_scores_dir / "scores.jsonl"
        assert scores_file.exists()
        with open(scores_file, 'r') as f:
            entry = json.loads(f.readline())
            assert entry["game_id"] == "game-123"
            assert entry["player"] == "Alice"
            assert entry["source"] == "game_autosubmit"

    @pytest.mark.asyncio
    async def test_autosubmit_uses_contract_and_keyword_supabase_mirror(self, mock_request, temp_scores_dir, monkeypatch):
        mock_request.app.state.backup_on_write = True
        write_scores_jsonl(
            mock_request.app.state.drive_root,
            [{
                "timestamp": "2026-01-01T00:00:00",
                "game_id": "game-old",
                "game": "Old Game",
                "player": "AAA",
                "score": 100,
                "source": "manual",
            }],
        )
        mirror_calls = []
        monkeypatch.setattr("backend.routers.scorekeeper._broadcast_score_update", lambda *args, **kwargs: None)

        def fake_insert_score(*args, **kwargs):
            mirror_calls.append({"args": args, "kwargs": kwargs})
            return True

        monkeypatch.setattr("backend.routers.scorekeeper.sb_insert_score", fake_insert_score)

        submit_data = GameAutoSubmit(
            game_id="game-123",
            game_title="Pac-Man",
            player="Alice",
            score=75000,
            session_id="session-abc",
            tournament_id="tourney-1",
        )

        result = await game_autosubmit(mock_request, submit_data)

        assert result["status"] == "submitted"
        assert result["backup_path"]
        assert Path(result["backup_path"]).exists()
        assert result["file_backup_path"]
        assert Path(result["file_backup_path"]).exists()

        rows = [
            json.loads(line)
            for line in (temp_scores_dir / "scores.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        assert rows[-1]["source"] == "game_autosubmit"
        assert rows[-1]["session_id"] == "session-abc"

        assert len(mirror_calls) == 1
        assert mirror_calls[0]["args"] == ()
        assert mirror_calls[0]["kwargs"]["device_id"] == "cabinet-test"
        assert mirror_calls[0]["kwargs"]["game_id"] == "game-123"
        assert mirror_calls[0]["kwargs"]["player"] == "Alice"
        assert mirror_calls[0]["kwargs"]["score"] == 75000
        assert mirror_calls[0]["kwargs"]["game_title"] == "Pac-Man"
        assert mirror_calls[0]["kwargs"]["source"] == "game_autosubmit"
        assert mirror_calls[0]["kwargs"]["metadata"] == {
            "frontend_source": "scorekeeper",
            "session_id": "session-abc",
            "tournament_id": "tourney-1",
        }

        log_file = mock_request.app.state.drive_root / ".aa" / "logs" / "scorekeeper_changes.jsonl"
        changes = [json.loads(line) for line in log_file.read_text(encoding="utf-8").splitlines()]
        assert changes[-1]["action"] == "game_autosubmit"
        assert changes[-1]["backup_path"] == result["backup_path"]
        assert changes[-1]["details"]["source"] == "game_autosubmit"
        assert changes[-1]["details"]["file_backup_path"] == result["file_backup_path"]

        duplicate = await game_autosubmit(mock_request, submit_data)
        assert duplicate["status"] == "duplicate_ignored"
        rows_after_duplicate = [
            json.loads(line)
            for line in (temp_scores_dir / "scores.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        assert len(rows_after_duplicate) == len(rows)

    @pytest.mark.asyncio
    async def test_autosubmit_leaderboard_rank(self, mock_request, temp_scores_dir):
        """Test leaderboard rank calculation with multiple scores."""
        # Submit first score
        submit1 = GameAutoSubmit(
            game_id="game-123",
            game_title="Pac-Man",
            player="Alice",
            score=50000
        )

        result1 = await game_autosubmit(mock_request, submit1)
        assert result1["leaderboard_rank"] == 1

        # Submit higher score
        submit2 = GameAutoSubmit(
            game_id="game-123",
            game_title="Pac-Man",
            player="Bob",
            score=75000
        )
        result2 = await game_autosubmit(mock_request, submit2)
        assert result2["leaderboard_rank"] == 1  # Bob is now #1

    @pytest.mark.asyncio
    async def test_autosubmit_tournament_detection(self, mock_request, temp_scores_dir):
        """Test tournament score detection (manual match update still required)."""
        submit_data = GameAutoSubmit(
            game_id="game-123",
            game_title="Pac-Man",
            player="Alice",
            score=75000,
            tournament_id="tournament-abc"
        )

        with patch('backend.routers.scorekeeper.get_tournament_config') as mock_config:
            # Mock tournament config with no active tournament
            mock_config_instance = Mock()
            mock_config_instance.resume_tournament = AsyncMock(return_value=None)
            mock_config.return_value = mock_config_instance

            result = await game_autosubmit(mock_request, submit_data)

            assert result["tournament_match_updated"] is False
            # Score still logged even if tournament update fails
            assert result["status"] == "submitted"


# ==================== Performance & Edge Cases ====================

class TestPerformanceAndEdgeCases:
    """Test timeout handling, large files, concurrent requests."""

    @pytest.mark.asyncio
    async def test_large_highscores_file(self, mock_request, tmp_path):
        """Test performance with a large scores.jsonl file."""
        rows = [
            {
                "game_id": f"game-{i}",
                "game_title": f"Game {i}",
                "game": f"Game {i}",
                "player": f"Player{j}",
                "score": j * 1000,
                "timestamp": f"2025-10-{j:02d}T12:00:00",
            }
            for i in range(1000)
            for j in range(1, 11)
        ]
        write_scores_jsonl(tmp_path, rows)

        import time
        start = time.time()
        result = await get_game_highscores(mock_request, "game-500", limit=10)
        duration = time.time() - start

        # Should complete quickly even with large file
        assert duration < 1.0, f"Took {duration}s, expected <1s"
        assert result["game_id"] == "game-500"
        assert len(result["scores"]) == 10

    @pytest.mark.asyncio
    async def test_concurrent_autosubmits(self, mock_request, temp_scores_dir):
        """Test concurrent score submissions don't corrupt JSONL."""
        async def submit_score(player, score):
            submit_data = GameAutoSubmit(
                game_id="game-123",
                game_title="Pac-Man",
                player=player,
                score=score
            )
            return await game_autosubmit(mock_request, submit_data)

        # Submit 10 scores concurrently
        tasks = [submit_score(f"Player{i}", i * 1000) for i in range(10)]
        results = await asyncio.gather(*tasks)

        assert len(results) == 10
        assert all(r["status"] == "submitted" for r in results)

        # Verify all entries written correctly
        scores_file = temp_scores_dir / "scores.jsonl"
        with open(scores_file, 'r') as f:
            lines = f.readlines()
            assert len(lines) == 10
            # Verify each line is valid JSON
            for line in lines:
                entry = json.loads(line.strip())
                assert "game_id" in entry
                assert "player" in entry
                assert "score" in entry


# ==================== Integration Tests ====================

class TestEndToEndIntegration:
    """End-to-end workflow tests."""

    @pytest.mark.asyncio
    async def test_game_end_to_leaderboard_flow(self, mock_request, tmp_path):
        """Test complete flow: game ends -> auto-submit -> appears in leaderboard."""
        # Create scores directory
        scores_dir = tmp_path / ".aa" / "state" / "scorekeeper"
        scores_dir.mkdir(parents=True, exist_ok=True)

        # Step 1: Auto-submit new high score
        submit_data = GameAutoSubmit(
            game_id="game-123",
            game_title="Pac-Man",
            player="Zoe",
            score=100000  # Highest score
        )

        submit_result = await game_autosubmit(mock_request, submit_data)
        assert submit_result["status"] == "submitted"
        assert submit_result["leaderboard_rank"] == 1

        # Step 2: Retrieve updated leaderboard from scores.jsonl
        scores_file = scores_dir / "scores.jsonl"
        assert scores_file.exists()

        # Verify Zoe's score is recorded
        with open(scores_file, 'r') as f:
            scores = [json.loads(line) for line in f if line.strip()]
            zoe_score = next((s for s in scores if s["player"] == "Zoe"), None)
            assert zoe_score is not None
            assert zoe_score["score"] == 100000


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--cov=backend/routers/scorekeeper", "--cov=backend/services/scorekeeper/models"])
