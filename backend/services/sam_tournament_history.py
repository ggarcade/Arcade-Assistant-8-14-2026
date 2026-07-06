"""Local tournament history for ScoreKeeper Sam.

Tournament history is cabinet truth, not model memory. This module enriches the
existing local JSON tournament files additively and keeps an append-only JSONL
ledger so Sam can answer later questions from deterministic evidence.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.services.sam_player_context import initials_from_name


HISTORY_QUERY_STOPWORDS = {
    "a",
    "an",
    "and",
    "at",
    "by",
    "did",
    "do",
    "for",
    "friday",
    "history",
    "in",
    "last",
    "match",
    "matches",
    "me",
    "on",
    "that",
    "the",
    "this",
    "tournament",
    "tournaments",
    "was",
    "week",
    "what",
    "when",
    "who",
    "win",
    "winner",
    "won",
}


def tournament_events_file(drive_root: Path) -> Path:
    return Path(drive_root) / ".aa" / "state" / "scorekeeper" / "tournament_events.jsonl"


def tournaments_dir(drive_root: Path) -> Path:
    return Path(drive_root) / ".aa" / "state" / "scorekeeper" / "tournaments"


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_text(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def compact_text(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())


def normalize_player_record(
    raw: Optional[Dict[str, Any]],
    *,
    fallback_name: Optional[str] = None,
    fallback_source: str = "manual",
    fallback_seat: Optional[str] = None,
) -> Dict[str, Any]:
    """Return the canonical readable player record shape."""
    raw = raw if isinstance(raw, dict) else {}
    display_name = (
        raw.get("displayName")
        or raw.get("display_name")
        or raw.get("name")
        or fallback_name
        or "TBD"
    )
    display_name = str(display_name).strip() or "TBD"
    source = raw.get("source") or fallback_source
    initials = raw.get("initials") or initials_from_name(display_name)
    consent = raw.get("consent") if isinstance(raw.get("consent"), dict) else {"accepted": False, "scopes": []}
    return {
        "displayName": display_name,
        "userId": raw.get("userId") or raw.get("user_id") or raw.get("player_id"),
        "initials": str(initials).strip().upper()[:3] or initials_from_name(display_name),
        "source": source,
        "seat": raw.get("seat") or fallback_seat,
        "consent": consent,
    }


def record_display_name(record: Optional[Dict[str, Any]]) -> str:
    if not isinstance(record, dict):
        return ""
    return str(record.get("displayName") or record.get("display_name") or record.get("name") or "").strip()


def player_records_by_name(tournament: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    records = tournament.get("player_records")
    if not isinstance(records, list):
        records = []
    lookup: Dict[str, Dict[str, Any]] = {}
    for index, raw in enumerate(records):
        record = normalize_player_record(raw if isinstance(raw, dict) else {}, fallback_seat=f"P{index + 1}")
        name = record_display_name(record)
        if name:
            lookup[compact_text(name)] = record
    return lookup


def record_for_player(
    tournament: Dict[str, Any],
    player_name: Any,
    *,
    fallback_seat: Optional[str] = None,
) -> Dict[str, Any]:
    name = str(player_name or "").strip() or "TBD"
    lookup = player_records_by_name(tournament)
    matched = lookup.get(compact_text(name))
    if matched:
        return normalize_player_record(matched, fallback_name=name, fallback_seat=fallback_seat)
    return normalize_player_record(None, fallback_name=name, fallback_seat=fallback_seat)


def decorate_tournament_for_create(
    tournament: Dict[str, Any],
    player_records: List[Dict[str, Any]],
    *,
    actor: Optional[Dict[str, Any]],
    source: str,
) -> Dict[str, Any]:
    """Add V1 readable record fields without changing old string fields."""
    tournament["record_version"] = max(int(tournament.get("record_version") or 0), 1)
    tournament["player_records"] = [
        normalize_player_record(record, fallback_seat=f"P{index + 1}")
        for index, record in enumerate(player_records)
    ]
    tournament["created_by"] = normalize_player_record(actor, fallback_source="system") if actor else None
    tournament["source"] = source
    ensure_match_records(tournament)
    return tournament


def ensure_match_records(tournament: Dict[str, Any]) -> None:
    """Ensure every match has readable record fields for both slots."""
    matches = tournament.get("matches")
    if not isinstance(matches, list):
        return
    for match in matches:
        if not isinstance(match, dict):
            continue
        if not isinstance(match.get("player1_record"), dict):
            match["player1_record"] = record_for_player(tournament, match.get("player1"), fallback_seat=None)
        if not isinstance(match.get("player2_record"), dict):
            match["player2_record"] = record_for_player(tournament, match.get("player2"), fallback_seat=None)
        if match.get("winner") and not isinstance(match.get("winner_record"), dict):
            match["winner_record"] = record_for_player(tournament, match.get("winner"), fallback_seat=None)


def apply_match_result_records(
    tournament: Dict[str, Any],
    match: Dict[str, Any],
    *,
    winner_name: str,
    actor: Optional[Dict[str, Any]],
    source: str,
    score_text: Optional[str] = None,
    reported_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Attach match result metadata while preserving old winner fields."""
    ensure_match_records(tournament)
    winner_record = record_for_player(tournament, winner_name)
    for slot in ("player1", "player2"):
        slot_record = match.get(f"{slot}_record")
        if isinstance(slot_record, dict) and compact_text(record_display_name(slot_record)) == compact_text(winner_name):
            winner_record = normalize_player_record(slot_record, fallback_name=winner_name)
            break

    match["winner_record"] = winner_record
    match["reported_at"] = reported_at or utc_timestamp()
    match["reported_by"] = normalize_player_record(actor, fallback_source="system") if actor else None
    match["source"] = source
    if score_text:
        match["score_text"] = str(score_text).strip()
    return winner_record


