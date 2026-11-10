"""Tests for the decision service (port 8004). No network, no API key.

Gemini is covered only through a fake `_call_model`; the real SDK call is untested.
All request values are invented illustrations.
"""
import copy
import itertools

import pytest
from fastapi.testclient import TestClient

from src.decision import config as C
from src.decision.api import app
from src.decision.contract_check import validate_response
from src.decision.gemini_reasoner import GeminiReasoner, strip_fences
from src.decision.honesty import check_output
from src.decision.reasoner import Reasoner, ReasonerError
from src.decision.sample_requests import base_request, with_stage_status
from src.decision.scoring import STAGES, compute_score
from src.decision.stub_reasoner import StubReasoner

URL = "/v1/decision/assess"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DECISION_LOG_PATH", str(tmp_path / "calls.jsonl"))
    app.state.reasoner = StubReasoner()
    return TestClient(app)


def post(client, req):
    r = client.post(URL, json=req)
    return r, r.json()


def test_health(client):
    j = client.get("/health").json()
    assert j["status"] == "ok" and j["service"] == "decision" and j["reasoner"] == "stub" and j["llmModel"] is None


def test_clean_case_is_valid_and_approved_by_stub(client):
    req = base_request()
    r, j = post(client, req)
    assert r.status_code == 200
    assert validate_response(j, req) == []
    assert j["recommendation"] == "APPROVE" and j["needsHumanReview"] is False
    assert j["reasoner"] == "stub" and "reasoner_is_stub" in j["warnings"]
    assert j["scoreBreakdown"]["baseScore"] == 24.0  # 0.12 / 0.5 * 100


def test_null_price_never_approves(client):
    req = base_request()
    req["valuation"].update(marketPrice=None, adjustedValue=None, comparableCount=0, confidence=0.0, needsReview=True)
    r, j = post(client, req)
    assert r.status_code == 200 and validate_response(j, req) == []
    assert j["recommendation"] == "REVIEW" and j["loanToAdjustedValue"] is None
    assert {"valuation_unavailable", "loan_to_value_unavailable", "valuation_needs_review"} <= set(j["warnings"])
    assert "price" in j["narrative"].lower()


def test_failed_stage_forces_review_and_is_stated(client):
    req = with_stage_status(base_request(), "damage", "failed")
    r, j = post(client, req)
    assert j["recommendation"] == "REVIEW" and j["needsHumanReview"] is True
    assert "stage_failed" in j["warnings"] and "failed" in j["narrative"].lower()


def test_default_risk_unavailable_uses_neutral_base_and_review(client):
    req = with_stage_status(base_request(), "defaultRisk", "failed")
    r, j = post(client, req)
    assert j["recommendation"] == "REVIEW" and "default_risk_unavailable" in j["warnings"]
    assert j["scoreBreakdown"]["usedFallbackProbability"] is True
    assert j["scoreBreakdown"]["defaultProbabilityUsed"] == C.FALLBACK_DEFAULT_PROBABILITY


def test_high_score_clean_inputs_rejects_but_gate_blocks_reject():
    req = base_request()
    req["defaultRisk"].update(defaultProbability=0.40, riskBand="HIGH")
    req["damage"]["summary"].update(overallSeverity="severe", damageCount=3)
    assert compute_score(req).recommendation == "REJECT"
    req["extraction"]["needsReview"] = True  # any gate downgrades REJECT to REVIEW
    assert compute_score(req).recommendation == "REVIEW"


def test_out_of_range_default_input_blocks_reject_and_is_stated(client):
    req = base_request()
    req["defaultRisk"].update(defaultProbability=0.40, riskBand="HIGH")
    req["damage"]["summary"].update(overallSeverity="severe", damageCount=3)
    r, j = post(client, req)
    assert j["recommendation"] == "REJECT"  # clean inputs: the rules reject
    req["defaultRisk"]["warnings"] = ["feature_out_of_range_loanToValue"]
    r, j = post(client, req)
    assert r.status_code == 200 and validate_response(j, req) == []
    assert j["recommendation"] == "REVIEW" and j["needsHumanReview"] is True
    assert "default_risk_out_of_range" in j["warnings"] and "default_risk_out_of_range" in j["scoreBreakdown"]["reviewGates"]
    assert "outside" in j["narrative"].lower() and "training" in j["narrative"].lower()
    assert any("loanToValue" in x["detail"] and "training" in x["detail"] for x in j["reasons"])


def test_thresholds_boundaries():
    req = base_request()
    req["damage"]["summary"].update(overallSeverity="none", damageCount=0)
    req["defaultRisk"]["defaultProbability"] = 0.175  # base 35.0, no adjustments -> APPROVE at the boundary
    assert compute_score(req).risk_score == 35 and compute_score(req).recommendation == "APPROVE"
    req["defaultRisk"]["defaultProbability"] = 0.18  # base 36 -> REVIEW
    assert compute_score(req).recommendation == "REVIEW"


