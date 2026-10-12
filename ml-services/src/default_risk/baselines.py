"""Step 5: train and compare baseline default-prediction models.

Run from ml-services/ with the venv active:  python -m src.default_risk.baselines

What it does
  1. Fits each model on the TRAIN split (class_weight="balanced" for imbalance).
  2. Picks each model's decision threshold on the VALIDATION split (maximises F1).
  3. Reports ROC-AUC, precision, recall, F1 and the confusion matrix on the TEST split.
  4. Saves a results table, plots and the fitted pipelines. Every number in the
     report comes from reports/baseline_results.csv, never from memory.
"""
import re
import time

import joblib
import matplotlib

matplotlib.use("Agg")  # draw to files, no window needed
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import train_test_split
from sklearn.svm import SVC

from . import config
from .data import engineer_features, load_raw, split_data
from .pipeline import feature_columns, make_pipeline

REPORTS_DIR = config.ROOT / "reports"
SVM_TRAIN_ROWS = 25_000  # an RBF SVM on all ~163k rows would take far too long


def model_specs():
    """(name, estimator, feature set, rows to train on or None for all). Baseline settings, NOT tuned."""

    def forest():
        return RandomForestClassifier(
            n_estimators=300,
            min_samples_leaf=50,  # stops trees memorising single borrowers; smoother probabilities
            class_weight="balanced",
            n_jobs=-1,
            random_state=config.SEED,
        )

    return [
        (
            "Logistic Regression",
            LogisticRegression(class_weight="balanced", max_iter=1000, random_state=config.SEED),
            config.DEPLOYABLE,
            None,
        ),
        ("Random Forest", forest(), config.DEPLOYABLE, None),
        (
            f"SVM (RBF, {SVM_TRAIN_ROWS // 1000}k-row subsample)",
            SVC(kernel="rbf", class_weight="balanced"),
            config.DEPLOYABLE,
            SVM_TRAIN_ROWS,
        ),
        ("Random Forest [reference, not deployable]", forest(), config.REFERENCE, None),
    ]


def scores(pipe, x):
    """Probability of default if the model has one, otherwise the SVM decision score."""
    if hasattr(pipe, "predict_proba"):
        return pipe.predict_proba(x)[:, 1]
    return pipe.decision_function(x)


def best_f1_threshold(y_true, score) -> float:
    """Threshold that maximises F1 on the data it is given (we pass the validation split)."""
    precision, recall, thresholds = precision_recall_curve(y_true, score)
    f1 = 2 * precision[:-1] * recall[:-1] / np.clip(precision[:-1] + recall[:-1], 1e-12, None)
    return float(thresholds[np.argmax(f1)])


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def main() -> None:
    REPORTS_DIR.mkdir(exist_ok=True)
    config.MODELS_DIR.mkdir(exist_ok=True)

    df = engineer_features(load_raw())
    train, val, test = split_data(df)
    y_val, y_test = val[config.TARGET], test[config.TARGET]

    rows, cms, curves = [], {}, {}
    for name, model, feature_set, n_rows in model_specs():
        cols = feature_columns(feature_set)
        if n_rows is None:
            fit_df = train
        else:
            n = min(n_rows, len(train) // 2)
            fit_df, _ = train_test_split(
                train, train_size=n, stratify=train[config.TARGET], random_state=config.SEED
            )

        print(f"\n[{name}] fitting on {len(fit_df):,} rows ...", flush=True)
        t0 = time.time()
        pipe = make_pipeline(model, feature_set).fit(fit_df[cols], fit_df[config.TARGET])
        fit_seconds = time.time() - t0

        s_val, s_test = scores(pipe, val[cols]), scores(pipe, test[cols])
        threshold = best_f1_threshold(y_val, s_val)
        pred = (s_test >= threshold).astype(int)
        tn, fp, fn, tp = confusion_matrix(y_test, pred).ravel()

        rows.append(
            {
                "model": name,
                "deployable": feature_set is config.DEPLOYABLE,
                "train_rows": len(fit_df),
                "val_roc_auc": roc_auc_score(y_val, s_val),
                "test_roc_auc": roc_auc_score(y_test, s_test),
                "threshold_from_val": threshold,
                "precision": precision_score(y_test, pred, zero_division=0),
                "recall": recall_score(y_test, pred),
                "f1": f1_score(y_test, pred),
                "TN": tn, "FP": fp, "FN": fn, "TP": tp,
                "fit_seconds": round(fit_seconds, 1),
            }
        )
        cms[name] = np.array([[tn, fp], [fn, tp]])
        curves[name] = roc_curve(y_test, s_test)[:2]
        joblib.dump(pipe, config.MODELS_DIR / f"baseline_{slug(name)}.joblib")
        print(f"[{name}] done in {fit_seconds:.0f}s | val AUC {rows[-1]['val_roc_auc']:.4f}", flush=True)

    results = pd.DataFrame(rows)
    results.to_csv(REPORTS_DIR / "baseline_results.csv", index=False)

    print("\n=== RESULTS (test split; threshold chosen on validation) ===")
    show = results.drop(columns=["TN", "FP", "FN", "TP", "fit_seconds"])
    print(show.to_string(index=False, float_format=lambda v: f"{v:.4f}"))

    print("\n=== CONFUSION MATRICES (test)  rows = actual, cols = predicted [no default, default] ===")
    for name, cm in cms.items():
        print(f"\n{name}\n{cm}")

    best = results[results["deployable"]].sort_values("val_roc_auc", ascending=False).iloc[0]
    print(f"\nBest DEPLOYABLE model by validation ROC-AUC: {best['model']}")

    # --- plots for the report ---
    fig, axes = plt.subplots(2, 2, figsize=(10, 8))
    for ax, (name, cm) in zip(axes.ravel(), cms.items()):
        sns.heatmap(cm, annot=True, fmt=",d", cmap="Blues", cbar=False, ax=ax,
                    xticklabels=["no default", "default"], yticklabels=["no default", "default"])
        ax.set_title(name, fontsize=9)
        ax.set_xlabel("predicted")
        ax.set_ylabel("actual")
    plt.tight_layout()
    plt.savefig(REPORTS_DIR / "baseline_confusion_matrices.png", dpi=150)
    plt.close()

    plt.figure(figsize=(6, 5))
    for name, (fpr, tpr) in curves.items():
        plt.plot(fpr, tpr, label=name)
    plt.plot([0, 1], [0, 1], "k--", label="chance (AUC 0.5)")
    plt.xlabel("false positive rate")
    plt.ylabel("true positive rate")
    plt.title("ROC curves (test split)")
    plt.legend(fontsize=7)
    plt.tight_layout()
    plt.savefig(REPORTS_DIR / "baseline_roc_curves.png", dpi=150)
    plt.close()

    print(f"\nSaved results + plots to {REPORTS_DIR} and fitted pipelines to {config.MODELS_DIR}")


if __name__ == "__main__":
    main()