def advance_winner_record(next_match: Dict[str, Any], slot: str, winner_record: Dict[str, Any]) -> None:
    if slot in {"player1", "player2"}:
        next_match[f"{slot}_record"] = normalize_player_record(winner_record)


def refresh_champion_record(tournament: Dict[str, Any]) -> bool:
    """Return True when a champion exists and the record is newly set or changed."""
    champion = tournament.get("champion") or tournament.get("winner")
    if not champion:
        tournament.pop("champion_record", None)
        return False

    previous = tournament.get("champion_record")
    champion_record = record_for_player(tournament, champion)
    if isinstance(previous, dict) and compact_text(record_display_name(previous)) == compact_text(champion):
        return False

    tournament["champion_record"] = champion_record
    tournament["completed_at"] = tournament.get("completed_at") or utc_timestamp()
    return True


def archive_tournament_record(tournament: Dict[str, Any], actor: Optional[Dict[str, Any]]) -> None:
    tournament["archived_by"] = normalize_player_record(actor, fallback_source="system") if actor else None


def append_tournament_event(
    drive_root: Path,
    event_type: str,
    tournament: Dict[str, Any],
    *,
    actor: Optional[Dict[str, Any]] = None,
    source: str = "scorekeeper",
    match: Optional[Dict[str, Any]] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Append a local tournament event and return the written event."""
    event = {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "timestamp": utc_timestamp(),
        "source": source,
        "tournament_id": tournament.get("id"),
        "tournament_name": tournament.get("name"),
        "game": tournament.get("game"),
        "status": tournament.get("status"),
        "actor": normalize_player_record(actor, fallback_source="system") if actor else None,
    }
    if tournament.get("champion") or tournament.get("winner"):
        event["champion"] = tournament.get("champion") or tournament.get("winner")
        if isinstance(tournament.get("champion_record"), dict):
            event["champion_record"] = tournament["champion_record"]
    if match:
        event["match"] = match_summary(match)
    if extra:
        event.update(extra)

    path = tournament_events_file(drive_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, default=str) + "\n")
    return event


def match_summary(match: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "match_index": match.get("match_index"),
        "round": match.get("round"),
        "player1": match.get("player1"),
        "player2": match.get("player2"),
        "winner": match.get("winner"),
        "status": match.get("status"),
        "reported_at": match.get("reported_at"),
        "score_text": match.get("score_text"),
        "player1_record": match.get("player1_record"),
        "player2_record": match.get("player2_record"),
        "winner_record": match.get("winner_record"),
    }


def normalize_tournament_for_history(
    tournament: Dict[str, Any],
    *,
    source_file: Optional[Path] = None,
    events: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    ensure_match_records(tournament)
    refresh_champion_record(tournament)
    records = [
        normalize_player_record(record if isinstance(record, dict) else {}, fallback_seat=f"P{index + 1}")
        for index, record in enumerate(tournament.get("player_records") or [])
        if isinstance(record, dict)
    ]
    if not records:
        records = [
            normalize_player_record(None, fallback_name=name, fallback_seat=f"P{index + 1}")
            for index, name in enumerate(tournament.get("players") or [])
        ]

    matches = [
        match_summary(match)
        for match in tournament.get("matches", [])
        if isinstance(match, dict)
    ]
    champion = tournament.get("champion") or tournament.get("winner")
    return {
        "id": tournament.get("id") or (source_file.stem if source_file else None),
        "name": tournament.get("name"),
        "game": tournament.get("game"),
        "status": tournament.get("status"),
        "created_at": tournament.get("created_at"),
        "completed_at": tournament.get("completed_at"),
        "archived_at": tournament.get("archived_at"),
        "champion": champion,
        "winner": tournament.get("winner"),
        "champion_record": tournament.get("champion_record") if isinstance(tournament.get("champion_record"), dict) else (
            record_for_player(tournament, champion) if champion else None
        ),
        "players": list(tournament.get("players") or [record_display_name(record) for record in records]),
        "player_records": records,
        "matches": matches,
        "events": events or [],
        "source_file": str(source_file) if source_file else None,
    }


def load_tournament_events(drive_root: Path) -> Dict[str, List[Dict[str, Any]]]:
    path = tournament_events_file(drive_root)
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    if not path.exists():
        return grouped
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        tournament_id = str(event.get("tournament_id") or "")
        if tournament_id:
            grouped.setdefault(tournament_id, []).append(event)
    return grouped


def load_tournament_history(drive_root: Path) -> List[Dict[str, Any]]:
    events_by_tournament = load_tournament_events(drive_root)
    directory = tournaments_dir(drive_root)
    if not directory.exists():
        return []
    records: List[Dict[str, Any]] = []
    for path in sorted(directory.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        tournament_id = str(data.get("id") or path.stem)
        records.append(normalize_tournament_for_history(
            data,
            source_file=path,
            events=events_by_tournament.get(tournament_id, []),
        ))
    records.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
    return records


def looks_like_tournament_history_query(text: str) -> bool:
    normalized = normalize_text(text)
    if not normalized:
        return False
    words = set(normalized.split())
    has_tournament_word = bool(words & {"tournament", "tournaments", "championship", "bracket"})
    has_bracket_round_word = bool(words & {"final", "finals", "semifinal", "semifinals"})
    has_outcome_word = bool(words & {"won", "winner", "champion", "beat", "defeated"})
    asks_who_beat = "who beat" in normalized or "who defeated" in normalized
    return (
        (has_tournament_word and (has_outcome_word or has_bracket_round_word))
        or (has_bracket_round_word and has_outcome_word)
        or asks_who_beat
    )


def query_tournament_history(
    drive_root: Path,
    *,
    query: Optional[str] = None,
    game: Optional[str] = None,
    player: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    limit: int = 20,
) -> Dict[str, Any]:
    limit = max(1, min(int(limit or 20), 100))
    records = load_tournament_history(drive_root)
    from_date = _parse_date(date_from)
    to_date = _parse_date(date_to)
    query_tokens = _meaningful_query_tokens(query)

    filtered: List[Dict[str, Any]] = []
    for record in records:
        if game and compact_text(game) not in compact_text(record.get("game")):
            continue
        if player and compact_text(player) not in _player_haystack(record):
            continue
        if query_tokens and not any(token in _record_haystack(record) for token in query_tokens):
            continue
        if from_date or to_date:
            record_date = _record_date(record)
            if not record_date:
                continue
            if from_date and record_date < from_date:
                continue
            if to_date and record_date > to_date:
                continue
        filtered.append(record)
        if len(filtered) >= limit:
            break

    return {
        "source": "local_tournament_files",
        "count": len(filtered),
        "filters": {
            "query": query,
            "game": game,
            "player": player,
            "date_from": date_from,
            "date_to": date_to,
            "limit": limit,
        },
        "tournaments": filtered,
    }


def _record_haystack(record: Dict[str, Any]) -> str:
    values: List[str] = [
        record.get("name"),
        record.get("game"),
        record.get("champion"),
        record.get("winner"),
        record.get("status"),
    ]
    values.extend(record.get("players") or [])
    for match in record.get("matches") or []:
        if isinstance(match, dict):
            values.extend([match.get("player1"), match.get("player2"), match.get("winner"), match.get("score_text")])
    return compact_text(" ".join(str(value or "") for value in values))


def _player_haystack(record: Dict[str, Any]) -> str:
    values: List[str] = []
    values.extend(record.get("players") or [])
    values.append(record.get("champion") or "")
    for player_record in record.get("player_records") or []:
        if isinstance(player_record, dict):
            values.extend([
                player_record.get("displayName"),
                player_record.get("userId"),
                player_record.get("initials"),
            ])
    for match in record.get("matches") or []:
        if isinstance(match, dict):
            values.extend([match.get("player1"), match.get("player2"), match.get("winner")])
    return compact_text(" ".join(str(value or "") for value in values))


def _meaningful_query_tokens(query: Optional[str]) -> List[str]:
    if not query:
        return []
    tokens = [
        compact_text(token)
        for token in normalize_text(query).split()
        if token and token not in HISTORY_QUERY_STOPWORDS
    ]
    return [token for token in tokens if len(token) >= 2]


def _parse_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    text = str(value).strip()
    try:
        return date.fromisoformat(text[:10])
    except Exception:
        return None


def _record_date(record: Dict[str, Any]) -> Optional[date]:
    for key in ("completed_at", "archived_at", "created_at"):
        parsed = _parse_date(record.get(key))
        if parsed:
            return parsed
    return None
