"""Strict loader and validator for the existing PM-Twin model bundle."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np


def load_model_bundle(path: str | Path) -> dict[str, Any]:
    model_path = Path(path).expanduser().resolve()
    if not model_path.is_file():
        raise FileNotFoundError(f"Model file not found: {model_path}")

    bundle = joblib.load(model_path)
    if not isinstance(bundle, dict):
        raise TypeError("The serialized model bundle must be a dictionary")

    required = {"model", "features", "threshold"}
    missing = required.difference(bundle)
    if missing:
        raise ValueError(f"Model bundle is missing keys: {sorted(missing)}")

    model = bundle["model"]
    features = bundle["features"]
    threshold = bundle["threshold"]
    if not callable(getattr(model, "predict_proba", None)):
        raise TypeError("The stored estimator must implement predict_proba")
    if not isinstance(features, (list, tuple)) or not features:
        raise ValueError("Model features must be a non-empty list or tuple")
    if len(set(features)) != len(features) or not all(isinstance(x, str) for x in features):
        raise ValueError("Model feature names must be unique strings")
    if not np.isfinite(float(threshold)) or not 0.0 <= float(threshold) <= 1.0:
        raise ValueError("Model threshold must be between 0 and 1")

    classes = getattr(model, "classes_", None)
    if classes is not None and 1 not in list(classes):
        raise ValueError("The estimator does not contain positive class 1")

    n_features = getattr(model, "n_features_in_", None)
    if n_features is not None and int(n_features) != len(features):
        raise ValueError(
            f"Feature-count mismatch: estimator expects {n_features}, bundle lists {len(features)}"
        )
    fitted_names = getattr(model, "feature_names_in_", None)
    if fitted_names is not None and list(fitted_names) != list(features):
        raise ValueError("Feature order in the bundle does not match the fitted estimator")

    # Runtime-only parallelism setting; fitted trees and learned parameters stay intact.
    if hasattr(model, "n_jobs"):
        model.n_jobs = 1

    return {**bundle, "features": list(features), "threshold": float(threshold)}
