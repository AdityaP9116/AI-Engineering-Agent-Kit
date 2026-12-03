import logging
import time
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict

from dashboard import db

logger = logging.getLogger("uvicorn.error")
app = FastAPI(
    title="Verification dashboard",
    version="1.0.0",
    description="Local synthetic fixture. The identity header is a test selector.",
    docs_url=None,
    redoc_url=None,
)
selector = APIKeyHeader(
    name="X-E2-Identity",
    description="Select a synthetic identity, atlas or beacon, in the local fixture.",
    auto_error=False,
)
OWNERS = {"atlas": "Atlas", "beacon": "Beacon"}


class Status(StrEnum):
    queued = "queued"
    running = "running"
    passed = "pass"
    failed = "fail"


class Run(BaseModel):
    id: str
    owner: Literal["Atlas", "Beacon"]
    title: str
    status: Status
    evidence: str


class StatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Status


class ApiError(BaseModel):
    detail: str


def choose_owner(identity: Annotated[str | None, Depends(selector)]) -> str:
    if identity not in OWNERS:
        raise HTTPException(401, "Select a supported local test identity")
    return OWNERS[identity]


Owner = Annotated[str, Depends(choose_owner)]
COMMON_ERRORS = {
    401: {"model": ApiError, "description": "Missing or unknown test identity"},
    503: {"model": ApiError, "description": "Local database unavailable"},
}
RUN_ERRORS = {
    **COMMON_ERRORS,
    404: {"model": ApiError, "description": "Run unavailable to this identity"},
}


@app.middleware("http")
async def request_log(request: Request, call_next):
    request_id = uuid4().hex
    start = time.monotonic()
    response = await call_next(request)
    route = request.scope.get("route")
    logger.info(
        "request_id=%s method=%s route=%s status=%d duration_ms=%.1f",
        request_id, request.method, getattr(route, "path", "unmatched"),
        response.status_code, (time.monotonic() - start) * 1000,
    )
    response.headers["X-Request-ID"] = request_id
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(psycopg.OperationalError)
async def database_unavailable(_request, _exception):
    return JSONResponse(status_code=503, content={"detail": "Local database unavailable"})


@app.get("/api/v1/runs", responses=COMMON_ERRORS)
def list_runs(owner: Owner) -> list[Run]:
    with db.connect() as conn:
        return db.list_runs(conn, owner)


@app.get("/api/v1/runs/{run_id}", responses=RUN_ERRORS)
def read_run(run_id: str, owner: Owner) -> Run:
    with db.connect() as conn:
        row = db.get_run(conn, owner, run_id)
    if row is None:
        raise HTTPException(404, "Run unavailable")
    return row


@app.patch("/api/v1/runs/{run_id}", responses=RUN_ERRORS)
def update_run(run_id: str, update: StatusUpdate, owner: Owner) -> Run:
    with db.connect() as conn:
        row = db.set_status(conn, owner, run_id, update.status.value)
    if row is None:
        raise HTTPException(404, "Run unavailable")
    return row


dist = Path(__file__).resolve().parents[1] / "web" / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="web")
