"""Checks that a decision response follows contract section 6 (0.5-draft + 0.6 additions).

Returns a list of problems (empty = valid). Used by pytest and run_scenarios.
"""
from __future__ import annotations

import re
from typing import Any

SNAKE = re.compile(r"^[a-z][a-z0-9_]*$")
REQUIRED = ("requestId", "applicationId", "service", "modelVersion", "reasoner", "llmModel", "stageStatus", "riskScore",
            "recommendation", "needsHumanReview", "reasons", "narrative", "loanToAdjustedValue", "confidence", "warnings")


def validate_response(resp: dict[str, Any], req: dict[str, Any]) -> list[str]:
    p: list[str] = []
    for k in REQUIRED:
        if k not in resp:
            p.append(f"missing key {k}")
    if p:
        return p
    if resp["requestId"] != req["requestId"] or resp["applicationId"] != req["applicationId"]:
        p.append("ids not echoed")
    if resp["service"] != "decision":
        p.append("service != decision")
    if resp["reasoner"] not in ("stub", "gemini"):
        p.append("reasoner must be stub or gemini")
    if resp["reasoner"] == "stub" and resp["llmModel"] is not None:
        p.append("stub must have llmModel null")
    if resp["stageStatus"] != req["stageStatus"]:
        p.append("stageStatus not echoed")
    rs = resp["riskScore"]
    if not (isinstance(rs, int) and not isinstance(rs, bool) and 0 <= rs <= 100):
        p.append("riskScore must be an int 0-100")
    if resp["recommendation"] not in ("APPROVE", "REVIEW", "REJECT"):
        p.append("bad recommendation")
    if not isinstance(resp["needsHumanReview"], bool):
        p.append("needsHumanReview must be bool")
    reasons = resp["reasons"]
    if not (isinstance(reasons, list) and 2 <= len(reasons) <= 6):
        p.append("reasons must have 2-6 items")
    else:
        for r in reasons:
            if r.get("impact") not in ("increases_risk", "decreases_risk", "neutral") or not r.get("factor") or not r.get("detail"):
                p.append(f"bad reason {r}")
    if not (isinstance(resp["narrative"], str) and 0 < len(resp["narrative"].split()) <= 120):
        p.append("narrative must be 1-120 words")
    ltav = resp["loanToAdjustedValue"]
    if ltav is not None and not isinstance(ltav, (int, float)):
        p.append("loanToAdjustedValue must be number or null")
    c = resp["confidence"]
    if not (isinstance(c, (int, float)) and 0 <= c <= 1):
        p.append("confidence must be 0-1")
    w = resp["warnings"]
    if not (isinstance(w, list) and all(isinstance(x, str) and SNAKE.match(x) for x in w)):
        p.append("warnings must be snake_case strings")
    # contract rules from 0.5
    val = req.get("valuation")
    price_missing = (not val) or val.get("marketPrice") is None or val.get("adjustedValue") is None
    if req["stageStatus"]["valuation"] != "ok":
        price_missing = True
    if price_missing:
        if resp["recommendation"] == "APPROVE":
            p.append("null price must never give APPROVE")
        if ltav is not None:
            p.append("loanToAdjustedValue must be null when the price is unavailable")
        for code in ("valuation_unavailable", "loan_to_value_unavailable"):
            if code not in w:
                p.append(f"missing warning {code}")
    return p
