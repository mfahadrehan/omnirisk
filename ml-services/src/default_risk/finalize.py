"""Step 6: calibrate the chosen model and save the deployable bundle.

Run from ml-services/ with the venv active:  python -m src.default_risk.finalize
Needs models/baseline_random_forest.joblib (created by baselines.py).
"""
import json

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.frozen import FrozenEstimator
from sklearn.metrics import brier_score_loss, roc_auc_score

from . import config
from .data import engineer_features, load_raw, split_data
from .pipeline import feature_columns
from .predict import BUNDLE_PATH, CONTRACT_TO_MODEL, MODEL_VERSION

BASE_MODEL_PATH = config.MODELS_DIR / "baseline_random_forest.joblib"
REPORTS_DIR = config.ROOT / "reports"


def build_bundle(base_pipe, train, val, test, n_boot=300, seed=config.SEED):
    """Calibrate on the validation split, evaluate on test. Returns (bundle, metrics)."""
    cols = feature_columns(config.DEPLOYABLE)
    y_val, y_test = val[config.TARGET], test[config.TARGET]

    calibrated = CalibratedClassifierCV(FrozenEstimator(base_pipe), method="sigmoid")
    calibrated.fit(val[cols], y_val)

    p_val = calibrated.predict_proba(val[cols])[:, 1]
    p_test = calibrated.predict_proba(test[cols])[:, 1]
    raw_test = base_pipe.predict_proba(test[cols])[:, 1]

    base_rate = float(train[config.TARGET].mean())
    low_cut, high_cut = (float(q) for q in np.quantile(p_val, [0.25, 0.75]))

    # bootstrap 95% interval for the test ROC-AUC
    rng = np.random.default_rng(seed)
    y_arr = y_test.to_numpy()
    aucs = []
    for _ in range(n_boot):
        idx = rng.integers(0, len(y_arr), len(y_arr))
        if y_arr[idx].min() != y_arr[idx].max():
            aucs.append(roc_auc_score(y_arr[idx], p_test[idx]))
    ci = [float(np.percentile(aucs, 2.5)), float(np.percentile(aucs, 97.5))]

    metrics = {
        "model_version": MODEL_VERSION,
        "train_default_rate": base_rate,
        "actual_test_default_rate": float(y_test.mean()),
        "mean_predicted_raw_balanced": float(raw_test.mean()),
        "mean_predicted_calibrated": float(p_test.mean()),
        "test_roc_auc_raw": float(roc_auc_score(y_test, raw_test)),
        "test_roc_auc_calibrated": float(roc_auc_score(y_test, p_test)),
        "test_roc_auc_calibrated_95ci_bootstrap": ci,
        "brier_raw_balanced": float(brier_score_loss(y_test, raw_test)),
        "brier_calibrated": float(brier_score_loss(y_test, p_test)),
        "brier_constant_base_rate": float(brier_score_loss(y_test, np.full(len(y_test), base_rate))),
        "band_cutoffs": {"low_below": low_cut, "high_from": high_cut},
    }

    ranges = {
        CONTRACT_TO_MODEL[name]: [float(train[CONTRACT_TO_MODEL[name]].min()),
                                  float(train[CONTRACT_TO_MODEL[name]].max())]
        for name in CONTRACT_TO_MODEL
    }
    bundle = {
        "model": calibrated,
        "model_version": MODEL_VERSION,
        "feature_columns": cols,
        "ranges": ranges,
        "band_cutoffs": metrics["band_cutoffs"],
        "train_default_rate": base_rate,
        "sklearn_version": sklearn.__version__,
    }

    tables = {"p_test": p_test, "y_test": y_arr, "low_cut": low_cut, "high_cut": high_cut}
    return bundle, metrics, tables


def main() -> None:
    if not BASE_MODEL_PATH.exists():
        raise SystemExit(f"{BASE_MODEL_PATH} not found. Run: python -m src.default_risk.baselines")

    df = engineer_features(load_raw())
    train, val, test = split_data(df)
    base_pipe = joblib.load(BASE_MODEL_PATH)

    bundle, metrics, t = build_bundle(base_pipe, train, val, test)

    print("=== CALIBRATION (test split) ===")
    print(f"actual default rate            : {metrics['actual_test_default_rate']:.4f}")
    print(f"mean prediction, raw (balanced): {metrics['mean_predicted_raw_balanced']:.4f}")
    print(f"mean prediction, calibrated    : {metrics['mean_predicted_calibrated']:.4f}")
    print(f"Brier raw / calibrated / constant base-rate: "
          f"{metrics['brier_raw_balanced']:.4f} / {metrics['brier_calibrated']:.4f} / "
          f"{metrics['brier_constant_base_rate']:.4f}   (lower is better)")
    print(f"ROC-AUC raw {metrics['test_roc_auc_raw']:.4f} | calibrated "
          f"{metrics['test_roc_auc_calibrated']:.4f} | 95% bootstrap CI "
          f"[{metrics['test_roc_auc_calibrated_95ci_bootstrap'][0]:.4f}, "
          f"{metrics['test_roc_auc_calibrated_95ci_bootstrap'][1]:.4f}]")

    frame = pd.DataFrame({"p": t["p_test"], "y": t["y_test"]})
    frame["decile"] = pd.qcut(frame["p"], 10, duplicates="drop", labels=False) + 1
    deciles = frame.groupby("decile").agg(rows=("y", "size"), mean_predicted=("p", "mean"),
                                          actual_default_rate=("y", "mean"))
    print("\n=== RELIABILITY BY DECILE OF PREDICTED RISK (test) ===")
    print(deciles.to_string(float_format=lambda v: f"{v:.4f}"))

    frame["band"] = np.where(frame["p"] < t["low_cut"], "LOW",
                             np.where(frame["p"] >= t["high_cut"], "HIGH", "MEDIUM"))
    bands = (frame.groupby("band").agg(rows=("y", "size"), actual_default_rate=("y", "mean"))
             .reindex(["LOW", "MEDIUM", "HIGH"]))
    print(f"\n=== RISK BANDS (cutoffs from validation quartiles: <{t['low_cut']:.4f} LOW, "
          f">={t['high_cut']:.4f} HIGH) ===")
    print(bands.to_string(float_format=lambda v: f"{v:.4f}"))

    config.MODELS_DIR.mkdir(exist_ok=True)
    REPORTS_DIR.mkdir(exist_ok=True)
    joblib.dump(bundle, BUNDLE_PATH)
    (REPORTS_DIR / "default_risk_v1_metrics.json").write_text(json.dumps(metrics, indent=2))
    print(f"\nSaved {BUNDLE_PATH} and reports/default_risk_v1_metrics.json")


if __name__ == "__main__":
    main()
