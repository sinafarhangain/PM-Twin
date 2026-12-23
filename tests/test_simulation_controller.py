from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

import numpy as np

from database.repository import SQLiteRepository
from services.simulation_controller import (
    ControllerState,
    InvalidStateTransition,
    SimulationController,
)
from services.simulation_engine import SimulationEngine
from tests.test_simulation_engine import FEATURES, DummyPredictor


class ControllerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        repo = SQLiteRepository(Path(self.temp.name) / "controller.db")
        engine = SimulationEngine(
            predictor=DummyPredictor("low"), features=FEATURES, threshold=0.31,
            repository=repo, n_steps=20, seed=1,
            failure_detector=lambda df, limits: np.zeros(len(df), dtype=bool),
        )
        self.controller = SimulationController(engine, interval_seconds=0.1)

    async def asyncTearDown(self):
        if self.controller.snapshot()["controller_state"] in {"running", "paused"}:
            await self.controller.stop()
        self.temp.cleanup()

    async def test_pause_resume_and_completion(self):
        run_id = await self.controller.start_new_run()
        await asyncio.sleep(0.16)
        await self.controller.pause()
        self.assertEqual(self.controller.snapshot()["controller_state"], "paused")
        paused_step = self.controller.snapshot()["step_index"]
        await asyncio.sleep(0.16)
        self.assertEqual(self.controller.snapshot()["step_index"], paused_step)
        await self.controller.resume()
        await self.controller.wait_until_finished(timeout=3.0)
        snapshot = self.controller.snapshot()
        self.assertEqual(snapshot["controller_state"], "completed")
        self.assertEqual(snapshot["step_index"], 20)
        self.assertEqual(self.controller.engine.repository.get_run(run_id)["status"], "completed")

    async def test_second_start_is_rejected_while_running(self):
        await self.controller.start_new_run()
        with self.assertRaises(InvalidStateTransition):
            await self.controller.start_new_run()

    async def test_stop_persists_terminal_status_after_inflight_step(self):
        run_id = await self.controller.start_new_run()
        await asyncio.sleep(0.02)
        await self.controller.stop()
        self.assertEqual(self.controller.snapshot()["controller_state"], "stopped")
        self.assertEqual(self.controller.engine.repository.get_run(run_id)["status"], "stopped")

    async def test_all_stopped_waits_for_operator_repair_then_resumes(self):
        failed_once = {"value": False}

        def fail_first_step(df, limits):
            if not failed_once["value"]:
                failed_once["value"] = True
                return np.ones(len(df), dtype=bool)
            return np.zeros(len(df), dtype=bool)

        repo = self.controller.engine.repository
        engine = SimulationEngine(
            predictor=DummyPredictor("low"), features=FEATURES, threshold=0.31,
            repository=repo, n_steps=5, seed=1,
            failure_detector=fail_first_step,
        )
        self.controller = SimulationController(engine, interval_seconds=0.1)
        run_id = await self.controller.start_new_run()

        for _ in range(100):
            if self.controller.snapshot()["controller_state"] == "paused":
                break
            await asyncio.sleep(0.01)
        self.assertEqual(self.controller.snapshot()["controller_state"], "paused")
        self.assertTrue(engine.all_machines_stopped)

        for machine_id in range(1, 5):
            await self.controller.approve_maintenance(machine_id, operator="test-operator")
        self.assertFalse(engine.all_machines_stopped)
        await self.controller.resume()
        await self.controller.wait_until_finished(timeout=3.0)
        self.assertEqual(self.controller.snapshot()["controller_state"], "completed")
        self.assertEqual(repo.get_run(run_id)["status"], "completed")

    async def test_switch_to_automatic_can_release_all_stopped_pause(self):
        failed_once = {"value": False}

        def fail_first_step(df, limits):
            if not failed_once["value"]:
                failed_once["value"] = True
                return np.ones(len(df), dtype=bool)
            return np.zeros(len(df), dtype=bool)

        repo = self.controller.engine.repository
        engine = SimulationEngine(
            predictor=DummyPredictor("low"), features=FEATURES, threshold=0.31,
            repository=repo, n_steps=4, seed=1,
            failure_detector=fail_first_step,
        )
        self.controller = SimulationController(engine, interval_seconds=0.1)
        await self.controller.start_new_run()
        for _ in range(100):
            if self.controller.snapshot()["controller_state"] == "paused":
                break
            await asyncio.sleep(0.01)
        self.assertTrue(engine.all_machines_stopped)

        await self.controller.set_repair_mode("automatic")
        await self.controller.resume()
        await self.controller.wait_until_finished(timeout=3.0)
        self.assertEqual(self.controller.snapshot()["controller_state"], "completed")
        self.assertFalse(engine.all_machines_stopped)

    async def test_pause_racing_with_last_step_never_hangs(self):
        repo = self.controller.engine.repository
        engine = SimulationEngine(
            predictor=DummyPredictor("low"), features=FEATURES, threshold=0.31,
            repository=repo, n_steps=1, seed=1,
            failure_detector=lambda df, limits: np.zeros(len(df), dtype=bool),
        )
        self.controller = SimulationController(engine, interval_seconds=0.1)
        await self.controller.start_new_run()
        try:
            await asyncio.wait_for(self.controller.pause(), timeout=2.0)
        except InvalidStateTransition:
            # The one-step run may finish before the pause command is accepted.
            self.assertEqual(self.controller.snapshot()["controller_state"], "completed")
        else:
            self.assertEqual(self.controller.snapshot()["controller_state"], "paused")
            await self.controller.resume()
            await self.controller.wait_until_finished(timeout=2.0)
            self.assertEqual(self.controller.snapshot()["controller_state"], "completed")


if __name__ == "__main__":
    unittest.main()
