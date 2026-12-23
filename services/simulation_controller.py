"""Async orchestration for a single shared PM-Twin simulation engine."""
from __future__ import annotations

import asyncio
from enum import Enum
from typing import Any

from services.simulation_engine import RepairMode, SimulationEngine, SimulationError


class ControllerState(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    STOPPED = "stopped"
    ERROR = "error"


class InvalidStateTransition(SimulationError):
    pass


class SimulationController:
    """One controller instance must be shared by all browser tabs in the app.

    The engine step runs in a worker thread so synchronous model inference and
    SQLite writes do not block NiceGUI's event loop. Engine-level locking
    serializes step execution with maintenance approvals and policy changes.
    """

    def __init__(self, engine: SimulationEngine, *, interval_seconds: float = 1.0) -> None:
        self.engine = engine
        self._interval_seconds = self._validate_interval(interval_seconds)
        self._state = ControllerState.IDLE
        self._task: asyncio.Task | None = None
        self._command_lock = asyncio.Lock()
        self._wake_event = asyncio.Event()
        self._paused_event = asyncio.Event()
        self._last_error: str | None = None

    @staticmethod
    def _validate_interval(value: float) -> float:
        value = float(value)
        if not 0.1 <= value <= 60.0:
            raise ValueError("interval_seconds must be between 0.1 and 60 seconds")
        return value

    async def start_new_run(self, *, total_steps: int | None = None) -> str:
        async with self._command_lock:
            if self._task is not None and not self._task.done():
                raise InvalidStateTransition("A simulation task is already active")
            if total_steps is None:
                run_id = await asyncio.to_thread(self.engine.start_new_run)
            else:
                run_id = await asyncio.to_thread(
                    self.engine.start_new_run, n_steps=total_steps
                )
            self._last_error = None
            self._state = ControllerState.RUNNING
            self._wake_event.clear()
            self._task = asyncio.create_task(self._run_loop(), name=f"pm-twin-{run_id}")
            return run_id

    async def pause(self) -> None:
        async with self._command_lock:
            if self._state is not ControllerState.RUNNING:
                raise InvalidStateTransition("Only a running simulation can be paused")
            self._state = ControllerState.PAUSED
            self._wake_event.set()
            # Wait until any in-flight step has committed and the loop has
            # reached its paused boundary before persisting the run status.
            task = self._task
            if task is not None and not task.done():
                pause_waiter = asyncio.create_task(self._paused_event.wait())
                done, _ = await asyncio.wait(
                    {pause_waiter, task}, return_when=asyncio.FIRST_COMPLETED
                )
                if pause_waiter not in done:
                    pause_waiter.cancel()
                    try:
                        await pause_waiter
                    except asyncio.CancelledError:
                        pass
            run_id = self.engine.run_id
            if self._state is ControllerState.PAUSED and run_id:
                await asyncio.to_thread(self.engine.repository.set_run_status, run_id, "paused")

    async def resume(self) -> None:
        async with self._command_lock:
            if self._state is not ControllerState.PAUSED:
                raise InvalidStateTransition("Only a paused simulation can be resumed")
            if self.engine.all_machines_stopped and (
                self.engine.repair_mode is RepairMode.MANUAL or not self.engine.has_pending_maintenance
            ):
                raise InvalidStateTransition("Approve maintenance or switch to automatic repair before resuming")
            self._state = ControllerState.RUNNING
            self._paused_event.clear()
            run_id = self.engine.run_id
            if run_id:
                await asyncio.to_thread(self.engine.repository.set_run_status, run_id, "running")
            self._wake_event.set()

    async def stop(self) -> None:
        async with self._command_lock:
            if self._state not in {ControllerState.RUNNING, ControllerState.PAUSED}:
                raise InvalidStateTransition("There is no running or paused simulation to stop")
            self._state = ControllerState.STOPPED
            self._wake_event.set()
            task = self._task
            run_id = self.engine.run_id
        if task is not None and task is not asyncio.current_task():
            await task
        if run_id:
            # Persist after the in-flight worker step has finished, so it cannot
            # overwrite the terminal status with "running".
            await asyncio.to_thread(self.engine.repository.set_run_status, run_id, "stopped")

    async def set_interval(self, interval_seconds: float) -> None:
        value = self._validate_interval(interval_seconds)
        async with self._command_lock:
            self._interval_seconds = value
            self._wake_event.set()

    async def set_repair_mode(self, mode: RepairMode | str) -> None:
        # Engine locking guarantees that a mode change made during a step is
        # serialized and becomes effective for the next not-yet-started step.
        await asyncio.to_thread(self.engine.set_repair_mode, mode)

    async def approve_maintenance(self, machine_id: int, *, operator: str | None = None) -> dict[str, Any]:
        return await asyncio.to_thread(
            self.engine.approve_maintenance, machine_id, operator=operator
        )

    def snapshot(self) -> dict[str, Any]:
        result = self.engine.snapshot()
        result.update({
            "controller_state": self._state.value,
            "interval_seconds": self._interval_seconds,
            "last_error": self._last_error,
        })
        return result

    async def wait_until_finished(self, timeout: float | None = None) -> None:
        task = self._task
        if task is None:
            return
        if timeout is None:
            await task
        else:
            await asyncio.wait_for(asyncio.shield(task), timeout=timeout)

    async def _run_loop(self) -> None:
        loop = asyncio.get_running_loop()
        try:
            while True:
                if self._state in {ControllerState.STOPPED, ControllerState.ERROR,
                                   ControllerState.COMPLETED}:
                    return
                if self._state is ControllerState.PAUSED:
                    self._wake_event.clear()
                    if self._state is not ControllerState.PAUSED:
                        continue
                    self._paused_event.set()
                    await self._wake_event.wait()
                    self._paused_event.clear()
                    continue

                started = loop.time()
                await asyncio.to_thread(self.engine.step)

                if self._state is ControllerState.STOPPED:
                    return
                if self.engine.is_complete:
                    self._state = ControllerState.COMPLETED
                    if self.engine.run_id:
                        await asyncio.to_thread(
                            self.engine.repository.set_run_status,
                            self.engine.run_id, "completed"
                        )
                    return

                if self.engine.all_machines_stopped:
                    # Wait for an operator repair instead of spinning or marking
                    # the whole simulation complete while steps remain.
                    self._state = ControllerState.PAUSED
                    if self.engine.run_id:
                        await asyncio.to_thread(
                            self.engine.repository.set_run_status,
                            self.engine.run_id, "paused"
                        )
                    continue

                elapsed = loop.time() - started
                delay = max(0.0, self._interval_seconds - elapsed)
                self._wake_event.clear()
                if self._state is not ControllerState.RUNNING:
                    continue
                try:
                    await asyncio.wait_for(self._wake_event.wait(), timeout=delay)
                except asyncio.TimeoutError:
                    pass
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self._last_error = f"{type(exc).__name__}: {exc}"
            self._state = ControllerState.ERROR
            if self.engine.run_id:
                try:
                    await asyncio.to_thread(
                        self.engine.repository.set_run_status,
                        self.engine.run_id, "error", self._last_error
                    )
                except Exception:
                    # Preserve the original engine/controller error for diagnostics.
                    pass
