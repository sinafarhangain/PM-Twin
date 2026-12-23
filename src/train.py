"""Train and select the PM-Twin failure classifier.

Safe to import: model training only runs through :func:`main`.
Run from the repository root with ``python -m src.train``.
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .features import add_features

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT_ROOT / "data" / "train.csv"
DEFAULT_MODEL_OUTPUT = PROJECT_ROOT / "models" / "model.joblib"

BASE = [
    "type_code",
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
]
ENGINEERED = BASE + ["power_W", "temp_diff_K", "strain"]


def cost(y: np.ndarray, probabilities: np.ndarray, threshold: float,
         c_fail: float = 10, c_alert: float = 1) -> float:
    """Return the configured cost of missed failures and issued alerts."""
    alerts = probabilities >= threshold
    missed_failures = ((y == 1) & ~alerts).sum()
    return float(c_fail * missed_failures + c_alert * alerts.sum())


def train_model(
    input_path: Path,
    model_output: Path,
    *,
    n_splits: int = 5,
    random_state: int = 42,
    n_jobs: int = 2,
) -> dict[str, object]:
    """Compare candidate models/features and save the selected fitted bundle."""
    if not input_path.is_file():
        raise FileNotFoundError(
            f"Training dataset not found: {input_path}. Run `python -m src.prepare` first."
        )

    df = add_features(pd.read_csv(input_path))
    y = df["Machine failure"].to_numpy()
    class_counts = np.bincount(y.astype(int), minlength=2)
    if class_counts.min() < n_splits:
        raise ValueError(
            f"Each class needs at least {n_splits} samples for stratified CV; "
            f"found {class_counts.tolist()}."
        )

    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=random_state)
    thresholds = np.arange(0.01, 0.91, 0.01)

    models = {
        "logreg": make_pipeline(
            StandardScaler(), LogisticRegression(max_iter=1000)
        ),
        "forest": RandomForestClassifier(
            n_estimators=200,
            min_samples_leaf=3,
            random_state=random_state,
            n_jobs=n_jobs,
        ),
    }

    results: list[tuple[float, str, str, float, np.ndarray, list[str]]] = []
    for model_name, model in models.items():
        for feature_set_name, columns in (("base", BASE), ("engineered", ENGINEERED)):
            started = time.perf_counter()
            probabilities = cross_val_predict(
                model,
                df[columns],
                y,
                cv=cv,
                method="predict_proba",
                n_jobs=1,
            )[:, 1]
            best_threshold = min(
                thresholds,
                key=lambda threshold: cost(y, probabilities, float(threshold)),
            )
            model_cost = cost(y, probabilities, float(best_threshold))
            results.append((model_cost, model_name, feature_set_name,
                            float(best_threshold), probabilities, columns))
            print(
                f"{model_name:7s} {feature_set_name:11s} "
                f"PR-AUC={average_precision_score(y, probabilities):.3f} "
                f"threshold={best_threshold:.2f} cost={model_cost:.0f} "
                f"time={time.perf_counter() - started:.1f}s"
            )

    best_cost, model_name, feature_set_name, best_threshold, probabilities, columns = min(
        results, key=lambda result: result[0]
    )
    print("\nbest:", model_name, feature_set_name)
    print("never alert:", cost(y, probabilities, 1.1),
          "| always alert:", cost(y, probabilities, 0.0))
    print("\nsensitivity (failure cost -> threshold):")
    for failure_cost in (5, 10, 20):
        selected_threshold = min(
            thresholds,
            key=lambda threshold: cost(
                y, probabilities, float(threshold), c_fail=failure_cost
            ),
        )
        print(failure_cost, round(float(selected_threshold), 2))

    selected_model = models[model_name].fit(df[columns], y)
    bundle = {
        "model": selected_model,
        "threshold": float(best_threshold),
        "features": columns,
    }
    model_output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, model_output)
    print(f"\nSaved model bundle: {model_output}")
    print(f"Selected cross-validation cost: {best_cost:.0f}")
    return bundle


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Train the PM-Twin failure prediction model.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_MODEL_OUTPUT)
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--random-state", type=int, default=42)
    parser.add_argument("--n-jobs", type=int, default=2)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    train_model(
        args.input,
        args.output,
        n_splits=args.folds,
        random_state=args.random_state,
        n_jobs=args.n_jobs,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
