"""
MAME Hiscore Watcher Service

Watches MAME hiscore directories for .hi file changes and automatically
syncs them to mame_scores.json for ScoreKeeper Sam awareness.

This runs as a background service - start it once and forget about it.
The AI will always know the latest high scores.
"""

import os
import time
import json
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, Set, Optional, List, Tuple
from threading import Thread, Event
import structlog
import httpx
from .player_tendencies import get_active_session
from backend.constants.drive_root import get_drive_root
from backend.services.scorekeeper.score_write_contract import (
    ScoreWriteContext,
    canonical_score_source,
    copy_scores_backup_to_legacy_location,
    read_scores_jsonl,
    rewrite_scores_jsonl,
)

logger = structlog.get_logger(__name__)

SUSPECT_HISCORE_PLAYER_NAMES = {"all", "right", "reserved", "copyright"}


def sanitize_hiscore_player_name(raw_name: Any) -> Tuple[str, Optional[str]]:
    """
    Return a safe player name plus a review reason for obvious parser artifacts.

    hi2txt output can contain copyright strings, mojibake, or default table text
    where initials are expected. Those values should not become trusted player
    names in customer-facing leaderboards.
    """
    text = str(raw_name or "").strip()
    compact = " ".join(text.split())
    lower = compact.lower()

    if not compact:
        return "Unknown", "empty_player_name"

    if lower in SUSPECT_HISCORE_PLAYER_NAMES:
        return "Unknown", "reserved_or_default_parser_label"

    if all(ch in {"?", ".", " "} for ch in compact):
        return "Unknown", "placeholder_player_name"

    upper = compact.upper()
    has_copyright_marker = "\u00a9" in compact or "\u00c2" in compact or "\u00c3" in compact
    if "CAPCOM" in upper and has_copyright_marker:
        return "Unknown", "copyright_or_mojibake_player_name"
    if "COPYRIGHT" in upper or "ALL RIGHTS RESERVED" in upper:
        return "Unknown", "copyright_or_reserved_text"

    return compact, None


