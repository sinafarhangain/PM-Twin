"""Evaluate a saved PM-Twin model on the held-out test dataset.

Safe to import: evaluation only runs through :func:`main`.
Run from the repository root with ``python -m src.evaluate``.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import joblib
import pandas as pd
from sklearn.inspection import permutation_importance
from sklearn.metrics import classification_report, confusion_matrix

from .features import add_features

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT_ROOT / "data" / "test.csv"
DEFAULT_MODEL = PROJECT_ROOT / "models" / "model.joblib"


def evaluate_model(
    input_path: Path,
    model_path: Path,
    *,
    n_repeats: int = 10,
    random_state: int = 42,
) -> dict[str, object]:
    """Evaluate the saved bundle and report classification and permutation metrics."""
    if not input_path.is_file():
        raise FileNotFoundError(
            f"Test dataset not found: {input_path}. Run `python -m src.prepare` first."
        )
    if not model_path.is_file():
        raise FileNotFoundError(f"Model bundle not found: {model_path}. Run `python -m src.train` first.")
    if n_repeats < 1:
        raise ValueError("n_repeats must be at least 1.")

    saved = joblib.load(model_path)
    required_bundle_keys = {"model", "threshold", "features"}
    missing_bundle_keys = required_bundle_keys.difference(saved)
    if missing_bundle_keys:
        raise ValueError(f"Model bundle is missing keys: {sorted(missing_bundle_keys)}")

    df = add_features(pd.read_csv(input_path))
    columns = list(saved["features"])
    missing_columns = set(columns).difference(df.columns)
    if missing_columns:
        raise ValueError(f"Evaluation dataset is missing model features: {sorted(missing_columns)}")

    X = df[columns]
    y = df["Machine failure"]
    probabilities = saved["model"].predict_proba(X)[:, 1]
    predictions = (probabilities >= float(saved["threshold"])).astype(int)

    matrix = confusion_matrix(y, predictions)
    report = classification_report(y, predictions, digits=3, zero_division=0)
    print(matrix)
    print(report)

    importance = permutation_importance(
        saved["model"],
        X,
        y,
        n_repeats=n_repeats,
        scoring="average_precision",
        random_state=random_state,
    )
    importance_series = pd.Series(
        importance.importances_mean, index=columns
    ).sort_values(ascending=False)
    print(importance_series)

    return {
        "confusion_matrix": matrix,
        "classification_report": report,
        "permutation_importance": importance_series,
        "threshold": float(saved["threshold"]),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Evaluate the PM-Twin model bundle.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--random-state", type=int, default=42)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    evaluate_model(
        args.input,
        args.model,
        n_repeats=args.repeats,
        random_state=args.random_state,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
