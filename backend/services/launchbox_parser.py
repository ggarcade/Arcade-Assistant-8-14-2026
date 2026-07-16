"""
LaunchBox XML platform/game parser.
Parses LaunchBox Data/*.xml files into an in-memory game index.

Cold parse time depends on library size and disk speed:
- ~9,800 games / 47 platforms: 300-400 seconds cold, CPU-bound XML parsing
- Subsequent runs use the signature-gated JSON parser cache (~2-5 seconds)

The parser cache is rebuilt automatically when the XML signature changes.
See _load_parser_cache_from_disk() and _current_xml_signature().
"""
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import logging
from datetime import datetime, timedelta
import random
import threading
import json
import os

from backend.models.game import Game
from backend.constants.a_drive_paths import LaunchBoxPaths, is_on_a_drive
from backend.constants.paths import Paths
from backend.services.image_scanner import scanner as image_scanner
from backend.services.launchbox_media_paths import (
    build_media_path_repair_stats,
    repair_parser_cache_payload,
)
from backend.services.launchbox_search import hybrid_search, search_index
from backend.services.platform_names import resolve_platform_filter

logger = logging.getLogger(__name__)


VIDEO_EXTENSIONS = [".mp4", ".avi", ".mkv", ".webm"]
IMAGE_EXTENSIONS = [".png", ".jpg", ".jpeg"]
MARQUEE_REGIONS = ["North America", "World", "Europe", "Japan", ""]
LORA_EXCLUDED_PLATFORM_EXACT = {
    "american laser games",
    "daphne",
    "tekoparrot arcade",
    "teknoparrot arcade",
    "taito type x",
}
LORA_EXCLUDED_PLATFORM_TOKEN = "gun games"


def _append_search_part(parts: List[str], label: str, value: Optional[str]) -> None:
    text = (value or "").strip()
    if text:
        parts.append(f"{label}: {text}")


def _build_search_text(
    title: Optional[str],
    platform: Optional[str],
    genre: Optional[str] = None,
    developer: Optional[str] = None,
    publisher: Optional[str] = None,
    notes: Optional[str] = None,
) -> str:
    """Build the canonical LaunchBox search document for lexical indexing."""
    parts: List[str] = []
    _append_search_part(parts, "Title", title or "Unknown")
    if platform and platform != "Unknown":
        _append_search_part(parts, "Platform", platform)
    _append_search_part(parts, "Genre", genre)
    _append_search_part(parts, "Developer", developer)
    _append_search_part(parts, "Publisher", publisher)
    _append_search_part(parts, "Details", notes)
    return " | ".join(parts)


def _sanitize_media_title(title: str) -> str:
    return (title or "").replace(":", "").replace("?", "").replace("*", "").replace("/", "").replace("\\", "").replace('"', "")


def _find_media_file(directory: Path, game_name: str, extensions: List[str]) -> Optional[Path]:
    if not directory.exists():
        return None

    game_lower = game_name.lower()
    try:
        for file in directory.iterdir():
            if not file.is_file():
                continue
            if file.suffix.lower() not in extensions:
                continue
            if file.stem.lower().startswith(game_lower):
                return file
    except Exception:
        return None

    return None


def _resolve_video_snap_path(launchbox_root: Path, platform_name: str, game_title: str) -> Optional[str]:
    clean_title = _sanitize_media_title(game_title)
    if not clean_title:
        return None

    video_file = _find_media_file(launchbox_root / "Videos" / platform_name, clean_title, VIDEO_EXTENSIONS)
    return str(video_file) if video_file else None


def _resolve_marquee_image_path(launchbox_root: Path, platform_name: str, game_title: str) -> Optional[str]:
    clean_title = _sanitize_media_title(game_title)
    if not clean_title:
        return None

    images_base = launchbox_root / "Images" / platform_name
    marquee_dirs = [
        images_base / "Arcade - Marquee",
        images_base / f"{platform_name} - Marquee",
        images_base / "Marquee",
        images_base / "Banner",
    ]

    for marquee_dir in marquee_dirs:
        for region in MARQUEE_REGIONS:
            search_dir = marquee_dir / region if region else marquee_dir
            image_file = _find_media_file(search_dir, clean_title, IMAGE_EXTENSIONS)
            if image_file:
                return str(image_file)

    return None


def get_platform_games(platform_name: str) -> List[Dict[str, str]]:
    """
    Parse games for a single platform directly from its XML file.

    Uses deterministic Paths constants so downstream endpoints can rely on
    A:\\LaunchBox\\Data\\Platforms without discovery.
    """
    xml_path = Paths.LaunchBox.platform_xml(platform_name)
    if not xml_path.exists():
        raise FileNotFoundError(f"Platform XML not found: {xml_path}")

    tree = ET.parse(xml_path)
    root = tree.getroot()
    games: List[Dict[str, str]] = []

    for elem in root.findall("Game"):
        gid = elem.findtext("ID") or elem.findtext("DatabaseID") or ""
        title = elem.findtext("Title") or "Unknown"
        application_path = elem.findtext("ApplicationPath") or ""
        command_line = elem.findtext("CommandLine") or ""

        games.append({
            "id": gid,
            "title": title,
            "platform": platform_name,
            "applicationPath": application_path,
            "commandLine": command_line,
        })

    return games


