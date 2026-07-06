"""SAM-owned active arcade session and tournament winner evidence.

This module is the bridge between LoRa's launch truth and ScoreKeeper Sam's
tournament truth. It deliberately keeps the model out of the decision path:
local launch state, MAME score evidence, and local tournament JSON decide what
Sam can say or write.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import structlog

from backend.services.sam_player_context import SamPlayerContextService
from backend.services.sam_tournament_history import (
    advance_winner_record,
    append_tournament_event,
    apply_match_result_records,
    ensure_match_records,
    normalize_player_record,
    refresh_champion_record,
)
from backend.services.scorekeeper.score_write_contract import create_scorekeeper_snapshot


logger = structlog.get_logger(__name__)

PENDING_CANDIDATE_STATUSES = {"pending"}
TERMINAL_CANDIDATE_STATUSES = {"applied", "rejected", "superseded"}
MAME_MATCH_STATE_SUPPORTED_ROMS = {"sf2", "mk"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def compact_text(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())


def normalized_title(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def parse_timestamp(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        text = str(value).replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except Exception:
        return None


class ActiveArcadeSessionService:
    """Owns current LoRa/SAM arcade session truth and winner candidates."""

    def __init__(self, drive_root: Path):
        self.drive_root = Path(drive_root)
        self.state_dir = self.drive_root / ".aa" / "state" / "scorekeeper"
        self.session_file = self.state_dir / "active_arcade_session.json"
        self.events_file = self.state_dir / "active_arcade_events.jsonl"
        self.pending_candidates_file = self.state_dir / "pending_winner_candidates.jsonl"
        self.current_match_file = self.state_dir / "current_match.json"
        self.match_results_file = self.state_dir / "match_results.json"
        self.match_state_file = self.state_dir / "mame_match_state.json"
        self.tournaments_dir = self.state_dir / "tournaments"

    # ------------------------------------------------------------------
    # Public session lifecycle
    # ------------------------------------------------------------------

    def get_active_session(self) -> Dict[str, Any]:
        session = self._read_json(self.session_file)
        return {
            "exists": isinstance(session, dict),
            "active_arcade_session": session if isinstance(session, dict) else None,
            "pending_winner_candidates": self.list_pending_candidates(limit=5)["items"],
        }

    def start_launch(
        self,
        *,
        game_id: Optional[str],
        game_title: str,
        platform: Optional[str],
        emulator: Optional[str] = None,
        rom_name: Optional[str] = None,
        source: str = "launchbox",
        player: Optional[str] = None,
        roster: Optional[List[Dict[str, Any]]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Record the active LoRa/SAM arcade session and baseline evidence."""
        actor = SamPlayerContextService(self.drive_root).get_active_context()
        session_id = str(uuid.uuid4())
        baseline = self._capture_mame_score_snapshot(rom_name)
        binding = self._bind_current_tournament(
            game_id=game_id,
            game_title=game_title,
            platform=platform,
            emulator=emulator,
            rom_name=rom_name,
            session_id=session_id,
        )

        session = {
            "schema_version": 1,
            "session_id": session_id,
            "status": "in_game",
            "source": source or "launchbox",
            "game_id": game_id,
            "game_title": game_title,
            "platform": platform,
            "emulator": emulator,
            "rom_name": rom_name,
            "player": player,
            "active_actor": actor,
            "roster": roster or [],
            "started_at": utc_now(),
            "ended_at": None,
            "baseline": baseline,
            "baseline_status": baseline.get("status"),
            "tournament_binding": binding,
            "winner_candidate": None,
            "auto_reported": False,
            "metadata": metadata or {},
        }
        self._write_json_atomic(self.session_file, session)
        self._append_event("launch_started", session=session)
        if binding.get("status") == "bound":
            self._write_current_match_compat(binding, session)
        return {
            "active_arcade_session": session,
            "tournament_binding": binding,
            "baseline_status": baseline.get("status"),
        }

    def finish_launch(
        self,
        *,
        game_id: Optional[str],
        duration_seconds: Optional[int] = None,
        score: Optional[int] = None,
        source: str = "launchbox",
        metadata: Optional[Dict[str, Any]] = None,
        auto_apply: bool = False,
    ) -> Dict[str, Any]:
        """Close the active arcade session and evaluate tournament evidence."""
        session = self._read_json(self.session_file)
        if not isinstance(session, dict):
            return {
                "active_arcade_session": None,
                "winner_candidate": None,
                "auto_reported": False,
                "reason": "no_active_arcade_session",
            }
        if game_id and session.get("game_id") and str(session.get("game_id")) != str(game_id):
            return {
                "active_arcade_session": session,
                "winner_candidate": None,
                "auto_reported": False,
                "reason": "active_session_game_mismatch",
            }

        final_snapshot = self._sync_and_capture_mame_scores(session.get("rom_name"))
        candidate = self._build_winner_candidate(session, final_snapshot)
        auto_report = None
        if candidate and candidate.get("confidence") == "high" and auto_apply:
            try:
                auto_report = self.apply_winner_candidate(
                    candidate,
                    source="sam_auto_tournament",
                    auto_candidate=True,
                )
                candidate["status"] = "applied" if auto_report.get("status") == "applied" else "pending"
            except Exception as exc:
                candidate["status"] = "pending"
                candidate["confidence"] = "low"
                candidate["auto_apply_error"] = str(exc)
                candidate["reason"] = "auto_apply_failed_needs_review"
                self.queue_winner_candidate(candidate)
        elif candidate:
            candidate = self.queue_winner_candidate(candidate)

        session = {
            **session,
            "status": "complete",
            "ended_at": utc_now(),
            "duration_seconds": duration_seconds,
            "reported_score": score,
            "final_snapshot": final_snapshot,
            "winner_candidate": candidate,
            "auto_reported": bool(auto_report and auto_report.get("status") == "applied"),
            "finish_source": source,
            "finish_metadata": metadata or {},
        }
        self._write_json_atomic(self.session_file, session)
        self._append_event("launch_finished", session=session, extra={"winner_candidate": candidate})
        return {
            "active_arcade_session": session,
            "tournament_binding": session.get("tournament_binding"),
            "baseline_status": session.get("baseline_status"),
            "winner_candidate": candidate,
            "auto_reported": bool(auto_report and auto_report.get("status") == "applied"),
            "auto_report": auto_report,
        }

    # ------------------------------------------------------------------
    # Pending winner candidate review
    # ------------------------------------------------------------------

    def list_pending_candidates(self, limit: int = 20) -> Dict[str, Any]:
        latest: Dict[str, Dict[str, Any]] = {}
        for row in self._read_jsonl(self.pending_candidates_file):
            candidate_id = str(row.get("candidate_id") or "")
            if candidate_id:
                latest[candidate_id] = row
        items = [
            item for item in latest.values()
            if item.get("status") in PENDING_CANDIDATE_STATUSES
        ]
        items.sort(key=lambda item: str(item.get("created_at") or item.get("updated_at") or ""), reverse=True)
        return {"count": len(items[:limit]), "items": items[:limit]}

    def queue_winner_candidate(self, candidate: Dict[str, Any]) -> Dict[str, Any]:
        candidate = {
            **candidate,
            "candidate_id": candidate.get("candidate_id") or str(uuid.uuid4()),
            "status": "pending",
            "created_at": candidate.get("created_at") or utc_now(),
            "updated_at": utc_now(),
        }
        self._append_jsonl(self.pending_candidates_file, candidate)
        self._append_event("winner_candidate_queued", extra={"candidate": candidate})
        return candidate

    def apply_pending_candidate(self, candidate_id: str, *, actor: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        candidate = self._load_pending_candidate(candidate_id)
        result = self.apply_winner_candidate(candidate, source="scorekeeper_review", actor=actor)
        self._append_candidate_status(candidate, "applied", {"apply_result": result})
        return result

    def reject_pending_candidate(
        self,
        candidate_id: str,
        *,
        actor: Optional[Dict[str, Any]] = None,
        reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        candidate = self._load_pending_candidate(candidate_id)
        status_row = self._append_candidate_status(
            candidate,
            "rejected",
            {"reason": reason or "operator_rejected", "actor": actor},
        )
        self._append_event("winner_candidate_rejected", extra={"candidate": status_row})
        return {"status": "rejected", "candidate": status_row}

    def apply_winner_candidate(
        self,
        candidate: Dict[str, Any],
        *,
        source: str,
        actor: Optional[Dict[str, Any]] = None,
        auto_candidate: bool = False,
    ) -> Dict[str, Any]:
        """Apply a candidate to the local tournament file with bracket advance."""
        binding = candidate.get("tournament_binding") or {}
        tournament_id = binding.get("tournament_id") or candidate.get("tournament_id")
        match_index = binding.get("match_index")
        winner = candidate.get("winner_player")
        if tournament_id is None or match_index is None or not winner:
            raise ValueError("Winner candidate is missing tournament_id, match_index, or winner_player.")

        tournament_file = self.tournaments_dir / f"{tournament_id}.json"
        tournament = self._read_json(tournament_file)
        if not isinstance(tournament, dict):
            raise FileNotFoundError(f"Tournament not found: {tournament_id}")

        ensure_match_records(tournament)
        matches = tournament.get("matches") if isinstance(tournament.get("matches"), list) else []
        if int(match_index) < 0 or int(match_index) >= len(matches):
            raise ValueError(f"Invalid match_index: {match_index}")

        match = matches[int(match_index)]
        if winner not in [match.get("player1"), match.get("player2")]:
            raise ValueError("Winner candidate does not match either player in the saved match.")
        if match.get("winner") and match.get("winner") != winner:
            raise ValueError("Saved match already has a different winner.")

        snapshot_path = create_scorekeeper_snapshot(self.drive_root, reason="winner_candidate")
        was_completed = self._status_bucket(tournament.get("status")) == "completed"
        match["winner"] = winner
        match["status"] = "completed"
        winner_record = apply_match_result_records(
            tournament,
            match,
            winner_name=winner,
            actor=actor or candidate.get("actor"),
            source=source,
            score_text=candidate.get("score_text"),
        )
        self._advance_match_winner(tournament, match, int(match_index), winner, winner_record)
        self._refresh_progress(tournament)
        refresh_champion_record(tournament)
        champion_declared = self._status_bucket(tournament.get("status")) == "completed" and not was_completed

        self._write_json_atomic(tournament_file, tournament)
        event_type = "match_auto_reported" if auto_candidate else "winner_candidate_applied"
        append_tournament_event(
            self.drive_root,
            event_type,
            tournament,
            actor=actor or candidate.get("actor"),
            source=source,
            match=match,
            extra={
                "candidate_id": candidate.get("candidate_id"),
                "confidence": candidate.get("confidence"),
                "evidence": candidate.get("evidence"),
                "snapshot_path": str(snapshot_path),
            },
        )
        if champion_declared:
            append_tournament_event(
                self.drive_root,
                "champion_declared",
                tournament,
                actor=actor or candidate.get("actor"),
                source=source,
                match=match,
            )

        self._append_event(event_type, extra={"candidate": candidate, "tournament_id": tournament_id})
        return {
            "status": "applied",
            "candidate_id": candidate.get("candidate_id"),
            "tournament": tournament,
            "match": match,
            "backup_path": str(snapshot_path),
        }

    # ------------------------------------------------------------------
    # Evidence and binding
    # ------------------------------------------------------------------

    def _bind_current_tournament(
        self,
        *,
        game_id: Optional[str],
        game_title: str,
        platform: Optional[str],
        emulator: Optional[str],
        rom_name: Optional[str],
        session_id: str,
    ) -> Dict[str, Any]:
        if not self._is_mame_arcade(platform, emulator):
            return {"status": "not_bound", "reason": "not_mame_arcade"}

        candidates = []
        for path in sorted(self.tournaments_dir.glob("*.json")) if self.tournaments_dir.exists() else []:
            tournament = self._read_json(path)
            if not isinstance(tournament, dict) or self._status_bucket(tournament.get("status")) != "active":
                continue
            match = self._current_match(tournament)
            if not match:
                continue
            if self._tournament_game_matches(tournament.get("game"), game_title, rom_name):
                candidates.append((tournament, match))

        if not candidates:
            return {"status": "not_bound", "reason": "no_matching_active_tournament"}
        if len(candidates) > 1:
            return {"status": "not_bound", "reason": "multiple_matching_tournaments"}

        tournament, match = candidates[0]
        return {
            "status": "bound",
            "session_id": session_id,
            "tournament_id": tournament.get("id"),
            "tournament_name": tournament.get("name"),
            "game": tournament.get("game"),
            "game_id": game_id,
            "match_index": match.get("match_index"),
            "round": match.get("round"),
            "player1": match.get("player1"),
            "player2": match.get("player2"),
            "player1_record": match.get("player1_record"),
            "player2_record": match.get("player2_record"),
            "match_id": f"{tournament.get('id')}:{match.get('match_index')}",
        }

    def _capture_mame_score_snapshot(self, rom_name: Optional[str]) -> Dict[str, Any]:
        if not rom_name:
            return {"status": "no_rom", "rom_name": None, "entries": [], "captured_at": utc_now()}
        try:
            from backend.services.hiscore_watcher import get_watcher

            watcher = get_watcher(str(self.drive_root))
            entries = watcher.get_game_scores(str(rom_name))
            return {
                "status": "captured" if entries else "no_scores",
                "rom_name": rom_name,
                "captured_at": utc_now(),
                "entries": [self._normalize_score_entry(entry) for entry in entries],
            }
        except Exception as exc:
            return {
                "status": "unavailable",
                "rom_name": rom_name,
                "captured_at": utc_now(),
                "entries": [],
                "error": str(exc),
            }

    def _sync_and_capture_mame_scores(self, rom_name: Optional[str]) -> Dict[str, Any]:
        try:
            from backend.services.hiscore_watcher import get_watcher

            watcher = get_watcher(str(self.drive_root))
            try:
                watcher.sync_all()
            except Exception as exc:
                logger.warning(
                    "sam_mame_score_sync_failed",
                    rom_name=rom_name,
                    error=str(exc),
                )
        except Exception as exc:
            logger.warning(
                "sam_mame_watcher_unavailable",
                rom_name=rom_name,
                error=str(exc),
            )
        return self._capture_mame_score_snapshot(rom_name)

    def _build_winner_candidate(self, session: Dict[str, Any], final_snapshot: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        binding = session.get("tournament_binding") if isinstance(session.get("tournament_binding"), dict) else {}
        if binding.get("status") != "bound":
            return None

        plugin_candidate = self._candidate_from_plugin_result(session, binding)
        if plugin_candidate:
            return plugin_candidate

        score_candidate = self._candidate_from_score_delta(session, binding, final_snapshot)
        if score_candidate:
            return score_candidate

        return {
            "candidate_id": str(uuid.uuid4()),
            "status": "pending",
            "confidence": "low",
            "reason": "no_unambiguous_winner_evidence",
            "session_id": session.get("session_id"),
            "tournament_binding": binding,
            "tournament_id": binding.get("tournament_id"),
            "match_index": binding.get("match_index"),
            "game_title": session.get("game_title"),
            "rom_name": session.get("rom_name"),
            "evidence": {
                "baseline": session.get("baseline"),
                "final_snapshot": final_snapshot,
            },
            "actor": session.get("active_actor"),
        }

    def _candidate_from_plugin_result(self, session: Dict[str, Any], binding: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        result = self._read_json(self.match_state_file)
        result_source = "mame_match_state"
        if not isinstance(result, dict):
            result = self._read_json(self.match_results_file)
            result_source = "match_results"
        if not isinstance(result, dict):
            return None
        result_time = parse_timestamp(result.get("timestamp") or result.get("reported_at"))
        started_at = parse_timestamp(session.get("started_at"))
        if result_source == "mame_match_state" and not result_time:
            logger.warning(
                "mame_match_state_missing_timestamp",
                file=str(self.match_state_file),
            )
            return None
        if result_time and started_at and result_time < started_at:
            return None
        if result_source == "mame_match_state":
            state_rom = compact_text(result.get("rom") or result.get("rom_name"))
            session_rom = compact_text(session.get("rom_name"))
            if state_rom not in MAME_MATCH_STATE_SUPPORTED_ROMS:
                logger.info(
                    "mame_match_state_rom_ignored",
                    rom=state_rom,
                    supported=sorted(MAME_MATCH_STATE_SUPPORTED_ROMS),
                )
                return None
            if session_rom and state_rom and state_rom != session_rom:
                return None
        if result.get("tournament_id") and str(result.get("tournament_id")) != str(binding.get("tournament_id")):
            return None
        if result.get("match_id") and str(result.get("match_id")) not in {
            str(binding.get("match_id")),
            f"{binding.get('tournament_id')}:{binding.get('match_index')}",
            str(binding.get("match_index")),
        }:
            return None
        winner = result.get("winner_player") or result.get("winner_name") or result.get("winner")
        winner_side = result.get("winner_side") or result.get("winner")
        winner_token = compact_text(winner_side or winner)
        if winner_token in {"p1", "player1", "1"}:
            winner = binding.get("player1")
        elif winner_token in {"p2", "player2", "2"}:
            winner = binding.get("player2")
        if winner not in {binding.get("player1"), binding.get("player2")}:
            return None
        loser = binding.get("player2") if winner == binding.get("player1") else binding.get("player1")
        reason = "mame_match_state_candidate" if result_source == "mame_match_state" else "mame_tournament_plugin_result"
        return {
            "candidate_id": str(uuid.uuid4()),
            "status": "candidate",
            "confidence": result.get("confidence") or "high",
            "reason": reason,
            "winner_player": winner,
            "loser_player": loser,
            "session_id": session.get("session_id"),
            "tournament_binding": binding,
            "tournament_id": binding.get("tournament_id"),
            "match_index": binding.get("match_index"),
            "game_title": session.get("game_title"),
            "rom_name": session.get("rom_name"),
            "score_text": result.get("score_text"),
            "memory_map_version": result.get("memory_map_version"),
            "evidence": {
                result_source: result,
                "confirmation_required": True,
            },
            "actor": session.get("active_actor"),
            "created_at": utc_now(),
        }

    def _candidate_from_score_delta(
        self,
        session: Dict[str, Any],
        binding: Dict[str, Any],
        final_snapshot: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        baseline = session.get("baseline") if isinstance(session.get("baseline"), dict) else {}
        player_deltas = []
        for player_name, record in [
            (binding.get("player1"), binding.get("player1_record")),
            (binding.get("player2"), binding.get("player2_record")),
        ]:
            identifiers = self._player_identifiers(player_name, record)
            before = self._best_score_for_identifiers(baseline.get("entries") or [], identifiers)
            after = self._best_score_for_identifiers(final_snapshot.get("entries") or [], identifiers)
            if after is not None and (before is None or after > before):
                player_deltas.append({
                    "player": player_name,
                    "before": before,
                    "after": after,
                    "delta": after - (before or 0),
                    "identifiers": sorted(identifiers),
                })

        if len(player_deltas) != 1:
            return None
        winner = player_deltas[0]["player"]
        loser = binding.get("player2") if winner == binding.get("player1") else binding.get("player1")
        return {
            "candidate_id": str(uuid.uuid4()),
            "status": "candidate",
            "confidence": "high",
            "reason": "mame_score_delta",
            "winner_player": winner,
            "loser_player": loser,
            "session_id": session.get("session_id"),
            "tournament_binding": binding,
            "tournament_id": binding.get("tournament_id"),
            "match_index": binding.get("match_index"),
            "game_title": session.get("game_title"),
            "rom_name": session.get("rom_name"),
            "score_text": f"{winner} score +{player_deltas[0]['delta']}",
            "evidence": {
                "baseline": baseline,
                "final_snapshot": final_snapshot,
                "player_deltas": player_deltas,
            },
            "actor": session.get("active_actor"),
            "created_at": utc_now(),
        }

    # ------------------------------------------------------------------
    # Tournament helpers
    # ------------------------------------------------------------------

    def _current_match(self, tournament: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        ensure_match_records(tournament)
        matches = tournament.get("matches") if isinstance(tournament.get("matches"), list) else []
        current_index = tournament.get("current_match")
        if current_index is not None:
            for match in matches:
                if match.get("match_index") == current_index and not match.get("winner"):
                    return match
        for match in matches:
            if (
                not match.get("winner")
                and match.get("player1") not in {None, "TBD"}
                and match.get("player2") not in {None, "TBD"}
            ):
                return match
        return None

    def _advance_match_winner(
        self,
        tournament: Dict[str, Any],
        match: Dict[str, Any],
        match_index: int,
        winner: str,
        winner_record: Dict[str, Any],
    ) -> None:
        current_round = int(match.get("round") or 1)
        final_round = max(
            (int(item.get("round") or 1) for item in tournament.get("matches", []) if isinstance(item, dict)),
            default=1,
        )
        if current_round >= final_round:
            return

        round_matches = [
            item for item in tournament.get("matches", [])
            if isinstance(item, dict) and int(item.get("round") or 1) == current_round
        ]
        round_matches.sort(key=lambda item: int(item.get("match_index") or 0))
        local_position = next(
            (
                index for index, item in enumerate(round_matches)
                if int(item.get("match_index") if item.get("match_index") is not None else -1) == match_index
            ),
            None,
        )
        if local_position is None:
            return
        next_round = current_round + 1
        next_position = local_position // 2
        slot = "player1" if local_position % 2 == 0 else "player2"
        next_round_matches = [
            item for item in tournament.get("matches", [])
            if isinstance(item, dict) and int(item.get("round") or 1) == next_round
        ]
        next_round_matches.sort(key=lambda item: int(item.get("match_index") or 0))
        if next_position >= len(next_round_matches):
            return
        next_match = next_round_matches[next_position]
        next_match[slot] = winner
        advance_winner_record(next_match, slot, winner_record)
        if next_match.get("player1") != "TBD" and next_match.get("player2") != "TBD":
            next_match["status"] = "pending"

    def _refresh_progress(self, tournament: Dict[str, Any]) -> None:
        matches = [match for match in tournament.get("matches", []) if isinstance(match, dict)]
        if not matches:
            tournament["status"] = tournament.get("status") or "active"
            tournament["current_match"] = None
            return

        final_round = max(int(match.get("round") or 1) for match in matches)
        final_matches = [match for match in matches if int(match.get("round") or 1) == final_round]
        final_match = sorted(final_matches, key=lambda match: int(match.get("match_index") or 0))[-1] if final_matches else None
        if final_match and final_match.get("winner"):
            tournament["status"] = "completed"
            tournament["winner"] = final_match["winner"]
            tournament["champion"] = final_match["winner"]
            tournament["current_round"] = final_round
            tournament["current_match"] = None
            return

        tournament["status"] = "active"
        tournament.pop("winner", None)
        tournament.pop("champion", None)
        for round_number in sorted({int(match.get("round") or 1) for match in matches}):
            round_matches = sorted(
                [match for match in matches if int(match.get("round") or 1) == round_number],
                key=lambda match: int(match.get("match_index") or 0),
            )
            for match in round_matches:
                if not match.get("winner") and match.get("player1") != "TBD" and match.get("player2") != "TBD":
                    tournament["current_round"] = round_number
                    tournament["current_match"] = match.get("match_index")
                    return
        tournament["current_match"] = None

    # ------------------------------------------------------------------
    # Small data helpers
    # ------------------------------------------------------------------

    def _write_current_match_compat(self, binding: Dict[str, Any], session: Dict[str, Any]) -> None:
        payload = {
            "p1_name": binding.get("player1"),
            "p2_name": binding.get("player2"),
            "tournament_id": binding.get("tournament_id"),
            "match_id": binding.get("match_id"),
            "match_index": binding.get("match_index"),
            "game": binding.get("game"),
            "session_id": session.get("session_id"),
            "started_at": session.get("started_at"),
            "status": "active",
            "source": "active_arcade_session",
        }
        self._write_json_atomic(self.current_match_file, payload)

    def _normalize_score_entry(self, entry: Any) -> Dict[str, Any]:
        entry = entry if isinstance(entry, dict) else {}
        score = entry.get("score", 0)
        try:
            score = int(score)
        except Exception:
            score = 0
        return {
            "name": entry.get("name") or entry.get("player") or entry.get("initials") or "???",
            "player": entry.get("player") or entry.get("name") or entry.get("initials") or "???",
            "initials": entry.get("initials") or entry.get("name") or entry.get("player") or "???",
            "score": score,
            "rank": entry.get("rank"),
            "source": entry.get("source"),
            "timestamp": entry.get("timestamp"),
        }

    def _player_identifiers(self, player_name: Any, record: Any) -> set[str]:
        identifiers = {compact_text(player_name)}
        if isinstance(record, dict):
            normalized = normalize_player_record(record, fallback_name=str(player_name or ""))
            identifiers.add(compact_text(normalized.get("displayName")))
            identifiers.add(compact_text(normalized.get("initials")))
            identifiers.add(compact_text(normalized.get("userId")))
        return {item for item in identifiers if item and item not in {"tbd", "none"}}

    def _best_score_for_identifiers(self, entries: List[Dict[str, Any]], identifiers: set[str]) -> Optional[int]:
        best: Optional[int] = None
        for entry in entries:
            names = {
                compact_text(entry.get("name")),
                compact_text(entry.get("player")),
                compact_text(entry.get("initials")),
            }
            if not identifiers.intersection(names):
                continue
            score = entry.get("score")
            try:
                score_int = int(score)
            except Exception:
                continue
            best = score_int if best is None else max(best, score_int)
        return best

    def _tournament_game_matches(self, tournament_game: Any, game_title: Any, rom_name: Any) -> bool:
        tournament_key = compact_text(tournament_game)
        title_key = compact_text(game_title)
        rom_key = compact_text(rom_name)
        if not tournament_key or tournament_key in {"arcade", "mame", "general"}:
            return False
        if tournament_key == title_key or (rom_key and tournament_key == rom_key):
            return True
        if len(tournament_key) >= 5 and len(title_key) >= 5:
            return tournament_key in title_key or title_key in tournament_key
        return False

    def _is_mame_arcade(self, platform: Any, emulator: Any) -> bool:
        text = normalized_title(f"{platform or ''} {emulator or ''}")
        return "mame" in text.split() or "arcade" in text.split()

    def _status_bucket(self, value: Any) -> str:
        text = str(value or "").strip().lower()
        if text in {"complete", "completed", "done"}:
            return "completed"
        if text in {"archive", "archived"}:
            return "archived"
        return "active"

    def _load_pending_candidate(self, candidate_id: str) -> Dict[str, Any]:
        latest: Optional[Dict[str, Any]] = None
        for row in self._read_jsonl(self.pending_candidates_file):
            if str(row.get("candidate_id")) == str(candidate_id):
                latest = row
        if not latest or latest.get("status") not in PENDING_CANDIDATE_STATUSES:
            raise FileNotFoundError(f"Pending winner candidate not found: {candidate_id}")
        return latest

    def _append_candidate_status(
        self,
        candidate: Dict[str, Any],
        status: str,
        extra: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        row = {
            **candidate,
            **(extra or {}),
            "status": status,
            "updated_at": utc_now(),
        }
        self._append_jsonl(self.pending_candidates_file, row)
        return row

    def _append_event(
        self,
        event_type: str,
        *,
        session: Optional[Dict[str, Any]] = None,
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        event = {
            "event_id": str(uuid.uuid4()),
            "event_type": event_type,
            "timestamp": utc_now(),
            "session_id": session.get("session_id") if isinstance(session, dict) else None,
            "game_id": session.get("game_id") if isinstance(session, dict) else None,
            "game_title": session.get("game_title") if isinstance(session, dict) else None,
            "source": session.get("source") if isinstance(session, dict) else "scorekeeper",
        }
        if extra:
            event.update(extra)
        self._append_jsonl(self.events_file, event)

    def _read_json(self, path: Path) -> Optional[Dict[str, Any]]:
        try:
            if not path.exists():
                return None
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    def _read_jsonl(self, path: Path) -> List[Dict[str, Any]]:
        if not path.exists():
            return []
        rows = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                data = json.loads(line)
                if isinstance(data, dict):
                    rows.append(data)
            except Exception:
                continue
        return rows

    def _write_json_atomic(self, path: Path, payload: Dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                json.dump(payload, handle, indent=2, default=str)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, path)
        except Exception:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise

    def _append_jsonl(self, path: Path, payload: Dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, default=str) + "\n")
