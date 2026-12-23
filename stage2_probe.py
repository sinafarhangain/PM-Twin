"""Read-only production-model integration probe for PM-Twin stage 2.

Run from the project root using the project's activated virtual environment:
    python stage2_probe.py

The probe loads the real model but writes only to a temporary SQLite database.
It does not modify data/plant.db or any project source/model file.
"""
from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.repository import SQLiteRepository  # noqa: E402
from services.model_loader import load_model_bundle  # noqa: E402
from services.simulation_engine import RepairMode, SimulationEngine  # noqa: E402
from src.simulator import TYPES, WEAR_STEP, has_failed, make_loads, sensor_frame  # noqa: E402


def main() -> int:
    bundle = load_model_bundle(ROOT / "models" / "model.joblib")
    model = bundle["model"]
    features = bundle["features"]
    threshold = bundle["threshold"]
    n_steps = 200
    seed = 1

    durations_ms: list[float] = []
    engine_rows: list[tuple] = []
    with tempfile.TemporaryDirectory(prefix="pm_twin_stage2_") as temp_dir:
        repository = SQLiteRepository(Path(temp_dir) / "stage2_probe.db")
        engine = SimulationEngine(
            predictor=model,
            features=features,
            threshold=threshold,
            repository=repository,
            n_steps=n_steps,
            seed=seed,
            repair_mode=RepairMode.AUTOMATIC,
        )
        run_id = engine.start_new_run()

        for _ in range(n_steps):
            started = time.perf_counter()
            result = engine.step()
            durations_ms.append((time.perf_counter() - started) * 1000.0)
            for row in result["readings"]:
                engine_rows.append((
                    result["step"], row["machine_id"], row["risk"],
                    row["status"], row["event"], row["wear"],
                ))

        # Re-run the legacy live.py policy, with corrected failure accounting, in memory as a regression oracle.
        torque, rpm, air, process, limits = make_loads(n_steps, 4, seed=seed)
        wear = np.zeros(4)
        tool = np.zeros(4, dtype=int)
        wear_step = pd.Series(TYPES).map(WEAR_STEP).to_numpy()
        legacy_rows: list[tuple] = []
        for step in range(n_steps):
            frame = sensor_frame(TYPES, torque[step], rpm[step], air[step], process[step], wear)
            risk = model.predict_proba(frame[features])[:, 1]
            failed = has_failed(frame, limits[tool, np.arange(4)])
            action = (risk >= threshold) & ~failed
            status = np.select([risk >= threshold, risk >= 0.1], ["Critical", "Warning"], "Normal")
            event = np.select([action, failed], ["maintenance", "failure"], "")
            for machine_index in range(4):
                legacy_rows.append((
                    step, machine_index + 1, float(risk[machine_index]),
                    str(status[machine_index]), str(event[machine_index]),
                    float(wear[machine_index]),
                ))
            replaced = action | failed
            wear = np.where(replaced, 0, wear + wear_step)
            tool += replaced

        if len(engine_rows) != len(legacy_rows):
            raise AssertionError(f"Expected {len(legacy_rows)} readings, got {len(engine_rows)}")
        for actual, expected in zip(engine_rows, legacy_rows):
            if actual[:2] != expected[:2] or actual[3:5] != expected[3:5]:
                raise AssertionError(f"Regression mismatch: actual={actual}, expected={expected}")
            if not np.isclose(actual[2], expected[2], rtol=0.0, atol=1e-12):
                raise AssertionError(f"Risk mismatch: actual={actual}, expected={expected}")
            if not np.isclose(actual[5], expected[5], rtol=0.0, atol=1e-12):
                raise AssertionError(f"Wear mismatch: actual={actual}, expected={expected}")

        counts = repository.counts()
        if counts["simulation_readings"] != n_steps * 4:
            raise AssertionError(f"Unexpected reading count: {counts}")
        if counts["simulation_runs"] != 1:
            raise AssertionError(f"Unexpected run count: {counts}")
        run = repository.get_run(run_id)
        if run is None or run["current_step"] != n_steps:
            raise AssertionError(f"Run metadata is inconsistent: {run}")

        integrity = repository.integrity_check()
        if integrity != "ok":
            raise AssertionError(f"SQLite integrity check failed: {integrity}")

    values = np.asarray(durations_ms, dtype=float)
    print("=== PM-TWIN STAGE 2 INTEGRATION PROBE ===")
    print(f"Model features: {len(features)}")
    print(f"Model threshold: {threshold:.6f}")
    print(f"Simulation: {n_steps} steps x 4 machines")
    print(f"Engine step mean: {values.mean():.3f} ms")
    print(f"Engine step median: {np.median(values):.3f} ms")
    print(f"Engine step p95: {np.percentile(values, 95):.3f} ms")
    print(f"Persisted readings: {n_steps * 4}")
    print("Legacy automatic-policy regression: PASS")
    print("SQLite transaction/integrity: PASS")
    print("Production model integration: PASS")
    print("Original data/plant.db: NOT MODIFIED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
