"""Hand-made, ILLUSTRATIVE decision requests for sweeps, tests and scenarios.

All values are invented inputs (not model outputs). They only exercise the
decision logic; they say nothing about model accuracy.
"""
from __future__ import annotations

import copy
from typing import Any


def base_request() -> dict[str, Any]:
    """A healthy case: every stage ok, low default probability, low loan-to-value."""
    return {
        "requestId": "req-sample",
        "applicationId": "app-sample",
        "application": {"loanAmount": 1800000, "vehicle": {"make": "Honda", "model": "Civic", "year": 2018}},
        "stageStatus": {"damage": "ok", "documents": "ok", "valuation": "ok", "defaultRisk": "ok"},
        "damage": {"summary": {"damageCount": 1, "overallSeverity": "minor", "affectedParts": []},
                   "confidence": 0.78, "warnings": []},
        "extraction": {"monthlyIncome": 250000, "monthlyDebtPayments": 20000, "debtToIncomeRatio": 0.08,
                       "employmentStatus": "SALARIED", "confidence": 0.85, "needsReview": False, "warnings": []},
        "valuation": {"marketPrice": 2800000, "repairDeduction": 10000, "adjustedValue": 2790000,
                      "comparableCount": 12, "confidence": 0.72, "needsReview": False,
                      "repairCostsIllustrative": True, "warnings": ["repair_costs_illustrative"]},
        "defaultRisk": {"defaultProbability": 0.12, "riskBand": "LOW",
                        "topFactors": [
                            {"feature": "creditScore", "value": 740.0, "contribution": -0.07, "direction": "decreases_risk"},
                            {"feature": "loanToValue", "value": 0.65, "contribution": -0.02, "direction": "decreases_risk"},
                            {"feature": "employmentType", "value": "SALARIED", "contribution": -0.01, "direction": "decreases_risk"},
                        ],
                        "confidence": 0.9, "warnings": []},
    }


def with_stage_status(req: dict[str, Any], stage: str, status: str) -> dict[str, Any]:
    """Return a copy where `stage` is failed/skipped (its block becomes null)."""
    r = copy.deepcopy(req)
    r["stageStatus"][stage] = status
    if status != "ok":
        r[{"documents": "extraction"}.get(stage, stage)] = None
    return r
