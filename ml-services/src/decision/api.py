"""FastAPI wrapper for the decision service (port 8004).

Run from ml-services:  uvicorn src.decision.api:app --port 8004

GET  /health                  -> status, service, modelVersion (+ reasoner, llmModel)
POST /v1/decision/assess      -> contract section 6 response
Errors (contract 1.7): 422 invalid_input, 500 internal_error, 502 upstream_error,
all as {"requestId": ..., "error": {"code": ..., "message": ...}}.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .api_models import DecisionRequest
from .reasoner import Reasoner, ReasonerError, get_reasoner
from .service import MODEL_VERSION, assess

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("omnirisk.decision")


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.reasoner = get_reasoner()  # bad REASONER / missing Gemini key stops startup here
    log.info("decision service ready, reasoner=%s llmModel=%s", app.state.reasoner.name, app.state.reasoner.llm_model)
    yield


app = FastAPI(title="OmniRisk decision service", version=MODEL_VERSION, lifespan=lifespan)


def _reasoner(request: Request) -> Reasoner:
    r = getattr(request.app.state, "reasoner", None)
    if r is None:  # e.g. TestClient used without the lifespan
        r = request.app.state.reasoner = get_reasoner()
    return r


def _error(request_id: str | None, status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"requestId": request_id, "error": {"code": code, "message": message}})


@app.get("/health")
def health(request: Request) -> dict[str, Any]:
    r = _reasoner(request)
    return {"status": "ok", "service": "decision", "modelVersion": MODEL_VERSION, "reasoner": r.name, "llmModel": r.llm_model}


@app.exception_handler(RequestValidationError)
async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    body = exc.body if isinstance(exc.body, dict) else {}
    rid = body.get("requestId") if isinstance(body.get("requestId"), str) else None
    parts = []
    for e in exc.errors()[:3]:
        names = [str(x) for x in e.get("loc", ())[1:] if not isinstance(x, int)]
        loc = ".".join(names) or "body"
        parts.append(f"{loc}: {e.get('msg')}")
    return _error(rid, 422, "invalid_input", "; ".join(parts) or "invalid request")


@app.post("/v1/decision/assess")
def assess_endpoint(req: DecisionRequest, request: Request):
    try:
        return assess(req, _reasoner(request))
    except ReasonerError as e:
        log.warning("requestId=%s upstream_error: %s", req.requestId, e)
        return _error(req.requestId, 502, "upstream_error", str(e))
    except Exception as e:  # unexpected: never leak details or a half-built score
        log.exception("requestId=%s internal_error", req.requestId)
        return _error(req.requestId, 500, "internal_error", f"{type(e).__name__}: decision failed")
