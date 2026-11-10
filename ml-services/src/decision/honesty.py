"""Honesty rules for the decision text, enforced in code for BOTH reasoners.

check_output() returns a list of problems (empty = fine). It is a keyword and
pattern check, not a proof that the text is truthful: it catches missing
required statements, causal or overconfident wording, a wrong score or
recommendation in the narrative, and a few formatting slips.

- Stub: a problem means a bug in the stub (the service returns 500).
- Gemini: a problem makes the output invalid -> one retry -> 502 upstream_error.
  The service never repairs or invents text.
"""
from __future__ import annotations

import re
from typing import Any

from .facts import required_statements
from .schemas import ReasonerOutput
from .scoring import ScoreResult

STAGE_WORDS = {
    "damage": ("damage",),
    "documents": ("document",),
    "valuation": ("valuation", "market", "price"),
    "defaultRisk": ("default",),
}
STATUS_WORDS = ("failed", "skipped", "missing", "unavailable", "insufficient data")

CAUSAL = re.compile(r"\b(because|caused|causes|causing|leads? to|led to|results? in|resulted in|as a result|due to)\b", re.I)
OVERCONFIDENT = re.compile(r"\b(will default|guarantee[sd]?|certain(ly)?|definitely|proves?|no risk|risk-free|safe borrower)\b", re.I)
SCORE_IN_TEXT = re.compile(r"(\d{1,3})\s*/\s*100")
COLON_GLITCH = re.compile(r":[A-Za-z]")
NEGATED_CAUSE = re.compile(r"\b(not|nor|no)\s+(what\s+|the\s+|a\s+)?(real-world\s+)?(causes?|caused)\b", re.I)


def _has_any(t: str, words: tuple[str, ...]) -> bool:
    return any(w in t for w in words)


def _statement_ok(code: str, t: str, score: ScoreResult) -> bool:
    if code == "stage_unavailable":
        return all(_has_any(t, STAGE_WORDS[s]) for s in score.unavailable_stages) and _has_any(t, STATUS_WORDS)
    if code == "valuation_unavailable":
        return "price" in t and _has_any(t, ("unavailable", "not available", "missing", "null"))
    if code == "default_risk_unavailable":
        return "default" in t and _has_any(t, ("unavailable", "not available", "missing"))
    if code == "default_risk_out_of_range":
        return "default" in t and "outside" in t and "training" in t
    if code == "documents_need_review":
        return "document" in t and "review" in t
    if code == "valuation_needs_review":
        return _has_any(t, ("valuation", "market")) and "review" in t
    if code == "low_confidence_inputs":
        return "confidence" in t and _has_any(t, ("low", "below"))
    if code == "repair_costs_illustrative":
        return "illustrative" in t
    return True


def check_output(req: dict[str, Any], score: ScoreResult, out: ReasonerOutput) -> list[str]:
    problems: list[str] = []
    reasons_t = " ".join(r.detail for r in out.reasons).lower()
    narr_t = out.narrative.lower()
    both_t = reasons_t + " " + narr_t

    # 1. required statements must be in the reasons AND in the narrative
    for st in required_statements(req, score):
        for where, t in (("reasons", reasons_t), ("narrative", narr_t)):
            if not _statement_ok(st["code"], t, score):
                problems.append(f"missing_statement:{st['code']}:{where}")

    # 2. no causal or overconfident wording
    for m in CAUSAL.finditer(NEGATED_CAUSE.sub(" ", both_t)):  # "not what causes default" is allowed
        problems.append(f"causal_wording:{m.group(0)}")
    for m in OVERCONFIDENT.finditer(both_t):
        problems.append(f"overconfident_wording:{m.group(0)}")

    # 3. the default model's weakness must be stated whenever its output is used
    if not score.used_fallback_probability and "weak" not in both_t:
        problems.append("missing_model_weakness")

    # 4. income / DTI only as evidence
    if "income" in both_t and "evidence" not in both_t:
        problems.append("income_not_marked_as_evidence")

    # 5. the narrative must not contradict the rule-based result
    for m in SCORE_IN_TEXT.finditer(out.narrative):
        if int(m.group(1)) != score.risk_score:
            problems.append(f"narrative_score_mismatch:{m.group(1)}")
    for other in {"APPROVE", "REVIEW", "REJECT"} - {score.recommendation}:
        if re.search(rf"\b{other}\b", out.narrative):
            problems.append(f"narrative_names_other_recommendation:{other}")

    # 6. formatting slip such as "issues:documents"
    if COLON_GLITCH.search(out.narrative):
        problems.append("narrative_missing_space_after_colon")
    return problems


if __name__ == "__main__":
    # Sweep: the STUB over every combination of stage status, review flags, null price
    # and illustrative repair costs. Inputs are invented; this checks the logic only.
    import copy
    import itertools

    from .sample_requests import base_request, with_stage_status
    from .scoring import STAGES, compute_score
    from .stub_reasoner import StubReasoner

    stub = StubReasoner()
    total = bad = approve_with_gate = 0
    first: list[str] = []
    for statuses in itertools.product(("ok", "failed", "skipped"), repeat=4):
        for docs_rev, val_rev, null_price, illus, oor in itertools.product((False, True), repeat=5):
            r = base_request()
            for st, s in zip(STAGES, statuses):
                r = with_stage_status(r, st, s)
            if r["extraction"]:
                r["extraction"]["needsReview"] = docs_rev
            if r["valuation"]:
                r["valuation"]["needsReview"] = val_rev
                r["valuation"]["repairCostsIllustrative"] = illus
                if null_price:
                    r["valuation"].update(marketPrice=None, adjustedValue=None, comparableCount=0, confidence=0.0)
            if r["defaultRisk"] and oor:
                r["defaultRisk"]["warnings"] = ["feature_out_of_range_loanToValue"]
            sc = compute_score(r)
            out = stub.explain(r, sc)
            total += 1
            problems = check_output(r, sc, out)
            if problems:
                bad += 1
                if len(first) < 5:
                    first.append(f"{statuses} docs_rev={docs_rev} val_rev={val_rev} null_price={null_price} illus={illus} oor={oor}: {problems}")
            if sc.recommendation == "APPROVE" and (sc.review_gates or not sc.price_available):
                approve_with_gate += 1
    print(f"stub sweep: {total} combinations, {bad} with honesty problems, {approve_with_gate} APPROVE with a gate or null price")
    for line in first:
        print("  ", line)
