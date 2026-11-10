"""STUB reasoner: template-based, deterministic, no LLM, no network.

Every response it produces is labelled `reasoner: "stub"` by the service. It
fills fixed sentence templates with the real input values and the real SHAP
factors, and it always states the required honesty points from facts.py.
It is NOT Gemini and its wording is not "AI reasoning"; it exists so the whole
pipeline runs without an API key.
"""
from __future__ import annotations

from typing import Any

from . import config as C
from .facts import required_statements
from .reasoner import Reasoner
from .schemas import MAX_NARRATIVE_WORDS, Reason, ReasonerOutput
from .scoring import ScoreResult, _ltav_points

MAX_REASONS = 6
GATE_PHRASES = {
    "price_unavailable": "market price unavailable",
    "default_risk_unavailable": "default-risk output unavailable",
    "default_risk_out_of_range": "default-model input outside training range",
    "documents_need_review": "documents flagged for review",
    "valuation_needs_review": "valuation flagged for review",
}


def _fmt(v: Any) -> str:
    if v is None:
        return "not provided"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, float):
        return f"{v:.2f}"
    return str(v)


def _pkr(x: Any) -> str:
    return f"PKR {int(round(float(x))):,}"


def _gate_phrase(g: str) -> str:
    if g in GATE_PHRASES:
        return GATE_PHRASES[g]
    kind, _, stage = g.partition(":")
    if kind.startswith("stage_"):
        return f"{stage} stage {kind[len('stage_'):]}"
    if kind == "low_confidence":
        return f"low confidence in {stage}"
    return g


