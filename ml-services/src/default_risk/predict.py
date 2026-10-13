"""Predict default risk from contract-format inputs (docs/api-contract.md, default-risk service).

Used by the FastAPI wrapper later. predict() takes the `features` object and returns the
fields of the response that come from the model (the wrapper adds requestId, applicationId, ...).

Demo:  python -m src.default_risk.predict
"""
import json
from functools import lru_cache

import joblib
import numpy as np
import pandas as pd

from . import config
from .explain import top_factors

MODEL_VERSION = "default-rf-1.0.0"
BUNDLE_PATH = config.MODELS_DIR / "default_risk_v1.joblib"

# contract feature name -> model column name
CONTRACT_TO_MODEL = {
    "loanToValue": "ltv_fraction",
    "applicantAge": "age_years",
    "creditScore": "credit_score",
    "activeLoanCount": "active_accts_total",
    "delinquentAccountCount": "overdue_accts_total",
    "creditHistoryMonths": "credit_history_months",
}
NUMERIC_FEATURES = list(CONTRACT_TO_MODEL)
EMPLOYMENT_MAP = {"SALARIED": "Salaried", "SELF_EMPLOYED": "Self employed"}

# `confidence` = how well the INPUT supports a prediction. It is NOT the model's skill and NOT a
# calibrated probability. These constants are design choices, not measured values.
PENALTY_NO_BUREAU = 0.30  # the strongest bureau signal is absent
PENALTY_MISSING = 0.10  # per missing non-credit feature (value was imputed)
PENALTY_OUT_OF_RANGE = 0.15  # per feature outside the range seen in training
MIN_CONFIDENCE = 0.05


@lru_cache(maxsize=1)
def load_bundle() -> dict:
    if not BUNDLE_PATH.exists():
        raise FileNotFoundError(f"{BUNDLE_PATH} not found. Run: python -m src.default_risk.finalize")
    return joblib.load(BUNDLE_PATH)


def _number(value, name):
    """None -> NaN; anything non-numeric is an error, not a silent guess."""
    if value is None:
        return np.nan
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number or null, got {value!r}") from None


def predict(features: dict, bundle: dict = None) -> dict:
    bundle = bundle or load_bundle()
    # Keys that are not model features (income, loan amount, ...) are ignored on purpose.
    raw = {name: features.get(name) for name in [*NUMERIC_FEATURES, "employmentType"]}
    values = {name: _number(raw[name], name) for name in NUMERIC_FEATURES}

    ltv = values["loanToValue"]
    if not np.isnan(ltv) and not 0 <= ltv <= 2:
        raise ValueError(f"loanToValue must be a fraction such as 0.78, got {ltv}")

    warnings, missing = [], []

    # Bureau score: null or 0 means "no bureau history" (same rule as training).
    no_bureau = bool(np.isnan(values["creditScore"]) or values["creditScore"] == 0)
    if no_bureau:
        values["creditScore"] = np.nan
        missing.append("creditScore")
        warnings.append("no_bureau_history")

    # Employment type: SALARIED / SELF_EMPLOYED are known; null or OTHER becomes the MISSING category.
    employment_in = raw["employmentType"]
    employment = EMPLOYMENT_MAP.get(str(employment_in).upper()) if employment_in is not None else None
    if employment is None:
        missing.append("employmentType")
        if employment_in is not None and str(employment_in).upper() != "OTHER":
            warnings.append("unrecognised_employment_type")

    missing_other = [n for n in NUMERIC_FEATURES if n != "creditScore" and np.isnan(values[n])]
    missing += missing_other
    if missing_other or "employmentType" in missing:
        warnings.append("features_imputed")

    # Compare with the range the model saw in training.
    out_of_range = []
    for name in NUMERIC_FEATURES:
        v = values[name]
        if np.isnan(v):
            continue
        lo, hi = bundle["ranges"][CONTRACT_TO_MODEL[name]]
        if v < lo or v > hi:
            out_of_range.append(name)
            warnings.append(f"feature_out_of_range_{name}")

    row = {CONTRACT_TO_MODEL[n]: values[n] for n in NUMERIC_FEATURES}
    row["employment_type"] = employment if employment is not None else np.nan
    row["no_bureau"] = int(no_bureau)
    frame = pd.DataFrame([row])[bundle["feature_columns"]]
    frame["employment_type"] = frame["employment_type"].astype(object)  # same dtype as in training

    p = float(bundle["model"].predict_proba(frame)[0, 1])
    cuts = bundle["band_cutoffs"]
    band = "LOW" if p < cuts["low_below"] else "HIGH" if p >= cuts["high_from"] else "MEDIUM"

    display = {n: (None if np.isnan(values[n]) else float(values[n])) for n in NUMERIC_FEATURES}
    display["employmentType"] = None if employment_in is None else str(employment_in)
    factors = top_factors(bundle, frame, display)

    confidence = 1.0
    confidence -= PENALTY_NO_BUREAU if no_bureau else 0
    confidence -= PENALTY_MISSING * (len(missing_other) + int("employmentType" in missing))
    confidence -= PENALTY_OUT_OF_RANGE * len(out_of_range)
    confidence = round(max(MIN_CONFIDENCE, confidence), 2)

    return {
        "service": "default-risk",
        "modelVersion": bundle.get("model_version", MODEL_VERSION),
        "defaultProbability": round(p, 4),
        "riskBand": band,
        "topFactors": factors,
        "missingFeatures": missing,
        "confidence": confidence,
        "warnings": warnings,
    }


if __name__ == "__main__":
    examples = {
        "full information": {
            "loanToValue": 0.78, "applicantAge": 34, "employmentType": "SALARIED", "creditScore": 710,
            "activeLoanCount": 1, "delinquentAccountCount": 0, "creditHistoryMonths": 48,
        },
        "no bureau history, LTV above anything seen in training": {
            "loanToValue": 0.99, "applicantAge": 41, "employmentType": "SELF_EMPLOYED", "creditScore": None,
            "activeLoanCount": 0, "delinquentAccountCount": 0, "creditHistoryMonths": 0,
        },
    }
    for label, feats in examples.items():
        print(f"--- {label}")
        print(json.dumps(predict(feats), indent=2))
