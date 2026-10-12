"""Load, clean, engineer and split the L&T vehicle-loan data."""
import re

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from . import config


def clean_name(col: str) -> str:
    """'PERFORM_CNS.SCORE' -> 'perform_cns_score' (same rule as the exploration notebook)."""
    return re.sub(r"[.\s]+", "_", col.strip()).lower()


def years_months_to_months(s: pd.Series) -> pd.Series:
    """'1yrs 11mon' -> 23"""
    parts = s.str.extract(r"(\d+)\s*yrs?\s*(\d+)\s*mon")
    return pd.to_numeric(parts[0]) * 12 + pd.to_numeric(parts[1])


def load_raw(path=config.RAW_TRAIN) -> pd.DataFrame:
    df = pd.read_csv(path).rename(columns=clean_name)
    assert df.columns.is_unique, "column-name cleaning created duplicates"
    return df


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """Turn raw columns into the model-ready columns listed in config.DEPLOYABLE / REFERENCE.

    Nothing here learns from the data, so it is safe to run on the whole dataset
    before splitting. Anything that learns (imputation, scaling, encoding) lives in
    the pipeline and is fitted on the training split only.
    """
    out = df.copy()

    # Age at disbursal. Two-digit birth years are read as 20xx, so older borrowers
    # get a date in the future; shift those back 100 years.
    dob = pd.to_datetime(out["date_of_birth"], format="%d-%m-%y")
    disb = pd.to_datetime(out["disbursaldate"], format="%d-%m-%y")
    dob = dob.where(dob <= disb, dob - pd.DateOffset(years=100))
    out["age_years"] = (disb - dob).dt.days / 365.25

    # The dataset stores LTV as a percentage; the API contract uses a 0-1 fraction.
    out["ltv_fraction"] = out["ltv"] / 100

    # A bureau score of 0 means "no bureau history", not a real score.
    out["no_bureau"] = (out["perform_cns_score"] == 0).astype(int)
    out["credit_score"] = out["perform_cns_score"].where(out["no_bureau"] == 0)

    out["active_accts_total"] = out["pri_active_accts"] + out["sec_active_accts"]
    out["overdue_accts_total"] = out["pri_overdue_accts"] + out["sec_overdue_accts"]
    out["avg_acct_age_months"] = years_months_to_months(out["average_acct_age"])
    out["credit_history_months"] = years_months_to_months(out["credit_history_length"])

    # Plain object column with np.nan for missing, so the imputer in the pipeline sees it.
    out["employment_type"] = out["employment_type"].astype(object).where(
        out["employment_type"].notna(), np.nan
    )
    return out


def split_data(df: pd.DataFrame, seed: int = config.SEED):
    """Stratified 70/15/15 split -> (train, val, test)."""
    hold = config.VAL_SIZE + config.TEST_SIZE
    train, temp = train_test_split(
        df, test_size=hold, stratify=df[config.TARGET], random_state=seed
    )
    val, test = train_test_split(
        temp, test_size=config.TEST_SIZE / hold, stratify=temp[config.TARGET], random_state=seed
    )
    return train, val, test
