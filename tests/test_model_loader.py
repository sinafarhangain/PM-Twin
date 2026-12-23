from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import joblib
import numpy as np

from services.model_loader import load_model_bundle


class SmallEstimator:
    classes_ = np.asarray([0, 1])
    n_features_in_ = 2
    feature_names_in_ = np.asarray(["a", "b"])
    n_jobs = -1

    def predict_proba(self, X):
        return np.tile([0.8, 0.2], (len(X), 1))


class ModelLoaderTests(unittest.TestCase):
    def test_loads_valid_bundle_and_sets_single_thread_runtime(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "model.joblib"
            model = SmallEstimator()
            joblib.dump({"model": model, "features": ["a", "b"], "threshold": 0.31}, path)
            bundle = load_model_bundle(path)
            self.assertEqual(bundle["features"], ["a", "b"])
            self.assertEqual(bundle["threshold"], 0.31)
            self.assertEqual(bundle["model"].n_jobs, 1)

    def test_rejects_feature_order_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "model.joblib"
            joblib.dump({"model": SmallEstimator(), "features": ["b", "a"], "threshold": 0.31}, path)
            with self.assertRaisesRegex(ValueError, "Feature order"):
                load_model_bundle(path)


if __name__ == "__main__":
    unittest.main()
