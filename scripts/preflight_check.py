#!/usr/bin/env python3
"""
Arcade Assistant startup preflight.

This legacy support check is intentionally small and console-safe. The
production desktop launcher now delegates to start-aa.bat, but support docs and
older operator habits still call this script directly when a cabinet does not
boot cleanly.

Exit codes:
  0 = all checks passed
  1 = critical failure
  2 = warnings only
"""

from __future__ import annotations

import contextlib
import io
import logging
import os
import socket
import sys
import warnings
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
os.chdir(PROJECT_ROOT)
sys.path.insert(0, str(PROJECT_ROOT))


class Colors:
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    CYAN = "\033[96m"
    BOLD = "\033[1m"
    RESET = "\033[0m"


def configure_console_output() -> None:
    """Keep startup diagnostics printable on older Windows code pages."""
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def pause_if_interactive() -> None:
    """Pause only when explicitly requested by an operator."""
    if "--pause" not in sys.argv:
        return
    try:
        input("Press Enter to continue...")
    except EOFError:
        pass


def print_header() -> None:
    print(
        f"""
{Colors.CYAN}{Colors.BOLD}==============================================================
           ARCADE ASSISTANT - STARTUP PREFLIGHT
=============================================================={Colors.RESET}
"""
    )


def check_pass(message: str) -> None:
    print(f"  {Colors.GREEN}[PASS]{Colors.RESET} {message}")


def check_warn(message: str) -> None:
    print(f"  {Colors.YELLOW}[WARN]{Colors.RESET} {message}")


def check_fail(message: str) -> None:
    print(f"  {Colors.RED}[FAIL]{Colors.RESET} {message}")


def section(title: str) -> None:
    print(f"\n{Colors.BOLD}[{title}]{Colors.RESET}")


@contextlib.contextmanager
def quiet_imports():
    """Suppress noisy module import output while preserving useful failures."""
    old_stdout = sys.stdout
    old_stderr = sys.stderr
    old_level = logging.root.level
    logging.root.setLevel(logging.ERROR)
    warnings.filterwarnings("ignore")
    sys.stdout = io.StringIO()
    sys.stderr = io.StringIO()
    try:
        yield
    finally:
        sys.stdout = old_stdout
        sys.stderr = old_stderr
        logging.root.setLevel(old_level)


def check_python_version() -> bool:
    section("Python Version")
    major, minor = sys.version_info[:2]
    if major >= 3 and minor >= 9:
        check_pass(f"Python {major}.{minor} (3.9+ required)")
        return True
    check_fail(f"Python {major}.{minor} is too old. Requires 3.9+")
    return False


def check_env_file() -> bool:
    section("Environment")
    if (PROJECT_ROOT / ".env").exists():
        check_pass(".env file found")
        return True
    check_fail(".env file missing - run install-cabinet.bat first")
    return False


def check_a_drive() -> bool:
    section("A: Drive")
    if os.name != "nt":
        check_warn("Not on Windows - skipping A: drive check")
        return True

    a_drive = Path("A:/")
    if not a_drive.exists():
        check_fail("A: drive not accessible - game library will not load")
        return False

    check_pass("A: drive accessible")
    launchbox_path = Path("A:/LaunchBox")
    if launchbox_path.exists():
        check_pass("LaunchBox folder found")
    else:
        check_warn("LaunchBox folder not found at A:/LaunchBox")
    return True


def check_backend_imports() -> tuple[bool, list[str]]:
    section("Backend Imports")
    errors: list[str] = []
    critical_modules = [
        ("backend.constants.paths", "Path constants"),
        ("backend.services.policies", "Security policies"),
        ("backend.services.audit_log", "Audit logging"),
        ("backend.services.launchbox_parser", "LaunchBox parser"),
        ("backend.services.launchbox_json_cache", "Game cache"),
        ("backend.services.launcher", "Game launcher"),
        ("backend.routers.launchbox", "LaunchBox router"),
        ("backend.routers.scorekeeper", "ScoreKeeper router"),
        ("backend.routers.controller", "Controller router"),
    ]

    all_ok = True
    for module_name, friendly_name in critical_modules:
        try:
            with quiet_imports():
                __import__(module_name)
            check_pass(friendly_name)
        except ImportError as exc:
            check_fail(f"{friendly_name}: {exc}")
            errors.append(f"{module_name}: {exc}")
            all_ok = False
        except Exception as exc:
            check_fail(f"{friendly_name}: {type(exc).__name__}: {exc}")
            errors.append(f"{module_name}: {exc}")
            all_ok = False

    if all_ok:
        try:
            with quiet_imports():
                from backend.app import app as _app  # noqa: F401
            check_pass("Full backend app loads successfully")
        except Exception as exc:
            check_fail(f"Backend app failed to load: {exc}")
            errors.append(f"backend.app: {exc}")
            all_ok = False

    return all_ok, errors


