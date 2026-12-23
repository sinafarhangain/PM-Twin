from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd

from database.repository import SQLiteRepository
from services.simulation_engine import (
    MaintenanceNotPending,
    RepairMode,
    SimulationEngine,
)
from src.simulator import TYPES, WEAR_STEP, has_failed, make_loads, sensor_frame

FEATURES = [
    "type_code", "Air temperature [K]", "Process temperature [K]",
    "Rotational speed [rpm]", "Torque [Nm]", "Tool wear [min]",
    "power_W", "temp_diff_K", "strain",
]


class DummyPredictor:
    classes_ = np.asarray([0, 1])
    n_jobs = None

    def __init__(self, mode="rising"):
        self.mode = mode
        self.calls = 0

    def predict_proba(self, X):
        self.calls += 1
        if self.mode == "high":
            p = np.full(len(X), 0.90)
        elif self.mode == "low":
            p = np.full(len(X), 0.01)
        else:
            wear = X["Tool wear [min]"].to_numpy(dtype=float)
            torque = X["Torque [Nm]"].to_numpy(dtype=float)
            z = (wear - 100.0) / 35.0 + (torque - 40.0) / 100.0
            p = 1.0 / (1.0 + np.exp(-z))
        return np.column_stack([1.0 - p, p])


class EngineTestCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "test.db"
        self.repo = SQLiteRepository(self.db_path)

    def tearDown(self):
        self.temp.cleanup()

    def engine(self, *, mode="low", repair_mode=RepairMode.MANUAL,
               n_steps=10, failure_detector=lambda df, limits: np.zeros(len(df), dtype=bool)):
        return SimulationEngine(
            predictor=DummyPredictor(mode), features=FEATURES, threshold=0.31,
            repository=self.repo, n_steps=n_steps, seed=1,
            repair_mode=repair_mode, failure_detector=failure_detector,
        )

    def test_automatic_mode_matches_reference_policy_for_sensor_risk_status_and_events(self):
        n_steps = 100
        predictor = DummyPredictor("rising")
        engine = SimulationEngine(
            predictor=predictor, features=FEATURES, threshold=0.31,
            repository=self.repo, n_steps=n_steps, seed=1,
            repair_mode=RepairMode.AUTOMATIC,
        )
        run_id = engine.start_new_run()

        torque, rpm, air, process, limits = make_loads(n_steps, 4, seed=1)
        wear = np.zeros(4)
        tool = np.zeros(4, dtype=int)
        wear_step = pd.Series(TYPES).map(WEAR_STEP).to_numpy()
        expected = []
        reference_predictor = DummyPredictor("rising")

        for i in range(n_steps):
            frame = sensor_frame(TYPES, torque[i], rpm[i], air[i], process[i], wear)
            risk = reference_predictor.predict_proba(frame[FEATURES])[:, 1]
            failed = has_failed(frame, limits[tool, np.arange(4)])
            act = (risk >= 0.31) & ~failed
            status = np.select([risk >= 0.31, risk >= 0.1], ["Critical", "Warning"], "Normal")
            event = np.select([act, failed], ["maintenance", "failure"], "")
            for j in range(4):
                expected.append((i, j + 1, float(risk[j]), str(status[j]), str(event[j]), float(wear[j])))
            replaced = act | failed
            wear = np.where(replaced, 0, wear + wear_step)
            tool += replaced

        actual = []
        for _ in range(n_steps):
            result = engine.step()
            for row in result["readings"]:
                actual.append((result["step"], row["machine_id"], row["risk"],
                               row["status"], row["event"], row["wear"]))

        self.assertEqual(len(actual), len(expected))
        for got, want in zip(actual, expected):
            self.assertEqual(got[:2], want[:2])
            self.assertAlmostEqual(got[2], want[2], places=12)
            self.assertEqual(got[3:5], want[3:5])
            self.assertAlmostEqual(got[5], want[5], places=12)
        self.assertEqual(engine.step_index, n_steps)
        self.assertEqual(self.repo.get_run(run_id)["status"], "running")

    def test_model_is_called_once_per_step_for_four_active_machines(self):
        predictor = DummyPredictor("low")
        engine = SimulationEngine(
            predictor=predictor, features=FEATURES, threshold=0.31,
            repository=self.repo, n_steps=3, seed=1,
            failure_detector=lambda df, limits: np.zeros(len(df), dtype=bool),
        )
        engine.start_new_run()
        engine.step()
        self.assertEqual(predictor.calls, 1)
        engine.step()
        self.assertEqual(predictor.calls, 2)

    def test_manual_preventive_repair_waits_for_operator_and_resets_wear(self):
        engine = self.engine(mode="high", repair_mode=RepairMode.MANUAL, n_steps=3)
        engine.start_new_run()
        result = engine.step()
        machine = result["states"][0]
        self.assertEqual(machine["pending_maintenance"], "preventive")
        self.assertGreater(machine["wear"], 0)
        self.assertEqual(machine["tool_index"], 0)

        approved = engine.approve_maintenance(1, operator="test-operator")
        self.assertEqual(approved["machine"]["wear"], 0.0)
        self.assertEqual(approved["machine"]["tool_index"], 1)
        self.assertIsNone(approved["machine"]["pending_maintenance"])
        with self.assertRaises(MaintenanceNotPending):
            engine.approve_maintenance(1)

    def test_manual_physical_failure_stops_machine_until_approved(self):
        engine = self.engine(
            mode="low", repair_mode=RepairMode.MANUAL, n_steps=3,
            failure_detector=lambda df, limits: np.ones(len(df), dtype=bool),
        )
        engine.start_new_run()
        result = engine.step()
        machine = result["states"][0]
        self.assertEqual(machine["status"], "stopped")
        self.assertEqual(machine["pending_maintenance"], "corrective")
        approved = engine.approve_maintenance(1)
        self.assertEqual(approved["machine"]["status"], "active")
        self.assertEqual(approved["machine"]["wear"], 0.0)

    def test_automatic_physical_failure_is_logged_and_repaired(self):
        engine = self.engine(
            mode="low", repair_mode=RepairMode.AUTOMATIC, n_steps=2,
            failure_detector=lambda df, limits: np.ones(len(df), dtype=bool),
        )
        engine.start_new_run()
        result = engine.step()
        machine = result["states"][0]
        self.assertEqual(machine["status"], "active")
        self.assertEqual(machine["wear"], 0.0)
        self.assertEqual(machine["tool_index"], 1)
        self.assertEqual(result["maintenance_events"][0]["maintenance_type"], "corrective")

    def test_switching_manual_pending_action_to_automatic_does_not_duplicate_repair(self):
        engine = self.engine(mode="high", repair_mode=RepairMode.MANUAL, n_steps=3)
        engine.start_new_run()
        engine.step()
        engine.set_repair_mode(RepairMode.AUTOMATIC)
        result = engine.step()
        preventive = [e for e in result["maintenance_events"] if e["maintenance_type"] == "preventive"]
        self.assertEqual(len(preventive), 4)
        self.assertEqual(len({e["machine_id"] for e in preventive}), 4)
        self.assertEqual(result["states"][0]["pending_maintenance"], None)

    def test_legacy_tables_are_preserved_and_new_data_is_separate(self):
        # Seed the original database shape before repository initialization.
        with closing(sqlite3.connect(self.db_path)) as con:
            con.execute("CREATE TABLE readings (step INTEGER, machine INTEGER)")
            con.execute("INSERT INTO readings VALUES (7, 2)")
            con.execute("CREATE TABLE maintenance (time TEXT, machine INTEGER, wear INTEGER)")
            con.execute("INSERT INTO maintenance VALUES ('legacy', 2, 33)")
            con.commit()
        repo = SQLiteRepository(self.db_path)
        engine = SimulationEngine(
            predictor=DummyPredictor("low"), features=FEATURES, threshold=0.31,
            repository=repo, n_steps=1, seed=1,
            failure_detector=lambda df, limits: np.zeros(len(df), dtype=bool),
        )
        engine.start_new_run()
        engine.step()
        with closing(sqlite3.connect(self.db_path)) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM readings").fetchone()[0], 1)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM maintenance").fetchone()[0], 1)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM simulation_readings").fetchone()[0], 4)
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_duplicate_step_rolls_back_without_advancing_run(self):
        engine = self.engine(mode="low", n_steps=2)
        engine.start_new_run()
        result = engine.step()
        states = [engine._state_dict(s) for s in engine.states.values()]
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.save_step(
                run_id=result["run_id"], step=0,
                readings=result["readings"], states=states, alerts=[], maintenance_events=[],
            )
        self.assertEqual(self.repo.get_run(result["run_id"])["current_step"], 1)
        self.assertEqual(self.repo.counts()["simulation_readings"], 4)

    def test_repair_mode_change_is_audited_for_next_step(self):
        engine = self.engine(mode="low", repair_mode=RepairMode.MANUAL, n_steps=3)
        run_id = engine.start_new_run()
        engine.step()
        engine.set_repair_mode(RepairMode.AUTOMATIC)
        run = self.repo.get_run(run_id)
        self.assertEqual(run["repair_mode"], "automatic")
        with closing(sqlite3.connect(self.db_path)) as con:
            setting = con.execute(
                "SELECT effective_step, setting_value FROM simulation_settings "
                "WHERE run_id=? AND setting_key='repair_mode' ORDER BY id DESC LIMIT 1",
                (run_id,),
            ).fetchone()
        self.assertEqual(setting, (1, "automatic"))


if __name__ == "__main__":
    unittest.main()
