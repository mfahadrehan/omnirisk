"""FastAPI wrapper for the default-risk service (docs/api-contract.md v0.2, section 4).

Run (from ml-services, venv active):
    uvicorn src.default_risk.api:app --port 8003 --reload

Endpoints:
    GET  /health
    POST /v1/default-risk/predict

The model code lives in predict.py; this file only adds the contract envelope
(requestId, applicationId, service) and the contract's error shape.
"""
import logging
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from .predict import MODEL_VERSION, load_bundle, predict

log = logging.getLogger("default-risk")
SERVICE = "default-risk"


class PredictRequest(BaseModel):
    # Extra keys inside `features` (loanAmount, monthlyIncome, ...) are ignored by predict(),
    # so `features` stays a plain dict and per-field validation happens in predict().
    model_config = ConfigDict(extra="ignore")

    requestId: str
    applicationId: str
    features: dict


def _error(status: int, code: str, message: str, request_id: Optional[str] = None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"requestId": request_id, "error": {"code": code, "message": message}},
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the model once at startup. If the file is missing the service refuses to start,
    # which is better than failing on the first real request.
    app.state.bundle = load_bundle()
    app.state.model_version = app.state.bundle.get("model_version", MODEL_VERSION)
    log.info("loaded model %s", app.state.model_version)
    yield


app = FastAPI(title="OmniRisk default-risk service", version="0.2", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    # Contract 1.7: 422 invalid_input. Echo requestId when the body has one.
    request_id = None
    try:
        body = await request.json()
        if isinstance(body, dict) and isinstance(body.get("requestId"), str):
            request_id = body["requestId"]
    except Exception:
        pass
    first = exc.errors()[0] if exc.errors() else {}
    where = ".".join(str(p) for p in first.get("loc", []) if p != "body")
    message = f"{where}: {first.get('msg', 'invalid request')}" if where else "invalid request"
    return _error(422, "invalid_input", message, request_id)


@app.get("/health")
def health():
    return {"status": "ok", "service": SERVICE, "modelVersion": app.state.model_version}


@app.post("/v1/default-risk/predict")
def predict_endpoint(req: PredictRequest):
    try:
        result = predict(req.features, app.state.bundle)
    except ValueError as exc:  # bad type or out-of-range loanToValue (raised by predict())
        return _error(422, "invalid_input", str(exc), req.requestId)
    except Exception:
        log.exception("predict failed (requestId=%s)", req.requestId)
        return _error(500, "internal_error", "unexpected failure in default-risk service", req.requestId)

    # Envelope first, then the model fields (predict() already sets `service`).
    return {"requestId": req.requestId, "applicationId": req.applicationId, **result}