def check_node_gateway() -> bool:
    section("Gateway (Node.js)")
    gateway_dir = PROJECT_ROOT / "gateway"
    if not gateway_dir.exists():
        check_fail("gateway/ folder not found")
        return False

    if not (gateway_dir / "server.js").exists():
        check_fail("gateway/server.js not found")
        return False
    check_pass("gateway/server.js exists")

    if (gateway_dir / "node_modules").exists() or (PROJECT_ROOT / "node_modules").exists():
        check_pass("node_modules installed")
        return True

    check_warn("node_modules missing - run npm install")
    return False


def check_game_cache() -> bool:
    section("Game Cache")
    cache_path = Path("A:/.aa/launchbox_games.json")
    if not cache_path.exists():
        check_warn("Game cache not found - first LaunchBox load will be slower")
        print("       Run: python scripts/build_launchbox_cache.py")
        return True

    try:
        size_mb = cache_path.stat().st_size / (1024 * 1024)
        check_pass(f"Game cache exists ({size_mb:.1f} MB)")
    except Exception:
        check_warn("Game cache exists but size could not be read")
    return True


def check_ports() -> bool:
    section("Network Ports")
    all_free = True
    for port, name in [(8000, "Backend"), (8787, "Gateway")]:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind(("127.0.0.1", port))
            check_pass(f"Port {port} ({name}) is available")
        except OSError:
            check_warn(f"Port {port} ({name}) may already be in use")
            all_free = False
        finally:
            sock.close()
    return all_free


def run_preflight() -> int:
    print_header()
    critical_failures: list[str] = []
    warnings_found: list[str] = []

    if not check_python_version():
        critical_failures.append("Python version")
    if not check_env_file():
        critical_failures.append(".env file")
    if not check_a_drive():
        warnings_found.append("A: drive")

    backend_ok, backend_errors = check_backend_imports()
    if not backend_ok:
        critical_failures.append("Backend imports")
        print(f"\n{Colors.RED}Backend import errors:{Colors.RESET}")
        for error in backend_errors:
            print(f"  - {error}")

    if not check_node_gateway():
        warnings_found.append("Gateway dependencies")

    check_game_cache()
    check_ports()

    print(f"\n{Colors.BOLD}{'=' * 60}{Colors.RESET}")
    if critical_failures:
        print(f"\n{Colors.RED}{Colors.BOLD}PRE-FLIGHT FAILED{Colors.RESET}")
        print("\nCritical issues that must be fixed:")
        for issue in critical_failures:
            print(f"  - {issue}")
        print(f"\n{Colors.YELLOW}The backend may not start until these are resolved.{Colors.RESET}")
        return 1

    if warnings_found:
        print(f"\n{Colors.YELLOW}{Colors.BOLD}PRE-FLIGHT PASSED WITH WARNINGS{Colors.RESET}")
        print("\nSome features may not work:")
        for issue in warnings_found:
            print(f"  - {issue}")
        print(f"\n{Colors.GREEN}You can still try starting Arcade Assistant.{Colors.RESET}")
        return 2

    print(f"\n{Colors.GREEN}{Colors.BOLD}ALL PRE-FLIGHT CHECKS PASSED{Colors.RESET}")
    print(f"\n{Colors.CYAN}Ready to start Arcade Assistant.{Colors.RESET}")
    return 0


if __name__ == "__main__":
    configure_console_output()
    try:
        exit_code = run_preflight()
        print()
        pause_if_interactive()
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print("\n\nCancelled.")
        sys.exit(1)
    except Exception as exc:
        print(f"\n{Colors.RED}Pre-flight check crashed: {exc}{Colors.RESET}")
        import traceback

        traceback.print_exc()
        pause_if_interactive()
        sys.exit(1)
