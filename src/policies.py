"""Maintenance-policy research experiments.

Importing this module is side-effect free. Experiments run only when ``run`` is
called explicitly or this file is executed as a script.
"""
from __future__ import annotations

import joblib
import numpy as np
import pandas as pd

try:
    from .simulator import TYPES, WEAR_STEP, make_loads, sensor_frame, has_failed
except ImportError:
    from simulator import TYPES, WEAR_STEP, make_loads, sensor_frame, has_failed


def run(policy, wear_limit=190, n_seeds=20, n_steps=500, model_bundle=None):
    if model_bundle is None and policy == "predictive":
        model_bundle = joblib.load("models/model.joblib")
    n = 4 * n_seeds
    types = np.tile(TYPES, n_seeds)
    step = pd.Series(types).map(WEAR_STEP).to_numpy()
    torque, rpm, air, process, limits = make_loads(n_steps, n)
    wear, tool = np.zeros(n), np.zeros(n, dtype=int)
    failures, actions = np.zeros(n), np.zeros(n)

    for i in range(n_steps):
        df = sensor_frame(types, torque[i], rpm[i], air[i], process[i], wear)
        act = np.zeros(n, dtype=bool)
        if policy == "periodic":
            act = wear >= wear_limit
        elif policy == "predictive":
            model = model_bundle["model"]
            if hasattr(model, "n_jobs"):
                model.n_jobs = 1
            act = model.predict_proba(df[model_bundle["features"]])[:, 1] >= model_bundle["threshold"]
        elif policy != "corrective":
            raise ValueError(f"Unknown maintenance policy: {policy}")
        # An alert on an already failed reading prevents nothing.
        failed = has_failed(df, limits[tool, np.arange(n)])
        act &= ~failed
        failures += failed
        actions += act
        replaced = act | failed
        wear = np.where(replaced, 0, wear + step)
        tool += replaced

    cost = (10 * failures + actions).reshape(n_seeds, 4).sum(axis=1)
    result = {
        "policy": policy,
        "failures_per_seed": float(failures.sum() / n_seeds),
        "actions_per_seed": float(actions.sum() / n_seeds),
        "cost_mean": float(cost.mean()),
        "cost_std": float(cost.std()),
    }
    print(f"{policy:10s} limit={wear_limit if policy == 'periodic' else '-'} "
          f"failures={result['failures_per_seed']:.1f} actions={result['actions_per_seed']:.1f} "
          f"cost={result['cost_mean']:.0f} +- {result['cost_std']:.0f}")
    return result


if __name__ == "__main__":
    run("corrective")
    for limit in [150, 170, 190, 210]:
        run("periodic", limit)
    run("predictive")
