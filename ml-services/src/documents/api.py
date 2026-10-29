"""Documents service (port 8002).

    uvicorn src.documents.api:app --port 8002

GET  /health
POST /v1/documents/extract          contract endpoint (JSON, fileUrl: http(s) or file:///)
POST /v1/documents/extract/upload   extra route for demos and curl: the raw file as request body

Errors always use the contract shape {"requestId", "error": {"code", "message"}}.
Limits below are design constants, not measured values.
"""
from __future__ import annotations

import logging
import os
import urllib.error
import urllib.request
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import urlparse
from urllib.request import url2pathname

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .reader import OcrUnavailable, UnreadableDocument, _configure_tesseract, detect_kind
from .service import MODEL_VERSION, DocInput, process

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("documents")

MAX_BYTES = int(os.environ.get("DOC_MAX_BYTES", str(10 * 1024 * 1024)))   # 10 MB
DOWNLOAD_TIMEOUT = float(os.environ.get("DOC_DOWNLOAD_TIMEOUT", "10"))     # seconds
ALLOW_FILE_URLS = os.environ.get("DOC_ALLOW_FILE_URLS", "1") == "1"        # dev shortcut (contract 1.3)

DocType = Literal["BANK_STATEMENT", "SALARY_SLIP", "INCOME_LETTER", "LOAN_APPLICATION", "UNKNOWN"]


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, request_id: Optional[str] = None):
        self.status, self.code, self.message, self.request_id = status, code, message, request_id


def _error(status: int, code: str, message: str, request_id: Optional[str]) -> JSONResponse:
    return JSONResponse(status_code=status,
                        content={"requestId": request_id, "error": {"code": code, "message": message}})


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        import pytesseract
        _configure_tesseract()
        log.info("Tesseract ready: %s", pytesseract.get_tesseract_version())
    except Exception as exc:  # text PDFs still work without OCR
        log.warning("OCR engine not available (%s): scanned files and images will fail", exc)
    yield


app = FastAPI(title="OmniRisk documents service", version=MODEL_VERSION, lifespan=lifespan)


@app.exception_handler(ApiError)
async def _api_error(_: Request, exc: ApiError):
    return _error(exc.status, exc.code, exc.message, exc.request_id)


@app.exception_handler(RequestValidationError)
async def _validation_error(_: Request, exc: RequestValidationError):
    body = getattr(exc, "body", None)
    rid = body.get("requestId") if isinstance(body, dict) and isinstance(body.get("requestId"), str) else None
    err = exc.errors()[0]
    where = ".".join(str(p) for p in err["loc"][1:])
    return _error(422, "invalid_input", f"{where + ': ' if where else ''}{err['msg']}", rid)


@app.exception_handler(Exception)
async def _unexpected(_: Request, exc: Exception):
    log.exception("unexpected error")
    return _error(500, "internal_error", "unexpected error", None)


# --- request models ---------------------------------------------------------------
class DocumentIn(BaseModel):
    assetId: str = Field(min_length=1)
    fileUrl: str = Field(min_length=1)
    documentType: DocType = "UNKNOWN"


class ExtractRequest(BaseModel):
    requestId: str = Field(min_length=1)
    applicationId: str = Field(min_length=1)
    documents: list[DocumentIn] = Field(min_length=1, max_length=5)


# --- helpers ------------------------------------------------------------------------
def fetch_bytes(file_url: str, request_id: str) -> bytes:
    parsed = urlparse(file_url)
    try:
        if parsed.scheme == "file":
            if not ALLOW_FILE_URLS:
                raise ApiError(422, "file_unreachable", "file:// URLs are disabled", request_id)
            path = Path(url2pathname(parsed.path))
            if not path.is_file():
                raise ApiError(422, "file_unreachable", f"file not found: {path.name}", request_id)
            if path.stat().st_size > MAX_BYTES:
                raise ApiError(422, "invalid_input", f"file larger than {MAX_BYTES} bytes", request_id)
            return path.read_bytes()
        if parsed.scheme in ("http", "https"):
            req = urllib.request.Request(file_url, headers={"User-Agent": "omnirisk-documents"})
            with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT) as resp:
                data = resp.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise ApiError(422, "invalid_input", f"file larger than {MAX_BYTES} bytes", request_id)
            return data
    except ApiError:
        raise
    except (urllib.error.URLError, OSError, TimeoutError, ValueError) as exc:
        raise ApiError(422, "file_unreachable", f"could not fetch file: {exc}", request_id) from exc
    raise ApiError(422, "invalid_input", "fileUrl must be http(s):// or file:///", request_id)


def run(request_id: str, application_id: Optional[str], docs: list[DocInput]) -> dict:
    for d in docs:
        if not d.data:
            raise ApiError(422, "invalid_input", f"{d.asset_id}: file is empty", request_id)
        if len(d.data) > MAX_BYTES:
            raise ApiError(422, "invalid_input", f"{d.asset_id}: file larger than {MAX_BYTES} bytes", request_id)
        try:
            detect_kind(d.data)
        except UnreadableDocument as exc:
            raise ApiError(422, "invalid_input", f"{d.asset_id}: {exc}", request_id) from exc
    try:
        return process(request_id, application_id, docs)
    except UnreadableDocument as exc:
        raise ApiError(422, "file_unreachable", str(exc), request_id) from exc
    except OcrUnavailable as exc:
        log.error("OCR unavailable: %s", exc)
        raise ApiError(500, "internal_error", f"OCR engine not available: {exc}", request_id) from exc


# --- routes -----------------------------------------------------------------------------
@app.get("/health")
def health():
    return {"status": "ok", "service": "documents", "modelVersion": MODEL_VERSION}


@app.post("/v1/documents/extract")
def extract(req: ExtractRequest):
    docs = [DocInput(d.assetId, d.documentType, fetch_bytes(d.fileUrl, req.requestId))
            for d in req.documents]
    return run(req.requestId, req.applicationId, docs)


@app.post("/v1/documents/extract/upload")
async def extract_upload(request: Request, documentType: DocType = "UNKNOWN",
                         requestId: Optional[str] = None, applicationId: Optional[str] = None,
                         assetId: str = "upload"):
    rid = requestId or str(uuid.uuid4())
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_BYTES:
        raise ApiError(422, "invalid_input", f"file larger than {MAX_BYTES} bytes", rid)
    data = await request.body()
    return await run_in_threadpool(run, rid, applicationId, [DocInput(assetId, documentType, data)])
