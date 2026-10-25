"""Tests for the FastAPI wrapper. They use a small synthetic model (same recipe as test_predict.py),
so they run without the real default_risk_v1.joblib and say nothing about real model quality."""
import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import RandomForestClassifier
from test_predict import FULL, make_raw

from src.default_risk import api, config
from src.default_risk.data import engineer_features, split_data
from src.default_risk.finalize import build_bundle
from src.default_risk.pipeline import feature_columns, make_pipeline

URL = "/v1/default-risk/predict"


@pytest.fixture(scope="module")
def bundle():
    df = engineer_features(make_raw())
    train, val, test = split_data(df)
    cols = feature_columns(config.DEPLOYABLE)
    rf = RandomForestClassifier(n_estimators=30, min_samples_leaf=20, class_weight="balanced", random_state=0)
    base = make_pipeline(rf).fit(train[cols], train[config.TARGET])
    return build_bundle(base, train, val, test, n_boot=20)[0]


@pytest.fixture()
def client(bundle, monkeypatch):
    monkeypatch.setattr(api, "load_bundle", lambda: bundle)  # skip the real model file
    with TestClient(api.app) as c:  # `with` runs the startup (lifespan) code
        yield c


def body(features=None, **extra):
    return {"requestId": "req-1", "applicationId": "app-1", "features": FULL if features is None else features, **extra}


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok" and r.json()["service"] == "default-risk"
    assert r.json()["modelVersion"]


def test_predict_returns_envelope_and_model_fields(client):
    r = client.post(URL, json=body())
    assert r.status_code == 200
    out = r.json()
    assert out["requestId"] == "req-1" and out["applicationId"] == "app-1"
    assert out["service"] == "default-risk"
    for key in ["modelVersion", "defaultProbability", "riskBand", "topFactors", "missingFeatures", "confidence", "warnings"]:
        assert key in out
    assert 0 <= out["defaultProbability"] <= 1


def test_extra_feature_keys_are_ignored(client):
    r = client.post(URL, json=body({**FULL, "loanAmount": 1_800_000, "monthlyIncome": 150000}))
    assert r.status_code == 200


def test_missing_features_still_predict(client):
    r = client.post(URL, json=body({"loanToValue": 0.7}))
    assert r.status_code == 200
    assert "features_imputed" in r.json()["warnings"]


@pytest.mark.parametrize("features", [{**FULL, "loanToValue": 78}, {**FULL, "applicantAge": "thirty"}])
def test_bad_values_give_422_invalid_input(client, features):
    r = client.post(URL, json=body(features))
    assert r.status_code == 422
    err = r.json()
    assert err["requestId"] == "req-1" and err["error"]["code"] == "invalid_input" and err["error"]["message"]


def test_missing_required_field_gives_422_with_request_id(client):
    r = client.post(URL, json={"requestId": "req-9", "features": FULL})  # no applicationId
    assert r.status_code == 422
    assert r.json()["requestId"] == "req-9" and r.json()["error"]["code"] == "invalid_input"


def test_unexpected_failure_gives_500_internal_error(client, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("model exploded")

    monkeypatch.setattr(api, "predict", boom)
    r = client.post(URL, json=body())
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "internal_error"
    assert "exploded" not in r.json()["error"]["message"]  # internals are not leaked
