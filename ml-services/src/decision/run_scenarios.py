"""Run 5 hand-made scenarios against the RUNNING decision service and save the results.

Start the service first:   uvicorn src.decision.api:app --port 8004
Then:                      python -m src.decision.run_scenarios

Inputs are INVENTED illustrations. The outputs written to the markdown file are
whatever the service actually returned; nothing is edited by hand. The "design
expectation" column was written before the run and is compared, not assumed.
"""
from __future__ import annotations

import copy
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import config as C
from .contract_check import validate_response
from .sample_requests import base_request, with_stage_status

URL = os.environ.get("DECISION_URL", "http://127.0.0.1:8004")
OUT = Path(__file__).resolve().parents[3] / "docs" / "results" / "decision_service_results.md"


def _scenarios() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    r = base_request()
    r["requestId"], r["applicationId"] = "scn-1", "app-scn-1"
    out.append(dict(name="1. Clean approve", req=r, expect=("APPROVE", False),
                    why="Every stage ok; LOW default band (12%); minor damage; loan is 65% of the adjusted value; no review flags."))

    r = base_request()
    r["requestId"], r["applicationId"] = "scn-2", "app-scn-2"
    r["damage"] = {"summary": {"damageCount": 4, "overallSeverity": "severe", "affectedParts": []}, "confidence": 0.80, "warnings": []}
    r["application"]["loanAmount"] = 1500000
    r["valuation"].update(marketPrice=2000000, repairDeduction=400000, adjustedValue=1600000)
    r["defaultRisk"] = {"defaultProbability": 0.30, "riskBand": "HIGH",
                        "topFactors": [
                            {"feature": "loanToValue", "value": 0.94, "contribution": 0.08, "direction": "increases_risk"},
                            {"feature": "creditScore", "value": 640.0, "contribution": 0.03, "direction": "increases_risk"},
                            {"feature": "employmentType", "value": "SELF_EMPLOYED", "contribution": 0.02, "direction": "increases_risk"}],
                        "confidence": 0.90, "warnings": []}
    out.append(dict(name="2. Heavy damage", req=r, expect=("REJECT", False),
                    why="Severe damage on 4 items, HIGH default band (30%), loan is 94% of the adjusted value (inside the model's training range), all inputs confident. Shows that REJECT needs clean inputs and a high score. The out-of-range case is covered by a test."))

    r = with_stage_status(base_request(), "damage", "failed")
    r["requestId"], r["applicationId"] = "scn-3", "app-scn-3"
    r["extraction"] = {"monthlyIncome": None, "monthlyDebtPayments": None, "debtToIncomeRatio": None, "employmentStatus": None,
                       "confidence": 0.0, "needsReview": True, "warnings": ["monthly_income_not_found"]}
    out.append(dict(name="3. Weak documents and a failed stage", req=r, expect=("REVIEW", True),
                    why="Damage stage failed; documents give no income (confidence 0.0, flagged). The score alone would be low, so the review gates must decide."))

    r = base_request()
    r["requestId"], r["applicationId"] = "scn-4", "app-scn-4"
    r["valuation"] = {"marketPrice": None, "repairDeduction": 36000, "adjustedValue": None, "comparableCount": 0, "confidence": 0.0,
                      "needsReview": True, "repairCostsIllustrative": True, "warnings": ["no_comparables", "repair_costs_illustrative"]}
    out.append(dict(name="4. Null price", req=r, expect=("REVIEW", True),
                    why="Market service found no comparables: price and adjusted value are null. The score alone would be low; a null price must never give APPROVE."))

    r = base_request()
    r["requestId"], r["applicationId"] = "scn-5", "app-scn-5"
    r["application"]["loanAmount"] = 2400000
    r["damage"] = {"summary": {"damageCount": 3, "overallSeverity": "severe", "affectedParts": []}, "confidence": 0.80, "warnings": []}
    r["extraction"].update(monthlyIncome=120000, monthlyDebtPayments=74400, debtToIncomeRatio=0.62)
    r["valuation"].update(marketPrice=2000000, repairDeduction=200000, adjustedValue=1800000)
    r["defaultRisk"].update(defaultProbability=0.10, riskBand="LOW")
    out.append(dict(name="5. Conflicting signals", req=r, expect=("REVIEW", True),
                    why="LOW default band (10%) but severe damage and a loan of 133% of the adjusted value; documents show DTI 0.62. Confident inputs, so no gate fires; the middle score decides."))
    return out


