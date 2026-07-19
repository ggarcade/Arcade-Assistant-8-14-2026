"""
Arcade Drive Manager — Backend API Server
FastAPI server providing drive detection, health checks, clone operations, and verification.
"""
import asyncio
import json
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from drive_detector import get_drives
from health_checker import check_drive_health
from clone_engine import clone_engine, CloneEngine
from verifier import verify_clone

app = FastAPI(title="Arcade Drive Manager", version="1.0.0")

# CORS for Vite dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:5174", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Default golden master path
GOLDEN_MASTER_PATH = r"W:\Arcade Assistant Master Build"


# ─── Models ────────────────────────────────────────────────────────
class CloneRequest(BaseModel):
    sourcePath: str = GOLDEN_MASTER_PATH
    targetPath: str


class VerifyRequest(BaseModel):
    sourcePath: str = GOLDEN_MASTER_PATH
    targetPath: str


# ─── Routes ────────────────────────────────────────────────────────
@app.get("/api/drives")
def api_get_drives():
    """List all connected drives with capacity and bus info."""
    try:
        return get_drives()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/health/{drive_letter}")
def api_health_check(drive_letter: str):
    """Run SMART health checks on a drive."""
    try:
        return check_drive_health(drive_letter)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/clone/start")
def api_start_clone(req: CloneRequest):
    """Start a robocopy clone operation."""
    try:
        clone_engine.start_clone(req.sourcePath, req.targetPath)
        return {"status": "started", "source": req.sourcePath, "target": req.targetPath}
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/clone/status")
def api_clone_status():
    """Get current clone progress."""
    return clone_engine.get_progress()


@app.post("/api/clone/abort")
def api_abort_clone():
    """Abort the running clone."""
    success = clone_engine.abort_clone()
    return {"aborted": success}


@app.get("/api/session")
def api_get_session():
    """Check for an incomplete clone session (resume feature)."""
    session = CloneEngine.get_saved_session()
    return {"session": session}


@app.delete("/api/session")
def api_clear_session():
    """Clear saved session."""
    CloneEngine.clear_session()
    return {"cleared": True}


@app.post("/api/verify")
def api_verify(req: VerifyRequest):
    """Run post-clone verification."""
    try:
        return verify_clone(req.sourcePath, req.targetPath)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── WebSocket for real-time clone progress ────────────────────────
@app.websocket("/ws/clone")
async def ws_clone_progress(websocket: WebSocket):
    """Stream clone progress updates via WebSocket."""
    await websocket.accept()

    try:
        while True:
            progress = clone_engine.get_progress()
            await websocket.send_json(progress)

            # If clone is done, send one final update and close
            if progress['status'] in ('complete', 'aborted', 'error'):
                break

            await asyncio.sleep(0.5)  # Update every 500ms
    except WebSocketDisconnect:
        pass
    except Exception:
        pass


# ─── Startup ───────────────────────────────────────────────────────
if __name__ == '__main__':
    import uvicorn
    print("=" * 50)
    print("  ARCADE DRIVE MANAGER — Backend Server")
    print(f"  Golden Master: {GOLDEN_MASTER_PATH}")
    print("  API: http://localhost:8420")
    print("=" * 50)
    uvicorn.run(app, host="0.0.0.0", port=8420, log_level="info")
