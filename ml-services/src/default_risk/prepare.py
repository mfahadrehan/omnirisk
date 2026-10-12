"""Step 4 check: load -> engineer -> split -> fit the preprocessor.

Run from ml-services/ with the venv active:  python -m src.default_risk.prepare
"""
import pandas as pd

from . import config
from .data import engineer_features, load_raw, split_data
from .pipeline import build_preprocessor, feature_columns


def main() -> None:
    df = engineer_features(load_raw())
    train, val, test = split_data(df)
    parts = [("train", train), ("val", val), ("test", test)]

    print(f"{'split':<6}{'rows':>10}{'default_rate':>15}")
    for name, part in parts:
        print(f"{name:<6}{len(part):>10,}{part[config.TARGET].mean():>15.4f}")

    # Keep the exact split so later notebooks and the report use the same rows.
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    ids = pd.concat([part[["uniqueid"]].assign(split=name) for name, part in parts])
    ids.to_csv(config.PROCESSED_DIR / "split_ids.csv", index=False)
    print(f"\nsaved split ids -> {config.PROCESSED_DIR / 'split_ids.csv'}")

    for label, fs in [("DEPLOYABLE", config.DEPLOYABLE), ("REFERENCE", config.REFERENCE)]:
        prep = build_preprocessor(fs)
        cols = feature_columns(fs)
        x_train = prep.fit_transform(train[cols])  # fitted on TRAIN only
        x_val = prep.transform(val[cols])
        print(f"\n{label}: {len(cols)} raw features -> {x_train.shape[1]} model inputs")
        print("  NaN left after preprocessing (train / val):",
              int(pd.isna(x_train).sum()), "/", int(pd.isna(x_val).sum()))
        print("  model inputs:", list(prep.get_feature_names_out()))


if __name__ == "__main__":
    main()
