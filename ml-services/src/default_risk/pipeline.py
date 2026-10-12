"""Reusable preprocessing + model pipelines (impute -> encode -> scale)."""
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from . import config


def feature_columns(feature_set: dict) -> list:
    """All raw input columns a feature set needs, in a fixed order."""
    return feature_set["numeric"] + feature_set["categorical"] + feature_set["binary"]


def build_preprocessor(feature_set: dict = config.DEPLOYABLE) -> ColumnTransformer:
    numeric = Pipeline(
        [
            ("impute", SimpleImputer(strategy="median")),
            ("scale", StandardScaler()),
        ]
    )
    categorical = Pipeline(
        [
            ("impute", SimpleImputer(strategy="constant", fill_value="MISSING")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    return ColumnTransformer(
        [
            ("num", numeric, feature_set["numeric"]),
            ("cat", categorical, feature_set["categorical"]),
            ("bin", "passthrough", feature_set["binary"]),
        ],
        remainder="drop",
        verbose_feature_names_out=False,
    )


def make_pipeline(model, feature_set: dict = config.DEPLOYABLE) -> Pipeline:
    """Preprocessor + any sklearn classifier as ONE object, so the exact same
    transformations run at training time and at prediction time."""
    return Pipeline([("prep", build_preprocessor(feature_set)), ("model", model)])
