"""Statements the decision text MUST contain when they are true (contract 0.5).

Built from the request and the ScoreResult only, so both reasoners (stub and
Gemini) work from the same list. Step 4 adds the check that enforces it.
"""
from __future__ import annotations

from typing import Any

from . import config as C
from .scoring import ScoreResult

STAGE_NAMES = {
    "damage": "damage detection",
    "documents": "document extraction",
    "valuation": "market valuation",
    "defaultRisk": "default-risk model",
}


def required_statements(req: dict[str, Any], score: ScoreResult) -> list[dict[str, str]]:
    """Each item: {code, group, text}. group is availability | review | illustrative."""
    out: list[dict[str, str]] = []
    val = req.get("valuation") if "valuation" not in score.unavailable_stages else None

    if score.unavailable_stages:
        parts = [f"{STAGE_NAMES[s]} {why}" for s, why in score.unavailable_stages.items()]
        out.append({"code": "stage_unavailable", "group": "availability",
                    "text": "Insufficient data: " + "; ".join(parts) + "."})
    if not score.price_available:
        out.append({"code": "valuation_unavailable", "group": "availability",
                    "text": "The market price is unavailable, so loan-to-value cannot be computed; a missing price never supports approval."})
    if score.used_fallback_probability:
        out.append({"code": "default_risk_unavailable", "group": "availability",
                    "text": "The default-risk output is unavailable; the score starts from the training-population default rate, which says nothing about this applicant."})

    if score.out_of_range_features:
        feats = ", ".join(score.out_of_range_features)
        out.append({"code": "default_risk_out_of_range", "group": "review",
                    "text": f"A default-model input ({feats}) was outside the range seen in training, so the default probability is less reliable."})

    if (req.get("extraction") or {}).get("needsReview") is True and "documents" not in score.unavailable_stages:
        out.append({"code": "documents_need_review", "group": "review",
                    "text": "The document extraction is flagged for human review."})
    if (val or {}).get("needsReview") is True:
        out.append({"code": "valuation_needs_review", "group": "review",
                    "text": "The market valuation is flagged for human review."})
    if score.low_confidence_stages:
        names = ", ".join(STAGE_NAMES[s] for s in score.low_confidence_stages)
        out.append({"code": "low_confidence_inputs", "group": "review",
                    "text": f"Confidence is below {C.CONFIDENCE_THRESHOLD} for: {names}."})

    if "repair_costs_illustrative" in score.warnings:
        out.append({"code": "repair_costs_illustrative", "group": "illustrative",
                    "text": "Repair-cost deductions are illustrative estimates, not verified workshop quotes."})
    return out
