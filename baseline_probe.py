"""Read-only PM-Twin baseline probe. Run from the project root in its .venv.
Does not write to the database or modify the model.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
MODEL_PATH = ROOT / "models" / "model.joblib"

if not MODEL_PATH.is_file():
    raise SystemExit(f"Model file not found: {MODEL_PATH}")
if not SRC.is_dir():
    raise SystemExit(f"Source directory not found: {SRC}")

sys.path.insert(0, str(SRC))
from simulator import TYPES, sensor_frame  # noqa: E402

print("=== PM-TWIN BASELINE PROBE (READ ONLY) ===")
print(f"Python: {sys.version.split()[0]}")
print(f"scikit-learn: {sklearn.__version__}")
print(f"joblib: {joblib.__version__}")
print(f"NumPy: {np.__version__}")
print(f"Pandas: {pd.__version__}")

saved = joblib.load(MODEL_PATH)
required = {"model", "features", "threshold"}
missing = required.difference(saved)
if missing:
    raise SystemExit(f"Model bundle is missing keys: {sorted(missing)}")

model = saved["model"]
features = list(saved["features"])
threshold = float(saved["threshold"])

# Same initial operating point as the current NiceGUI dashboard.
rpm = np.full(4, 1540.0)
torque = np.full(4, 40.0)
wear = np.full(4, 50.0)
air = np.full(4, 300.0)
process = air + 10.0

frame = sensor_frame(TYPES, torque, rpm, air, process, wear)
missing_features = [name for name in features if name not in frame.columns]
if missing_features:
    raise SystemExit(f"Model features missing from generated frame: {missing_features}")
X = frame.loc[:, features]

if getattr(model, "n_features_in_", len(features)) != len(features):
    raise SystemExit(
        f"Feature-count mismatch: model expects {getattr(model, 'n_features_in_', 'unknown')}, "
        f"bundle lists {len(features)}"
    )

probabilities = np.asarray(model.predict_proba(X)[:, 1], dtype=float)
if probabilities.shape != (4,):
    raise SystemExit(f"Unexpected probability shape: {probabilities.shape}")
if not np.isfinite(probabilities).all() or ((probabilities < 0) | (probabilities > 1)).any():
    raise SystemExit("Model returned invalid probabilities")

print(f"Model class: {type(model).__module__}.{type(model).__name__}")
print(f"Feature count: {len(features)}")
print(f"Feature order: {features}")
print(f"Threshold: {threshold:.12g}")
print(f"Initial risk by machine: {[round(float(x), 8) for x in probabilities]}")
print(f"Initial status by machine: {[('Critical' if x >= threshold else 'Warning' if x >= 0.1 else 'Normal') for x in probabilities]}")

# Warm-up, then benchmark one batch inference for all four machines.
for _ in range(20):
    model.predict_proba(X)

timings_ms = []
for _ in range(500):
    start = time.perf_counter()
    model.predict_proba(X)
    timings_ms.append((time.perf_counter() - start) * 1000.0)

arr = np.asarray(timings_ms)
print(f"Batch inference mean (4 machines): {arr.mean():.4f} ms")
print(f"Batch inference median (4 machines): {np.median(arr):.4f} ms")
print(f"Batch inference p95 (4 machines): {np.percentile(arr, 95):.4f} ms")
print("MODEL LOAD + FEATURE + PREDICTION: PASS")
print("No database writes were performed.")