class LaunchBoxParser:
    """
    Singleton parser service for LaunchBox platform XMLs.
    Maintains in-memory cache of all games for fast filtering.
    """
    HIDDEN_MISSING_PS2_PLATFORM = "Sony Playstation 2"

    _instance = None
    _lock = threading.RLock()
    _cache: Dict[str, Game] = {}
    _platforms: List[str] = []
    _genres: List[str] = []
    _xml_files_parsed: int = 0
    _last_updated: Optional[datetime] = None
    _loaded_from_disk: bool = False  # Track whether cache was loaded from disk
    _library_source: str = "uninitialized"
    _cache_repair_stats: Dict[str, Any] = build_media_path_repair_stats()

    # Cache configuration
    CACHE_DIR = Path(__file__).parent.parent / "cache"
    PARSER_CACHE_FILE = CACHE_DIR / "launchbox_parser_cache.json"
    PARSER_CACHE_MAX_AGE_DAYS = 7
    PARSER_CACHE_SIGNATURE_BACKSTOP_DAYS = 30  # WHY [SS-LORA-FP-03]: XML signatures do the real freshness work; this is only a periodic safety reparse.

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        # Lazy initialization - parse on first use or explicit initialize()
        if not hasattr(self, "_cache_repair_stats") or not isinstance(self._cache_repair_stats, dict):
            self._cache_repair_stats = build_media_path_repair_stats()

    def _has_cache(self) -> bool:
        """Return whether a published library snapshot exists."""
        with self._lock:
            return bool(self._cache)

    def _state_snapshot(
        self,
    ) -> Tuple[Dict[str, Game], List[str], List[str], int, Optional[datetime], bool, str]:
        """Return a stable snapshot of parser state for lock-free filtering."""
        with self._lock:
            return (
                dict(self._cache),
                list(self._platforms),
                list(self._genres),
                self._xml_files_parsed,
                self._last_updated,
                self._loaded_from_disk,
                self._library_source,
            )

    def _publish_state(
        self,
        cache: Dict[str, Game],
        platforms: List[str],
        genres: List[str],
        xml_files_parsed: int,
        last_updated: Optional[datetime],
        loaded_from_disk: bool,
        library_source: str,
    ) -> None:
        """Publish a complete library snapshot in one locked assignment."""
        with self._lock:
            self._cache = dict(cache)
            self._platforms = list(platforms)
            self._genres = list(genres)
            self._xml_files_parsed = xml_files_parsed
            self._last_updated = last_updated
            self._loaded_from_disk = loaded_from_disk
            self._library_source = library_source

    def get_runtime_status(self) -> Dict[str, Any]:
        """Return parser status without initializing or reparsing LaunchBox XML."""
        cache, platforms, genres, xml_files_parsed, last_updated, loaded_from_disk, source = self._state_snapshot()
        return {
            "size": len(cache),
            "platforms_count": len(platforms),
            "genres_count": len(genres),
            "xml_files_parsed": xml_files_parsed,
            "last_updated": last_updated.isoformat() if last_updated else None,
            "loaded_from_disk": loaded_from_disk,
            "source": source,
            "initialized": bool(cache),
            **self._cache_repair_stats,
        }

    def initialize(self):
        """
        Explicitly initialize the parser. Call after server startup.

        Attempts to load from disk cache first for faster startup (2-3s vs 10s).
        Falls back to parsing XML files if cache is unavailable or stale.
        """
        if not self._has_cache():
            # Try to load from disk cache first
            if self._load_parser_cache_from_disk():
                logger.info("Using cached parser data - skipping XML parse")
                return

            # Fall back to full XML parse if cache load failed
            self._parse_all_platforms()

            # Save the parsed data to disk for next time
            if self._has_cache() and is_on_a_drive():
                self._save_parser_cache_to_disk()

    def _ensure_game_search_text(self, game: Game) -> None:
        if game.search_text:
            return
        game.search_text = _build_search_text(
            title=game.title,
            platform=game.platform,
            genre=game.genre,
            developer=game.developer,
            publisher=game.publisher,
            notes=game.notes,
        )

    def _build_search_index_for_cache(self, cache: Dict[str, Game]) -> None:
        """Rebuild the global BM25 index from the supplied cache snapshot."""
        for game in cache.values():
            self._ensure_game_search_text(game)

        search_docs = {
            game_id: game.search_text
            for game_id, game in cache.items()
            if game.search_text
        }
        search_index.build(search_docs)

    def _build_search_index(self) -> None:
        """Rebuild the global BM25 index from the current parser snapshot."""
        cache, *_ = self._state_snapshot()
        self._build_search_index_for_cache(cache)

    def _search_vector_inputs_for_cache(self, cache: Dict[str, Game]) -> Tuple[List[str], List[str]]:
        game_ids: List[str] = []
        search_texts: List[str] = []
        for game_id, game in cache.items():
            self._ensure_game_search_text(game)
            if game.search_text:
                game_ids.append(game_id)
                search_texts.append(game.search_text)
        return game_ids, search_texts

    def _search_vector_inputs(self) -> Tuple[List[str], List[str]]:
        cache, *_ = self._state_snapshot()
        return self._search_vector_inputs_for_cache(cache)

    def _build_vector_index_for_cache(self, cache: Dict[str, Game]) -> None:
        """Build the optional semantic vector cache from current search text."""
        try:
            from backend.services.embedding_engine import embedding_engine

            if not embedding_engine.is_available:
                return
            game_ids, search_texts = self._search_vector_inputs_for_cache(cache)
            embedding_engine.build_library_vectors(game_ids, search_texts)
        except Exception as exc:
            logger.info("Semantic vector build skipped: %s", exc)

    def _build_vector_index(self) -> None:
        cache, *_ = self._state_snapshot()
        self._build_vector_index_for_cache(cache)

    def _load_or_build_vector_index_for_cache(self, cache: Dict[str, Game]) -> None:
        """Load semantic vectors, rebuilding if cached IDs no longer align."""
        try:
            from backend.services.embedding_engine import embedding_engine

            game_ids, search_texts = self._search_vector_inputs_for_cache(cache)
            if embedding_engine.load_library_vectors(expected_ids=game_ids):
                return
            if embedding_engine.is_available:
                embedding_engine.build_library_vectors(game_ids, search_texts)
        except Exception as exc:
            logger.debug("Semantic vector cache load skipped: %s", exc)

    def _load_or_build_vector_index(self) -> None:
        cache, *_ = self._state_snapshot()
        self._load_or_build_vector_index_for_cache(cache)

    def _apply_search_filter(self, results: List[Game], search: str) -> List[Game]:
        """Apply hybrid search when available, preserving ranked order."""
        ranked = hybrid_search(search, top_k=200)
        if ranked:
            rank_by_id = {game_id: rank for rank, (game_id, _) in enumerate(ranked)}
            filtered = [game for game in results if game.id in rank_by_id]
            filtered.sort(key=lambda game: rank_by_id.get(game.id, len(rank_by_id)))
            return filtered

        search_lower = search.lower()
        return [
            g for g in results
            if search_lower in g.title.lower()
            or (g.developer and search_lower in g.developer.lower())
            or (g.publisher and search_lower in g.publisher.lower())
        ]

    def _parse_all_platforms(self):
        """Parse all platform XMLs in Data/Platforms directory."""

        if not is_on_a_drive():
            logger.warning("Drive root not configured/detected - loading mock data")
            self._load_mock_data()
            return

        # Initialize ImageScanner first (it will scan in parallel)
        logger.info("Initializing image scanner...")
        image_scanner._ensure_initialized()

        platforms_dir = LaunchBoxPaths.PLATFORMS_DIR

        if not platforms_dir.exists():
            logger.error(f"Platforms directory not found: {platforms_dir}")
            self._load_mock_data()
            return

        xml_files = LaunchBoxPaths.get_platform_xml_files()

        if not xml_files:
            logger.error(f"No XML files found in {platforms_dir}")
            self._load_mock_data()
            return

        logger.info(f"Parsing {len(xml_files)} platform XML files from drive root...")

        new_cache: Dict[str, Game] = {}
        platforms_set = set()
        genres_set = set()
        xml_files_parsed = 0
        parse_start = datetime.now()
        self._parse_start_time = parse_start  # Track for duration calculation

        for xml_file in xml_files:
            try:
                tree = ET.parse(xml_file)
                root = tree.getroot()

                for game_elem in root.findall('Game'):
                    try:
                        game = self._parse_game_element(game_elem)
                        new_cache[game.id] = game

                        if game.platform:
                            platforms_set.add(game.platform)
                        if game.genre:
                            genres_set.add(game.genre)

                    except Exception as e:
                        # Skip individual game parse errors
                        logger.debug(f"Failed to parse game in {xml_file.name}: {e}")
                        continue

                xml_files_parsed += 1

            except Exception as e:
                logger.error(f"Failed to parse {xml_file.name}: {e}")
                continue

        platforms = sorted(platforms_set)
        genres = sorted(genres_set)
        last_updated = datetime.now()
        self._build_search_index_for_cache(new_cache)
        self._build_vector_index_for_cache(new_cache)
        # WHY [LORA-LOAD-MENU-01]: rebuilds must not expose a half-empty cache to /games.
        self._publish_state(new_cache, platforms, genres, xml_files_parsed, last_updated, False, "xml_parse")

        parse_duration = (last_updated - parse_start).total_seconds()

        logger.info(
            f"✅ Parsed {len(new_cache)} games across {len(platforms)} platforms "
            f"in {parse_duration:.2f}s"
        )

    def _parse_game_element(self, elem: ET.Element) -> Game:
        """Parse single <Game> XML element into Game model."""

        # Helper to safely get text
        def get_text(tag: str, default=None):
            child = elem.find(tag)
            if child is not None and child.text is not None:
                return child.text.strip()
            return default

        # Extract year from ReleaseDate (format: YYYY-MM-DDTHH:MM:SS or YYYY-MM-DD)
        release_date = get_text('ReleaseDate', '')
        year = None
        if release_date:
            try:
                year = int(release_date[:4])
            except (ValueError, IndexError):
                pass

        # Core fields
        game_id = get_text('ID', '')
        game_title = get_text('Title', 'Unknown')
        platform_name = get_text('Platform', 'Unknown')
        genre_text = get_text('Genre', '')
        developer_text = get_text('Developer', '')
        publisher_text = get_text('Publisher', '')
        notes_text = get_text('Notes', '')
        search_text = _build_search_text(
            title=game_title,
            platform=platform_name,
            genre=genre_text,
            developer=developer_text,
            publisher=publisher_text,
            notes=notes_text,
        )
        launchbox_root = LaunchBoxPaths._get_launchbox_root_dynamic()

        # Use ImageScanner to get actual image paths with fuzzy matching
        # This handles filename sanitization mismatches automatically
        clear_logo_path = image_scanner.get_image_path(game_title, platform_name, "clear_logo")
        box_front_path = image_scanner.get_image_path(game_title, platform_name, "box_front")
        screenshot_path = image_scanner.get_image_path(game_title, platform_name, "screenshot")

        # Fall back to constructed paths if scanner not initialized (development mode)
        if not any([clear_logo_path, box_front_path, screenshot_path]):
            # Map platform names for fallback
            image_platform = platform_name
            if platform_name == "Arcade MAME":
                image_platform = "Arcade"

            # Construct fallback paths (may not exist)
            if not box_front_path:
                box_front = LaunchBoxPaths.IMAGES_DIR / image_platform / "Box - Front" / f"{game_title}-01.png"
                box_front_path = str(box_front)
            if not screenshot_path:
                screenshot = LaunchBoxPaths.IMAGES_DIR / image_platform / "Screenshot - Gameplay" / f"{game_title}-01.png"
                screenshot_path = str(screenshot)
            if not clear_logo_path:
                clear_logo = LaunchBoxPaths.IMAGES_DIR / image_platform / "Clear Logo" / f"{game_title}-01.png"
                clear_logo_path = str(clear_logo)

        video_snap_path = _resolve_video_snap_path(launchbox_root, platform_name, game_title)
        marquee_image_path = _resolve_marquee_image_path(launchbox_root, platform_name, game_title)

        # Categories (single or list)
        categories: List[str] = []
        # Single Category element
        single_cat = get_text('Category', '')
        if single_cat:
            categories.append(single_cat)
        # Categories container
        cats_elem = elem.find('Categories')
        if cats_elem is not None:
            for c in cats_elem.findall('Category'):
                if c is not None and c.text:
                    categories.append(c.text.strip())
        # De-duplicate and normalize spacing
        categories = [c for c in {c.strip(): None for c in categories if c and c.strip()}.keys()]

        return Game(
            id=game_id,
            title=game_title,
            platform=platform_name,
            genre=genre_text,
            developer=developer_text,
            publisher=publisher_text,
            year=year,
            region=get_text('Region', ''),
            notes=notes_text or None,
            search_text=search_text,
            rom_path=get_text('ApplicationPath', ''),
            emulator_id=get_text('Emulator', ''),
            application_path=get_text('ApplicationPath', ''),
            box_front_path=box_front_path,
            screenshot_path=screenshot_path,
            clear_logo_path=clear_logo_path,
            video_snap_path=video_snap_path,
            marquee_image_path=marquee_image_path,
            categories=categories or None,
        )

    def _load_mock_data(self):
        """Load mock games for development without A: drive."""
        mock_games = [
            Game(id="1", title="Street Fighter II", platform="Arcade", genre="Fighting", year=1991),
            Game(id="2", title="Pac-Man", platform="Arcade", genre="Maze", year=1980),
            Game(id="3", title="Donkey Kong", platform="Arcade", genre="Platform", year=1981),
            Game(id="4", title="Galaga", platform="Arcade", genre="Shooter", year=1981),
            Game(id="5", title="Ms. Pac-Man", platform="Arcade", genre="Maze", year=1982),
            Game(id="6", title="Mortal Kombat", platform="Arcade", genre="Fighting", year=1992),
            Game(id="7", title="Super Mario Bros.", platform="NES", genre="Platform", year=1985),
            Game(id="8", title="The Legend of Zelda", platform="NES", genre="Adventure", year=1986),
            Game(id="9", title="Metroid", platform="NES", genre="Action", year=1986),
            Game(id="10", title="Contra", platform="NES", genre="Shooter", year=1987),
            Game(id="11", title="Super Mario World", platform="SNES", genre="Platform", year=1990),
            Game(id="12", title="Sonic the Hedgehog", platform="Sega Genesis", genre="Platform", year=1991),
            Game(id="13", title="Tetris", platform="Arcade", genre="Puzzle", year=1984),
            Game(id="14", title="Space Invaders", platform="Arcade", genre="Shooter", year=1978),
            Game(id="15", title="Asteroids", platform="Arcade", genre="Shooter", year=1979),
        ]

        new_cache = {game.id: game for game in mock_games}
        platforms = ["Arcade", "NES", "SNES", "Sega Genesis"]
        genres = ["Fighting", "Maze", "Platform", "Shooter", "Adventure", "Action", "Puzzle"]
        self._build_search_index_for_cache(new_cache)
        self._build_vector_index_for_cache(new_cache)
        self._publish_state(new_cache, platforms, genres, 0, datetime.now(), False, "mock")

        logger.info(f"📦 Loaded {len(mock_games)} mock games (Drive root not available)")

    def _current_xml_signature(self) -> str:
        """Return the current platform XML signature, or empty string when unavailable."""
        try:
            # WHY [SS-LORA-FP-01]: reuse the existing LaunchBox change detector without
            # hoisting an import that would create launchbox_cache -> launchbox_parser cycle.
            from backend.services.launchbox_cache import _compute_signature, _iter_platform_xmls

            if not _iter_platform_xmls():
                return ""
            return _compute_signature()
        except Exception as exc:
            logger.warning(
                "LaunchBox XML signature unavailable; falling back to parser cache age gate: %s",
                exc,
            )
            return ""

    def _save_parser_cache_to_disk(self):
        """
        Save the current parser cache to disk for faster subsequent startups.

        The cache file includes all parsed games, platforms, genres, and metadata.
        """
        try:
            cache, platforms, genres, xml_files_parsed, last_updated, _, _ = self._state_snapshot()

            # Create cache directory if it doesn't exist
            self.CACHE_DIR.mkdir(parents=True, exist_ok=True)

            # Convert Game objects to dictionaries for JSON serialization
            cache_dict = {}
            for game_id, game in cache.items():
                cache_dict[game_id] = {
                    "id": game.id,
                    "title": game.title,
                    "platform": game.platform,
                    "genre": game.genre,
                    "developer": game.developer,
                    "publisher": game.publisher,
                    "year": game.year,
                    "region": game.region,
                    "notes": game.notes,
                    "search_text": game.search_text,
                    "rom_path": game.rom_path,
                    "emulator_id": game.emulator_id,
                    "application_path": game.application_path,
                    "box_front_path": game.box_front_path,
                    "screenshot_path": game.screenshot_path,
                    "clear_logo_path": game.clear_logo_path,
                    "video_snap_path": game.video_snap_path,
                    "marquee_image_path": game.marquee_image_path,
                }

            # Calculate parse duration (if we just parsed)
            parse_duration = 0
            if hasattr(self, '_parse_start_time'):
                parse_duration = (datetime.now() - self._parse_start_time).total_seconds()

            # Prepare cache data with metadata
            cache_data = {
                "version": "1.1",
                "created_at": datetime.now().isoformat(),
                "parse_duration_seconds": parse_duration,
                "games_count": len(cache),
                "platforms_count": len(platforms),
                "genres_count": len(genres),
                "xml_files_parsed": xml_files_parsed,
                "last_updated": last_updated.isoformat() if last_updated else None,
                "xml_signature": self._current_xml_signature(),  # WHY [SS-LORA-FP-01]: unchanged XMLs should keep the warm cache instead of paying a cold reparse.
                "cache": cache_dict,
                "platforms": platforms,
                "genres": genres,
            }

            # Write cache to disk
            with open(self.PARSER_CACHE_FILE, 'w', encoding='utf-8') as f:
                json.dump(cache_data, f, separators=(',', ':'))  # Compact JSON

            # Calculate file size for logging
            file_size_mb = os.path.getsize(self.PARSER_CACHE_FILE) / (1024 * 1024)

            logger.info(
                f"✅ Parser cache saved to disk: {self.PARSER_CACHE_FILE} "
                f"({len(cache):,} games, {file_size_mb:.1f}MB)"
            )

        except Exception as e:
            logger.error(f"Failed to save parser cache to disk: {e}")
            # Non-critical error - continue without disk cache

    def _write_parser_cache_payload_to_disk(self, cache_data: Dict[str, Any]) -> None:
        with open(self.PARSER_CACHE_FILE, 'w', encoding='utf-8') as f:
            json.dump(cache_data, f, separators=(',', ':'))

    def _load_parser_cache_from_disk(self) -> bool:
        """
        Load parser cache from disk if available and valid.

        Returns:
            True if cache was successfully loaded, False otherwise.
        """
        try:
            # Check if cache file exists
            if not self.PARSER_CACHE_FILE.exists():
                logger.info("No parser cache file found - will perform full XML parse")
                return False

            # Load cache data
            with open(self.PARSER_CACHE_FILE, 'r', encoding='utf-8') as f:
                cache_data = json.load(f)

            # Validate cache version
            cache_version = cache_data.get("version", "0.0")
            if cache_version not in ("1.0", "1.1"):
                logger.warning(f"Incompatible parser cache version {cache_version} - will reparse")
                return False

            # Check cache age
            created_at_str = cache_data.get("created_at")
            if not created_at_str:
                logger.warning("Parser cache missing creation timestamp - will reparse")
                return False

            created_at = datetime.fromisoformat(created_at_str)
            cache_age = datetime.now() - created_at

            cached_sig = cache_data.get("xml_signature")
            current_sig = self._current_xml_signature()

            if cached_sig and current_sig:
                if cached_sig != current_sig:
                    logger.info(
                        "LaunchBox XMLs changed since parser cache was written - will reparse"
                    )  # WHY [SS-LORA-FP-02]: XML edits must not stay invisible for up to 7 days.
                    return False
                if cache_age > timedelta(days=self.PARSER_CACHE_SIGNATURE_BACKSTOP_DAYS):
                    logger.info(
                        f"Parser cache matched XML signature but exceeded backstop age "
                        f"({cache_age.days}d > {self.PARSER_CACHE_SIGNATURE_BACKSTOP_DAYS}d) - periodic reparse"
                    )  # WHY [SS-LORA-FP-03]: defense-in-depth for mtime-preserving edits.
                    return False
            else:
                if cache_age > timedelta(days=self.PARSER_CACHE_MAX_AGE_DAYS):
                    logger.info(
                        f"Parser cache is stale ({cache_age.days} days old, max {self.PARSER_CACHE_MAX_AGE_DAYS}) "
                        f"- will reparse XML files"
                    )  # WHY [SS-LORA-FP-02]: legacy or signature-unavailable caches keep the old age gate.
                    return False

            # Load cache into memory
            cache_dict = cache_data.get("cache", {})

            # Normalize cached Windows paths when running under WSL
            # Ensures any A:\ absolute paths work on /mnt/a in WSL
            try:
                import platform

                def _is_wsl() -> bool:
                    try:
                        return platform.system() == 'Linux' and 'microsoft' in platform.release().lower()
                    except Exception:
                        return False

                def _normalize_path(p: str) -> str:
                    if not isinstance(p, str):
                        return p
                    # Convert absolute X:\ paths to /mnt/x POSIX when under WSL
                    # Detect generic Windows path "X:\"
                    if len(p) > 2 and p[1] == ':' and p[2] in ('\\', '/'):
                        drive = p[0].lower()
                        return p.replace(f"{p[0].upper()}:\\", f"/mnt/{drive}/").replace("\\", "/")
                    return p

                if _is_wsl() and isinstance(cache_dict, dict):
                    for _gid, entry in list(cache_dict.items()):
                        if isinstance(entry, dict):
                            for k, v in list(entry.items()):
                                if isinstance(v, str):
                                    entry[k] = _normalize_path(v)
                                elif isinstance(v, list):
                                    entry[k] = [_normalize_path(x) for x in v]
            except Exception:
                # Non-fatal; proceed with original cache if normalization fails
                pass

            cache_data, repair_stats = repair_parser_cache_payload(cache_data)
            if repair_stats.get("unrecoverable_stale_path_count", 0):
                logger.info(
                    "Parser cache contains %s unrecoverable stale LaunchBox media paths - will reparse",
                    repair_stats["unrecoverable_stale_path_count"],
                )
                self._cache_repair_stats = repair_stats
                return False

            cache_dict = cache_data.get("cache", {})
            if repair_stats.get("repaired_path_count", 0):
                self._write_parser_cache_payload_to_disk(cache_data)
                repair_stats["repair_persisted"] = True

            # Convert dictionaries back to Game objects
            new_cache: Dict[str, Game] = {}
            for game_id, game_dict in cache_dict.items():
                new_cache[game_id] = Game(**game_dict)

            for game in new_cache.values():
                self._ensure_game_search_text(game)

            # Load platforms and genres
            platforms = cache_data.get("platforms", [])
            genres = cache_data.get("genres", [])
            xml_files_parsed = cache_data.get("xml_files_parsed", 0)

            # Load last updated timestamp
            last_updated = None
            last_updated_str = cache_data.get("last_updated")
            if last_updated_str:
                last_updated = datetime.fromisoformat(last_updated_str)

            self._build_search_index_for_cache(new_cache)
            self._load_or_build_vector_index_for_cache(new_cache)
            self._publish_state(new_cache, platforms, genres, xml_files_parsed, last_updated, True, "disk")
            self._cache_repair_stats = repair_stats

            # Calculate file size for logging
            file_size_mb = os.path.getsize(self.PARSER_CACHE_FILE) / (1024 * 1024)

            logger.info(
                f"✅ Parser cache loaded from disk: {cache_data.get('games_count', 0):,} games "
                f"from {cache_data.get('platforms_count', 0)} platforms "
                f"(cache age: {cache_age.days} days, {cache_age.seconds//3600} hours, "
                f"file size: {file_size_mb:.1f}MB)"
            )

            return True

        except json.JSONDecodeError as e:
            logger.error(f"Parser cache file is corrupted: {e}")
            return False
        except Exception as e:
            logger.error(f"Failed to load parser cache from disk: {e}")
            return False

    # Public API

    def load_external_games(self, games: List[Game], source: str) -> dict:
        """Replace parser cache with a verified external LaunchBox snapshot."""
        if not games:
            raise ValueError("External LaunchBox snapshot contained no games")

        new_cache = {game.id: game for game in games if game.id and game.title}
        if not new_cache:
            raise ValueError("External LaunchBox snapshot had no usable games")

        platforms = sorted({game.platform for game in new_cache.values() if game.platform})
        genres = sorted({game.genre for game in new_cache.values() if game.genre})
        self._build_search_index_for_cache(new_cache)
        self._build_vector_index_for_cache(new_cache)
        self._publish_state(new_cache, platforms, genres, 0, datetime.now(), source == "plugin_cache", source)

        logger.info("Loaded LaunchBox parser cache from %s: %s games", source, len(new_cache))
        return self.get_cache_stats()

    def _ensure_initialized(self):
        """Ensure parser is initialized (thread-safe lazy loading)."""
        if not self._has_cache():
            with self._lock:
                if not self._cache:  # Double-check pattern
                    self.initialize()

    def _resolve_game_application_path(self, game: Game) -> Optional[Path]:
        """Resolve a game's LaunchBox application path against the LaunchBox root."""
        raw_path = (game.application_path or game.rom_path or "").strip().strip('"')
        if not raw_path:
            return None

        candidate = Path(raw_path)
        if not candidate.is_absolute():
            launchbox_root = LaunchBoxPaths._get_launchbox_root_dynamic()
            candidate = (launchbox_root / raw_path).resolve()

        return candidate

    def _is_hidden_missing_ps2_game(self, game: Game) -> bool:
        """Hide PS2 entries from the GUI when their listed ROM path is missing on disk."""
        if not game or game.platform != self.HIDDEN_MISSING_PS2_PLATFORM:
            return False

        resolved_path = self._resolve_game_application_path(game)
        return resolved_path is None or not resolved_path.exists()

    @staticmethod
    def _is_lora_excluded_platform(platform_name: Optional[str]) -> bool:
        normalized = (platform_name or "").strip().lower()
        if not normalized:
            return False
        if normalized in LORA_EXCLUDED_PLATFORM_EXACT:
            return True
        return LORA_EXCLUDED_PLATFORM_TOKEN in normalized

    def _get_visible_games(self, exclude_lora_specialized: bool = False) -> List[Game]:
        """Return cached games after applying panel visibility filtering."""
        cache, *_ = self._state_snapshot()
        return self._visible_games_from_cache(cache, exclude_lora_specialized=exclude_lora_specialized)

    def _visible_games_from_cache(self, cache: Dict[str, Game], exclude_lora_specialized: bool = False) -> List[Game]:
        """Return visible games from a stable cache snapshot."""
        results = [game for game in cache.values() if not self._is_hidden_missing_ps2_game(game)]
        if exclude_lora_specialized:
            results = [
                game for game in results
                if not self._is_lora_excluded_platform(getattr(game, "platform", ""))
            ]
        return results

    def get_all_games(self, exclude_lora_specialized: bool = False) -> List[Game]:
        """Get all games from cache."""
        self._ensure_initialized()
        return self._get_visible_games(exclude_lora_specialized=exclude_lora_specialized)

    def get_paginated_games(
        self,
        platform: Optional[str] = None,
        genre: Optional[str] = None,
        search: Optional[str] = None,
        year_min: Optional[int] = None,
        year_max: Optional[int] = None,
        sort_by: str = 'title',
        sort_order: str = 'asc',
        page: int = 1,
        limit: int = 50,
        exclude_lora_specialized: bool = False,
    ) -> Dict[str, Any]:
        """
        Filter, sort, and paginate games from the cache.
        Returns a dictionary containing the list of games for the page and the total count.
        """
        self._ensure_initialized()

        cache, platforms, _, _, _, _, _ = self._state_snapshot()

        # Start with all games
        results = self._visible_games_from_cache(cache, exclude_lora_specialized=exclude_lora_specialized)

        # Apply filters
        if platform:
            canonical_platform, platform_matched = resolve_platform_filter(platform, platforms)
            if not platform_matched:
                logger.info("Unknown LaunchBox platform filter returned no games: requested=%r", platform)
                results = []
            elif canonical_platform is not None:
                if canonical_platform != platform:
                    logger.debug("Normalized LaunchBox platform filter: requested=%r canonical=%r", platform, canonical_platform)
                platform_key = canonical_platform.casefold()
                results = [g for g in results if g.platform and g.platform.casefold() == platform_key]
        
        if genre:
            genre_lower = genre.lower()
            results = [g for g in results if g.genre and g.genre.lower() == genre_lower]

        preserve_search_rank = False
        if search:
            preserve_search_rank = search_index.is_built
            results = self._apply_search_filter(results, search)

        # Apply year range filter (inclusive)
        if year_min is not None:
            try:
                year_min_int = int(year_min)
            except (TypeError, ValueError):
                year_min_int = None
            if year_min_int is not None:
                results = [g for g in results if isinstance(g.year, int) and g.year >= year_min_int]

        if year_max is not None:
            try:
                year_max_int = int(year_max)
            except (TypeError, ValueError):
                year_max_int = None
            if year_max_int is not None:
                results = [g for g in results if isinstance(g.year, int) and g.year <= year_max_int]
        
        # Apply sorting
        if sort_by and not (preserve_search_rank and sort_by == 'title' and sort_order == 'asc'):
            # Safely get attribute, default to empty string for sorting
            results.sort(
                key=lambda g: (getattr(g, sort_by, None) or '').lower() if isinstance(getattr(g, sort_by, None), str) else getattr(g, sort_by, 0) or 0,
                reverse=(sort_order == 'desc')
            )

        # Get total count before pagination
        total_games = len(results)

        # Apply pagination
        start_index = (page - 1) * limit
        end_index = start_index + limit
        paginated_results = results[start_index:end_index]

        return {
            "games": paginated_results,
            "total": total_games,
            "page": page,
            "limit": limit
        }

    def get_game_by_id(self, game_id: str) -> Optional[Game]:
        """Get single game by ID."""
        self._ensure_initialized()
        with self._lock:
            game = self._cache.get(game_id)
        if game and self._is_hidden_missing_ps2_game(game):
            return None
        return game

    def get_platforms(self, exclude_lora_specialized: bool = False) -> List[str]:
        """Get list of all platforms."""
        self._ensure_initialized()
        cache, platforms, _, _, _, _, _ = self._state_snapshot()
        if not exclude_lora_specialized:
            return platforms
        return sorted({
            game.platform
            for game in self._visible_games_from_cache(cache, exclude_lora_specialized=True)
            if getattr(game, "platform", None)
        })

    def get_genres(self, exclude_lora_specialized: bool = False) -> List[str]:
        """Get list of all genres."""
        self._ensure_initialized()
        cache, _, genres, _, _, _, _ = self._state_snapshot()
        if not exclude_lora_specialized:
            return genres
        return sorted({
            game.genre
            for game in self._visible_games_from_cache(cache, exclude_lora_specialized=True)
            if getattr(game, "genre", None)
        })

    def filter_games(
        self,
        platform: Optional[str] = None,
        genre: Optional[str] = None,
        decade: Optional[int] = None,
        search: Optional[str] = None,
        exclude_lora_specialized: bool = False,
    ) -> List[Game]:
        """
        Filter games by multiple criteria.

        Args:
            platform: Filter by exact platform name
            genre: Filter by exact genre name
            decade: Filter by decade (e.g., 1980 for 1980-1989)
            search: Search in title, developer, publisher (case-insensitive)

        Returns:
            Filtered list of games
        """
        self._ensure_initialized()
        cache, platforms, _, _, _, _, _ = self._state_snapshot()
        results = self._visible_games_from_cache(cache, exclude_lora_specialized=exclude_lora_specialized)

        if platform:
            canonical_platform, platform_matched = resolve_platform_filter(platform, platforms)
            if not platform_matched:
                logger.info("Unknown LaunchBox platform filter returned no games: requested=%r", platform)
                results = []
            elif canonical_platform is not None:
                if canonical_platform != platform:
                    logger.debug("Normalized LaunchBox platform filter: requested=%r canonical=%r", platform, canonical_platform)
                platform_key = canonical_platform.casefold()
                results = [g for g in results if g.platform and g.platform.casefold() == platform_key]

        if genre:
            results = [g for g in results if g.genre == genre]

        if decade:
            decade_end = decade + 10
            results = [g for g in results if g.year and decade <= g.year < decade_end]

        if search:
            results = self._apply_search_filter(results, search)

        return results

    def get_random_game(self, **filter_kwargs) -> Optional[Game]:
        """Get random game, optionally filtered."""
        filtered = self.filter_games(**filter_kwargs)
        return random.choice(filtered) if filtered else None

    def get_cache_stats(self, exclude_lora_specialized: bool = False) -> dict:
        """Get cache statistics for debugging."""
        self._ensure_initialized()
        cache, _, _, xml_files_parsed, last_updated, loaded_from_disk, library_source = self._state_snapshot()
        visible_games = self._visible_games_from_cache(cache, exclude_lora_specialized=exclude_lora_specialized)
        visible_platforms = {
            game.platform
            for game in visible_games
            if getattr(game, "platform", None)
        }
        visible_genres = {
            game.genre
            for game in visible_games
            if getattr(game, "genre", None)
        }

        # Check if cache file exists and get its info
        cache_file_info = {}
        if self.PARSER_CACHE_FILE.exists():
            try:
                file_stat = self.PARSER_CACHE_FILE.stat()
                cache_file_info = {
                    "cache_file_exists": True,
                    "cache_file_size_mb": file_stat.st_size / (1024 * 1024),
                    "cache_file_modified": datetime.fromtimestamp(file_stat.st_mtime).isoformat()
                }
            except Exception:
                cache_file_info = {"cache_file_exists": False}
        else:
            cache_file_info = {"cache_file_exists": False}

        real_external_source = library_source in {"plugin_bridge", "plugin_cache"}
        mock_data = library_source == "mock" or (
            not real_external_source and (not is_on_a_drive() or xml_files_parsed == 0)
        )

        return {
            "total_games": len(visible_games),
            "hidden_missing_ps2_games": sum(1 for game in cache.values() if self._is_hidden_missing_ps2_game(game)),
            "hidden_lora_specialized_games": sum(
                1 for game in cache.values()
                if self._is_lora_excluded_platform(getattr(game, "platform", ""))
            ),
            "platforms_count": len(visible_platforms),
            "genres_count": len(visible_genres),
            "xml_files_parsed": xml_files_parsed,
            "last_updated": last_updated.isoformat() if last_updated else None,
            "is_mock_data": mock_data,
            "a_drive_status": LaunchBoxPaths.get_status_message(),
            "cache_source": library_source or ("disk" if loaded_from_disk else "xml_parse"),
            "loaded_from_disk": loaded_from_disk,
            **cache_file_info,
            "cache_max_age_days": self.PARSER_CACHE_MAX_AGE_DAYS,
            **self._cache_repair_stats,
        }


# Singleton instance
parser = LaunchBoxParser()