class StubReasoner(Reasoner):
    name = "stub"
    llm_model = None

    def explain(self, req: dict[str, Any], score: ScoreResult) -> ReasonerOutput:
        stmts = required_statements(req, score)
        reasons: list[Reason] = []

        # 1) required honesty statements, merged into at most three reasons
        for group, factor in (("availability", "data_availability"), ("review", "review_flags"), ("illustrative", "repair_costs")):
            texts = [s["text"] for s in stmts if s["group"] == group]
            if texts:
                reasons.append(Reason(factor=factor, impact="neutral", detail=" ".join(texts)))

        # 2) evidence reasons in priority order, as many as still fit
        cands: list[Reason] = []
        dr = req.get("defaultRisk") if "defaultRisk" not in score.unavailable_stages else None

        if dr and not score.used_fallback_probability:
            p = score.default_probability_used
            band = dr.get("riskBand")
            impact = {"LOW": "decreases_risk", "HIGH": "increases_risk"}.get(band, "neutral")
            cands.append(Reason(
                factor="defaultProbability", impact=impact,
                detail=(f"The default model estimates a {p * 100:.1f}% default probability (risk band {band}). "
                        "This is a weak signal (test ROC-AUC about 0.62) from a model trained on another market, so it is not a verdict.")))

        if score.loan_to_adjusted_value is not None:
            pts = _ltav_points(score.loan_to_adjusted_value)
            cands.append(Reason(
                factor="loanToAdjustedValue",
                impact="increases_risk" if pts > 0 else "decreases_risk" if pts < 0 else "neutral",
                detail=(f"The loan is about {score.loan_to_adjusted_value * 100:.0f}% of the damage-adjusted vehicle value, "
                        "which rests on asking prices from one market snapshot.")))

        dmg = req.get("damage") if "damage" not in score.unavailable_stages else None
        if dmg:
            summ = dmg.get("summary") or {}
            sev, count = summ.get("overallSeverity"), summ.get("damageCount")
            tail = (" Severity is a heuristic from box area, and the detector missed about four in ten annotated damage boxes in testing, "
                    "so 'none' is weak evidence." if sev == "none" else " Severity is a heuristic derived from box area.")
            cands.append(Reason(
                factor="damage", impact="increases_risk" if sev in ("minor", "moderate", "severe") else "neutral",
                detail=f"Damage detection found {count} item(s) with overall severity {sev}.{tail}"))

        tops = (dr or {}).get("topFactors") or []
        if tops:
            cands.append(self._shap_reason(tops[0]))

        ext = req.get("extraction") if "documents" not in score.unavailable_stages else None
        if ext:
            income, dti = ext.get("monthlyIncome"), ext.get("debtToIncomeRatio")
            a = f"Documents show a monthly income of {_pkr(income)}." if income is not None else "Monthly income could not be extracted (insufficient data)."
            b = (f" Debt-to-income is {dti:.2f}, counting existing obligations only." if dti is not None
                 else " Existing debt payments could not be extracted, so debt-to-income is unknown (insufficient data).")
            cands.append(Reason(factor="debtToIncomeRatio", impact="neutral",
                                detail=a + b + " This is supporting evidence only; income and debt-to-income are not inputs to the default model."))

        if len(tops) > 1:
            cands.append(self._shap_reason(tops[1]))

        for c in cands:
            if len(reasons) < MAX_REASONS:
                reasons.append(c)

        if len(reasons) < 2:  # degenerate case: keep the contract minimum of 2
            reasons.append(Reason(
                factor="recommendation_basis", impact="neutral",
                detail=f"Score {score.risk_score}/100 against the APPROVE threshold of {C.APPROVE_MAX_SCORE} and the REJECT threshold of {C.REJECT_MIN_SCORE}; most inputs are missing (insufficient data)."))

        return ReasonerOutput(
            reasons=reasons,
            narrative=self._narrative(score, req),
            needsHumanReview=bool(score.needs_review or score.confidence < C.CONFIDENCE_THRESHOLD),
        )

    # ------------------------------------------------------------------
    @staticmethod
    def _shap_reason(t: dict[str, Any]) -> Reason:
        up = t.get("direction") == "increases_risk"
        value = "no bureau history" if (t.get("feature") == "creditScore" and t.get("value") is None) else _fmt(t.get("value"))
        return Reason(
            factor=str(t.get("feature", "unknown")), impact="increases_risk" if up else "decreases_risk",
            detail=(f"In the default model, {t.get('feature')} = {value} {'raises' if up else 'lowers'} the predicted default probability. "
                    "SHAP describes what the model learned, not a real-world cause of default."))

    @staticmethod
    def _narrative(score: ScoreResult, req: dict[str, Any]) -> str:
        s_score = f"Risk score {score.risk_score}/100 (higher is riskier); recommendation {score.recommendation}."
        if score.used_fallback_probability:
            s_model = "The default-risk output is unavailable (insufficient data), so the score starts from a neutral base rate."
        else:
            band = (req.get("defaultRisk") or {}).get("riskBand")
            s_model = (f"The default model gives {score.default_probability_used * 100:.1f}% (band {band}), "
                       "a weak signal (test ROC-AUC about 0.62).")
        phrases = [_gate_phrase(g) for g in score.review_gates]
        if not score.price_available and GATE_PHRASES["price_unavailable"] not in phrases:
            phrases.append(GATE_PHRASES["price_unavailable"])  # e.g. whole valuation stage failed
        s_flags_full = f"Open issues: {'; '.join(phrases)}." if phrases else ""
        s_flags_short = (f"Open issues: {'; '.join(phrases[:3])}, and others." if len(phrases) > 3 else s_flags_full)
        s_illus = "Repair costs are illustrative estimates." if "repair_costs_illustrative" in score.warnings else ""
        adj = ", ".join(f"{a.rule.replace('_', ' ')} ({a.points:+g})" for a in score.adjustments)
        s_adj = f"Score adjustments: {adj}." if adj else ""
        s_close = "Income and debt-to-income are evidence only, and no cause of default is implied."
        s_close_short = "Evidence only; no cause of default is implied."

        variants = [
            (s_flags_full, s_adj, s_close),
            (s_flags_full, "", s_close),
            (s_flags_short, "", s_close),
            (s_flags_short, "", s_close_short),
        ]
        text = ""
        for flags, adjs, close in variants:
            text = " ".join(p for p in (s_score, s_model, flags, s_illus, adjs, close) if p)
            if len(text.split()) <= MAX_NARRATIVE_WORDS:
                break
        return text


if __name__ == "__main__":
    import json

    from .scoring import _EXAMPLE, compute_score

    sc = compute_score(_EXAMPLE)
    out = StubReasoner().explain(_EXAMPLE, sc)
    print("STUB reasoner output for the contract example INPUTS (illustrative):")
    print(json.dumps(out.model_dump(), indent=2))
