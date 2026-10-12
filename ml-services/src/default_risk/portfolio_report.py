"""What does the model buy a lender? Default rate among APPROVED loans at different approval rates.

Run from ml-services/ with the venv active:  python -m src.default_risk.portfolio_report
Uses the saved, calibrated model (models/default_risk_v1.joblib) on the TEST split.
Rule simulated: approve the lowest-risk X% of applicants, decline the rest.
"""
import joblib
import numpy as np
import pandas as pd

from . import config
from .data import engineer_features, load_raw, split_data
from .pipeline import feature_columns
from .predict import BUNDLE_PATH


def summarise(label, approved_y, total_bad, total_good):
    k = len(approved_y)
    bad_approved = int(approved_y.sum())
    return {
        "rule": label,
        "approved": f"{k:,}",
        "approval_rate": k / (total_bad + total_good),
        "default_rate_among_approved": approved_y.mean() if k else np.nan,
        "defaulters_declined": 1 - bad_approved / total_bad,
        "good_borrowers_declined": 1 - (k - bad_approved) / total_good,
    }


def main() -> None:
    df = engineer_features(load_raw())
    _, _, test = split_data(df)
    cols = feature_columns(config.DEPLOYABLE)
    bundle = joblib.load(BUNDLE_PATH)

    p = bundle["model"].predict_proba(test[cols])[:, 1]
    y = test[config.TARGET].to_numpy()
    total_bad, total_good = int(y.sum()), int(len(y) - y.sum())

    order = np.argsort(p, kind="stable")  # lowest predicted risk first
    y_sorted = y[order]

    rows = []
    for share in [1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.25]:
        k = int(round(share * len(y)))
        rows.append(summarise(f"approve lowest-risk {share:.0%}", y_sorted[:k], total_bad, total_good))

    cuts = bundle["band_cutoffs"]
    rows.append(summarise("approve LOW + MEDIUM (decline HIGH)", y[p < cuts["high_from"]], total_bad, total_good))
    rows.append(summarise("approve LOW only", y[p < cuts["low_below"]], total_bad, total_good))

    print(f"Test split: {len(y):,} applicants | default rate if everyone is approved: {y.mean():.2%}\n")
    print(pd.DataFrame(rows).to_string(index=False, float_format=lambda v: f"{v:.2%}"))


if __name__ == "__main__":
    main()
