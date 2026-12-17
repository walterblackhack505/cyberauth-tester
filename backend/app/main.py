"""CyberAuth Tester — FastAPI application entrypoint."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .api import assessments, dashboard, lab, settings
from .config import get_settings
from .db import SessionLocal, get_engine
from .security import install_log_redaction
from .services import seed_builtin_profiles
from .tester.runner import mark_interrupted_runs

log = logging.getLogger("cyberauth")
MAX_BODY_BYTES = 64 * 1024


@asynccontextmanager
async def lifespan(_app: FastAPI):
    install_log_redaction()
    get_engine()
    with SessionLocal() as db:
        seed_builtin_profiles(db)
    mark_interrupted_runs()
    log.info("CyberAuth Tester ready. The authentication lab is in-process only and not network-exposed.")
    yield


def create_app() -> FastAPI:
    cfg = get_settings()
    logging.basicConfig(level=cfg.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = FastAPI(title="CyberAuth Tester API", version=__version__, lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware, allow_origins=cfg.cors_origin_list, allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Content-Type"],
    )

    @app.middleware("http")
    async def guard(request: Request, call_next):
        cl = request.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > MAX_BODY_BYTES:
            return JSONResponse({"detail": "Request body too large"}, status_code=413)
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "font-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
        )
        if request.url.path.startswith("/api/"):
            resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_req: Request, exc: RequestValidationError):
        # Never echo submitted values (they may contain passwords) back to the client.
        errors = [{"loc": e.get("loc"), "msg": e.get("msg"), "type": e.get("type")} for e in exc.errors()]
        return JSONResponse({"detail": errors}, status_code=422)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "version": __version__}

    for r in (dashboard.router, lab.router, assessments.router, settings.router):
        app.include_router(r)

    dist = Path(cfg.frontend_dist)
    if (dist / "index.html").exists():
        if (dist / "assets").exists():
            app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa(full_path: str):
            if full_path.startswith("api/"):
                return JSONResponse({"detail": "Not Found"}, status_code=404)
            candidate = (dist / full_path).resolve()
            if full_path and candidate.is_file() and dist.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(dist / "index.html")

    return app


app = create_app()


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    s = get_settings()
    if s.host not in ("127.0.0.1", "localhost", "::1"):
        log.warning("Binding to %s exposes the CyberAuth UI beyond this machine. "
                    "Use 127.0.0.1 unless you are inside a container.", s.host)
    uvicorn.run("app.main:app", host=s.host, port=s.port, reload=False)
