import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestClassifier

from src.default_risk import config
from src.default_risk.data import engineer_features, split_data
from src.default_risk.finalize import build_bundle
from src.default_risk.pipeline import feature_columns, make_pipeline
from src.default_risk.predict import predict

FULL = {
    "loanToValue": 0.78, "applicantAge": 34, "employmentType": "SALARIED", "creditScore": 710,
    "activeLoanCount": 1, "delinquentAccountCount": 0, "creditHistoryMonths": 48,
}


def make_raw(n=3000, seed=1):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({
        "uniqueid": np.arange(n),
        "date_of_birth": [f"15-06-{y:02d}" for y in rng.integers(60, 96, n)],
        "disbursaldate": ["03-08-18"] * n,
        "ltv": rng.uniform(40, 95, n),
        "perform_cns_score": np.where(rng.random(n) < 0.5, 0, rng.integers(300, 890, n)),
        "pri_active_accts": rng.integers(0, 5, n), "sec_active_accts": rng.integers(0, 2, n),
        "pri_overdue_accts": rng.integers(0, 3, n), "sec_overdue_accts": np.zeros(n, dtype=int),
        "average_acct_age": ["1yrs 11mon"] * n,
        "credit_history_length": [f"{a}yrs {b}mon" for a, b in zip(rng.integers(0, 7, n), rng.integers(0, 12, n))],
        "employment_type": rng.choice(["Salaried", "Self employed", None], n),
        config.TARGET: (rng.random(n) < 0.2).astype(int),
    })


@pytest.fixture(scope="module")
def bundle():
    df = engineer_features(make_raw())
    train, val, test = split_data(df)
    cols = feature_columns(config.DEPLOYABLE)
    rf = RandomForestClassifier(n_estimators=30, min_samples_leaf=20, class_weight="balanced",
                                random_state=0)
    base = make_pipeline(rf).fit(train[cols], train[config.TARGET])
    return build_bundle(base, train, val, test, n_boot=20)[0]


def test_output_has_contract_fields(bundle):
    out = predict(FULL, bundle)
    assert out["service"] == "default-risk"
    assert 0 <= out["defaultProbability"] <= 1
    assert out["riskBand"] in {"LOW", "MEDIUM", "HIGH"}
    assert 0 <= out["confidence"] <= 1
    assert out["missingFeatures"] == [] and out["warnings"] == []


def test_no_bureau_lowers_confidence_and_is_flagged(bundle):
    full = predict(FULL, bundle)
    none = predict({**FULL, "creditScore": None}, bundle)
    zero = predict({**FULL, "creditScore": 0}, bundle)
    assert "no_bureau_history" in none["warnings"] and "creditScore" in none["missingFeatures"]
    assert none["confidence"] < full["confidence"]
    assert zero["warnings"] == none["warnings"]  # a score of 0 means "no history"


def test_out_of_range_input_warns(bundle):
    out = predict({**FULL, "loanToValue": 0.99}, bundle)
    assert "feature_out_of_range_loanToValue" in out["warnings"]


def test_missing_and_unknown_inputs_do_not_crash(bundle):
    out = predict({"loanToValue": 0.7, "employmentType": "FREELANCER", "monthlyIncome": 150000}, bundle)
    assert "unrecognised_employment_type" in out["warnings"]
    assert "applicantAge" in out["missingFeatures"] and "features_imputed" in out["warnings"]
    assert 0 <= out["defaultProbability"] <= 1  # monthlyIncome is ignored, not an error


def test_bad_inputs_raise(bundle):
    with pytest.raises(ValueError):
        predict({**FULL, "loanToValue": 78}, bundle)  # percentage instead of fraction
    with pytest.raises(ValueError):
        predict({**FULL, "applicantAge": "thirty"}, bundle)


def test_top_factors_are_valid_and_json_serialisable(bundle):
    import json

    out = predict(FULL, bundle)
    factors = out["topFactors"]
    assert 1 <= len(factors) <= 5
    assert all(set(f) == {"feature", "value", "contribution", "direction"} for f in factors)
    assert all(f["direction"] in {"increases_risk", "decreases_risk"} for f in factors)
    sizes = [abs(f["contribution"]) for f in factors]
    assert sizes == sorted(sizes, reverse=True)
    json.dumps(out)  # must not contain numpy types


def test_no_bureau_applicant_has_null_credit_score_value(bundle):
    out = predict({**FULL, "creditScore": None}, bundle)
    for f in out["topFactors"]:
        if f["feature"] == "creditScore":
            assert f["value"] is None


def test_shap_is_additive(bundle):
    import numpy as np

    from src.default_risk.explain import _pipeline, shap_values

    frame = engineer_features(make_raw(n=200, seed=5))[feature_columns(config.DEPLOYABLE)]
    values, base, _, x = shap_values(bundle, frame)
    forest_p = _pipeline(bundle).named_steps["model"].predict_proba(x)[:, 1]
    assert np.abs(base + values.sum(axis=1) - forest_p).max() < 1e-6
