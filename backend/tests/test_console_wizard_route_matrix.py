from fastapi import FastAPI

from backend.routers import console, console_wizard, dewey, wiz


def test_active_console_wizard_route_matrix_is_present_in_openapi() -> None:
    app = FastAPI()
    app.include_router(console_wizard.router, prefix="/api")
    app.include_router(console.router, prefix="/api/local/console")
    app.include_router(dewey.router)
    app.include_router(wiz.router, prefix="/api/local/wiz")
    paths = app.openapi()["paths"]

    expected = {
        ("get", "/api/local/console_wizard/emulators"),
        ("get", "/api/local/console_wizard/health"),
        ("get", "/api/local/console_wizard/devices"),
        ("get", "/api/local/console_wizard/controllers/all"),
        ("get", "/api/local/console_wizard/cabinet-context"),
        ("get", "/api/local/console_wizard/status/chuck"),
        ("post", "/api/local/console_wizard/generate-configs"),
        ("post", "/api/local/console_wizard/auto-configure-all"),
        ("post", "/api/local/console_wizard/sync-from-chuck"),
        ("post", "/api/local/console_wizard/set-defaults"),
        ("post", "/api/local/console_wizard/restore/{emulator}"),
        ("post", "/api/local/console_wizard/restore-all"),
        ("get", "/api/local/console_wizard/controller-config-preview/{emulator}"),
        ("post", "/api/local/console_wizard/controller-config-apply/{emulator}"),
        ("post", "/api/local/console_wizard/controller-config-restore/{emulator}"),
        ("post", "/api/local/console_wizard/pcsx2/keyboard/preview"),
        ("post", "/api/local/console_wizard/pcsx2/keyboard/apply"),
        ("post", "/api/local/console_wizard/pcsx2/keyboard/restore"),
        ("post", "/api/local/console_wizard/dolphin/gcpadnew/preview"),
        ("post", "/api/local/console_wizard/dolphin/gcpadnew/apply"),
        ("post", "/api/local/console_wizard/dolphin/gcpadnew/restore"),
        ("post", "/api/local/console_wizard/cemu/controller-profile/preview"),
        ("post", "/api/local/console_wizard/cemu/controller-profile/backups/list"),
        ("post", "/api/local/console_wizard/cemu/controller-profile/backups/create"),
        ("post", "/api/local/console_wizard/cemu/controller-profile/proposed-config"),
        ("post", "/api/local/console_wizard/cemu/controller-profile/apply-plan"),
        ("post", "/api/local/console_wizard/cemu/controller-profile/apply"),
        ("post", "/api/local/console_wizard/cemu/controller-profile/restore"),
        ("get", "/api/local/console/profiles"),
        ("get", "/api/local/console/gamepad/preferences"),
        ("post", "/api/local/console/gamepad/preferences"),
        ("get", "/api/local/console/gamepad/cabinet-exclusions"),
        ("post", "/api/local/console/gamepad/cabinet-exclusions"),
        ("post", "/api/local/console/apply-config"),
        ("post", "/api/local/console/retroarch/config/preview"),
        ("post", "/api/local/console/retroarch/config/apply"),
        ("post", "/api/local/wiz/chat"),
        ("get", "/api/local/dewey/handoff/{target}"),
    }

    missing = sorted(
        f"{method.upper()} {path}"
        for method, path in expected
        if path not in paths or method not in paths[path]
    )
    assert missing == []
