"""HTTP layer (FastAPI). Thin: SQL lives in queries.py, row shaping in shaping.py."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse

from api import __version__
from api.config import Config
from api.db import Database, DatabaseUnavailableError
from api.shaping import shape_boards, shape_networks

log = logging.getLogger("api")

BOARD_ID_PATTERN = r"^esp-[0-9a-f]{4}$"


def utc_now() -> datetime:
    return datetime.now(UTC)


def create_app(
    config: Config, store: Database, clock: Callable[[], datetime] = utc_now
) -> FastAPI:
    app = FastAPI(title="WiFiScan API", version=__version__)

    @app.middleware("http")
    async def no_cache(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(DatabaseUnavailableError)
    async def database_unavailable(_request: Request, exc: DatabaseUnavailableError):
        log.warning("%s", exc)
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    @app.get("/health")
    def health() -> dict:
        """The process runs. Never touches the database."""
        return {"status": "ok"}

    @app.get("/ready")
    def ready():
        try:
            store.ping()
        except DatabaseUnavailableError as exc:
            log.warning("not ready: %s", exc)
            return JSONResponse(status_code=503, content={"status": "not ready",
                                                          "reason": str(exc)})
        return {"status": "ready"}

    @app.get("/version")
    def version() -> dict:
        return {"version": config.app_version, "color": config.app_color,
                "git_sha": config.git_sha}

    @app.get("/api/boards")
    def boards() -> dict:
        return {
            "stale_after_s": config.stale_after_s,
            "boards": shape_boards(store.boards(), clock(), config.stale_after_s),
        }

    @app.get("/api/networks")
    def networks(
        board: Annotated[str | None, Query(pattern=BOARD_ID_PATTERN)] = None,
    ) -> dict:
        since = clock() - timedelta(seconds=config.network_ttl_s)
        return {
            "ttl_s": config.network_ttl_s,
            "board": board,
            "networks": shape_networks(store.network_rows(since, board)),
        }

    return app
