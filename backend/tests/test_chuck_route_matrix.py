from fastapi import FastAPI

from backend.routers import chuck, chuck_hardware, controller, dewey, hardware


def test_active_controller_chuck_route_matrix_has_no_missing_contracts():
    app = FastAPI()
    app.include_router(controller.router, prefix="/api/local/controller")
    app.include_router(chuck_hardware.router, prefix="/api/local/controller")
    app.include_router(hardware.router, prefix="/api/local/hardware")
    app.include_router(dewey.router)
    app.include_router(chuck.router, prefix="/api/local/chuck")
    schema_paths = app.openapi()["paths"]

    required = {
        ("get", "/api/local/dewey/handoff/{target}"),
        ("post", "/api/local/chuck/chat"),
        ("get", "/api/local/chuck/readiness"),
        ("post", "/api/local/chuck/diagnose"),
        ("get", "/api/local/chuck/controller-config-preview/{emulator}"),
        ("post", "/api/local/chuck/configure-all/preview"),
        ("post", "/api/local/chuck/configure-all/apply"),
        ("post", "/api/local/chuck/overrides/preview"),
        ("post", "/api/local/chuck/overrides/apply"),
        ("post", "/api/local/chuck/overrides/{override_id}/delete-preview"),
        ("delete", "/api/local/chuck/overrides/{override_id}"),
        ("get", "/api/local/controller/mapping"),
        ("post", "/api/local/controller/mapping/preview"),
        ("post", "/api/local/controller/mapping/apply"),
        ("post", "/api/local/controller/mapping/reset/preview"),
        ("post", "/api/local/controller/mapping/reset"),
        ("get", "/api/local/controller/status"),
        ("get", "/api/local/controller/devices"),
        ("post", "/api/local/controller/refresh"),
        ("get", "/api/local/controller/input/proof/status"),
        ("post", "/api/local/controller/input/proof/start"),
        ("post", "/api/local/controller/input/proof/accept"),
        ("get", "/api/local/controller/baseline"),
        ("get", "/api/local/controller/cascade/status"),
        ("post", "/api/local/controller/cascade/preview"),
        ("get", "/api/local/hardware/arcade/boards"),
    }

    missing = sorted(
        f"{method.upper()} {path}"
        for method, path in required
        if method not in schema_paths.get(path, {})
    )
    assert missing == []