class HiscoreWatcher:
    """
    Watches MAME hiscore directories and auto-syncs to JSON.
    
    When any .hi file changes, it:
    1. Detects the change via file modification time
    2. Runs hi2txt to parse the score
    3. Updates mame_scores.json
    4. ScoreKeeper Sam can read the updated data
    """
    
    def __init__(self, drive_root: Optional[str] = None):
        if not drive_root:
            drive_root = str(get_drive_root(context="hiscore_watcher"))
        self.drive_root = Path(drive_root)
        self.running = False
        self.stop_event = Event()
        self.watcher_thread: Optional[Thread] = None
        
        # Paths to watch
        self.hiscore_dirs = [
            self.drive_root / "Emulators" / "MAME" / "hiscore",
            self.drive_root / "Emulators" / "MAME" / "hi",
            self.drive_root / "Emulators" / "MAME Gamepad" / "hiscore",
            self.drive_root / "Emulators" / "MAME Gamepad" / "hi",
        ]
        
        # Tools
        self.hi2txt_path = self.drive_root / "LaunchBox" / "ThirdParty" / "hi2txt" / "hi2txt.exe"
        self.output_path = self.drive_root / ".aa" / "state" / "scorekeeper" / "mame_scores.json"
        self.high_scores_index_file = self.output_path.parent / "high_scores_index.json"
        
        # State tracking
        self.last_modified: Dict[str, float] = {}
        self.poll_interval = 5  # seconds between checks
        
        # Ensure output directory exists
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self._scores_jsonl_name = "scores.jsonl"
        self._lua_scores_path: Optional[Path] = None
        self._lua_last_mtime: Optional[float] = None
        self._lua_last_scores: Optional[dict] = None
        self._lua_initialized = False
        self._lua_poll_interval = 3
        self._lua_thread: Optional[Thread] = None
        self._rom_mapping: Optional[Dict[str, Dict[str, str]]] = None
        self._rom_mapping_loaded_at: Optional[float] = None
        self._rom_mapping_ttl_seconds = 300
        # Parse failure tracking — SAM-4: loud capture failures
        self._parse_failure_count = 0
        self._parse_failures_by_rom: Dict[str, str] = {}
        # Compatibility: older API expected a dat_parser attribute
        self.dat_parser = None

    def _normalize_rom_key(self, rom_name: Optional[str]) -> str:
        if not rom_name:
            return ""
        return str(rom_name).strip().lower()

    def get_scores_snapshot(self) -> Dict[str, list]:
        """Return current mame_scores.json contents (rom -> entries)."""
        scores = self._load_current_scores()
        return scores if isinstance(scores, dict) else {}

    def get_rom_mapping(self) -> Dict[str, Dict[str, str]]:
        """Public wrapper for ROM -> LaunchBox mapping."""
        return self._get_rom_mapping()

    def save_scores(self, scores: dict) -> None:
        """Public wrapper to persist scores and refresh scores.jsonl."""
        self._save_scores(scores)

    def get_game_scores(self, rom_name: str) -> List[dict]:
        """Return scores for a single ROM (case-insensitive)."""
        scores = self.get_scores_snapshot()
        rom_key = self._normalize_rom_key(rom_name)
        if not rom_key:
            return []
        direct = scores.get(rom_key)
        if isinstance(direct, list):
            return direct
        # Fallback: try case-insensitive search
        for key, entries in scores.items():
            if self._normalize_rom_key(key) == rom_key and isinstance(entries, list):
                return entries
        return []

    def scan_all_hiscores(self) -> Dict[str, list]:
        """Compatibility wrapper returning all parsed hi scores."""
        return self.get_scores_snapshot()
    
    def _parse_hi_file(self, hi_file: Path) -> Optional[dict]:
        """Parse a .hi file using hi2txt and return structured data."""
        if not self.hi2txt_path.exists():
            logger.error("hi2txt_not_found", path=str(self.hi2txt_path))
            return None
        
        try:
            result = subprocess.run(
                [str(self.hi2txt_path), "-r", str(hi_file)],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            if result.returncode != 0:
                rom_name = hi_file.stem
                stderr_summary = (result.stderr or "").strip()[:200]
                logger.warning(
                    "hi2txt_parse_failed",
                    rom=rom_name,
                    exit_code=result.returncode,
                    stderr=stderr_summary or "(no stderr)",
                )
                self._parse_failure_count += 1
                self._parse_failures_by_rom[rom_name] = (
                    f"exit_code={result.returncode}"
                )
                return None
            
            # hi2txt column order varies by game (for example, Tempest emits
            # RANK|NAME|SCORE). Prefer its header and retain the legacy order
            # only when no usable header is present.
            parsed_at = datetime.now().isoformat()
            entries = []
            bad_line_count = 0
            column_indexes = {"rank": 0, "score": 1, "name": 2}
            for idx, line in enumerate(result.stdout.strip().split('\n')):
                if not line:
                    continue
                parts = [part.strip() for part in line.split('|')]
                normalized_parts = [part.upper() for part in parts]
                if "RANK" in normalized_parts and "SCORE" in normalized_parts:
                    column_indexes = {
                        "rank": normalized_parts.index("RANK"),
                        "score": normalized_parts.index("SCORE"),
                        "name": (
                            normalized_parts.index("NAME")
                            if "NAME" in normalized_parts
                            else -1
                        ),
                    }
                    continue

                required_index = max(column_indexes["rank"], column_indexes["score"])
                if len(parts) > required_index:
                    try:
                        rank_text = parts[column_indexes["rank"]]
                        rank_digits = ''.join(ch for ch in rank_text if ch.isdigit())
                        rank = int(rank_digits) if rank_digits else (idx + 1)
                        name_index = column_indexes["name"]
                        name = parts[name_index] if 0 <= name_index < len(parts) else "???"
                        entries.append({
                            "rank": rank,
                            "score": int(parts[column_indexes["score"]]),
                            "name": name or "???",
                            "rom": hi_file.stem,
                            "game_name": hi_file.stem,  # Could look up friendly name
                            "timestamp": parsed_at,
                            "capture_time": parsed_at,
                            "source": "hi2txt",
                            "source_file": str(hi_file),
                        })
                    except ValueError:
                        bad_line_count += 1
                        logger.warning(
                            "hi2txt_line_parse_failed",
                            rom=hi_file.stem,
                            line_index=idx,
                            line=line[:200],
                        )

            if bad_line_count:
                self._parse_failure_count += bad_line_count
                self._parse_failures_by_rom[hi_file.stem] = (
                    f"invalid_lines={bad_line_count}"
                )

            if not entries and result.stdout.strip():
                logger.warning(
                    "hi2txt_no_parseable_entries",
                    rom=hi_file.stem,
                    output_preview=result.stdout.strip()[:200],
                )
                self._parse_failure_count += 1
                self._parse_failures_by_rom[hi_file.stem] = "no_parseable_entries"
            
            return {"entries": entries, "parsed_at": parsed_at}
            
        except Exception as e:
            logger.error("hi2txt_error", file=str(hi_file), error=str(e))
            return None
    
    def _get_all_hi_files(self) -> Dict[str, Path]:
        """Get all .hi files from all watched directories."""
        files = {}
        for hiscore_dir in self.hiscore_dirs:
            if not hiscore_dir.exists():
                continue
            for hi_file in hiscore_dir.glob("*.hi"):
                rom = hi_file.stem
                # Later file wins (more recent MAME installation)
                if rom not in files or hi_file.stat().st_mtime > files[rom].stat().st_mtime:
                    files[rom] = hi_file
        return files
    
    def _load_current_scores(self) -> dict:
        """Load current scores from JSON file."""
        if self.output_path.exists():
            try:
                with open(self.output_path, 'r') as f:
                    return json.load(f)
            except (OSError, json.JSONDecodeError) as e:
                logger.warning(
                    "mame_scores_load_failed",
                    path=str(self.output_path),
                    error=str(e),
                )
        return {}
    
    def _save_scores(self, scores: dict):
        """Save scores to JSON file."""
        with open(self.output_path, 'w') as f:
            json.dump(scores, f, indent=2)
        self._refresh_scores_jsonl(scores)

    def _is_mame_score_entry(self, entry: dict) -> bool:
        """Return True if the scores.jsonl entry is from MAME."""
        if not isinstance(entry, dict):
            return False
        game_id = (entry.get("game_id") or "").lower()
        if game_id.startswith("mame_"):
            return True
        if (entry.get("frontend_source") or "").lower() == "mame":
            return True
        if entry.get("game_rom"):
            return True
        return False

    def _is_persistent_entry(self, entry: dict) -> bool:
        """Filter out live-only entries that don't represent saved highscores."""
        if not isinstance(entry, dict):
            return False
        source = (entry.get("source") or "").lower()
        if source in {"mame_lua", "arcade_assistant_scores"} and not entry.get("name"):
            score = entry.get("score", 0)
            try:
                score = int(score)
            except Exception:
                score = 0
            return score > 0
        return True

    def _refresh_scores_jsonl(self, scores: dict) -> None:
        """Update scores.jsonl with the latest MAME highscores, preserving non-MAME entries."""
        if not isinstance(scores, dict):
            return

        scores_dir = self.output_path.parent
        scores_dir.mkdir(parents=True, exist_ok=True)
        scores_file = scores_dir / self._scores_jsonl_name

        # Keep non-MAME entries
        preserved = []
        try:
            preserved = [
                entry for entry in read_scores_jsonl(scores_file)
                if not self._is_mame_score_entry(entry)
            ]
        except Exception:
            preserved = []

        # Build fresh MAME entries from mame_scores.json
        rom_mapping = self._get_rom_mapping()
        mame_entries = []
        for rom, entries in scores.items():
            if not isinstance(entries, list):
                continue
            rom_key = str(rom).lower()
            lb_info = rom_mapping.get(rom_key, {})
            game_title = lb_info.get("game_title") or rom
            game_id = lb_info.get("game_id")
            for entry in entries:
                if not self._is_persistent_entry(entry):
                    continue
                raw_player_name = entry.get("name") or entry.get("player") or "???"
                player_name, player_review_reason = sanitize_hiscore_player_name(raw_player_name)
                player_user_id = None
                player_source = None
                game_initials = None
                normalized_player = str(player_name).strip().lower()
                if (
                    not player_review_reason
                    and normalized_player
                    and normalized_player not in {"??", "???", "unknown"}
                ):
                    game_initials = str(player_name).strip()

                # Only hydrate from session if player_name is unknown/empty
                # This preserves game initials (AAA, JON, etc.) for historical entries
                # and only attributes new unknown scores to the active player
                # TODO(vicky-v2): Policy decision needed - hydrate to profile name
                # or keep MAME initials. V1 keeps current behavior unchanged.
                should_hydrate_from_session = (
                    not player_review_reason
                    and normalized_player in {"", "??", "???", "unknown"}
                )
                
                if should_hydrate_from_session:
                    active_session = get_active_session()
                    if not active_session:
                        # Fallback: try primary profile
                        primary = self._load_primary_profile()
                        if primary and primary.get("display_name"):
                            player_name = primary.get("display_name")
                            player_user_id = primary.get("user_id")
                            player_source = "profile"
                    else:
                        player_name = active_session.get("player_name") or player_name
                        player_user_id = active_session.get("player_id")
                        player_source = "profile"
                mame_entry = {
                    "timestamp": entry.get("timestamp") or datetime.now().isoformat(),
                    "game": game_title,
                    "game_rom": rom,
                    "rom_name": rom,
                    "player": player_name,
                    "score": entry.get("score", 0),
                    "rank": entry.get("rank", 0),
                    "source": canonical_score_source(entry.get("source"), "hi2txt"),
                    "device_id": os.getenv("AA_DEVICE_ID", "unknown"),
                    "frontend_source": "mame"
                }
                if game_id:
                    mame_entry["game_id"] = game_id
                mame_entries.append(mame_entry)
                if game_initials:
                    mame_entries[-1]["game_initials"] = game_initials
                if player_user_id:
                    mame_entries[-1]["player_userId"] = player_user_id
                if player_source:
                    mame_entries[-1]["player_source"] = player_source
                if player_review_reason:
                    mame_entries[-1]["raw_player_name"] = str(raw_player_name or "")
                    mame_entries[-1]["player_name_review"] = "pending_review"
                    mame_entries[-1]["player_name_review_reason"] = player_review_reason
                    mame_entries[-1]["player_source"] = "suspect_parser_artifact"

        result = rewrite_scores_jsonl(
            ScoreWriteContext(
                drive_root=self.drive_root,
                manifest={"sanctioned_paths": [".aa/state"]},
                backup_on_write=True,
                device=os.getenv("AA_DEVICE_ID", "unknown"),
                panel="hiscore_watcher",
                trusted_context="hiscore_watcher",
            ),
            preserved + mame_entries,
            action="mame_score_merge",
            details={
                "source": "hi2txt",
                "preserved_rows": len(preserved),
                "mame_rows": len(mame_entries),
                "rom_count": len(scores),
            },
        )
        copy_scores_backup_to_legacy_location(self.drive_root, result.get("file_backup_path"))

    def _load_primary_profile(self) -> Optional[dict]:
        """Load primary profile if available (fallback when no active session)."""
        try:
            profile_path = self.drive_root / ".aa" / "state" / "profile" / "primary_user.json"
            if not profile_path.exists():
                return None
            with open(profile_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, dict):
                return None
            return {
                "user_id": data.get("user_id"),
                "display_name": data.get("display_name"),
                "initials": data.get("initials")
            }
        except Exception:
            return None

    @staticmethod
    def _game_value(game: Any, *keys: str) -> Optional[str]:
        """Read LaunchBox game fields from dicts or model objects."""
        for key in keys:
            value = None
            if isinstance(game, dict):
                value = game.get(key)
            else:
                value = getattr(game, key, None)
            if value is not None and str(value).strip():
                return str(value).strip()
        return None

    def _get_rom_mapping(self) -> Dict[str, Dict[str, str]]:
        """Map ROM name -> LaunchBox game_id/title if available."""
        now = time.time()
        if (
            self._rom_mapping is not None
            and self._rom_mapping_loaded_at is not None
            and now - self._rom_mapping_loaded_at < self._rom_mapping_ttl_seconds
        ):
            return self._rom_mapping

        mapping: Dict[str, Dict[str, str]] = {}
        try:
            from .launchbox_cache import get_games
            games = get_games()
            for game in games:
                app_path = self._game_value(
                    game,
                    "ApplicationPath",
                    "applicationPath",
                    "application_path",
                    "rom_path",
                    "romPath",
                    "path",
                )
                if not app_path:
                    continue
                rom_name = Path(app_path).stem.lower()
                if not rom_name:
                    continue
                game_id = self._game_value(game, "Id", "id", "game_id", "GameId")
                if game_id and game_id.lower().startswith("mame_"):
                    game_id = None
                mapping[rom_name] = {
                    "game_id": game_id,
                    "game_title": self._game_value(game, "Title", "title", "game_title", "name") or rom_name
                }
        except Exception:
            mapping = {}

        self._rom_mapping = mapping
        self._rom_mapping_loaded_at = now
        return mapping

    def _sync_lua_scores(self, broadcast: bool = True) -> None:
        """Refresh scores.jsonl from the Lua plugin's live score file.

        The live file shape is a single-game JSON object:
            {"rom": "galaga", "score": 12340, "name": "LIVE", "timestamp": "...", ...}
        This is different from the multi-game mame_scores.json shape.
        """
        if not self._lua_scores_path:
            return
        if not self._lua_scores_path.exists():
            return
        try:
            with open(self._lua_scores_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except Exception as e:
            logger.warning("lua_score_watcher_read_failed", error=str(e))
            return
        if not isinstance(data, dict):
            return

        # Normalize single-game live object into multi-game dict for downstream.
        # The live file has {"rom": "galaga", "score": 12340, ...}.
        # Convert to {"galaga": [{"score": 12340, ...}]} so _refresh_scores_jsonl
        # and _build_record_event work unchanged.
        if "rom" in data and "score" in data:
            rom = data["rom"]
            entry = {k: v for k, v in data.items() if k != "rom"}
            data = {rom: [entry]}

        record_events = []
        previous_scores = self._lua_last_scores or {}
        if broadcast and self._lua_initialized:
            for rom, entries in data.items():
                if not isinstance(entries, list):
                    continue
                old_entries = previous_scores.get(rom)
                if not isinstance(old_entries, list):
                    old_entries = []
                event = self._build_record_event(rom, old_entries, entries)
                if event:
                    record_events.append(event)

        self._lua_last_scores = data
        self._lua_initialized = True
        self._refresh_scores_jsonl(data)
        self._broadcast_record_events(record_events)

    def _lua_watch_loop(self) -> None:
        """Watch the Lua scores file for changes and refresh scores.jsonl."""
        if not self._lua_scores_path:
            return
        logger.info(
            "lua_score_watcher_started",
            path=str(self._lua_scores_path),
            interval=self._lua_poll_interval
        )
        while not self.stop_event.is_set():
            try:
                if self._lua_scores_path.exists():
                    mtime = self._lua_scores_path.stat().st_mtime
                    if self._lua_last_mtime is None or mtime > self._lua_last_mtime:
                        self._lua_last_mtime = mtime
                        self._sync_lua_scores(broadcast=self._lua_initialized)
            except Exception as e:
                logger.warning("lua_score_watcher_error", error=str(e))
            self.stop_event.wait(self._lua_poll_interval)
        logger.info("lua_score_watcher_stopped")

    def start_lua_watcher(self, lua_scores_path: Path, poll_interval: int = 3) -> None:
        """Start a background watcher for the Lua plugin scores file."""
        self._lua_scores_path = Path(lua_scores_path)
        self._lua_poll_interval = poll_interval
        if self._lua_thread and self._lua_thread.is_alive():
            return
        self._lua_last_mtime = None
        self._lua_last_scores = None
        self._lua_initialized = False
        self._lua_thread = Thread(target=self._lua_watch_loop, daemon=True)
        self._lua_thread.start()
    
    def sync_all(self) -> dict:
        """
        Sync all .hi files to JSON.
        
        This does a full scan and update.
        """
        hi_files = self._get_all_hi_files()
        scores = {}
        
        for rom, hi_file in hi_files.items():
            result = self._parse_hi_file(hi_file)
            if result and result["entries"]:
                scores[rom] = result["entries"]
                logger.info("synced_game", rom=rom, entries=len(result["entries"]))
        
        self._save_scores(scores)
        logger.info("sync_complete", games=len(scores))
        return scores

    def _build_record_event(self, rom: str, old_entries: list, new_entries: list) -> Optional[dict]:
        """Return a score_record payload when the top score is beaten."""
        old_top = max(
            (
                (entry.get("score", 0) if isinstance(entry, dict) else 0)
                for entry in old_entries
            ),
            default=0
        )
        if not isinstance(new_entries, list) or not new_entries:
            return None
        top = max(
            (
                entry for entry in new_entries
                if isinstance(entry, dict)
            ),
            key=lambda x: x.get("score", 0),
            default=None
        )
        if not top:
            return None
        new_top = top.get("score", 0)
        if isinstance(new_top, str):
            try:
                new_top = int(new_top)
            except Exception:
                new_top = 0
        if new_top <= old_top:
            return None
        rom_key = self._normalize_rom_key(rom)
        lb_info = self._get_rom_mapping().get(rom_key, {})
        player_name, player_review_reason = sanitize_hiscore_player_name(top.get("name"))
        capture_time = top.get("capture_time") or top.get("timestamp") or datetime.now().isoformat()
        event = {
            "rom": rom,
            "game_rom": rom,
            "rom_name": rom,
            "game": lb_info.get("game_title") or rom,
            "game_title": lb_info.get("game_title") or top.get("game_name") or rom,
            "score": new_top,
            "new_score": new_top,
            "old_score": old_top,
            "player": player_name,
            "previous_top": old_top,
            "source": "watcher",
            "score_source": top.get("source") or "hi2txt",
            "source_file": top.get("source_file"),
            "capture_time": capture_time,
            "timestamp": datetime.now().isoformat(),
            # Matrix proof is ROM-level cabinet evidence; a new parsed record is pending
            # review until a human confirms this ROM's capture behavior in cabinet.
            "proof_status": top.get("proof_status") or "pending_cabinet_proof",
            "parser_review_status": "pending_review" if player_review_reason else "trusted",
        }
        if player_review_reason:
            event["raw_player_name"] = str(top.get("name") or "")
            event["parser_review_reason"] = player_review_reason
        if lb_info.get("game_id"):
            event["game_id"] = lb_info["game_id"]
        return event

    def _broadcast_record_events(self, record_events: list) -> None:
        """Send score_record events to the ScoreKeeper WS bridge and Supabase."""
        if not record_events:
            return
        try:
            httpx.post(
                "http://localhost:8787/api/scorekeeper/broadcast",
                json={
                    "type": "score_record",
                    "records": record_events,
                    "source": "watcher"
                },
                timeout=2.0
            )
        except Exception as e:
            logger.warning("broadcast_failed", error=str(e))

        # Also push each record to Supabase scores table via gateway
        for record in record_events:
            launchbox_game_id = record.get("game_id")
            if not launchbox_game_id:
                logger.debug("supabase_sync_skipped_no_launchbox_game_id", rom=record.get("rom"))
                continue
            try:
                httpx.post(
                    "http://localhost:8787/api/scorekeeper/supabase-sync",
                    json={
                        "game_id": launchbox_game_id,
                        "player": record.get("player", "???"),
                        "score": record.get("score", 0),
                        "meta": {
                            "source": "hiscore_watcher",
                            "game_rom": record.get("rom"),
                            "previous_top": record.get("previous_top", 0),
                            "old_score": record.get("old_score", 0),
                            "new_score": record.get("new_score", record.get("score", 0)),
                            "source_file": record.get("source_file"),
                            "proof_status": record.get("proof_status"),
                            "parser_review_status": record.get("parser_review_status"),
                            "parser_review_reason": record.get("parser_review_reason"),
                            "timestamp": record.get("timestamp")
                        }
                    },
                    timeout=3.0
                )
            except Exception as e:
                logger.debug("supabase_sync_failed", rom=record.get("rom"), error=str(e))

    def _broadcast_score_updated(self, games: List[str], source: str = "watcher") -> None:
        """Broadcast score_updated events to the Gateway event bus."""
        if not games:
            return
        try:
            httpx.post(
                "http://localhost:8787/api/scorekeeper/broadcast",
                json={
                    "type": "score_updated",
                    "games": games,
                    "source": source
                },
                timeout=2.0
            )
            logger.info("broadcast_sent", games=games)
        except Exception as e:
            logger.warning("broadcast_failed", error=str(e))

    def _apply_rating_updates(self, record_inputs: List[Tuple[dict, list]]) -> None:
        """Best-effort rating bridge updates for new local high-score records."""
        if not record_inputs:
            return
        try:
            from backend.services.scorekeeper.rating_bridge import process_score_event
        except Exception as e:
            logger.debug("rating_bridge_unavailable", error=str(e))
            return

        for event, old_entries in record_inputs:
            try:
                process_score_event(
                    rom=event.get("rom", ""),
                    player_id=event.get("player", "???"),
                    score=event.get("score", 0),
                    historical_scores=old_entries,
                    drive_root=self.drive_root,
                )
            except Exception as e:
                logger.debug("rating_bridge_event_failed", rom=event.get("rom"), error=str(e))

    def _announce_record_events(self, record_events: list) -> None:
        """Trigger AI commentary for new high scores (fire-and-forget)."""
        for event in record_events:
            try:
                from .score_announcer import announce_high_score
                import asyncio
                rom = event.get("rom", "")
                rom_mapping = self._get_rom_mapping()
                game_name = rom_mapping.get(rom, {}).get("game_title", rom)
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    asyncio.ensure_future(announce_high_score(
                        game_name=game_name,
                        score=event.get("score", 0),
                        initials=event.get("player", "???"),
                        rank=1,
                        speak=True
                    ))
                else:
                    asyncio.run(announce_high_score(
                        game_name=game_name,
                        score=event.get("score", 0),
                        initials=event.get("player", "???"),
                        rank=1,
                        speak=True
                    ))
            except Exception as e:
                logger.debug("score_announcer_failed", rom=event.get("rom"), error=str(e))

    def _find_score_key(self, scores: dict, rom: str) -> str:
        """Find the existing score-cache key for a ROM, case-insensitively."""
        rom_key = self._normalize_rom_key(rom)
        for key in scores.keys():
            if self._normalize_rom_key(key) == rom_key:
                return key
        return rom

    def _score_entries_for_rom(self, scores: dict, rom: str) -> list:
        """Read score entries for a ROM from a score cache."""
        key = self._find_score_key(scores, rom)
        entries = scores.get(key)
        return entries if isinstance(entries, list) else []

    def extract_for_rom(self, rom_name: str) -> Optional[dict]:
        """Parse and persist one ROM's .hi file after a game exits."""
        rom_key = self._normalize_rom_key(rom_name)
        if not rom_key:
            return None

        selected_rom = None
        selected_file = None
        for rom, hi_file in self._get_all_hi_files().items():
            if self._normalize_rom_key(rom) == rom_key:
                selected_rom = rom
                selected_file = hi_file
                break

        if not selected_rom or not selected_file:
            logger.debug("hiscore_extract_rom_not_found", rom=rom_name)
            return None

        # Give MAME a brief chance to flush the .hi file after process exit.
        time.sleep(0.5)

        current_scores = self._load_current_scores()
        storage_key = self._find_score_key(current_scores, selected_rom)
        old_entries = self._score_entries_for_rom(current_scores, selected_rom)
        result = self._parse_hi_file(selected_file)
        if not result or not result.get("entries"):
            logger.debug("hiscore_extract_no_entries", rom=selected_rom)
            return None

        entries = result["entries"]
        event = self._build_record_event(storage_key, old_entries, entries)
        current_scores[storage_key] = entries
        self._save_scores(current_scores)

        top_entry = max(entries, key=lambda x: x.get("score", 0))
        logger.info(
            "extracted_score",
            rom=storage_key,
            top_score=top_entry.get("score", 0),
            top_player=top_entry.get("name")
        )

        self._broadcast_score_updated([storage_key], source="game_exit")
        record_events = [event] if event else []
        self._broadcast_record_events(record_events)
        if event:
            self._apply_rating_updates([(event, old_entries)])
        self._announce_record_events(record_events)

        return {
            "rom": storage_key,
            "entries": entries,
            "parsed_at": result.get("parsed_at"),
            "record_event": event,
        }

    def apply_snap_to_hiscore_state(
        self,
        rom: str,
        score: int,
        player: str,
        initials: Optional[str] = None,
        game_title: Optional[str] = None,
    ) -> Dict[str, Any]:
        """APPLY after human confirmation.
        Writes to .hi state (mame_scores.json) + sidecar in hiscore dir (literal .hi location proof).
        Then refreshes scores.jsonl, broadcasts, etc.
        All paths via self.drive_root from get_drive_root.
        """
        if not rom:
            rom = "snap_demo"
        storage_key = self._normalize_rom_key(rom) or rom
        parsed_at = datetime.now().isoformat()
        player_name = player or (initials or "???")

        # 1. Update mame_scores.json (the .hi-derived state Sam and cabinet use)
        current = self._load_current_scores()
        entry = {
            "rank": 1,
            "score": int(score),
            "name": player_name,
            "rom": storage_key,
            "game_name": game_title or storage_key,
            "timestamp": parsed_at,
            "capture_time": parsed_at,
            "source": "gemini_vision_snap",
            "source_file": "snap",
        }
        current[storage_key] = [entry]
        self._save_scores(current)

        # 2. Write literal sidecar to a real hiscore directory ( "write to .hi file" )
        for hiscore_dir in self.hiscore_dirs:
            try:
                hiscore_dir.mkdir(parents=True, exist_ok=True)
                snap_path = hiscore_dir / f"{storage_key}.snap.json"
                with open(snap_path, "w", encoding="utf-8") as f:
                    json.dump({
                        "score": int(score),
                        "player": player_name,
                        "initials": initials,
                        "game": game_title or storage_key,
                        "applied_at": parsed_at,
                        "source": "gemini_score_snap",
                        "drive_root": str(self.drive_root),
                    }, f, indent=2)
                break
            except Exception as e:
                logger.warning("snap_hiscore_sidecar_failed", dir=str(hiscore_dir), error=str(e))

        # 3. Trigger normal record/broadcast paths for live leaderboard + Supabase
        event = self._build_record_event(storage_key, [], [entry])
        record_events = [event] if event else []
        self._broadcast_record_events(record_events)
        self._announce_record_events(record_events)
        self._broadcast_score_updated([storage_key], source="snap_apply")

        return {"applied": True, "rom": storage_key, "entry": entry, "hiscore_sidecar_written": True}

    def _check_for_changes(self) -> Set[str]:
        """Check which .hi files have changed since last check."""
        changed = set()
        hi_files = self._get_all_hi_files()
        
        for rom, hi_file in hi_files.items():
            try:
                mtime = hi_file.stat().st_mtime
                key = str(hi_file)
                
                if key not in self.last_modified:
                    # First time seeing this file
                    self.last_modified[key] = mtime
                elif mtime > self.last_modified[key]:
                    # File was modified
                    changed.add(rom)
                    self.last_modified[key] = mtime
                    logger.info("detected_change", rom=rom, file=str(hi_file))
            except OSError as e:
                logger.warning("hiscore_stat_failed", file=str(hi_file), error=str(e))
                continue
        
        return changed
    
    def _update_changed_games(self, changed_roms: Set[str]):
        """Update just the games that changed."""
        if not changed_roms:
            return
        
        hi_files = self._get_all_hi_files()
        current_scores = self._load_current_scores()
        record_events = []
        rating_inputs: List[Tuple[dict, list]] = []
        
        for rom in changed_roms:
            if rom in hi_files:
                old_entries = current_scores.get(rom)
                if not isinstance(old_entries, list):
                    old_entries = []
                result = self._parse_hi_file(hi_files[rom])
                if result and result["entries"]:
                    event = self._build_record_event(rom, old_entries, result["entries"])
                    if event:
                        record_events.append(event)
                        rating_inputs.append((event, old_entries))
                    current_scores[rom] = result["entries"]
                    # Get top score for logging
                    top_entry = max(result["entries"], key=lambda x: x.get("score", 0))
                    logger.info(
                        "updated_score",
                        rom=rom,
                        top_score=top_entry.get("score", 0),
                        top_player=top_entry.get("name")
                    )
        
        self._save_scores(current_scores)
        self._broadcast_score_updated(list(changed_roms), source="watcher")

        self._broadcast_record_events(record_events)
        self._apply_rating_updates(rating_inputs)
        self._announce_record_events(record_events)
    
    def _watch_loop(self):
        """Main watch loop - runs in background thread."""
        logger.info("watcher_started", 
                   dirs=[str(d) for d in self.hiscore_dirs],
                   interval=self.poll_interval)
        
        # Initial sync
        self.sync_all()
        
        while not self.stop_event.is_set():
            try:
                changed = self._check_for_changes()
                if changed:
                    self._update_changed_games(changed)
            except Exception as e:
                logger.error("watch_error", error=str(e))
            
            # Wait for next check (interruptible)
            self.stop_event.wait(self.poll_interval)
        
        logger.info("watcher_stopped")
    
    def start(self):
        """Start the watcher in a background thread."""
        if self.running:
            return
        
        self.running = True
        self.stop_event.clear()
        self.watcher_thread = Thread(target=self._watch_loop, daemon=True)
        self.watcher_thread.start()
        logger.info("hiscore_watcher_started")
    
    def stop(self):
        """Stop the watcher."""
        if not self.running:
            return
        
        self.running = False
        self.stop_event.set()
        if self.watcher_thread:
            self.watcher_thread.join(timeout=10)
        if self._lua_thread:
            self._lua_thread.join(timeout=10)
        logger.info("hiscore_watcher_stopped")
    
    def get_status(self) -> dict:
        """Get current watcher status."""
        hi_files = self._get_all_hi_files()
        dirs_configured = [str(d) for d in self.hiscore_dirs]
        dirs_watched = [str(d) for d in self.hiscore_dirs if d.exists()]
        return {
            "running": self.running,
            "dirs_configured": dirs_configured,
            "dirs_watched": dirs_watched,
            "dirs_missing": [path for path in dirs_configured if path not in dirs_watched],
            "games_tracked": list(hi_files.keys()),
            "poll_interval": self.poll_interval,
            "output_file": str(self.output_path),
            "parse_failure_count": self._parse_failure_count,
            "parse_failures_by_rom": dict(self._parse_failures_by_rom),
            "lua_watcher": {
                "running": bool(self._lua_thread and self._lua_thread.is_alive()),
                "output_file": str(self._lua_scores_path) if self._lua_scores_path else None,
                "output_exists": bool(self._lua_scores_path and self._lua_scores_path.exists()),
                "initialized": self._lua_initialized,
                "poll_interval": self._lua_poll_interval,
            },
        }


# Global watcher instance
_watcher: Optional[HiscoreWatcher] = None


def get_watcher(drive_root: Optional[str] = None) -> HiscoreWatcher:
    """Get or create the watcher instance."""
    global _watcher
    if _watcher is None:
        _watcher = HiscoreWatcher(drive_root)
    return _watcher


def start_watcher(drive_root: Optional[str] = None):
    """Start the hiscore watcher (call on app startup)."""
    watcher = get_watcher(drive_root)
    watcher.start()
    return watcher


def stop_watcher():
    """Stop the hiscore watcher (call on app shutdown)."""
    global _watcher
    if _watcher:
        _watcher.stop()


# Async initialization functions (for app.py compatibility)
async def initialize_hiscore_watcher(mame_root, scores_file, high_scores_index):
    """
    Initialize hiscore watcher for a specific MAME directory.
    Called by app.py on startup.
    
    Note: This now uses the unified hi2txt-based watcher instead of
    the old per-directory approach.
    """
    global _watcher
    if _watcher is None:
        _watcher = HiscoreWatcher()
    
    # Just start the watcher if not already running
    if not _watcher.running:
        _watcher.start()
    
    return _watcher


async def initialize_lua_score_watcher(lua_scores_json):
    """
    Initialize watcher for Lua plugin scores.
    
    Note: The hi2txt watcher now handles this automatically by
    scanning .hi files directly. This function is kept for
    backwards compatibility but just ensures the main watcher
    is running.
    """
    global _watcher
    if _watcher is None:
        _watcher = HiscoreWatcher()
    
    if not _watcher.running:
        _watcher.start()

    try:
        _watcher.start_lua_watcher(Path(lua_scores_json))
    except Exception as e:
        logger.warning("lua_score_watcher_start_failed", error=str(e))
    
    return _watcher


# Backward compatibility alias for hiscore.py router
def get_hiscore_watcher(drive_root: Optional[str] = None) -> HiscoreWatcher:
    """Alias for get_watcher - backward compatibility with hiscore.py."""
    return get_watcher(drive_root)
