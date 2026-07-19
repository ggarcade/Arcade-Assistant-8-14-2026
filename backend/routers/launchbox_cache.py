from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
import subprocess
import sys
import logging
from pathlib import Path

from backend.services import launchbox_cache as lb
from backend.services.launchbox_json_cache import json_cache
from backend.services.launchbox_parser import parser
from backend.services.image_scanner import scanner as image_scanner

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/launchbox/cache", tags=["launchbox-cache"])


@router.get("/status")
def cache_status():
    """Get combined cache status from both parser and JSON cache."""
    parser_status = lb.status()
    json_status = json_cache.get_cache_stats()
    return {
        "parser": parser_status,
        "json_cache": json_status,
    }


@router.post("/revalidate")
async def cache_revalidate():
    """Full deep revalidate: JSON cache + parser XML cache + image scanner cache.

    This is the handler behind the 'CACHE FRESH' button in the UI.
    It ensures that newly added games, artwork, and metadata all appear
    without requiring a server restart.
    """
    results = {}

    # 1. Revalidate the lightweight JSON cache (fast)
    try:
        results["json_cache"] = lb.revalidate()
    except Exception as e:
        logger.error(f"JSON cache revalidate failed: {e}")
        results["json_cache"] = {"error": str(e)}

    # 2. Rebuild the parser XML cache (re-parses all platform XMLs, saves to disk)
    try:
        def _rebuild_parser():
            parser._cache.clear()
            parser._platforms = []
            parser._genres = []
            parser._xml_files_parsed = 0
            parser._loaded_from_disk = False
            parser._last_updated = None
            parser._initialized = False if hasattr(parser, '_initialized') else None
            parser.initialize()
            return parser.get_cache_stats()

        parser_stats = await run_in_threadpool(_rebuild_parser)
        results["parser_rebuild"] = {
            "success": True,
            "total_games": parser_stats.get("total_games", 0),
            "platforms_count": parser_stats.get("platforms_count", 0),
            "cache_source": parser_stats.get("cache_source", "unknown"),
        }
    except Exception as e:
        logger.error(f"Parser cache rebuild failed: {e}")
        results["parser_rebuild"] = {"success": False, "error": str(e)}

    # 3. Rebuild the image scanner cache (rescans all image directories, saves to disk)
    try:
        await run_in_threadpool(image_scanner.refresh_cache)
        img_stats = image_scanner.get_cache_stats()
        results["image_scanner_rebuild"] = {
            "success": True,
            "images_found": img_stats.get("images_found", 0),
            "platforms_scanned": img_stats.get("platforms_scanned", 0),
            "scan_duration": img_stats.get("scan_duration", 0),
        }
    except Exception as e:
        logger.error(f"Image scanner rebuild failed: {e}")
        results["image_scanner_rebuild"] = {"success": False, "error": str(e)}

    # Build summary for the frontend
    total_games = results.get("parser_rebuild", {}).get("total_games", 0)
    total_images = results.get("image_scanner_rebuild", {}).get("images_found", 0)

    return {
        "reloaded": True,
        "after": {"size": total_games},
        "summary": f"Rebuilt: {total_games} games, {total_images} images",
        "details": results,
    }


@router.post("/reload")
def cache_reload():
    return lb.force_reload()


@router.post("/rebuild")
def cache_rebuild():
    """
    Rebuild the JSON cache from LaunchBox XML files.
    
    This runs the cache builder script and reloads the in-memory cache.
    Use this after adding new games to LaunchBox.
    """
    try:
        # Find the cache builder script
        project_root = Path(__file__).parent.parent.parent
        script_path = project_root / "scripts" / "build_launchbox_cache.py"
        
        if not script_path.exists():
            return {
                "success": False,
                "error": f"Cache builder script not found at {script_path}"
            }
        
        # Run the cache builder
        result = subprocess.run(
            [sys.executable, str(script_path)],
            capture_output=True,
            text=True,
            timeout=120  # 2 minute timeout
        )
        
        if result.returncode != 0:
            return {
                "success": False,
                "error": "Cache builder failed",
                "stderr": result.stderr[-500:] if result.stderr else None
            }
        
        # Reload the JSON cache in memory
        json_cache.reload()
        stats = json_cache.get_cache_stats()
        
        return {
            "success": True,
            "message": "JSON cache rebuilt and reloaded",
            "stats": stats
        }
        
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "error": "Cache builder timed out after 120 seconds"
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e)
        }

