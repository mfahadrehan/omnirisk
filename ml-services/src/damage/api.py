"""FastAPI wrapper for the damage service (docs/api-contract.md section 2).

Run (from ml-services, venv active):
    uvicorn src.damage.api:app --port 8001

Endpoints:
    GET  /health
    POST /v1/damage/detect          contract endpoint: JSON with fileUrl per image (1 to 10 images)
    POST /v1/damage/detect/upload   extra for demos and curl: send ONE photo as the raw request body

Configuration (environment variables, all optional):
    DAMAGE_WEIGHTS          path to damage_best.pt             (default ml-services/models/damage_best.pt)
    DAMAGE_SCORE_THRESHOLD  detection cut-off                  (default 0.35, chosen on validation)
    DAMAGE_MAX_BYTES        largest accepted photo in bytes    (default 15 MB, design constant)
    DAMAGE_FETCH_TIMEOUT    seconds to wait for a download     (default 10)
    ALLOW_FILE_URLS         "1" accepts file:/// URLs (dev shortcut from the contract), "0" refuses them
"""
import logging
import os
import uuid
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import quality, severity
from .detector import load_detector
from .engine import SCORE_THRESHOLD, SERVICE, DamageEngine
from .images import FileUnreachable, read_bytes

log = logging.getLogger("damage")
MAX_BYTES = int(os.getenv("DAMAGE_MAX_BYTES", str(15 * 1024 * 1024)))
FETCH_TIMEOUT = float(os.getenv("DAMAGE_FETCH_TIMEOUT", "10"))
ALLOW_FILE_URLS = os.getenv("ALLOW_FILE_URLS", "1") == "1"


class ImageRef(BaseModel):
    assetId: str = Field(min_length=1)
    fileUrl: str = Field(min_length=1)


class DetectRequest(BaseModel):
    requestId: str
    applicationId: str
    images: list[ImageRef] = Field(min_length=1, max_length=10)


def _error(status: int, code: str, message: str, request_id: Optional[str] = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"requestId": request_id, "error": {"code": code, "message": message}})


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load everything once at startup; a missing weights or severity file stops the service with a clear message.
    detector = load_detector()
    detector.warmup()
    app.state.engine = DamageEngine(
        detector, severity.load_thresholds(), quality.load_thresholds(),
        float(os.getenv("DAMAGE_SCORE_THRESHOLD", str(SCORE_THRESHOLD))))
    log.info("loaded %s", detector.model_version)
    yield


app = FastAPI(title="OmniRisk damage service", version="0.2", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    request_id = None
    try:
        body = await request.json()
        if isinstance(body, dict) and isinstance(body.get("requestId"), str):
            request_id = body["requestId"]
    except Exception:  # noqa: BLE001
        pass
    first = exc.errors()[0] if exc.errors() else {}
    where = ".".join(str(p) for p in first.get("loc", []) if p != "body")
    return _error(422, "invalid_input", f"{where}: {first.get('msg', 'invalid request')}" if where else "invalid request", request_id)


@app.get("/health")
def health():
    return {"status": "ok", "service": SERVICE, "modelVersion": app.state.engine.detector.model_version}


@app.post("/v1/damage/detect")
def detect(req: DetectRequest):
    engine: DamageEngine = app.state.engine
    results = []
    try:
        for ref in req.images:
            try:
                data = read_bytes(ref.fileUrl, MAX_BYTES, FETCH_TIMEOUT, ALLOW_FILE_URLS)
                results.append(engine.analyse(ref.assetId, data))
            except FileUnreachable as exc:
                return _error(422, "file_unreachable", f"{ref.assetId}: {exc}", req.requestId)
        return engine.respond(req.requestId, req.applicationId, results)
    except Exception:  # noqa: BLE001
        log.exception("detect failed (requestId=%s)", req.requestId)
        return _error(500, "internal_error", "unexpected failure in damage service", req.requestId)


@app.post(
    "/v1/damage/detect/upload",
    openapi_extra={"requestBody": {"required": True, "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}},
)
async def detect_upload(request: Request, requestId: Optional[str] = None, applicationId: Optional[str] = None):
    """Send one photo (JPEG, PNG or WebP) as the raw request body. Handy for demos and curl."""
    rid, aid = requestId or str(uuid.uuid4()), applicationId or "upload-demo"
    chunks, total = [], 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_BYTES:
            return _error(422, "invalid_input", f"photo larger than {MAX_BYTES // (1024 * 1024)} MB", rid)
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        return _error(422, "invalid_input", "empty request body: send the photo as the body", rid)
    engine: DamageEngine = app.state.engine
    try:
        result = await run_in_threadpool(engine.analyse, "upload", data)
        return engine.respond(rid, aid, [result])
    except FileUnreachable as exc:
        return _error(422, "invalid_input", str(exc), rid)
    except Exception:  # noqa: BLE001
        log.exception("upload detect failed (requestId=%s)", rid)
        return _error(500, "internal_error", "unexpected failure in damage service", rid)
