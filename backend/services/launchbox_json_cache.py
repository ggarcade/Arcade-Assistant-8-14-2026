"""
LaunchBox JSON Cache Loader

Provides fast game data access by loading from pre-built JSON cache
instead of parsing XML files at runtime.

Usage:
    from backend.services.launchbox_json_cache import json_cache
    games = json_cache.get_all_games()
"""

import os
import json
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
import threading

from backend.services.platform_names import resolve_platform_filter

logger = logging.getLogger(__name__)


class LaunchBoxJSONCache:
    """
    JSON-based game cache for fast startup and queries.
    
    Falls back to XML parser if JSON cache is unavailable.
    """
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._games: List[Dict[str, Any]] = []
        self._games_by_id: Dict[str, Dict[str, Any]] = {}
        self._platforms: List[str] = []
        self._genres: List[str] = []
        self._metadata: Dict[str, Any] = {}
        self._loaded = False
        self._initialized = True
    
    def _get_cache_path(self) -> Path:
        """Get path to JSON cache file. No CWD fallback per Slice 2 contract."""
        from backend.constants.drive_root import get_drive_root
        try:
            aa_drive_root = str(get_drive_root(allow_cwd_fallback=False))
        except Exception as exc:
            logger.warning("AA drive root unavailable while resolving LaunchBox JSON cache path: %s", exc)
            # Return sentinel that will fail to load cache (not a silent CWD)
            aa_drive_root = "<AA_DRIVE_ROOT_NOT_SET>"
        return Path(aa_drive_root) / '.aa' / 'launchbox_games.json'

    @staticmethod
    def _format_mtime(timestamp: float) -> str:
        """Format file mtimes for cache freshness logs."""
        return datetime.fromtimestamp(timestamp).astimezone().isoformat(timespec='seconds')

    def _get_newest_platform_xml_mtime(self) -> Optional[Tuple[Path, float]]:
        """Return the newest platform XML mtime without parsing XML contents."""
        from backend.constants.a_drive_paths import LaunchBoxPaths

        xml_files = LaunchBoxPaths.get_platform_xml_files()
        if not xml_files:
            logger.warning(
                "No LaunchBox platform XML files found while checking JSON cache freshness: platforms_dir=%s",
                LaunchBoxPaths.PLATFORMS_DIR,
            )
            return None

        newest_xml_path: Optional[Path] = None
        newest_xml_mtime: Optional[float] = None
        for xml_path in xml_files:
            try:
                xml_mtime = xml_path.stat().st_mtime
            except OSError as exc:
                logger.warning(
                    "Could not stat LaunchBox platform XML during JSON cache freshness check: xml_path=%s error=%s",
                    xml_path,
                    exc,
                )
                continue

            if newest_xml_mtime is None or xml_mtime > newest_xml_mtime:
                newest_xml_path = xml_path
                newest_xml_mtime = xml_mtime

        if newest_xml_path is None or newest_xml_mtime is None:
            logger.error("Could not stat any LaunchBox platform XML files; JSON cache freshness cannot be trusted")
            return None

        return newest_xml_path, newest_xml_mtime

    def _current_xml_signature(self) -> str:
        """Return the LaunchBox XML signature used by the parser cache layer."""
        try:
            from backend.services.launchbox_cache import _compute_signature

            return _compute_signature()
        except Exception as exc:
            logger.warning("LaunchBox JSON cache status could not compute XML signature: %s", exc)
            return ""

    def get_status(self) -> Dict[str, Any]:
        """Return JSON cache status without loading, reparsing, or rebuilding."""
        cache_path = self._get_cache_path()
        with self._lock:
            loaded = self._loaded
            in_memory_games = len(self._games)
            in_memory_platforms = len(self._platforms)
            in_memory_genres = len(self._genres)
            cache_version = self._metadata.get("version", "unknown")
            generated_at = self._metadata.get("generated_at")
            source = "json_cache" if self._metadata else "not_loaded"

        status: Dict[str, Any] = {
            "cache_path": str(cache_path),
            "exists": cache_path.exists(),
            "loaded": loaded,
            "in_memory_games": in_memory_games,
            "in_memory_platforms": in_memory_platforms,
            "in_memory_genres": in_memory_genres,
            "cache_version": cache_version,
            "generated_at": generated_at,
            "source": source,
            "stale": False,
            "staleness_reason": None,
            "xml_signature": self._current_xml_signature(),
        }

        if cache_path.exists():
            try:
                cache_stat = cache_path.stat()
                status.update({
                    "cache_mtime": self._format_mtime(cache_stat.st_mtime),
                    "cache_mtime_epoch": cache_stat.st_mtime,
                    "cache_file_size_mb": cache_stat.st_size / (1024 * 1024),
                })
            except OSError as exc:
                logger.warning("Could not stat LaunchBox JSON cache status path: cache_path=%s error=%s", cache_path, exc)
                status.update({
                    "stale": True,
                    "staleness_reason": "cache_stat_failed",
                    "cache_stat_error": str(exc),
                })
                return status
        else:
            status.update({
                "stale": True,
                "staleness_reason": "cache_missing",
            })
            return status

        newest_platform_xml = self._get_newest_platform_xml_mtime()
        if newest_platform_xml is None:
            status.update({
                "xml_freshness_known": False,
                "stale": True,
                "staleness_reason": "xml_mtime_unavailable",
            })
            return status

        newest_xml_path, newest_xml_mtime = newest_platform_xml
        status.update({
            "xml_freshness_known": True,
            "newest_xml": str(newest_xml_path),
            "newest_xml_mtime": self._format_mtime(newest_xml_mtime),
            "newest_xml_mtime_epoch": newest_xml_mtime,
        })

        cache_mtime = status.get("cache_mtime_epoch")
        if isinstance(cache_mtime, (int, float)) and cache_mtime < newest_xml_mtime:
            status.update({
                "stale": True,
                "staleness_reason": "cache_older_than_platform_xml",
            })

        return status
    
    def _ensure_loaded(self) -> None:
        """Load cache from disk if not already loaded."""
        if self._loaded:
            return
        
        with self._lock:
            if self._loaded:
                return
            
            cache_path = self._get_cache_path()
            
            if not cache_path.exists():
                logger.warning("JSON cache not found at %s, falling back to parser cache", cache_path)
                self._load_from_parser(force_xml_reparse=False)
                return

            newest_platform_xml = self._get_newest_platform_xml_mtime()
            if newest_platform_xml is not None:
                newest_xml_path, newest_xml_mtime = newest_platform_xml
                try:
                    cache_mtime = cache_path.stat().st_mtime
                except OSError as exc:
                    logger.warning(
                        "JSON cache exists but cannot be statted, rebuilding from platform XMLs: cache_path=%s error=%s",
                        cache_path,
                        exc,
                    )
                    self._load_from_parser(force_xml_reparse=False)
                    return

                if cache_mtime < newest_xml_mtime:
                    # WHY [LORA-LOAD-MENU-01]: stale status is visible, but GET/status must not force a 4-minute reparse.
                    logger.warning(
                        "LaunchBox JSON cache stale; loading existing JSON until explicit rebuild: cache_path=%s cache_mtime=%s "
                        "newest_xml=%s newest_xml_mtime=%s",
                        cache_path,
                        self._format_mtime(cache_mtime),
                        newest_xml_path,
                        self._format_mtime(newest_xml_mtime),
                    )
            else:
                logger.warning(
                    "Loading JSON cache without XML freshness proof because no platform XML mtimes were available: cache_path=%s",
                    cache_path,
                )
            
            try:
                logger.info(f"Loading JSON cache from {cache_path}...")
                start = datetime.now()
                
                with open(cache_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                self._metadata = data.get('metadata', {})
                self._platforms = data.get('platforms', [])
                self._genres = data.get('genres', [])
                self._games = data.get('games', [])
                
                # Build ID lookup index
                self._games_by_id = {g['id']: g for g in self._games if g.get('id')}
                
                elapsed = (datetime.now() - start).total_seconds()
                logger.info(
                    f"✅ JSON cache loaded: {len(self._games)} games, "
                    f"{len(self._platforms)} platforms in {elapsed:.2f}s"
                )
                self._loaded = True
                
            except Exception:
                logger.exception("Failed to load JSON cache from %s, falling back to parser cache", cache_path)
                self._load_from_parser(force_xml_reparse=False)
    
    def _load_from_parser(self, force_xml_reparse: bool = False) -> None:
        """Fallback: load data from XML parser."""
        try:
            from backend.services.launchbox_parser import parser

            if force_xml_reparse:
                logger.warning("Forcing LaunchBox XML reparse so parser disk cache cannot mask newer platform XMLs")
                # WHY [LORA-LOAD-MENU-01]: parser rebuilds are copy-on-write; no private cache reset is needed.
                parser._parse_all_platforms()
            else:
                parser.initialize()
            
            games = parser.get_all_games()
            self._games = [self._serialize_game(g) for g in games]
            self._games_by_id = {g['id']: g for g in self._games if g.get('id')}
            self._platforms = parser.get_platforms()
            self._genres = parser.get_genres()
            self._loaded = True
            
            logger.info(f"Loaded {len(self._games)} games from XML parser (fallback)")
            
        except Exception:
            logger.exception("Parser fallback failed while rebuilding LaunchBox JSON cache")
            self._loaded = False
            raise
    
    def _serialize_game(self, game) -> Dict[str, Any]:
        """Serialize a Game model to dict."""
        return {
            'id': game.id,
            'title': game.title,
            'sort_title': (game.title or '').lower(),
            'platform': game.platform,
            'year': game.year,
            'genre': game.genre,
            'developer': game.developer,
            'publisher': game.publisher,
            'region': game.region,
            'clear_logo_path': game.clear_logo_path,
            'box_front_path': game.box_front_path,
            'screenshot_path': game.screenshot_path,
            'rom_path': game.rom_path,
            'application_path': game.application_path,
            'emulator_id': game.emulator_id,
            'categories': game.categories or [],
        }
    
    def get_all_games(self) -> List[Dict[str, Any]]:
        """Get all games from cache."""
        self._ensure_loaded()
        return self._games
    
    def get_game_by_id(self, game_id: str) -> Optional[Dict[str, Any]]:
        """Get single game by ID."""
        self._ensure_loaded()
        return self._games_by_id.get(game_id)
    
    def get_platforms(self) -> List[str]:
        """Get list of all platforms."""
        self._ensure_loaded()
        return self._platforms
    
    def get_genres(self) -> List[str]:
        """Get list of all genres."""
        self._ensure_loaded()
        return self._genres
    
    def filter_games(
        self,
        platform: Optional[str] = None,
        genre: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Filter games by criteria.
        
        Args:
            platform: Filter by platform name
            genre: Filter by genre name
            search: Search in title (case-insensitive)
            limit: Maximum results
        
        Returns:
            Filtered list of games
        """
        self._ensure_loaded()
        
        results = self._games
        
        if platform and platform.lower() != 'all':
            canonical_platform, platform_matched = resolve_platform_filter(platform, self._platforms)
            if not platform_matched:
                logger.info("Unknown LaunchBox JSON platform filter returned no games: requested=%r", platform)
                results = []
            elif canonical_platform is not None:
                if canonical_platform != platform:
                    logger.debug("Normalized LaunchBox JSON platform filter: requested=%r canonical=%r", platform, canonical_platform)
                platform_key = canonical_platform.casefold()
                results = [
                    g for g in results
                    if isinstance(g.get('platform'), str) and g.get('platform').casefold() == platform_key
                ]
        
        if genre and genre.lower() != 'all':
            results = [g for g in results if g.get('genre') == genre]
        
        if search:
            search_lower = search.lower()
            results = [g for g in results if search_lower in (g.get('title') or '').lower()]
        
        return results[:limit]
    
    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        self._ensure_loaded()
        status = self.get_status()
        return {
            'total_games': len(self._games),
            'platforms_count': len(self._platforms),
            'genres_count': len(self._genres),
            'cache_version': self._metadata.get('version', 'unknown'),
            'generated_at': self._metadata.get('generated_at'),
            'source': 'json_cache' if self._metadata else 'parser_fallback',
            'cache_path': status.get('cache_path'),
            'stale': status.get('stale', False),
            'staleness_reason': status.get('staleness_reason'),
            'newest_xml': status.get('newest_xml'),
            'newest_xml_mtime': status.get('newest_xml_mtime'),
        }
    
    def reload(self) -> None:
        """Force reload cache from disk."""
        with self._lock:
            self._loaded = False
            self._games = []
            self._games_by_id = {}
            self._platforms = []
            self._genres = []
            self._metadata = {}
        self._ensure_loaded()


# Singleton instance
json_cache = LaunchBoxJSONCache()
