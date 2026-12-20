"""FastAPI application: REST API + the built React app (single process for local use)."""

from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import scheduler
from app.api import agent, auth, farm, herd, webhooks
from app.config import get_settings
from app.db import Base, engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("dairy")


def _warm_rag() -> None:
    try:
        from app.rag.retriever import get_retriever

        info = get_retriever().ensure().info
        log.info("RAG index ready: %s", info)
    except Exception:  # pragma: no cover - logged, search will retry lazily
        log.exception("RAG warm-up failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    s.effective_secret()  # fail fast on an insecure production config
    if s.database_url.startswith("sqlite"):
        Base.metadata.create_all(engine)  # local convenience; use `alembic upgrade head` for Postgres
    threading.Thread(target=_warm_rag, daemon=True).start()
    scheduler.start()
    yield
    scheduler.shutdown()


app = FastAPI(title="Dairy Farm Agent (Saathi)", version="1.0.0", lifespan=lifespan,
              docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)

_s = get_settings()
app.add_middleware(CORSMiddleware, allow_origins=_s.cors_origin_list, allow_credentials=False,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"])


# The built web app has no inline scripts and loads nothing from other origins. Inline *styles* are needed
# (Recharts positions elements with style attributes). The Swagger page (/api/docs) loads its assets from a
# CDN, so it is left out of the policy.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "font-src 'self' data:; connect-src 'self'; media-src 'self' blob:; object-src 'none'; base-uri 'self'; "
       "form-action 'self'; frame-ancestors 'none'")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    if request.url.path != "/api/docs":
        resp.headers.setdefault("Content-Security-Policy", CSP)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    resp.headers.setdefault("Permissions-Policy", "camera=(), geolocation=(), microphone=(self)")
    return resp


for r in (auth.router, herd.router, agent.router, farm.router, webhooks.router):
    app.include_router(r)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.exception_handler(ValueError)
async def value_error(_request: Request, exc: ValueError):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


# ------------------------------------------------------------------ SPA
_dist = Path(_s.frontend_dist)
if (_dist / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        f = (_dist / path).resolve()
        if path and f.is_file() and _dist.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(_dist / "index.html")
else:  # pragma: no cover - dev mode uses the Vite server

    @app.get("/", include_in_schema=False)
    def root() -> dict:
        return {"message": "API running. Build the frontend (npm run build) or use the Vite dev server on :5173.",
                "docs": "/api/docs"}
