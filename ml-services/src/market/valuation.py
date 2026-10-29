"""Market valuation from a listings CSV (Day 6, step 2).

Method (comparable adjustment, as in simple appraisal):
  1. Fit  log(price) = alpha_model + beta * year + gamma * (mileage_km / 10_000)
     on the listings, with one intercept per make+model. beta (value gained per
     newer model year) and gamma (value lost per 10,000 km) are SHARED across
     models: a deliberate simplification, because most models have few listings.
  2. For a target car, take comparables = same make+model, |year diff| <= 1
     (widened to 2 if fewer than MIN_COMPS).
  3. Move each comparable's price to the target's year and mileage with beta and gamma.
  4. marketPrice = median of the adjusted prices; range = 25th to 75th percentile
     (never narrower than +/-MIN_HALF_WIDTH of the median).

Everything here uses ASKING prices from listings, not sale prices.
Confidence is a heuristic built from design constants (see CONF_*), not a calibrated probability.

CLI (run from ml-services, venv active):
  python -m src.market.valuation fit
  python -m src.market.valuation estimate --make Honda --model Civic --year 2018 --km 80000
  python -m src.market.valuation eval            leave-one-out check -> docs/results/market_valuation_results.md
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PARAMS_PATH = Path(__file__).with_name("valuation_params.json")
CSV_CANDIDATES = [ROOT / "samples" / "market" / "market_sample.csv",
                  ROOT / "data" / "processed" / "market_sample.csv"]
RESULTS_MD = ROOT.parent / "docs" / "results" / "market_valuation_results.md"

# ---- design constants (heuristics, not measured) ----
BAND_YEARS = (1, 2)       # try +/-1 year, then widen to +/-2
MIN_COMPS = 5             # below this the case goes to review
MIN_HALF_WIDTH = 0.10     # price range is at least +/-10% of the median
ROUND_TO = 1_000          # PKR; avoids false precision
CONF_FULL_COMPS = 10      # comparables needed for full count score
CONF_MAX = 0.90
CONF_CACHED_PENALTY = 0.05
CONF_NO_MILEAGE_PENALTY = 0.05
CONF_FEW_COMPS_CAP = 0.55  # below the 0.6 review threshold on purpose
CONFIDENCE_THRESHOLD = float(os.environ.get("CONFIDENCE_THRESHOLD", "0.6"))


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def find_csv() -> Path:
    env = os.environ.get("MARKET_CSV")
    for p in ([Path(env)] if env else []) + CSV_CANDIDATES:
        if p.exists():
            return p
    raise FileNotFoundError("no market CSV found (set MARKET_CSV or copy it to samples/market/)")


def load_listings(path: Path | None = None) -> pd.DataFrame:
    df = pd.read_csv(path or find_csv())
    df["mk"] = df["make"].map(norm) + "|" + df["model"].map(norm)
    df["year"] = df["year"].astype(int)
    df["price_pkr"] = df["price_pkr"].astype(float)
    df["mileage_km"] = pd.to_numeric(df.get("mileage_km"), errors="coerce")
    return df


# ---------------------------------------------------------------- fit
@dataclass
class Params:
    beta_per_year: float       # d log(price) / d year        (expected >= 0)
    gamma_per_10k_km: float    # d log(price) / d 10,000 km   (expected <= 0)
    n_rows_used: int
    n_models: int
    raw_beta: float
    raw_gamma: float
    clamped: list


def fit_params(df: pd.DataFrame) -> Params:
    d = df.dropna(subset=["mileage_km"])
    counts = d["mk"].value_counts()
    d = d[d["mk"].isin(counts[counts >= 2].index)]
    if len(d) < 20:
        return Params(0.0, 0.0, len(d), d["mk"].nunique(), 0.0, 0.0, ["too_few_rows"])
    models = sorted(d["mk"].unique())
    X = np.zeros((len(d), len(models) + 2))
    for j, m in enumerate(models):
        X[:, j] = (d["mk"] == m).to_numpy()
    X[:, -2] = d["year"].to_numpy() - 2000
    X[:, -1] = d["mileage_km"].to_numpy() / 10_000
    y = np.log(d["price_pkr"].to_numpy())
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    raw_b, raw_g = float(coef[-2]), float(coef[-1])
    b, g, clamped = raw_b, raw_g, []
    if b < 0:
        b = 0.0; clamped.append("beta_negative_set_to_0")
    if g > 0:
        g = 0.0; clamped.append("gamma_positive_set_to_0")
    return Params(b, g, len(d), len(models), raw_b, raw_g, clamped)


def save_params(p: Params) -> None:
    PARAMS_PATH.write_text(json.dumps(asdict(p), indent=2), encoding="utf-8")


def load_params() -> Params:
    return Params(**json.loads(PARAMS_PATH.read_text(encoding="utf-8")))


# ---------------------------------------------------------------- estimate
def _round(x: float) -> int:
    return int(round(x / ROUND_TO) * ROUND_TO)


def estimate_price(df: pd.DataFrame, p: Params, make: str, model: str, year: int,
                   km: float | None, source: str = "cached") -> dict:
    key = norm(make) + "|" + norm(model)
    pool = df[df["mk"] == key]
    if pool.empty and " " in model.strip():       # "Corolla Altis" -> "Corolla"
        key = norm(make) + "|" + norm(model.split()[0])
        pool = df[df["mk"] == key]
    warnings: list[str] = []
    comps = pd.DataFrame()
    for band in BAND_YEARS:
        comps = pool[(pool["year"] - year).abs() <= band]
        if len(comps) >= MIN_COMPS:
            break
    n = len(comps)
    if n == 0:
        return {"marketPrice": None, "priceRange": {"low": None, "high": None},
                "comparableCount": 0, "confidence": 0.0, "needsReview": True,
                "warnings": ["no_comparables"], "relIqr": None}

    adj = comps["price_pkr"] * np.exp(p.beta_per_year * (year - comps["year"]))
    if km is not None:
        has = comps["mileage_km"].notna()
        adj = adj.where(~has, adj * np.exp(p.gamma_per_10k_km * (km - comps["mileage_km"]) / 10_000))
    else:
        warnings.append("mileage_not_provided")
    med = float(adj.median())
    q25, q75 = float(adj.quantile(0.25)), float(adj.quantile(0.75))
    low = min(q25, med * (1 - MIN_HALF_WIDTH))
    high = max(q75, med * (1 + MIN_HALF_WIDTH))
    rel_iqr = (q75 - q25) / med if med else 0.0

    conf = CONF_MAX * min(n / CONF_FULL_COMPS, 1.0) * (1 - min(rel_iqr, 0.5))
    if source == "cached":
        conf -= CONF_CACHED_PENALTY
    if km is None:
        conf -= CONF_NO_MILEAGE_PENALTY
    if n < MIN_COMPS:
        conf = min(conf, CONF_FEW_COMPS_CAP)
        warnings.append("few_comparables")
    conf = round(max(conf, 0.0), 2)
    return {"marketPrice": _round(med), "priceRange": {"low": _round(low), "high": _round(high)},
            "comparableCount": int(n), "confidence": conf,
            "needsReview": bool(conf < CONFIDENCE_THRESHOLD or n < MIN_COMPS),
            "warnings": warnings, "relIqr": round(rel_iqr, 3)}


# ---------------------------------------------------------------- leave-one-out check
def leave_one_out(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for i in df.index:
        rest = df.drop(index=i)
        p = fit_params(rest)
        r = df.loc[i]
        km = None if pd.isna(r["mileage_km"]) else float(r["mileage_km"])
        est = estimate_price(rest, p, r["make"], r["model"], int(r["year"]), km)
        if est["marketPrice"] is None:
            rows.append({"n": 0, "ape": None, "inside": None, "conf": 0.0})
            continue
        true = float(r["price_pkr"])
        rows.append({"n": est["comparableCount"], "ape": abs(est["marketPrice"] - true) / true,
                     "inside": est["priceRange"]["low"] <= true <= est["priceRange"]["high"],
                     "conf": est["confidence"]})
    return pd.DataFrame(rows)


def write_eval(df: pd.DataFrame, res: pd.DataFrame, p: Params) -> str:
    ok = res.dropna(subset=["ape"])
    lines = ["# Market valuation: leave-one-out check", "",
             f"Listings: {len(df)}; scored: {len(ok)}; no comparables: {int((res['n'] == 0).sum())}.",
             f"Fitted year effect beta = {p.beta_per_year:.4f} per year (raw {p.raw_beta:.4f}); "
             f"mileage effect gamma = {p.gamma_per_10k_km:.4f} per 10,000 km (raw {p.raw_gamma:.4f}); "
             f"rows used {p.n_rows_used}, models {p.n_models}; clamped: {p.clamped or 'none'}.", "",
             "Each listing is removed, the model is refitted without it, and its own asking price is estimated "
             "from the rest. Errors are against ASKING prices, not sale prices.", "",
             f"- Median absolute % error: {ok['ape'].median():.1%}",
             f"- Mean absolute % error: {ok['ape'].mean():.1%}",
             f"- True price inside the returned range: {ok['inside'].mean():.1%}", "",
             "| comparables | listings | median abs % error | inside range |", "|---|---|---|---|"]
    bins = [(1, 4), (5, 9), (10, 19), (20, 10_000)]
    for lo, hi in bins:
        s = ok[(ok["n"] >= lo) & (ok["n"] <= hi)]
        if len(s):
            lines.append(f"| {lo}-{hi if hi < 10_000 else '+'} | {len(s)} | {s['ape'].median():.1%} | {s['inside'].mean():.1%} |")
    lines += ["", "Limits: asking prices, one source, one scrape date, user-entered mileage, "
              "duplicates by the same seller are possible, shared year/mileage slopes across models."]
    text = "\n".join(lines)
    RESULTS_MD.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_MD.write_text(text, encoding="utf-8")
    return text


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fit")
    sub.add_parser("eval")
    e = sub.add_parser("estimate")
    e.add_argument("--make", required=True); e.add_argument("--model", required=True)
    e.add_argument("--year", type=int, required=True); e.add_argument("--km", type=float)
    a = ap.parse_args()
    df = load_listings()
    if a.cmd == "fit":
        p = fit_params(df); save_params(p); print(json.dumps(asdict(p), indent=2))
    elif a.cmd == "eval":
        p = fit_params(df); print(write_eval(df, leave_one_out(df), p))
    else:
        print(json.dumps(estimate_price(df, load_params(), a.make, a.model, a.year, a.km), indent=2))


if __name__ == "__main__":
    main()
