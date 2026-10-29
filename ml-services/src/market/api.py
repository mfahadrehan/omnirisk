"""Market valuation + repair-cost service, port 8005 (contract section 5, 0.4-draft).

  uvicorn src.market.api:app --port 8005
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal, Optional

import pandas as pd
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from src.market import valuation as val
from src.market.repair import load_repair_costs, price_damage

MODEL_VERSION = "market-1.0.0"
UNMAPPED_CONF_PENALTY = 0.15            # design constant (contract: lowered when unmapped)
app = FastAPI(title="OmniRisk market service")


# ---------------------------------------------------------------- schemas
class Vehicle(BaseModel):
    make: str = Field(min_length=1, max_length=40)
    model: str = Field(min_length=1, max_length=40)
    year: int = Field(ge=1990, le=2027)
    mileageKm: Optional[float] = Field(default=None, ge=0, le=1_000_000)


class Damage(BaseModel):
    label: str = Field(min_length=1, max_length=40)
    part: Optional[str] = None
    severity: Literal["minor", "moderate", "severe"]


class EstimateRequest(BaseModel):
    requestId: str = Field(min_length=1)
    applicationId: str = Field(min_length=1)
    vehicle: Vehicle
    damage: list[Damage] = Field(default_factory=list, max_length=50)


# ---------------------------------------------------------------- data access (patched in tests)
@lru_cache(maxsize=1)
def get_listings():
    df = val.load_listings()
    try:
        params = val.load_params()
    except FileNotFoundError:
        params = val.fit_params(df)
    return df, params


def get_repair_costs():
    return load_repair_costs()


# ---------------------------------------------------------------- errors in contract shape
def _error(status: int, code: str, message: str, request_id=None):
    return JSONResponse(status_code=status,
                        content={"requestId": request_id, "error": {"code": code, "message": message}})


@app.exception_handler(RequestValidationError)
async def on_validation_error(request: Request, exc: RequestValidationError):
    rid = None
    try:
        rid = (await request.json()).get("requestId")
    except Exception:
        pass
    first = exc.errors()[0]
    where = ".".join(str(x) for x in first["loc"] if x != "body")
    return _error(422, "invalid_input", f"{where}: {first['msg']}", rid)


# ---------------------------------------------------------------- routes
@app.get("/health")
def health():
    try:
        df, _ = get_listings()
        return {"status": "ok", "service": "market", "modelVersion": MODEL_VERSION, "listings": int(len(df))}
    except Exception as e:                                   # missing CSV etc.
        return {"status": "error", "service": "market", "modelVersion": MODEL_VERSION, "detail": str(e)[:200]}


@app.post("/v1/valuation/estimate")
def estimate(req: EstimateRequest):
    try:
        df, params = get_listings()
        table, origin = get_repair_costs()
    except Exception as e:
        return _error(500, "internal_error", f"market data unavailable: {e}"[:300], req.requestId)

    est = val.estimate_price(df, params, req.vehicle.make, req.vehicle.model,
                             req.vehicle.year, req.vehicle.mileageKm, source="cached")
    warnings = list(est["warnings"])
    if "manual" in set(df.get("source", [])):
        warnings.append("market_sample_hand_entered")

    breakdown, unmapped = price_damage([d.model_dump() for d in req.damage], table)
    deduction = int(sum(b["cost"] for b in breakdown))
    price = est["marketPrice"]
    adjusted = None if price is None else max(int(price) - deduction, 0)

    conf = est["confidence"]
    if unmapped:
        warnings.append("damage_without_repair_cost")
        conf = max(round(conf - UNMAPPED_CONF_PENALTY, 2), 0.0)
    if origin == "csv":
        warnings.append("repair_costs_from_csv_fallback")
    if any(b["isIllustrative"] for b in breakdown):
        warnings.append("repair_costs_illustrative")

    fetched = None
    if "scraped_at" in df.columns and df["scraped_at"].notna().any():
        fetched = str(df["scraped_at"].dropna().max())

    return {
        "requestId": req.requestId, "applicationId": req.applicationId,
        "service": "market", "modelVersion": MODEL_VERSION, "currency": "PKR",
        "marketPrice": price, "priceRange": est["priceRange"],
        "comparableCount": est["comparableCount"],
        "source": "cached", "listingsFetchedAt": fetched,
        "repairDeduction": deduction, "adjustedValue": adjusted,
        "repairBreakdown": breakdown, "unmappedDamage": unmapped,
        "confidence": conf,
        "needsReview": bool(est["needsReview"] or unmapped or conf < val.CONFIDENCE_THRESHOLD),
        "warnings": warnings,
    }
