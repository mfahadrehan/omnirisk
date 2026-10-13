"""SHAP explanations for the default-risk model.

Library part : used by predict() to fill the contract's `topFactors`.
Script part  : python -m src.default_risk.explain   (global importance plots + sanity checks)

SHAP values here are on the Random Forest's OWN probability scale (before calibration). Only their
sign and relative size are meaningful for the contract, not their absolute size.
"""
import numpy as np
import pandas as pd
import shap

# model input (after preprocessing) -> contract feature name
INPUT_TO_CONTRACT = {
    "ltv_fraction": "loanToValue",
    "age_years": "applicantAge",
    "credit_score": "creditScore",
    "no_bureau": "creditScore",  # the score and its 'no history' flag are one idea for the user
    "active_accts_total": "activeLoanCount",
    "overdue_accts_total": "delinquentAccountCount",
    "credit_history_months": "creditHistoryMonths",
}
EMPLOYMENT_PREFIX = "employment_type_"


def contract_name(input_name: str) -> str:
    return "employmentType" if input_name.startswith(EMPLOYMENT_PREFIX) else INPUT_TO_CONTRACT[input_name]


def _pipeline(bundle: dict):
    """calibrator -> frozen estimator -> the preprocessing + Random Forest pipeline."""
    return bundle["model"].calibrated_classifiers_[0].estimator.estimator


def _explainer(bundle: dict):
    if "_shap_explainer" not in bundle:  # built once, kept in memory only (never saved)
        bundle["_shap_explainer"] = shap.TreeExplainer(_pipeline(bundle).named_steps["model"])
    return bundle["_shap_explainer"]


def shap_values(bundle: dict, frame: pd.DataFrame):
    """SHAP values for the 'default' class. Returns (values, base_value, input_names, matrix)."""
    prep = _pipeline(bundle).named_steps["prep"]
    x = prep.transform(frame)
    names = list(prep.get_feature_names_out())
    explainer = _explainer(bundle)
    values = explainer.shap_values(x, check_additivity=False)  # checked explicitly in the script
    values = np.stack(values, axis=-1) if isinstance(values, list) else np.asarray(values)
    if values.ndim == 3:
        values = values[:, :, 1]
    base = float(np.atleast_1d(explainer.expected_value)[-1])
    return values, base, names, x


def by_contract_feature(values: np.ndarray, names: list) -> pd.DataFrame:
    """Add up SHAP values of inputs that belong to the same contract feature (SHAP is additive)."""
    out = {}
    for j, name in enumerate(names):
        key = contract_name(name)
        out[key] = out.get(key, 0) + values[:, j]
    return pd.DataFrame(out)


def top_factors(bundle: dict, frame: pd.DataFrame, display_values: dict, k: int = 5) -> list:
    """Contract `topFactors` for ONE applicant: up to k features, largest |contribution| first."""
    values, _, names, _ = shap_values(bundle, frame)
    agg = by_contract_feature(values, names).iloc[0]
    factors = []
    for feature in agg.abs().sort_values(ascending=False).index:
        c = float(agg[feature])
        if c == 0:
            continue
        factors.append({
            "feature": feature,
            "value": display_values.get(feature),
            "contribution": round(c, 4),
            "direction": "increases_risk" if c > 0 else "decreases_risk",
        })
    return factors[:k]


def main() -> None:
    import joblib
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from . import config
    from .data import engineer_features, load_raw, split_data
    from .pipeline import feature_columns
    from .predict import BUNDLE_PATH

    bundle = joblib.load(BUNDLE_PATH)
    _, _, test = split_data(engineer_features(load_raw()))
    sample = test.sample(n=min(2000, len(test)), random_state=config.SEED).reset_index(drop=True)
    values, base, names, x = shap_values(bundle, sample[feature_columns(config.DEPLOYABLE)])
    print(f"explained {len(sample):,} test applicants\n")

    # 1) additivity: base value + sum of SHAP values must equal the forest's own probability
    forest_p = _pipeline(bundle).named_steps["model"].predict_proba(x)[:, 1]
    err = float(np.abs(base + values.sum(axis=1) - forest_p).max())
    print(f"additivity check: max |base + sum(SHAP) - forest probability| = {err:.2e}  (should be about 0)\n")

    # 2) global importance by contract feature
    agg = by_contract_feature(values, names)
    importance = agg.abs().mean().sort_values(ascending=False)
    table = pd.DataFrame({"mean_abs_shap": importance, "share_of_total": importance / importance.sum()})
    print("=== GLOBAL IMPORTANCE (mean |SHAP|, by contract feature) ===")
    print(table.to_string(float_format=lambda v: f"{v:.4f}"))

    # 3) plausibility: which direction does each feature push?
    print("\n=== DIRECTION CHECK (Spearman between feature value and its SHAP value) ===")
    source = {"loanToValue": "ltv_fraction", "applicantAge": "age_years", "creditScore": "credit_score",
              "activeLoanCount": "active_accts_total", "delinquentAccountCount": "overdue_accts_total",
              "creditHistoryMonths": "credit_history_months"}
    for feature, col in source.items():
        pair = pd.concat([sample[col], agg[feature]], axis=1).dropna()
        rho = pair.iloc[:, 0].corr(pair.iloc[:, 1], method="spearman")
        tendency = "higher value -> higher risk" if rho > 0 else "higher value -> lower risk"
        print(f"{feature:<24} rho = {rho:+.3f}   ({tendency})")
    emp = agg["employmentType"].groupby(sample["employment_type"].fillna("MISSING")).mean()
    print("\nmean SHAP of employmentType by category:\n" + emp.to_string(float_format=lambda v: f"{v:+.4f}"))
    nb = agg["creditScore"].groupby(sample["no_bureau"]).mean()
    print("\nmean SHAP of creditScore, no_bureau=0 vs 1:\n" + nb.to_string(float_format=lambda v: f"{v:+.4f}"))

    # 4) plots for the report
    reports = config.ROOT / "reports"
    reports.mkdir(exist_ok=True)
    plt.figure(figsize=(7, 4))
    importance.sort_values().plot.barh()
    plt.xlabel("mean |SHAP value| (forest probability scale)")
    plt.title("Global feature importance (Random Forest, test sample)")
    plt.tight_layout()
    plt.savefig(reports / "shap_global_importance.png", dpi=150)
    plt.close()
    try:
        shap.summary_plot(values, features=x, feature_names=names, show=False)
        plt.tight_layout()
        plt.savefig(reports / "shap_summary_beeswarm.png", dpi=150)
        plt.close()
    except Exception as exc:  # the bar chart above is enough if the beeswarm fails
        print(f"\n(beeswarm plot skipped: {type(exc).__name__}: {exc})")
    print(f"\nSaved plots to {reports}")


if __name__ == "__main__":
    main()
