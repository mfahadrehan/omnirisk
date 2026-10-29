"""One test for the market service: contract shape, price, repair, adjusted value, null/unmapped cases.
Uses a small SYNTHETIC listing table and no database (loaders are patched)."""
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from src.market import api, valuation as val


def _fake_listings():
    rng = np.random.default_rng(1)
    rows = []
    for year in range(2014, 2022):
        for _ in range(4):
            km = float(rng.uniform(20_000, 150_000))
            rows.append(dict(make="Toyota", model="Corolla", variant="", year=year, mileage_km=km,
                             price_pkr=4_000_000 * np.exp(0.06 * (year - 2018) + rng.normal(0, 0.03)),
                             source="pakwheels", scraped_at="2026-10-29T08:00:00+00:00"))
    df = pd.DataFrame(rows)
    df["mk"] = df["make"].map(val.norm) + "|" + df["model"].map(val.norm)
    return df, val.Params(0.06, -0.0014, len(df), 1, 0.06, -0.0014, [])


def test_estimate_contract(monkeypatch):
    monkeypatch.setattr(api, "get_listings", _fake_listings)
    monkeypatch.setattr(api, "get_repair_costs", lambda: (
        {("dent", "moderate"): (28000, "x", True), ("tire_flat", "minor"): (None, None, True)}, "db"))
    c = TestClient(api.app)
    assert c.get("/health").json()["service"] == "market"

    body = {"requestId": "r1", "applicationId": "a1",
            "vehicle": {"make": "Toyota", "model": "Corolla", "year": 2018, "mileageKm": 60000},
            "damage": [{"label": "dent", "part": None, "severity": "moderate"},
                       {"label": "tire_flat", "part": None, "severity": "minor"}]}
    r = c.post("/v1/valuation/estimate", json=body)
    assert r.status_code == 200
    j = r.json()
    for k in ["requestId", "applicationId", "service", "modelVersion", "currency", "marketPrice", "priceRange",
              "comparableCount", "source", "listingsFetchedAt", "repairDeduction", "adjustedValue",
              "repairBreakdown", "unmappedDamage", "confidence", "needsReview", "warnings"]:
        assert k in j
    assert j["requestId"] == "r1" and j["source"] == "cached"
    assert j["repairDeduction"] == 28000 and j["adjustedValue"] == j["marketPrice"] - 28000
    assert j["repairBreakdown"][0]["isIllustrative"] is True
    assert len(j["unmappedDamage"]) == 1 and "damage_without_repair_cost" in j["warnings"]
    assert j["needsReview"] is True and 0 <= j["confidence"] <= 1
    assert j["priceRange"]["low"] <= j["marketPrice"] <= j["priceRange"]["high"]

    # adjusted value never below zero
    monkeypatch.setattr(api, "get_repair_costs", lambda: ({("dent", "moderate"): (9_000_000, "x", True)}, "db"))
    j2 = c.post("/v1/valuation/estimate", json={**body, "damage": body["damage"][:1]}).json()
    assert j2["adjustedValue"] == 0

    # unknown car: null price, review, no invented number
    j3 = c.post("/v1/valuation/estimate", json={**body, "vehicle": {"make": "BMW", "model": "X5", "year": 2020}}).json()
    assert j3["marketPrice"] is None and j3["adjustedValue"] is None
    assert j3["needsReview"] is True and "no_comparables" in j3["warnings"]

    # validation error uses the contract error shape and echoes requestId
    bad = c.post("/v1/valuation/estimate", json={**body, "vehicle": {"make": "Toyota", "model": "Corolla", "year": 1800}})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "invalid_input"
    assert bad.json()["requestId"] == "r1"
