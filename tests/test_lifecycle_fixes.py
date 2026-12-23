"""Regression tests for run, alert and maintenance lifecycle bugs."""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import numpy as np

from database.repository import SQLiteRepository
from services.simulation_engine import (
    RepairMode,
    SimulationEngine,
    SimulationError,
    reading_predates_repair,
)
from tests.test_simulation_engine import FEATURES, DummyPredictor


class LifecycleTestCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "test.db"
        self.repo = SQLiteRepository(self.db_path)

    def tearDown(self):
        self.temp.cleanup()

    def engine(self, *, mode="high", repair_mode=RepairMode.MANUAL):
        return SimulationEngine(
            predictor=DummyPredictor(mode), features=FEATURES, threshold=0.31,
            repository=self.repo, n_steps=10, seed=1, repair_mode=repair_mode,
            failure_detector=lambda df, limits: np.zeros(len(df), dtype=bool),
        )

    def query(self, sql):
        with closing(sqlite3.connect(self.db_path)) as con:
            return con.execute(sql).fetchall()

    def test_approving_repair_resolves_only_that_machines_alerts(self):
        engine = self.engine()
        engine.start_new_run()
        engine.step()
        engine.approve_maintenance(1)
        rows = self.query("SELECT machine_id, status FROM alerts ORDER BY machine_id")
        self.assertEqual(rows, [(1, "resolved"), (2, "open"), (3, "open"), (4, "open")])

    def test_automatic_repair_leaves_no_open_alert(self):
        engine = self.engine(repair_mode=RepairMode.AUTOMATIC)
        engine.start_new_run()
        engine.step()
        self.assertEqual(self.query("SELECT DISTINCT status FROM alerts"), [("resolved",)])

    def test_alert_from_new_tool_survives_switch_to_automatic(self):
        engine = self.engine()
        engine.start_new_run()
        engine.step()
        engine.predictor.predict_proba = lambda X: np.tile([0.8, 0.2], (len(X), 1))
        engine.set_repair_mode(RepairMode.AUTOMATIC)
        engine.step()
        self.assertEqual(
            self.query("SELECT step, alert_type, status FROM alerts WHERE machine_id=1 ORDER BY id"),
            [(0, "predictive_maintenance", "resolved"), (1, "risk_warning", "open")],
        )

    def test_repair_is_rejected_after_run_is_closed(self):
        for status in ("stopped", "completed", "error"):
            with self.subTest(status=status):
                engine = self.engine()
                run_id = engine.start_new_run()
                engine.step()
                self.repo.set_run_status(run_id, status)
                with self.assertRaises(SimulationError):
                    engine.approve_maintenance(1)
                self.assertEqual(self.query("SELECT COUNT(*) FROM maintenance_events"), [(0,)])

    def test_reading_is_flagged_as_stale_until_next_step(self):
        engine = self.engine()
        engine.start_new_run()
        engine.step()
        self.assertFalse(reading_predates_repair(engine.snapshot()["machines"][0]))
        engine.approve_maintenance(1)
        self.assertTrue(reading_predates_repair(engine.snapshot()["machines"][0]))
        engine.step()
        self.assertFalse(reading_predates_repair(engine.snapshot()["machines"][0]))

    def test_interrupted_runs_are_closed_and_finished_runs_are_untouched(self):
        finished = self.engine()
        finished_id = finished.start_new_run()
        self.repo.set_run_status(finished_id, "completed")
        orphan_id = self.engine().start_new_run()

        self.assertEqual(SQLiteRepository(self.db_path).close_interrupted_runs(), 1)

        self.assertEqual(self.repo.get_run(finished_id)["status"], "completed")
        orphan = self.repo.get_run(orphan_id)
        self.assertEqual(orphan["status"], "stopped")
        self.assertIsNotNone(orphan["completed_at"])
        self.assertIn("interrupted", orphan["error_message"])


if __name__ == "__main__":
    unittest.main()