def test_invalid_input_returns_contract_422(client):
    req = base_request()
    req["application"]["loanAmount"] = -5
    r, j = post(client, req)
    assert r.status_code == 422 and j["error"]["code"] == "invalid_input" and j["requestId"] == "req-sample"
    r, j = post(client, {"requestId": "r9"})
    assert r.status_code == 422 and j["requestId"] == "r9"


def test_probability_out_of_range_is_rejected(client):
    req = base_request()
    req["defaultRisk"]["defaultProbability"] = 23  # percent instead of fraction
    r, j = post(client, req)
    assert r.status_code == 422 and j["error"]["code"] == "invalid_input"


def test_reasoner_failure_returns_502_never_a_score(client):
    class Boom(Reasoner):
        name, llm_model = "gemini", "x"

        def explain(self, req, score):
            raise ReasonerError("Gemini request failed (TimeoutError): timed out")

    app.state.reasoner = Boom()
    r, j = post(client, base_request())
    assert r.status_code == 502 and j["error"]["code"] == "upstream_error" and "riskScore" not in j


def test_stub_text_passes_honesty_checks_on_all_combinations():
    stub = StubReasoner()
    for statuses in itertools.product(("ok", "failed", "skipped"), repeat=4):
        for docs_rev, val_rev, null_price, illus, oor in itertools.product((False, True), repeat=5):
            r = base_request()
            for st, s in zip(STAGES, statuses):
                r = with_stage_status(r, st, s)
            if r["extraction"]:
                r["extraction"]["needsReview"] = docs_rev
            if r["valuation"]:
                r["valuation"].update(needsReview=val_rev, repairCostsIllustrative=illus)
                if null_price:
                    r["valuation"].update(marketPrice=None, adjustedValue=None, comparableCount=0, confidence=0.0)
            if r["defaultRisk"] and oor:
                r["defaultRisk"]["warnings"] = ["feature_out_of_range_loanToValue"]
            sc = compute_score(r)
            assert check_output(r, sc, stub.explain(r, sc)) == [], (statuses, docs_rev, val_rev, null_price, illus, oor)
            if sc.recommendation == "APPROVE":
                assert not sc.review_gates and sc.price_available


# ---- Gemini reasoner with a fake client (the real SDK call is NOT tested) ----
def _fake_gemini(replies):
    g = GeminiReasoner(api_key="SECRETKEY", model="fake-model", check_sdk=False)
    it, g.calls = iter(replies), 0

    def call(system, prompt):
        g.calls += 1
        r = next(it)
        if isinstance(r, Exception):
            raise r
        return r

    g._call_model = call
    return g


def _good(req):
    sc = compute_score(req)
    return sc, StubReasoner().explain(req, sc)


def test_strip_fences():
    assert strip_fences('```json\n{"a": 1}\n```') == '{"a": 1}'
    assert strip_fences('Here you go: {"a": 1} thanks') == '{"a": 1}'


def test_gemini_accepts_fenced_json_and_retries_once_on_invalid():
    req = base_request()
    sc, good = _good(req)
    g = _fake_gemini(["```json\n" + good.model_dump_json() + "\n```"])
    assert g.explain(req, sc).narrative == good.narrative and g.calls == 1
    g = _fake_gemini(["not json at all", good.model_dump_json()])
    assert g.explain(req, sc).narrative == good.narrative and g.calls == 2


def test_gemini_invalid_twice_is_502_and_key_never_leaks(client):
    req = base_request()
    g = _fake_gemini(["nope", "{}"])
    app.state.reasoner = g
    r, j = post(client, req)
    assert r.status_code == 502 and g.calls == 2 and "SECRETKEY" not in r.text
    g = _fake_gemini([RuntimeError("boom SECRETKEY")])
    app.state.reasoner = g
    r, j = post(client, req)
    assert r.status_code == 502 and g.calls == 1 and "SECRETKEY" not in r.text


def test_gemini_noncompliant_text_is_rejected_then_retried():
    req = with_stage_status(base_request(), "valuation", "failed")
    sc, good = _good(req)
    bad = good.model_copy(update={"narrative": "Risk score 12/100. The applicant defaults because of age. REJECT."})
    g = _fake_gemini([bad.model_dump_json(), good.model_dump_json()])
    assert g.explain(req, sc).narrative == good.narrative and g.calls == 2
    g = _fake_gemini([bad.model_dump_json(), bad.model_dump_json()])
    with pytest.raises(ReasonerError):
        g.explain(req, sc)


def test_gemini_cannot_lower_review_flag(client):
    req = with_stage_status(base_request(), "damage", "failed")
    sc, good = _good(req)
    lowered = good.model_copy(update={"needsHumanReview": False})
    app.state.reasoner = _fake_gemini([lowered.model_dump_json()])
    r, j = post(client, req)
    assert r.status_code == 200 and j["needsHumanReview"] is True and j["reasoner"] == "gemini" and j["llmModel"] == "fake-model"
