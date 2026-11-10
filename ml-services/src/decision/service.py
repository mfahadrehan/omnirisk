"""Decision service core (no web code): request -> contract section 6 response.

Order: validate (done by FastAPI) -> deterministic score -> reasoner explains ->
honesty check -> merge review flags -> response. Never invents a score: if the
reasoner fails, ReasonerError propagates and the API returns 502.
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import config as C
from . import env
from .api_models import DecisionRequest
from .honesty import check_output
from .reasoner import Reasoner, ReasonerError
from .scoring import compute_score

MODEL_VERSION = "decision-rules-1.0.0"  # free text per contract; the text writer is reported in `reasoner`
log = logging.getLogger("omnirisk.decision")
_LOG_LOCK = threading.Lock()
# data/ is git-ignored (status file), so call logs never reach git by accident.
_DEFAULT_LOG = Path(__file__).resolve().parents[2] / "data" / "decision_logs" / "decision_calls.jsonl"


def _redact(text: str) -> str:
    """Remove the Gemini key from anything we log (belt and braces; it is never put there)."""
    key = env.get("GEMINI_API_KEY")
    return text.replace(key, "***") if key else text


def log_call(entry: dict[str, Any]) -> None:
    """One JSON line per call: inputs and outputs, no secrets."""
    line = _redact(json.dumps(entry, ensure_ascii=False, default=str))
    log.info("decision call %s", line)
    path = Path(env.get("DECISION_LOG_PATH") or _DEFAULT_LOG)
    try:
        with _LOG_LOCK:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
    except OSError as e:  # logging must never break a decision
        log.warning("could not write call log: %s", e)


def assess(req: DecisionRequest, reasoner: Reasoner) -> dict[str, Any]:
    d = req.model_dump()
    score = compute_score(d)

    out = reasoner.explain(d, score)  # may raise ReasonerError -> 502

    problems = check_output(d, score, out)
    if problems:
        if reasoner.name == "stub":
            raise RuntimeError("stub reasoner produced non-compliant text: " + ", ".join(problems))
        raise ReasonerError("reasoner output failed honesty checks: " + ", ".join(problems))

    # Gemini can raise the review flag, never lower the rule-based one.
    needs_review = bool(out.needsHumanReview or score.needs_review or score.confidence < C.CONFIDENCE_THRESHOLD)

    warnings = list(score.warnings)
    if reasoner.name == "stub":
        warnings.append("reasoner_is_stub")  # so no UI can show stub text as AI reasoning

    response = {
        "requestId": req.requestId,
        "applicationId": req.applicationId,
        "service": "decision",
        "modelVersion": MODEL_VERSION,
        "reasoner": reasoner.name,
        "llmModel": reasoner.llm_model,
        "stageStatus": req.stageStatus.model_dump(),
        "riskScore": score.risk_score,
        "recommendation": score.recommendation,
        "needsHumanReview": needs_review,
        "reasons": [r.model_dump() for r in out.reasons],
        "narrative": out.narrative,
        "loanToAdjustedValue": score.loan_to_adjusted_value,
        "confidence": score.confidence,
        "warnings": warnings,
        "scoreBreakdown": {
            "baseScore": score.base_score,
            "defaultProbabilityUsed": score.default_probability_used,
            "usedFallbackProbability": score.used_fallback_probability,
            "adjustments": [{"rule": a.rule, "points": a.points, "detail": a.detail} for a in score.adjustments],
            "reviewGates": score.review_gates,
        },
    }
    log_call({"at": datetime.now(timezone.utc).isoformat(), "input": d, "output": response})
    return response
