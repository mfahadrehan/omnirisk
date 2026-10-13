import numpy as np
import pandas as pd

from src.default_risk import config
from src.default_risk.data import engineer_features, split_data, years_months_to_months
from src.default_risk.pipeline import build_preprocessor, feature_columns


def make_raw(n=400, seed=0):
    rng = np.random.default_rng(seed)
    return pd.DataFrame(
        {
            "uniqueid": np.arange(n),
            "date_of_birth": ["15-06-84", "01-01-55"] * (n // 2),
            "disbursaldate": ["03-08-18"] * n,
            "ltv": rng.uniform(40, 95, n),
            "perform_cns_score": np.where(rng.random(n) < 0.5, 0, rng.integers(300, 890, n)),
            "pri_active_accts": rng.integers(0, 5, n),
            "sec_active_accts": rng.integers(0, 2, n),
            "pri_overdue_accts": rng.integers(0, 3, n),
            "sec_overdue_accts": np.zeros(n, dtype=int),
            "average_acct_age": ["1yrs 11mon"] * n,
            "credit_history_length": ["2yrs 0mon"] * n,
            "employment_type": rng.choice(["Salaried", "Self employed", None], n),
            config.TARGET: (rng.random(n) < 0.2).astype(int),
        }
    )


def test_years_months_parsing():
    s = pd.Series(["1yrs 11mon", "0yrs 0mon", "3yrs 2mon"])
    assert years_months_to_months(s).tolist() == [23, 0, 38]


def test_two_digit_birth_year_is_fixed():
    df = engineer_features(make_raw())
    assert df["age_years"].min() > 18          # no negative / absurd ages
    assert 62 < df["age_years"].iloc[1] < 64   # born "01-01-55", disbursed 2018 -> about 63


def test_score_zero_means_missing_and_flag_set():
    df = engineer_features(make_raw())
    zero = df["perform_cns_score"] == 0
    assert df.loc[zero, "credit_score"].isna().all()
    assert (df.loc[zero, "no_bureau"] == 1).all()
    assert df.loc[~zero, "credit_score"].notna().all()


def test_preprocessor_handles_missing_and_unseen_category():
    df = engineer_features(make_raw())
    cols = feature_columns(config.DEPLOYABLE)
    prep = build_preprocessor().fit(df[cols])
    new = df[cols].iloc[:3].copy()
    new["credit_score"] = np.nan
    new["employment_type"] = ["Freelancer", np.nan, "Salaried"]  # unseen / missing / known
    out = prep.transform(new)
    assert not pd.isna(out).any()
    assert out.shape[1] == len(prep.get_feature_names_out())


def test_split_is_stratified_disjoint_and_complete():
    df = engineer_features(make_raw(n=2000))
    train, val, test = split_data(df)
    assert len(train) + len(val) + len(test) == len(df)
    assert set(train.uniqueid).isdisjoint(val.uniqueid)
    assert set(train.uniqueid).isdisjoint(test.uniqueid)
    assert set(val.uniqueid).isdisjoint(test.uniqueid)
    overall = df[config.TARGET].mean()
    for part in (train, val, test):
        assert abs(part[config.TARGET].mean() - overall) < 0.01
