"""How much accuracy can this dataset honestly give? A 'ceiling test' with a stronger model.

Run from ml-services/ with the venv active:  python -m src.default_risk.ceiling_test

Trains a gradient-boosted model (no class weighting, so it optimises for plain accuracy/log-loss)
on three feature sets and reports, on the TEST split, the best accuracy it can reach with a
threshold chosen on VALIDATION, next to the "always predict no default" baseline.
  A  deployable   : the features the app can supply
  B  reference    : adds raw amounts and extra bureau columns
  C  all columns  : also internal codes (branch, supplier, pincode, employee) and ID-document
                    flags. The app can NOT supply these, so C is a curiosity, never a result to deploy.
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import accuracy_score, precision_score, recall_score, roc_auc_score

from . import config
from .data import engineer_features, load_raw, split_data

EXTRA_C = [
    "branch_id", "supplier_id", "manufacturer_id", "current_pincode_id", "state_id", "employee_code_id",
    "mobileno_avl_flag", "aadhar_flag", "pan_flag", "voterid_flag", "driving_flag", "passport_flag",
    "pri_no_of_accts", "sec_no_of_accts",
]


def with_employment_code(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["employment_code"] = out["employment_type"].map({"Salaried": 0, "Self employed": 1})  # NaN stays NaN
    return out


def main() -> None:
    df = with_employment_code(engineer_features(load_raw()))
    train, val, test = split_data(df)
    y_tr, y_val, y_te = (p[config.TARGET].to_numpy() for p in (train, val, test))
    baseline = 1 - y_te.mean()

    base_cols = [c for c in config.DEPLOYABLE["numeric"] + config.DEPLOYABLE["binary"]] + ["employment_code"]
    ref_cols = [c for c in config.REFERENCE["numeric"] + config.REFERENCE["binary"]] + ["employment_code"]
    sets = {
        "A deployable": base_cols,
        "B reference (adds amounts, extra bureau)": ref_cols,
        "C all columns (incl. internal codes)": ref_cols + [c for c in EXTRA_C if c in df.columns],
    }

    rows = []
    for name, cols in sets.items():
        model = HistGradientBoostingClassifier(
            max_iter=500, learning_rate=0.05, max_leaf_nodes=31, l2_regularization=1.0,
            early_stopping=True, n_iter_no_change=20, random_state=config.SEED,
        ).fit(train[cols], y_tr)
        p_val, p_te = model.predict_proba(val[cols])[:, 1], model.predict_proba(test[cols])[:, 1]

        grid = np.unique(np.quantile(p_val, np.linspace(0, 1, 400)))
        t = grid[int(np.argmax([accuracy_score(y_val, p_val >= g) for g in grid]))]  # chosen on validation
        pred = p_te >= t
        rows.append({
            "feature set": name,
            "n_features": len(cols),
            "val_auc": roc_auc_score(y_val, p_val),
            "test_auc": roc_auc_score(y_te, p_te),
            "best_test_accuracy": accuracy_score(y_te, pred),
            "gain_vs_baseline_pts": (accuracy_score(y_te, pred) - baseline) * 100,
            "flagged": f"{pred.mean():.1%}",
            "precision": precision_score(y_te, pred, zero_division=0),
            "recall": recall_score(y_te, pred, zero_division=0),
        })
        print(f"[{name}] done", flush=True)

    print(f"\nTest split: {len(y_te):,} rows | baseline accuracy (always 'no default'): {baseline:.4f}\n")
    print(pd.DataFrame(rows).to_string(index=False, float_format=lambda v: f"{v:.4f}"))


if __name__ == "__main__":
    main()
