"""
oizysAE — FastAPI Backend
AERIS Coding Agent v1.0.0

Entry point. Mounts static frontend, exposes /api routes.
Local dev : uvicorn main:app --reload
Production: managed by Procfile / Koyeb
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from dotenv import load_dotenv

from routes import router
from database import init_db

# load_dotenv() searches current dir then parent dirs — works both from
# /backend (local uvicorn --reload) and from repo root (Procfile cd backend)
load_dotenv()
load_dotenv(Path(__file__).parent.parent / ".env", override=False)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup & shutdown events."""
    print("\n╔══════════════════════════════════╗")
    print("║  oizysAE — AERIS Coding Agent   ║")
    print("║  v1.0.0  ·  Backend ONLINE      ║")
    print("╚══════════════════════════════════╝\n")
    init_db()
    yield
    print("\n[oizysAE] Shutting down...")


app = FastAPI(
    title="oizysAE",
    description="AERIS Coding Agent — AI-powered coding assistant",
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS ──────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── API ROUTES ────────────────────────────────────────────────────
app.include_router(router, prefix="/api")

# ── SERVE FRONTEND ────────────────────────────────────────────────
# Resolve frontend path — works in all layouts:
#   Local dev : repo/backend/main.py  → repo/frontend/
#   Koyeb     : /app/backend/main.py  → /app/frontend/
_here = Path(__file__).resolve().parent
_candidates = [
    _here.parent / "frontend",   # repo root/frontend  (normal)
    _here / "frontend",          # backend/frontend    (edge case)
    Path(os.getcwd()) / "frontend",
]
frontend_path = next((p for p in _candidates if p.exists()), None)

if frontend_path:
    # Mount static assets at /static for efficient serving
    app.mount("/static", StaticFiles(directory=str(frontend_path)), name="static")

    @app.get("/")
    async def serve_index():
        return FileResponse(str(frontend_path / "index.html"))

    @app.get("/{full_path:path}")
    async def catch_all(full_path: str):
        # Serve actual files (style.css, app.js, etc.)
        target = frontend_path / full_path
        if target.exists() and target.is_file():
            return FileResponse(str(target))
        # SPA fallback
        return FileResponse(str(frontend_path / "index.html"))
else:
    @app.get("/")
    async def no_frontend():
        return {"status": "ok", "api": "/api/", "error": "frontend not found"}
