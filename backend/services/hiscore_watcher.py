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
import base64
import hashlib
import logging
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
    _file_lock,
    canonical_score_source,
    copy_scores_backup_to_legacy_location,
    create_scorekeeper_snapshot,
    log_scorekeeper_change,
    rewrite_scores_jsonl,
    scores_file_path,
)

logger = structlog.get_logger(__name__)

SUSPECT_HISCORE_PLAYER_NAMES = {"all", "right", "reserved", "copyright"}


def read_scores_jsonl_strict(scores_file: Path) -> List[Dict[str, Any]]:
    """Read every JSONL row or fail before a projection can discard data."""
    if not scores_file.exists():
        return []

    rows: List[Dict[str, Any]] = []
    with open(scores_file, "r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            raw = line.strip()
            if not raw:
                continue
            try:
                row = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Malformed scores.jsonl row {line_number}: {exc.msg}"
                ) from exc
            if not isinstance(row, dict):
                raise ValueError(
                    f"Malformed scores.jsonl row {line_number}: expected an object"
                )
            rows.append(row)
    return rows


def sanitize_hiscore_player_name(raw_name: Any) -> Tuple[str, Optional[str]]:
    """Keep parser artifacts from becoming trusted customer identities."""
    text = str(raw_name or "").strip()
    compact = " ".join(text.split())
    lower = compact.casefold()
    if not compact:
        return "Unknown", "empty_player_name"
    if lower in SUSPECT_HISCORE_PLAYER_NAMES:
        return "Unknown", "reserved_or_default_parser_label"
    if all(character in {"?", ".", " "} for character in compact):
        return "Unknown", "placeholder_player_name"

    upper = compact.upper()
    has_copyright_marker = any(marker in compact for marker in ("©", "Â", "Ã"))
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
    
    def __init__(
        self,
        drive_root: Optional[str] = None,
        *,
        recover_transactions: bool = True,
    ):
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
        self._transaction_journal_path = (
            self.drive_root
            / ".aa"
            / "state"
            / "transactions"
            / "mame_score_transaction.json"
        )
        self._lua_scores_path: Optional[Path] = None
        self._lua_last_mtime: Optional[float] = None
        self._lua_last_scores: Optional[dict] = None
        self._lua_initialized = False
        self._lua_poll_interval = 3
        self._lua_thread: Optional[Thread] = None
        self._rom_mapping: Optional[Dict[str, Dict[str, str]]] = None
        self._rom_mapping_loaded_at: Optional[float] = None
        self._rom_mapping_ttl_seconds = 300
        self._parse_failure_count = 0
        self._parse_failures_by_rom: Dict[str, int] = {}
        # Compatibility: older API expected a dat_parser attribute
        self.dat_parser = None
        if recover_transactions:
            self._recover_incomplete_score_transaction()

    def _normalize_rom_key(self, rom_name: Optional[str]) -> str:
        if not rom_name:
            return ""
        return str(rom_name).strip().lower()

    def get_scores_snapshot(self) -> Dict[str, list]:
        """Return current mame_scores.json contents (rom -> entries)."""
        with _file_lock(scores_file_path(self.drive_root)):
            return self._load_current_scores()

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

    def _record_parse_failure(self, hi_file: Path, reason: str) -> None:
        rom = hi_file.stem
        self._parse_failure_count += 1
        self._parse_failures_by_rom[rom] = self._parse_failures_by_rom.get(rom, 0) + 1
        logger.warning(
            "hi2txt_parse_failed",
            rom=rom,
            file=str(hi_file),
            reason=reason,
            failure_count=self._parse_failure_count,
        )
        logging.getLogger(__name__).warning(
            "hi2txt_parse_failed rom=%s file=%s reason=%s failure_count=%s",
            rom,
            hi_file,
            reason,
            self._parse_failure_count,
        )
    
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
                self._record_parse_failure(
                    hi_file,
                    str(result.stderr or f"exit_code_{result.returncode}"),
                )
                return None
            
            lines = [line for line in result.stdout.splitlines() if line.strip()]
            header = []
            if lines and lines[0].strip().upper().startswith("RANK|"):
                header = [part.strip().upper() for part in lines.pop(0).split("|")]
            rank_index = header.index("RANK") if "RANK" in header else 0
            score_index = header.index("SCORE") if "SCORE" in header else 1
            name_index = header.index("NAME") if "NAME" in header else 2

            entries = []
            for idx, line in enumerate(lines, start=1):
                parts = [part.strip() for part in line.split('|')]
                if len(parts) > max(rank_index, score_index):
                    try:
                        rank_text = parts[rank_index]
                        rank_digits = ''.join(ch for ch in rank_text if ch.isdigit())
                        rank = int(rank_digits) if rank_digits else idx
                        name = parts[name_index] if len(parts) > name_index else "???"
                        entries.append({
                            "rank": rank,
                            "score": int(parts[score_index].replace(",", "")),
                            "name": name or "???",
                            "rom": hi_file.stem,
                            "game_name": hi_file.stem,
                            "timestamp": datetime.now().isoformat(),
                            "source": "hi2txt",
                            "source_file": str(hi_file),
                        })
                    except ValueError:
                        continue
            
            return {"entries": entries, "parsed_at": datetime.now().isoformat()}
            
        except Exception as e:
            self._record_parse_failure(hi_file, str(e))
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
        """Load the cache, distinguishing absent state from corrupt state."""
        if not self.output_path.exists():
            return {}
        try:
            with open(self.output_path, "r", encoding="utf-8") as handle:
                scores = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Could not read {self.output_path}: {exc}") from exc
        return self._normalize_score_cache(scores)

    @staticmethod
    def _normalize_integer(value: Any, *, field: str, rom: str) -> int:
        if value is None or value == "":
            return 0
        if isinstance(value, bool):
            raise ValueError(f"Invalid {field} for {rom!r}: booleans are not scores")
        try:
            normalized = int(str(value).strip().replace(",", ""))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid {field} for {rom!r}: {value!r}") from exc
        if normalized < 0:
            raise ValueError(f"Invalid {field} for {rom!r}: values cannot be negative")
        return normalized

    @classmethod
    def _normalize_score_cache(cls, scores: Any) -> Dict[str, List[Dict[str, Any]]]:
        if not isinstance(scores, dict):
            raise ValueError("MAME score cache must be a ROM-to-scores object")
        normalized_scores: Dict[str, List[Dict[str, Any]]] = {}
        for rom, entries in scores.items():
            if not isinstance(rom, str) or not rom.strip():
                raise ValueError("MAME score cache contains an invalid ROM key")
            if not isinstance(entries, list) or not all(
                isinstance(entry, dict) for entry in entries
            ):
                raise ValueError(f"MAME score cache entries for {rom!r} are invalid")
            normalized_entries = []
            for entry in entries:
                normalized_entry = dict(entry)
                normalized_entry["score"] = cls._normalize_integer(
                    normalized_entry.get("score", 0),
                    field="score",
                    rom=rom,
                )
                normalized_entry["rank"] = cls._normalize_integer(
                    normalized_entry.get("rank", 0),
                    field="rank",
                    rom=rom,
                )
                normalized_entries.append(normalized_entry)
            normalized_scores[rom] = normalized_entries
        return normalized_scores

    @staticmethod
    def _file_state(path: Path) -> Dict[str, Any]:
        existed = path.exists()
        content = path.read_bytes() if existed else b""
        return {
            "existed": existed,
            "content": base64.b64encode(content).decode("ascii"),
        }

    @staticmethod
    def _state_content(state: Dict[str, Any]) -> bytes:
        try:
            return base64.b64decode(str(state.get("content") or ""), validate=True)
        except Exception as exc:
            raise ValueError("Score transaction journal contains invalid file data") from exc

    @staticmethod
    def _content_hash(path: Path) -> Optional[str]:
        if not path.exists():
            return None
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def _write_transaction_journal(self, journal: Dict[str, Any]) -> None:
        path = self._transaction_journal_path
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = path.with_suffix(".tmp")
        temporary_path.write_text(json.dumps(journal, indent=2), encoding="utf-8")
        temporary_path.replace(path)

    def _restore_transaction_state(self, journal: Dict[str, Any]) -> None:
        files = journal.get("files")
        if not isinstance(files, dict):
            raise ValueError("Score transaction journal is missing file state")
        for key, path in (
            ("scores_jsonl", scores_file_path(self.drive_root)),
            ("mame_scores", self.output_path),
        ):
            state = files.get(key)
            if not isinstance(state, dict) or not isinstance(state.get("existed"), bool):
                raise ValueError(f"Score transaction journal has invalid {key} state")
            self._restore_exact_file(
                path,
                state["existed"],
                self._state_content(state),
            )

    def _recover_incomplete_score_transaction(self) -> None:
        path = self._transaction_journal_path
        if not path.exists():
            return
        scores_file = scores_file_path(self.drive_root)
        with _file_lock(scores_file):
            try:
                journal = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(journal, dict):
                    raise ValueError("Score transaction journal must be an object")
                phase = journal.get("phase")
                expected = journal.get("expected")
                committed_matches = (
                    phase == "committed"
                    and isinstance(expected, dict)
                    and self._content_hash(scores_file) == expected.get("scores_jsonl")
                    and self._content_hash(self.output_path) == expected.get("mame_scores")
                )
                if not committed_matches:
                    self._restore_transaction_state(journal)
                log_scorekeeper_change(
                    drive_root=self.drive_root,
                    action="mame_score_transaction_reconciled",
                    details={
                        "journal_phase": phase,
                        "result": (
                            "committed_verified"
                            if committed_matches
                            else "prior_state_restored"
                        ),
                    },
                    device=os.getenv("AA_DEVICE_ID", "unknown"),
                    panel="hiscore_watcher",
                )
                path.unlink()
            except Exception as exc:
                raise RuntimeError(
                    "Recovery required: could not reconcile the MAME score transaction"
                ) from exc

    @staticmethod
    def _restore_exact_file(path: Path, existed: bool, content: bytes) -> None:
        if not existed:
            if path.exists():
                path.unlink()
            return
        restore_path = path.with_suffix(path.suffix + ".restore")
        restore_path.write_bytes(content)
        restore_path.replace(path)
    
    def _save_scores(self, scores: dict):
        """Persist the MAME cache and JSONL projection as one rollback unit."""
        scores = self._normalize_score_cache(scores)
        if not scores:
            raise ValueError("Refusing to replace MAME score state with an empty cache")

        scores_file = scores_file_path(self.drive_root)
        scores_file.parent.mkdir(parents=True, exist_ok=True)
        context = ScoreWriteContext(
            drive_root=self.drive_root,
            manifest={"sanctioned_paths": [".aa/state"]},
            backup_on_write=True,
            device=os.getenv("AA_DEVICE_ID", "unknown"),
            panel="hiscore_watcher",
            trusted_context="hiscore_watcher",
        )

        with _file_lock(scores_file):
            existing_rows = read_scores_jsonl_strict(scores_file)
            preserved = [
                row for row in existing_rows if not self._is_mame_score_entry(row)
            ]
            mame_rows = self.compile_mame_score_rows(scores)
            output_existed = self.output_path.exists()
            output_before = self.output_path.read_bytes() if output_existed else b""
            scores_existed = scores_file.exists()
            scores_before = scores_file.read_bytes() if scores_existed else b""
            cache_content = json.dumps(scores, indent=2).encode("utf-8")
            journal = {
                "version": 1,
                "phase": "staged",
                "created_at": datetime.now().isoformat(),
                "files": {
                    "scores_jsonl": self._file_state(scores_file),
                    "mame_scores": self._file_state(self.output_path),
                },
            }
            result = None
            cache_snapshot = None
            temporary_path = self.output_path.with_suffix(".tmp")

            try:
                self._write_transaction_journal(journal)
                result = rewrite_scores_jsonl(
                    context,
                    preserved + mame_rows,
                    action="mame_score_merge",
                    details={
                        "source": "hi2txt",
                        "preserved_rows": len(preserved),
                        "mame_rows": len(mame_rows),
                        "rom_count": len(scores),
                    },
                )
                if not result.get("backup_path") and output_before != cache_content:
                    cache_snapshot = create_scorekeeper_snapshot(
                        self.drive_root,
                        reason="mame_score_cache_refresh",
                    )

                if not output_existed or output_before != cache_content:
                    temporary_path.write_bytes(cache_content)
                    temporary_path.replace(self.output_path)

                if cache_snapshot:
                    log_scorekeeper_change(
                        drive_root=self.drive_root,
                        action="mame_score_cache_refresh",
                        details={
                            "target_file": str(self.output_path),
                            "rom_count": len(scores),
                            "trusted_context": "hiscore_watcher",
                        },
                        backup_path=cache_snapshot,
                        device=os.getenv("AA_DEVICE_ID", "unknown"),
                        panel="hiscore_watcher",
                    )
                journal["phase"] = "committed"
                journal["expected"] = {
                    "scores_jsonl": self._content_hash(scores_file),
                    "mame_scores": self._content_hash(self.output_path),
                }
                self._write_transaction_journal(journal)
                self._transaction_journal_path.unlink()
            except Exception as exc:
                if temporary_path.exists():
                    try:
                        temporary_path.unlink()
                    except OSError as cleanup_exc:
                        logger.warning(
                            "score_transaction_temp_cleanup_failed",
                            path=str(temporary_path),
                            error=str(cleanup_exc),
                        )
                restoration_errors = []
                for path, existed, content in (
                    (scores_file, scores_existed, scores_before),
                    (self.output_path, output_existed, output_before),
                ):
                    try:
                        self._restore_exact_file(path, existed, content)
                    except Exception as restore_exc:
                        restoration_errors.append(f"{path}: {restore_exc}")
                if restoration_errors:
                    raise RuntimeError(
                        "Score transaction failed and exact rollback was incomplete: "
                        + "; ".join(restoration_errors)
                    ) from exc
                if self._transaction_journal_path.exists():
                    try:
                        self._transaction_journal_path.unlink()
                    except OSError as journal_cleanup_exc:
                        raise RuntimeError(
                            "Score transaction rolled back, but its recovery journal "
                            "could not be cleared"
                        ) from journal_cleanup_exc
                try:
                    log_scorekeeper_change(
                        drive_root=self.drive_root,
                        action="mame_score_merge_rolled_back",
                        details={
                            "error": str(exc),
                            "rom_count": len(scores),
                            "exact_restore": True,
                        },
                        backup_path=(
                            Path(result["backup_path"])
                            if result and result.get("backup_path")
                            else cache_snapshot
                        ),
                        device=os.getenv("AA_DEVICE_ID", "unknown"),
                        panel="hiscore_watcher",
                    )
                except Exception as audit_exc:
                    logger.error(
                        "score_transaction_rollback_audit_failed",
                        error=str(audit_exc),
                    )
                raise

        try:
            copy_scores_backup_to_legacy_location(
                self.drive_root,
                result.get("file_backup_path") if result else None,
            )
        except Exception as exc:
            logger.warning("legacy_score_backup_copy_failed", error=str(exc))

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

    def compile_mame_score_rows(
        self,
        scores: dict,
        *,
        hydrate_live_player_context: bool = True,
    ) -> List[Dict[str, Any]]:
        """Compile MAME rows, optionally hydrating unknown players from live state."""
        scores = self._normalize_score_cache(scores)
        rom_mapping = self._get_rom_mapping()
        mame_entries: List[Dict[str, Any]] = []
        for rom, entries in scores.items():
            rom_key = str(rom).lower()
            lb_info = rom_mapping.get(rom_key, {})
            game_title = lb_info.get("game_title") or rom
            game_id = lb_info.get("game_id")
            for entry in entries:
                if not self._is_persistent_entry(entry):
                    continue
                raw_player_name = entry.get("name") or entry.get("player") or "???"
                player_name, player_review_reason = sanitize_hiscore_player_name(
                    raw_player_name
                )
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
                    try:
                        from backend.services.scorekeeper.sam_enhanced import (
                            InitialsMappingService,
                        )

                        mapping = InitialsMappingService(self.drive_root).resolve_initials(
                            game_initials,
                            game_id=game_id,
                        )
                        if mapping:
                            player_name = mapping.profile_name
                            player_user_id = mapping.profile_id
                            player_source = "profile"
                    except Exception as exc:
                        logger.warning(
                            "initials_resolution_failed",
                            initials=game_initials,
                            error=str(exc),
                        )

                should_hydrate_from_session = (
                    hydrate_live_player_context
                    and not player_review_reason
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
                    "frontend_source": "mame",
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
                    mame_entries[-1]["player_name_review_reason"] = (
                        player_review_reason
                    )
                    mame_entries[-1]["player_source"] = "suspect_parser_artifact"
        return mame_entries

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
        """Read LaunchBox fields from dictionaries or model objects."""
        for key in keys:
            value = game.get(key) if isinstance(game, dict) else getattr(game, key, None)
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
                if game_id and game_id.casefold().startswith("mame_"):
                    game_id = None
                mapping[rom_name] = {
                    "game_id": game_id,
                    "game_title": self._game_value(
                        game,
                        "Title",
                        "title",
                        "game_title",
                        "name",
                    ) or rom_name,
                }
        except Exception:
            mapping = {}

        self._rom_mapping = mapping
        self._rom_mapping_loaded_at = now
        return mapping

    def _sync_lua_scores(self, broadcast: bool = True) -> None:
        """Refresh scores.jsonl from the Lua plugin's mame_scores.json."""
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
        live_rom = self._normalize_rom_key(data.get("rom"))
        if live_rom and "score" in data:
            live_entry = dict(data)
            live_entry.pop("rom", None)
            data = {live_rom: [live_entry]}

        normalized_data = {
            self._normalize_rom_key(rom): entries
            for rom, entries in data.items()
            if self._normalize_rom_key(rom)
            and isinstance(entries, list)
            and all(isinstance(entry, dict) for entry in entries)
        }
        if not normalized_data:
            return
        normalized_data = self._normalize_score_cache(normalized_data)

        with _file_lock(scores_file_path(self.drive_root)):
            current_scores = self._load_current_scores()
            merged_scores = dict(current_scores)
            merged_scores.update(normalized_data)

            record_events = []
            previous_scores = self._lua_last_scores or current_scores
            if broadcast and self._lua_initialized:
                for rom, entries in normalized_data.items():
                    old_entries = previous_scores.get(rom)
                    if not isinstance(old_entries, list):
                        old_entries = []
                    event = self._build_record_event(rom, old_entries, entries)
                    if event:
                        record_events.append(event)

            self._save_scores(merged_scores)
            self._lua_last_scores = merged_scores
            self._lua_initialized = True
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
        if not hi_files:
            logger.warning("sync_skipped_no_hiscore_files")
            with _file_lock(scores_file_path(self.drive_root)):
                return self._load_current_scores()

        parsed_scores = {}
        
        for rom, hi_file in hi_files.items():
            result = self._parse_hi_file(hi_file)
            if result and result["entries"]:
                parsed_scores[rom] = result["entries"]
                logger.info("synced_game", rom=rom, entries=len(result["entries"]))

        if not parsed_scores:
            logger.warning("sync_skipped_no_successful_parses", files=len(hi_files))
            with _file_lock(scores_file_path(self.drive_root)):
                return self._load_current_scores()

        parsed_scores = self._normalize_score_cache(parsed_scores)
        with _file_lock(scores_file_path(self.drive_root)):
            scores = self._load_current_scores()
            scores.update(parsed_scores)
            self._save_scores(scores)
        logger.info(
            "sync_complete",
            games=len(scores),
            parsed_roms=list(parsed_scores),
        )
        return scores

    def _build_record_event(self, rom: str, old_entries: list, new_entries: list) -> Optional[dict]:
        """Return a score_record payload when the top score is beaten."""
        old_top = max(
            (
                self._normalize_integer(
                    entry.get("score", 0),
                    field="score",
                    rom=rom,
                )
                for entry in old_entries
                if isinstance(entry, dict)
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
            key=lambda entry: self._normalize_integer(
                entry.get("score", 0),
                field="score",
                rom=rom,
            ),
            default=None
        )
        if not top:
            return None
        new_top = self._normalize_integer(
            top.get("score", 0),
            field="score",
            rom=rom,
        )
        if new_top <= old_top:
            return None
        raw_player_name = top.get("name") or top.get("player") or "???"
        player_name, player_review_reason = sanitize_hiscore_player_name(
            raw_player_name
        )
        lb_info = self._get_rom_mapping().get(self._normalize_rom_key(rom), {})
        game_title = lb_info.get("game_title") or rom
        event = {
            "rom": rom,
            "game_rom": rom,
            "rom_name": rom,
            "game": game_title,
            "game_title": game_title,
            "score": new_top,
            "player": player_name,
            "previous_top": old_top,
            "old_score": old_top,
            "new_score": new_top,
            "score_source": canonical_score_source(top.get("source"), "hi2txt"),
            "proof_status": "pending_cabinet_proof",
            "parser_review_status": (
                "pending_review" if player_review_reason else "trusted"
            ),
            "source": "watcher",
            "timestamp": datetime.now().isoformat(),
        }
        if lb_info.get("game_id"):
            event["game_id"] = lb_info["game_id"]
        if top.get("source_file"):
            event["source_file"] = str(top["source_file"])
        if player_review_reason:
            event["raw_player_name"] = str(raw_player_name)
            event["parser_review_reason"] = player_review_reason
        return event

    def _broadcast_record_events(
        self,
        record_events: list,
        *,
        sync_remote: bool = True,
    ) -> None:
        """Send local record events and optionally use the existing remote bridge."""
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

        if not sync_remote:
            return

        for record in record_events:
            launchbox_game_id = record.get("game_id")
            if not launchbox_game_id:
                logger.debug(
                    "supabase_sync_skipped_no_launchbox_game_id",
                    rom=record.get("rom"),
                )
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
                            "timestamp": record.get("timestamp")
                        }
                    },
                    timeout=3.0
                )
            except Exception as e:
                logger.debug("supabase_sync_failed", rom=record.get("rom"), error=str(e))

    def _broadcast_score_updated(
        self,
        games: List[str],
        source: str = "watcher",
    ) -> None:
        """Broadcast score-cache changes to the local Gateway event bus."""
        if not games:
            return
        try:
            httpx.post(
                "http://localhost:8787/api/scorekeeper/broadcast",
                json={"type": "score_updated", "games": games, "source": source},
                timeout=2.0,
            )
            logger.info("broadcast_sent", games=games)
        except Exception as e:
            logger.warning("broadcast_failed", error=str(e))

    def _apply_rating_updates(self, record_inputs: List[Tuple[dict, list]]) -> None:
        """Best-effort rating updates for new local high-score records."""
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
                logger.debug(
                    "rating_bridge_event_failed",
                    rom=event.get("rom"),
                    error=str(e),
                )

    def _announce_record_events(self, record_events: list) -> None:
        """Trigger the established high-score commentary path, best effort."""
        for event in record_events:
            try:
                import asyncio
                from .score_announcer import announce_high_score

                rom = event.get("rom", "")
                game_name = self._get_rom_mapping().get(rom, {}).get(
                    "game_title",
                    rom,
                )
                coroutine = announce_high_score(
                    game_name=game_name,
                    score=event.get("score", 0),
                    initials=event.get("player", "???"),
                    rank=1,
                    speak=True,
                )
                try:
                    loop = asyncio.get_running_loop()
                except RuntimeError:
                    asyncio.run(coroutine)
                else:
                    loop.create_task(coroutine)
            except Exception as e:
                logger.debug(
                    "score_announcer_failed",
                    rom=event.get("rom"),
                    error=str(e),
                )

    def _find_score_key(self, scores: dict, rom: str) -> str:
        """Find an existing score-cache key case-insensitively."""
        rom_key = self._normalize_rom_key(rom)
        for key in scores:
            if self._normalize_rom_key(key) == rom_key:
                return key
        return rom

    def _score_entries_for_rom(self, scores: dict, rom: str) -> list:
        key = self._find_score_key(scores, rom)
        entries = scores.get(key)
        return entries if isinstance(entries, list) else []

    def extract_for_rom(self, rom_name: str) -> Optional[dict]:
        """Parse and persist exactly one ROM after its game process exits."""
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
        if not selected_rom or selected_file is None:
            logger.debug("hiscore_extract_rom_not_found", rom=rom_name)
            return None

        result = self._parse_hi_file(selected_file)
        if not result or not result.get("entries"):
            logger.debug("hiscore_extract_no_entries", rom=selected_rom)
            return None

        entries = self._normalize_score_cache(
            {selected_rom: result["entries"]}
        )[selected_rom]
        with _file_lock(scores_file_path(self.drive_root)):
            current_scores = self._load_current_scores()
            storage_key = self._find_score_key(current_scores, selected_rom)
            old_entries = self._score_entries_for_rom(current_scores, selected_rom)
            event = self._build_record_event(storage_key, old_entries, entries)
            current_scores[storage_key] = entries
            self._save_scores(current_scores)

        top_entry = max(entries, key=lambda entry: entry.get("score", 0))
        logger.info(
            "extracted_score",
            rom=storage_key,
            top_score=top_entry.get("score", 0),
            top_player=top_entry.get("name"),
        )

        record_events = [event] if event else []
        side_effects = (
            lambda: self._broadcast_record_events(
                record_events,
                sync_remote=False,
            ),
            lambda: self._apply_rating_updates(
                [(event, old_entries)] if event else []
            ),
        )
        for side_effect in side_effects:
            try:
                side_effect()
            except Exception as e:
                logger.warning(
                    "hiscore_extract_side_effect_failed",
                    rom=storage_key,
                    error=str(e),
                )

        return {
            "rom": storage_key,
            "entries": entries,
            "parsed_at": result.get("parsed_at"),
            "record_event": event,
        }
    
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
            except:
                continue
        
        return changed
    
    def _update_changed_games(self, changed_roms: Set[str]):
        """Update just the games that changed."""
        if not changed_roms:
            return

        hi_files = self._get_all_hi_files()
        parsed_scores = {}
        for rom in changed_roms:
            if rom in hi_files:
                result = self._parse_hi_file(hi_files[rom])
                if result and result["entries"]:
                    parsed_scores[rom] = result["entries"]

        if not parsed_scores:
            logger.warning(
                "changed_score_update_skipped_no_successful_parses",
                roms=sorted(changed_roms),
            )
            return

        parsed_scores = self._normalize_score_cache(parsed_scores)
        record_events = []
        record_inputs = []
        updated_roms = []
        with _file_lock(scores_file_path(self.drive_root)):
            current_scores = self._load_current_scores()
            for rom, entries in parsed_scores.items():
                storage_key = self._find_score_key(current_scores, rom)
                old_entries = current_scores.get(storage_key)
                if not isinstance(old_entries, list):
                    old_entries = []
                event = self._build_record_event(storage_key, old_entries, entries)
                if event:
                    record_events.append(event)
                    record_inputs.append((event, old_entries))
                current_scores[storage_key] = entries
                updated_roms.append(storage_key)
                top_entry = max(entries, key=lambda entry: entry.get("score", 0))
                logger.info(
                    "updated_score",
                    rom=rom,
                    top_score=top_entry.get("score", 0),
                    top_player=top_entry.get("name"),
                )
            self._save_scores(current_scores)

        self._broadcast_score_updated(updated_roms, source="watcher")
        self._broadcast_record_events(record_events)
        self._apply_rating_updates(record_inputs)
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
        watched = [str(path) for path in self.hiscore_dirs if path.exists()]
        return {
            "running": self.running,
            "dirs_configured": [str(path) for path in self.hiscore_dirs],
            "dirs_watched": watched,
            "dirs_missing": [
                str(path) for path in self.hiscore_dirs if not path.exists()
            ],
            "games_tracked": list(hi_files.keys()),
            "poll_interval": self.poll_interval,
            "output_file": str(self.output_path)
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
