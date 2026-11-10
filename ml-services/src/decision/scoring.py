"""Deterministic score logic for the decision service. No LLM, no randomness.

Input: the contract section 6 request as a plain dict.
Output: ScoreResult (score, recommendation, review gates, warnings, confidence).
The reasoner (stub or Gemini) later explains this result; it cannot change it.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from . import config as C

STAGES = ("damage", "documents", "valuation", "defaultRisk")
# stageStatus key -> request block key
BLOCK_KEY = {
    "damage": "damage",
    "documents": "extraction",
    "valuation": "valuation",
    "defaultRisk": "defaultRisk",
}


@dataclass
class Adjustment:
    rule: str
    points: float
    detail: str


@dataclass
class ScoreResult:
    risk_score: int
    base_score: float
    default_probability_used: float
    used_fallback_probability: bool
    adjustments: list[Adjustment]
    recommendation: str
    review_gates: list[str]  # why APPROVE/REJECT was blocked; empty = none
    needs_review: bool  # True if recommendation is REVIEW or any gate fired
    loan_to_adjusted_value: float | None
    confidence: float
    warnings: list[str]
    unavailable_stages: dict[str, str] = field(default_factory=dict)  # stage -> failed|skipped|missing
    low_confidence_stages: list[str] = field(default_factory=list)
    price_available: bool = False
    out_of_range_features: list[str] = field(default_factory=list)  # from default-risk warnings feature_out_of_range_<name>

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _num(x: Any) -> float | None:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _ltav_points(ltav: float) -> int:
    for upper, pts in C.LTAV_BANDS:
        if ltav < upper:
            return pts
    return C.LTAV_BANDS[-1][1]


def compute_score(req: dict[str, Any]) -> ScoreResult:
    status = req.get("stageStatus") or {}
    thr = C.CONFIDENCE_THRESHOLD

    # --- which stages can we use? -----------------------------------------
    block: dict[str, dict | None] = {}
    unavailable: dict[str, str] = {}
    for st in STAGES:
        b = req.get(BLOCK_KEY[st])
        if status.get(st) == "ok" and isinstance(b, dict):
            block[st] = b
        else:
            block[st] = None
            s = status.get(st)
            unavailable[st] = s if s in ("failed", "skipped") else "missing"

    val = block["valuation"]
    price_ok = bool(
        val and _num(val.get("marketPrice")) is not None and _num(val.get("adjustedValue")) is not None
    )

    # --- loanToAdjustedValue (never invented) -----------------------------
    ltav: float | None = None
    loan = _num((req.get("application") or {}).get("loanAmount"))
    if price_ok and loan is not None:
        adj_value = _num(val["adjustedValue"])
        if adj_value and adj_value > 0:
            ltav = round(loan / adj_value, 4)

    # --- base score from defaultProbability -------------------------------
    dr = block["defaultRisk"]
    prob = _num(dr.get("defaultProbability")) if dr else None
    used_fallback = prob is None
    if used_fallback:
        prob = C.FALLBACK_DEFAULT_PROBABILITY
    base = max(0.0, min(100.0, prob / C.PROB_AT_SCORE_100 * 100.0))
    # The default model warns when an input lies outside the range seen in training
    # (contract section 4): its probability is then an extrapolation.
    oor = sorted(
        x[len("feature_out_of_range_"):]
        for x in ((dr or {}).get("warnings") or [])
        if isinstance(x, str) and x.startswith("feature_out_of_range_")
    )

    adjustments: list[Adjustment] = []

    # --- adjustment: damage severity --------------------------------------
    dmg = block["damage"]
    if dmg:
        summ = dmg.get("summary") or {}
        sev = summ.get("overallSeverity")
        pts = C.DAMAGE_SEVERITY_POINTS.get(sev, 0)
        if pts:
            adjustments.append(Adjustment("damage_severity", pts, f"overall damage severity is {sev}"))
        count = summ.get("damageCount")
        if isinstance(count, int) and count > 1:
            extra = min((count - 1) * C.EXTRA_DAMAGE_POINTS_EACH, C.EXTRA_DAMAGE_POINTS_CAP)
            adjustments.append(Adjustment("damage_count", extra, f"{count} damage items detected"))

    # --- adjustment: loan-to-adjusted-value -------------------------------
    if ltav is not None:
        pts = _ltav_points(ltav)
        if pts:
            adjustments.append(Adjustment("loan_to_adjusted_value", pts, f"loan is {ltav:.2f} x adjusted vehicle value"))

    # --- adjustment: uncertainty (missing / low-confidence), capped --------
    low_conf: list[str] = []
    used_unc = 0.0

    def add_unc(rule: str, pts: float, detail: str) -> None:
        nonlocal used_unc
        room = C.UNCERTAINTY_POINTS_CAP - used_unc
        give = min(pts, room)
        if give > 0:
            adjustments.append(Adjustment(rule, give, detail))
            used_unc += give

    for st in STAGES:
        if block[st] is None:
            add_unc("missing_stage", C.MISSING_STAGE_POINTS[st], f"{st} stage is {unavailable[st]}")
        elif st == "valuation" and not price_ok:
            add_unc("missing_stage", C.MISSING_STAGE_POINTS[st], "market price is unavailable")
        else:
            conf = _num(block[st].get("confidence"))
            if conf is not None and conf < thr:
                low_conf.append(st)
                add_unc("low_confidence", C.LOW_CONFIDENCE_POINTS_PER_STAGE, f"{st} confidence {conf:.2f} is below {thr}")

    # a valuation with a null price has confidence 0 by contract; list it as low confidence too
    if val and not price_ok:
        conf = _num(val.get("confidence"))
        if conf is not None and conf < thr and "valuation" not in low_conf:
            low_conf.append("valuation")

    total = base + sum(a.points for a in adjustments)
    risk_score = int(round(max(0.0, min(100.0, total))))

    # --- review gates (block APPROVE and REJECT) ---------------------------
    gates: list[str] = []
    for st, why in unavailable.items():
        gates.append(f"stage_{why}:{st}")
    if val and not price_ok:
        gates.append("price_unavailable")
    if used_fallback:
        gates.append("default_risk_unavailable")
    if oor:
        gates.append("default_risk_out_of_range")
    if (block["documents"] or {}).get("needsReview") is True:
        gates.append("documents_need_review")
    if (val or {}).get("needsReview") is True:
        gates.append("valuation_needs_review")
    for st in low_conf:
        gates.append(f"low_confidence:{st}")

    # --- recommendation ------------------------------------------------------
    if risk_score >= C.REJECT_MIN_SCORE and not gates:
        rec = "REJECT"
    elif risk_score <= C.APPROVE_MAX_SCORE and not gates:
        rec = "APPROVE"
    else:
        rec = "REVIEW"

    # --- confidence ---------------------------------------------------------
    used_conf = [c for st in STAGES if block[st] and (c := _num(block[st].get("confidence"))) is not None]
    conf_total = min(used_conf) if used_conf else 0.0
    conf_total -= C.CONFIDENCE_PENALTY_PER_MISSING_STAGE * len(unavailable)
    conf_total = round(max(0.0, conf_total), 2)

    # --- warnings (contract section 6 draft codes + default_risk_unavailable)
    w: list[str] = []
    if low_conf:
        w.append("low_confidence_inputs")
    if "failed" in unavailable.values() or "missing" in unavailable.values():
        w.append("stage_failed")
    if "skipped" in unavailable.values():
        w.append("stage_skipped")
    if not price_ok:
        w.append("valuation_unavailable")
    if ltav is None:
        w.append("loan_to_value_unavailable")
    if val and (val.get("repairCostsIllustrative") is True or "repair_costs_illustrative" in (val.get("warnings") or [])):
        w.append("repair_costs_illustrative")
    if (val or {}).get("needsReview") is True:
        w.append("valuation_needs_review")
    if (block["documents"] or {}).get("needsReview") is True:
        w.append("documents_need_review")
    if used_fallback:
        w.append("default_risk_unavailable")
    if oor:
        w.append("default_risk_out_of_range")

    return ScoreResult(
        risk_score=risk_score,
        base_score=round(base, 2),
        default_probability_used=prob,
        used_fallback_probability=used_fallback,
        adjustments=adjustments,
        recommendation=rec,
        review_gates=gates,
        needs_review=bool(gates) or rec == "REVIEW",
        loan_to_adjusted_value=ltav,
        confidence=conf_total,
        warnings=w,
        unavailable_stages=unavailable,
        low_confidence_stages=low_conf,
        price_available=price_ok,
        out_of_range_features=oor,
    )


# Contract section 6 example request (illustrative inputs, not model outputs).
_EXAMPLE = {
    "application": {"loanAmount": 1800000, "vehicle": {"make": "Toyota", "model": "Corolla", "year": 2018}},
    "stageStatus": {"damage": "ok", "documents": "ok", "valuation": "ok", "defaultRisk": "ok"},
    "damage": {"summary": {"damageCount": 1, "overallSeverity": "moderate", "affectedParts": []}, "confidence": 0.55},
    "extraction": {"monthlyIncome": 150000, "confidence": 0.0, "needsReview": True},
    "valuation": {"marketPrice": 2400000, "repairDeduction": 85000, "adjustedValue": 2315000,
                  "confidence": 0.60, "needsReview": False, "repairCostsIllustrative": True},
    "defaultRisk": {"defaultProbability": 0.23, "riskBand": "MEDIUM", "confidence": 0.64},
}

if __name__ == "__main__":
    import json

    print("Contract section 6 example INPUTS (illustrative), scored by this code:")
    print(json.dumps(compute_score(_EXAMPLE).to_dict(), indent=2))