def post_json(url: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    data = json.dumps(body).encode("utf-8")
    rq = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(rq, timeout=90) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def get_json(url: str) -> dict[str, Any]:
    with urllib.request.urlopen(url, timeout=10) as resp:
        return json.loads(resp.read())


def run_all(post: Callable[[dict[str, Any]], tuple[int, dict[str, Any]]]) -> list[dict[str, Any]]:
    results = []
    for s in _scenarios():
        status, resp = post(copy.deepcopy(s["req"]))
        problems = validate_response(resp, s["req"]) if status == 200 else [f"HTTP {status}: {resp}"]
        s.update(status=status, resp=resp, problems=problems)
        results.append(s)
    return results


def write_markdown(results: list[dict[str, Any]], health: dict[str, Any], path: Path = OUT) -> None:
    L = []
    L.append("# Decision service: scenario results (port 8004)\n")
    L.append(f"Generated by `python -m src.decision.run_scenarios` on {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC. Do not edit by hand.\n")
    L.append(f"Service: `{health.get('modelVersion')}`, reasoner **`{health.get('reasoner')}`**, llmModel `{health.get('llmModel')}`.\n")
    L.append("> **Read this first.** The inputs below are invented illustrations written to exercise the rules. "
             "The outputs are exactly what the service returned. They say nothing about model accuracy. "
             "When the reasoner is `stub`, the reasons and narrative come from fixed templates, not from an LLM. "
             "The score and recommendation are deterministic rules and never come from Gemini. "
             "The thresholds and weights are design choices, not measured values.\n")
    L.append("## Summary\n")
    L.append("| Scenario | Design expectation | Score | Recommendation | Needs human review | Confidence | Loan / adjusted value | Matches expectation | Contract-valid |")
    L.append("|---|---|---:|---|:-:|---:|---:|:-:|:-:|")
    for s in results:
        r = s["resp"] if s["status"] == 200 else {}
        got = (r.get("recommendation"), r.get("needsHumanReview"))
        ok = "yes" if got == s["expect"] else "**NO**"
        valid = "yes" if not s["problems"] else "**NO**"
        L.append(f"| {s['name']} | {s['expect'][0]}, review={s['expect'][1]} | {r.get('riskScore')} | {r.get('recommendation')} | {r.get('needsHumanReview')} | {r.get('confidence')} | {r.get('loanToAdjustedValue')} | {ok} | {valid} |")
    L.append("")
    for s in results:
        L.append(f"## {s['name']}\n")
        L.append(f"**Why this scenario:** {s['why']}\n")
        if s["problems"]:
            L.append("**Contract problems:** " + "; ".join(s["problems"]) + "\n")
        L.append("Request (invented inputs):\n")
        L.append("```json\n" + json.dumps(s["req"], indent=2) + "\n```\n")
        L.append(f"Response (HTTP {s['status']}):\n")
        L.append("```json\n" + json.dumps(s["resp"], indent=2) + "\n```\n")
    L.append("## Design constants used (`src/decision/config.py`)\n")
    L.append(f"- Base score = defaultProbability / {C.PROB_AT_SCORE_100} x 100. APPROVE at or below {C.APPROVE_MAX_SCORE}, REJECT at or above {C.REJECT_MIN_SCORE}, both only with no review gate; otherwise REVIEW.")
    L.append(f"- Damage severity points {C.DAMAGE_SEVERITY_POINTS}; loan-to-adjusted-value bands {[(b if b != float('inf') else 'inf', p) for b, p in C.LTAV_BANDS]}.")
    L.append(f"- Missing-stage points {C.MISSING_STAGE_POINTS}; low-confidence points {C.LOW_CONFIDENCE_POINTS_PER_STAGE} per stage; uncertainty cap {C.UNCERTAINTY_POINTS_CAP}; confidence threshold {C.CONFIDENCE_THRESHOLD}.\n")
    L.append("## Limitations\n")
    L.append("- Five invented cases are an illustration of the rules, not an evaluation. No real applications were scored.")
    L.append("- The default model is weak (test ROC-AUC 0.6222) and trained on another market's approved loans; the score inherits that.")
    L.append("- Loan-to-adjusted-value partly repeats the default model's loanToValue feature (double counting), kept small on purpose.")
    L.append("- Repair costs are illustrative placeholders; the market price is an asking-price snapshot from one source.")
    L.append("- The Gemini reasoner is written but untested against the real API; every result above used the reasoner named at the top.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def main() -> None:
    health = get_json(f"{URL}/health")
    results = run_all(lambda body: post_json(f"{URL}/v1/decision/assess", body))
    write_markdown(results, health)
    print(f"reasoner={health.get('reasoner')} llmModel={health.get('llmModel')}")
    print(f"{'scenario':42} {'score':>5} {'recommendation':>14} {'review':>6} {'conf':>5}  expected          contract")
    for s in results:
        r = s["resp"] if s["status"] == 200 else {}
        exp = f"{s['expect'][0]}/{s['expect'][1]}"
        print(f"{s['name']:42} {str(r.get('riskScore')):>5} {str(r.get('recommendation')):>14} {str(r.get('needsHumanReview')):>6} {str(r.get('confidence')):>5}  {exp:17} {'valid' if not s['problems'] else 'PROBLEMS: ' + '; '.join(s['problems'])}")
    print(f"written: {OUT}")


if __name__ == "__main__":
    main()
