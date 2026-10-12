"""Accuracy in context: what accuracy can this data honestly give?

Run from ml-services/ with the venv active:  python -m src.default_risk.accuracy_report
Uses the saved, calibrated model (models/default_risk_v1.joblib) on the TEST split.
"""
import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, balanced_accuracy_score, precision_score, recall_score

from . import config
from .data import engineer_features, load_raw, split_data
from .pipeline import feature_columns
from .predict import BUNDLE_PATH

SWEEP = [0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.50]


def row(label, y, pred):
    return {
        "setting": label,
        "flagged_as_default": f"{pred.mean():.1%}",
        "accuracy": accuracy_score(y, pred),
        "balanced_accuracy": balanced_accuracy_score(y, pred),
        "precision": precision_score(y, pred, zero_division=0),
        "recall": recall_score(y, pred, zero_division=0),
    }


def main() -> None:
    df = engineer_features(load_raw())
    _, val, test = split_data(df)
    cols = feature_columns(config.DEPLOYABLE)
    model = joblib.load(BUNDLE_PATH)["model"]

    p_val = model.predict_proba(val[cols])[:, 1]
    p_test = model.predict_proba(test[cols])[:, 1]
    y_val, y_test = val[config.TARGET].to_numpy(), test[config.TARGET].to_numpy()

    # threshold that maximises accuracy on VALIDATION (never on test)
    grid = np.unique(np.quantile(p_val, np.linspace(0, 1, 400)))
    t_best = grid[int(np.argmax([accuracy_score(y_val, p_val >= t) for t in grid]))]

    rows = [row("always predict 'no default'", y_test, np.zeros_like(y_test))]
    rows += [row(f"model, threshold {t:.2f}", y_test, p_test >= t) for t in SWEEP]
    rows.append(row(f"model, accuracy-max threshold {t_best:.3f} (chosen on validation)", y_test, p_test >= t_best))

    print(f"Test split: {len(y_test):,} rows | default rate {y_test.mean():.2%}\n")
    print(pd.DataFrame(rows).to_string(index=False, float_format=lambda v: f"{v:.4f}"))


if __name__ == "__main__":
    main()
