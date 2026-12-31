"""One central place for unexpected failures, such as the database being down."""
import logging

import asyncpg
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

log = logging.getLogger(__name__)

DATABASE_DOWN = (
    OSError,                              # cannot reach the server at all
    asyncpg.PostgresConnectionError,      # the connection broke
    asyncpg.CannotConnectNowError,        # the database is still starting
    asyncpg.AdminShutdownError,           # the database is shutting down
)


async def database_down(request: Request, error: Exception) -> JSONResponse:
    log.error("database or system error on %s", request.url.path, exc_info=error)
    return JSONResponse(
        status_code=503,
        content={"detail": "Service is temporarily unavailable. Try again shortly."})


def add_error_handlers(app: FastAPI) -> None:
    for error_type in DATABASE_DOWN:
        app.add_exception_handler(error_type, database_down)
