"""A failure that is already true must never be counted as prevention."""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import numpy as np

from database.repository import SQLiteRepository
from services.simulation_engine import RepairMode, SimulationEngine
from src import policies
from tests.test_simulation_engine import FEATURES, DummyPredictor


class AlwaysAlert:
    def predict_proba(self, X):
        return np.tile([0.1, 0.9], (len(X), 1))


def all_failed(df, limits):
    return np.ones(len(df), dtype=bool)


class FailureAccountingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "test.db"

    def tearDown(self):
        self.temp.cleanup()

    def engine(self, *, repair_mode=RepairMode.MANUAL):
        return SimulationEngine(
            predictor=DummyPredictor("high"), features=FEATURES, threshold=0.31,
            repository=SQLiteRepository(self.db_path), n_steps=10, seed=1,
            repair_mode=repair_mode,
            failure_detector=lambda df, limits: np.zeros(len(df), dtype=bool),
        )

    def query(self, sql):
        with closing(sqlite3.connect(self.db_path)) as con:
            return con.execute(sql).fetchall()

    def test_alert_at_the_moment_of_failure_is_a_corrective_repair(self):
        engine = self.engine(repair_mode=RepairMode.AUTOMATIC)
        engine.failure_detector = all_failed
        engine.start_new_run()
        result = engine.step()

        self.assertEqual({r["event"] for r in result["readings"]}, {"failure"})
        self.assertEqual({r["status"] for r in result["readings"]}, {"Critical"})
        self.assertEqual(
            self.query("SELECT DISTINCT maintenance_type, trigger_reason FROM maintenance_events"),
            [("corrective", "physical_failure")],
        )

    def test_failure_right_after_switching_to_automatic_is_recorded(self):
        engine = self.engine()
        engine.start_new_run()
        engine.step()
        engine.set_repair_mode(RepairMode.AUTOMATIC)
        engine.failure_detector = all_failed
        engine.step()

        self.assertEqual(
            self.query("SELECT maintenance_type FROM maintenance_events "
                       "WHERE machine_id=1 ORDER BY id"),
            [("preventive",), ("corrective",)],
        )
        self.assertEqual(self.query("SELECT DISTINCT status FROM alerts"), [("resolved",)])

    def test_policy_experiment_counts_failures_the_model_only_detected(self):
        bundle = {"model": AlwaysAlert(), "features": ["Torque [Nm]"], "threshold": 0.31}
        result = policies.run("predictive", n_seeds=2, n_steps=50, model_bundle=bundle)

        self.assertGreater(result["failures_per_seed"], 0)
        self.assertEqual(result["failures_per_seed"] + result["actions_per_seed"], 4 * 50)


if __name__ == "__main__":
    unittest.main()
