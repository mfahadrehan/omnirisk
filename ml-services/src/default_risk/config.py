"""Central settings for the default-risk model: one place to change features, seed and paths."""
from pathlib import Path

SEED = 42
ROOT = Path(__file__).resolve().parents[2]  # ml-services/
RAW_TRAIN = ROOT / "data" / "raw" / "loan" / "train.csv"
PROCESSED_DIR = ROOT / "data" / "processed"
MODELS_DIR = ROOT / "models"

TARGET = "loan_default"

# Stratified split: 70% train / 15% validation / 15% test.
VAL_SIZE = 0.15
TEST_SIZE = 0.15

# Features the product can actually supply (they map to docs/api-contract.md).
# Raw money amounts are deliberately excluded: the training data is in a different
# currency and a much lower price range than our demo cars, so the model would have
# to extrapolate far outside what it has seen.
DEPLOYABLE = {
    "numeric": [
        "ltv_fraction",
        "age_years",
        "credit_score",
        "active_accts_total",
        "overdue_accts_total",
        "credit_history_months",
    ],
    "binary": ["no_bureau"],
    "categorical": ["employment_type"],
}

# Wider set used ONLY as an upper-bound reference in the report.
# The app cannot serve these features, so this model is never deployed.
REFERENCE = {
    "numeric": DEPLOYABLE["numeric"]
    + [
        "disbursed_amount",
        "asset_cost",
        "avg_acct_age_months",
        "no_of_inquiries",
        "new_accts_in_last_six_months",
        "delinquent_accts_in_last_six_months",
        "primary_instal_amt",
        "pri_current_balance",
        "pri_sanctioned_amount",
        "pri_disbursed_amount",
    ],
    "binary": DEPLOYABLE["binary"],
    "categorical": DEPLOYABLE["categorical"],
}
