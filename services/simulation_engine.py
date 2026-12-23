"""Deterministic, step-based simulation engine for four PM-Twin machines.

The physical feature calculations and simulator functions are imported from
``src.simulator`` without changing their mathematical definitions.
"""
from __future__ import annotations

import copy
import threading
import uuid
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Protocol

import numpy as np
import pandas as pd

from database.repository import SQLiteRepository
from src.simulator import TYPES, WEAR_STEP, has_failed, make_loads, sensor_frame


def reading_predates_repair(state: dict[str, Any]) -> bool:
    """True when the stored reading and risk belong to an already replaced tool."""
    reading = state.get("last_reading")
    return bool(reading) and reading["tool_index"] != state["tool_index"]


class Predictor(Protocol):
    def predict_proba(self, X: pd.DataFrame) -> np.ndarray: ...


class RepairMode(str, Enum):
    MANUAL = "manual"
    AUTOMATIC = "automatic"


class MachineStatus(str, Enum):
    ACTIVE = "active"
    STOPPED = "stopped"


class SimulationError(RuntimeError):
    pass


class SimulationComplete(SimulationError):
    pass


class MaintenanceNotPending(SimulationError):
    pass


@dataclass
class MachineState:
    machine_id: int
    machine_type: str
    wear: float = 0.0
    tool_index: int = 0
    status: str = MachineStatus.ACTIVE.value
    pending_maintenance: str | None = None
    last_risk: float = 0.0
    last_alert_level: str = "normal"
    last_reading: dict[str, Any] | None = None


class SimulationEngine:
    """Runs one deterministic simulation and persists each completed step.

    ``predictor`` is injected so the engine can be tested independently of the
    serialized production model. Production construction should pass the model
    loaded from ``models/model.joblib`` and its exact saved feature order.
    """

    def __init__(
        self,
        *,
        predictor: Predictor,
        features: list[str],
        threshold: float,
        repository: SQLiteRepository,
        n_steps: int = 200,
        seed: int = 1,
        repair_mode: RepairMode | str = RepairMode.MANUAL,
        warning_threshold: float = 0.10,
        failure_detector=has_failed,
    ) -> None:
        if not features or len(set(features)) != len(features):
            raise ValueError("features must be a non-empty list with unique names")
        if not np.isfinite(threshold) or not 0.0 <= float(threshold) <= 1.0:
            raise ValueError("threshold must be between 0 and 1")
        if not np.isfinite(warning_threshold) or not 0.0 <= warning_threshold <= 1.0:
            raise ValueError("warning_threshold must be between 0 and 1")
        if int(n_steps) <= 0:
            raise ValueError("n_steps must be positive")

        self.predictor = predictor
        self.features = list(features)
        self.threshold = float(threshold)
        self.repository = repository
        self.n_steps = int(n_steps)
        self.seed = int(seed)
        self.warning_threshold = float(warning_threshold)
        self.failure_detector = failure_detector
        self.repair_mode = RepairMode(repair_mode)
        self.machine_types = [str(x) for x in TYPES.tolist()]
        if len(self.machine_types) != 4:
            raise ValueError("The current PM-Twin engine requires exactly four machines")

        # Four-row inference does not benefit from forest-level parallel workers;
        # setting n_jobs=1 avoids thread-pool overhead without changing predictions.
        if hasattr(self.predictor, "n_jobs"):
            self.predictor.n_jobs = 1

        self._lock = threading.RLock()
        self.run_id: str | None = None
        self.step_index = 0
        self.states: dict[int, MachineState] = {}
        self._loads: tuple[np.ndarray, ...] | None = None
        self._snapshot_cache: dict[str, Any] = {
            "run_id": None, "step_index": 0, "total_steps": self.n_steps,
            "repair_mode": self.repair_mode.value, "threshold": self.threshold,
            "complete": False, "machines": [],
        }

    def start_new_run(self, *, n_steps: int | None = None) -> str:
        """Start a new run, optionally overriding the configured step count."""
        with self._lock:
            requested_steps = self.n_steps if n_steps is None else int(n_steps)
            if requested_steps <= 0:
                raise ValueError("n_steps must be a positive integer")
            if n_steps is not None and float(n_steps) != requested_steps:
                raise ValueError("n_steps must be a positive integer")

            if self.run_id is not None:
                current = self.repository.get_run(self.run_id)
                if current and current["status"] in {"running", "paused"}:
                    raise SimulationError("An unfinished run already exists; stop or resume it first")

            run_id = uuid.uuid4().hex
            new_loads = make_loads(requested_steps, 4, seed=self.seed)
            new_states = {
                machine_id: MachineState(machine_id, machine_type)
                for machine_id, machine_type in enumerate(self.machine_types, start=1)
            }
            # Persist the run before swapping the in-memory runtime. If SQLite
            # rejects creation, the previous engine state remains untouched.
            self.repository.create_run(
                run_id=run_id,
                seed=self.seed,
                total_steps=requested_steps,
                repair_mode=self.repair_mode.value,
                threshold=self.threshold,
                features=self.features,
            )
            self.n_steps = requested_steps
            self._loads = new_loads
            self.step_index = 0
            self.states = new_states
            self.run_id = run_id
            self._publish_snapshot()
            return run_id

    @property
    def is_complete(self) -> bool:
        with self._lock:
            return self.step_index >= self.n_steps

    @property
    def all_machines_stopped(self) -> bool:
        with self._lock:
            return bool(self.states) and all(
                state.status == MachineStatus.STOPPED.value for state in self.states.values()
            )

    @property
    def has_pending_maintenance(self) -> bool:
        with self._lock:
            return any(state.pending_maintenance is not None for state in self.states.values())

    def step(self) -> dict[str, Any]:
        """Calculate and atomically persist exactly one simulation step."""
        with self._lock:
            if self.run_id is None or self._loads is None:
                raise SimulationError("Call start_new_run() before step()")
            if self.is_complete:
                raise SimulationComplete("The simulation has no remaining steps")
            if self.all_machines_stopped and (
                self.repair_mode is RepairMode.MANUAL or not self.has_pending_maintenance
            ):
                raise SimulationError("All machines are stopped; approve a repair or enable automatic repair")

            step = self.step_index
            torque_all, rpm_all, air_all, process_all, limits = self._loads
            next_states = {mid: MachineState(**asdict(state)) for mid, state in self.states.items()}
            readings: list[dict[str, Any]] = []
            alerts: list[dict[str, Any]] = []
            maintenance_events: list[dict[str, Any]] = []

            # A switch from manual to automatic takes effect at this step. Any
            # already-pending action is handled before new sensor acquisition.
            pre_repaired_ids: set[int] = set()
            pre_corrected_ids: set[int] = set()
            if self.repair_mode is RepairMode.AUTOMATIC:
                for state in next_states.values():
                    if state.pending_maintenance:
                        if state.pending_maintenance == "corrective":
                            pre_corrected_ids.add(state.machine_id)
                        maintenance_events.append(self._repair_state(
                            state,
                            maintenance_type=state.pending_maintenance,
                            trigger_reason="repair_mode_changed_to_automatic",
                            repair_mode=RepairMode.AUTOMATIC,
                            operator=None,
                        ))
                        pre_repaired_ids.add(state.machine_id)

            active_ids = [mid for mid, state in next_states.items()
                          if state.status == MachineStatus.ACTIVE.value]

            if active_ids:
                indices = np.asarray([mid - 1 for mid in active_ids], dtype=int)
                wear = np.asarray([next_states[mid].wear for mid in active_ids], dtype=float)
                types = np.asarray([self.machine_types[i] for i in indices])
                frame = sensor_frame(
                    types,
                    torque_all[step, indices],
                    rpm_all[step, indices],
                    air_all[step, indices],
                    process_all[step, indices],
                    wear,
                )
                missing = [name for name in self.features if name not in frame.columns]
                if missing:
                    raise SimulationError(f"Simulator output is missing model features: {missing}")

                probabilities = self._predict(frame[self.features])
                tool_indices = np.asarray([next_states[mid].tool_index for mid in active_ids], dtype=int)
                tool_indices = np.clip(tool_indices, 0, limits.shape[0] - 1)
                physical_failures = np.asarray(
                    self.failure_detector(frame, limits[tool_indices, indices]), dtype=bool
                )
                if physical_failures.shape != (len(active_ids),):
                    raise SimulationError("failure_detector returned an invalid shape")

                for position, machine_id in enumerate(active_ids):
                    state = next_states[machine_id]
                    risk = float(probabilities[position])
                    model_triggered = risk >= self.threshold
                    failed = bool(physical_failures[position])
                    tool_index_before = state.tool_index
                    previous_alert_level = state.last_alert_level

                    # A failure condition that is already true is a failure, even
                    # if the model alerts on the same reading: nothing was
                    # prevented, so it is recorded as a corrective repair.
                    if self.repair_mode is RepairMode.AUTOMATIC:
                        # One corrective record per machine and step is allowed.
                        new_failure = failed and machine_id not in pre_corrected_ids
                        if new_failure:
                            status, event = self._risk_status(risk), "failure"
                            maintenance_events.append(self._repair_state(
                                state, "corrective", "physical_failure", RepairMode.AUTOMATIC, None
                            ))
                            alerts.append(self._alert(
                                machine_id, "machine_failure", "critical", risk,
                                "خرابی فیزیکی تشخیص داده شد و تعمیر اصلاحی خودکار اجرا شد.",
                            ))
                        elif machine_id in pre_repaired_ids:
                            # Avoid a duplicate same-step repair after a pending
                            # manual action was converted to automatic mode.
                            status, event = self._risk_status(risk), "maintenance"
                            state.wear += float(WEAR_STEP[state.machine_type])
                        elif model_triggered:
                            status, event = "Critical", "maintenance"
                            maintenance_events.append(self._repair_state(
                                state, "preventive", "risk_threshold", RepairMode.AUTOMATIC, None
                            ))
                            if previous_alert_level != "critical":
                                alerts.append(self._alert(
                                    machine_id, "predictive_maintenance", "critical", risk,
                                    "تعمیر پیشگیرانه به‌صورت خودکار اجرا شد.",
                                ))
                        else:
                            status = self._risk_status(risk)
                            event = ""
                            state.wear += float(WEAR_STEP[state.machine_type])
                    else:
                        if failed:
                            status, event = "Failed", "failure"
                            state.status = MachineStatus.STOPPED.value
                            state.pending_maintenance = "corrective"
                            alerts.append(self._alert(
                                machine_id, "machine_failure", "critical", risk,
                                "خرابی فیزیکی تشخیص داده شد؛ دستگاه متوقف و منتظر تعمیر است.",
                            ))
                        elif model_triggered:
                            status = "Critical"
                            event = "maintenance_pending" if state.pending_maintenance != "preventive" else ""
                            if state.pending_maintenance is None:
                                state.pending_maintenance = "preventive"
                                alerts.append(self._alert(
                                    machine_id, "predictive_maintenance", "critical", risk,
                                    "ریسک از آستانه عبور کرده؛ تعمیر پیشگیرانه نیازمند تأیید اپراتور است.",
                                ))
                            state.wear += float(WEAR_STEP[state.machine_type])
                        else:
                            status = self._risk_status(risk)
                            event = ""
                            state.wear += float(WEAR_STEP[state.machine_type])

                    alert_level = self._alert_level(risk, failed, model_triggered)
                    if alert_level == "warning" and previous_alert_level != "warning":
                        alerts.append(self._alert(
                            machine_id, "risk_warning", "warning", risk,
                            "ریسک دستگاه وارد محدوده نیازمند بررسی شده است.",
                        ))
                    state.last_alert_level = alert_level
                    state.last_risk = risk

                    reading = self._reading_dict(
                        frame.iloc[position], machine_id=machine_id, risk=risk,
                        status=status, event=event, tool_index=tool_index_before,
                    )
                    state.last_reading = reading
                    readings.append(reading)

            # If every machine was already stopped, still persist the global step
            # state only when there is pending work to close; normally the controller
            # marks the run complete immediately after the prior committed step.
            state_rows = [self._state_dict(s) for s in next_states.values()]
            self.repository.save_step(
                run_id=self.run_id,
                step=step,
                readings=readings,
                states=state_rows,
                alerts=alerts,
                maintenance_events=maintenance_events,
            )
            self.states = next_states
            self.step_index += 1
            self._publish_snapshot()
            return {
                "run_id": self.run_id,
                "step": step,
                "readings": readings,
                "states": self.snapshot()["machines"],
                "alerts": alerts,
                "maintenance_events": maintenance_events,
                "complete": self.is_complete,
            }

    def set_repair_mode(self, mode: RepairMode | str) -> None:
        new_mode = RepairMode(mode)
        with self._lock:
            if self.run_id is None:
                self.repair_mode = new_mode
                self._publish_snapshot()
                return
            if new_mode is self.repair_mode:
                return
            # Policy changes on an active/paused run are audited and take effect
            # at the next not-yet-started step. On a terminal run, the selection
            # becomes the default for the next run rather than mutating history.
            run = self.repository.get_run(self.run_id)
            if run and run["status"] in {"running", "paused"}:
                self.repository.record_setting(
                    self.run_id, self.step_index, "repair_mode", new_mode.value
                )
            self.repair_mode = new_mode
            self._publish_snapshot()

    def approve_maintenance(self, machine_id: int, *, operator: str | None = None) -> dict[str, Any]:
        with self._lock:
            if self.run_id is None:
                raise SimulationError("No active simulation run")
            if machine_id not in self.states:
                raise ValueError(f"Unknown machine id: {machine_id}")
            run = self.repository.get_run(self.run_id)
            if not run or run["status"] not in {"running", "paused"}:
                raise SimulationError("The run is closed; its history can no longer change")
            state = self.states[machine_id]
            if state.pending_maintenance is None:
                raise MaintenanceNotPending(f"Machine {machine_id} has no pending maintenance")

            next_state = MachineState(**asdict(state))
            event = self._repair_state(
                next_state,
                next_state.pending_maintenance,
                "operator_approved",
                RepairMode.MANUAL,
                operator,
            )
            effective_step = max(0, self.step_index - 1)
            self.repository.record_manual_maintenance(
                run_id=self.run_id,
                step=effective_step,
                event=event,
                state=self._state_dict(next_state),
            )
            self.states[machine_id] = next_state
            self._publish_snapshot()
            return {"event": event, "machine": self._state_dict(next_state)}

    def snapshot(self) -> dict[str, Any]:
        # Atomic pointer replacement in _publish_snapshot keeps UI polling
        # non-blocking while the worker thread computes/persists a step.
        return copy.deepcopy(self._snapshot_cache)

    def _publish_snapshot(self) -> None:
        self._snapshot_cache = {
            "run_id": self.run_id,
            "step_index": self.step_index,
            "total_steps": self.n_steps,
            "repair_mode": self.repair_mode.value,
            "threshold": self.threshold,
            "complete": self.step_index >= self.n_steps,
            "machines": [self._state_dict(s) for s in self.states.values()],
        }

    def _predict(self, frame: pd.DataFrame) -> np.ndarray:
        probabilities = np.asarray(self.predictor.predict_proba(frame), dtype=float)
        if probabilities.ndim != 2 or probabilities.shape[0] != len(frame):
            raise SimulationError("predict_proba returned an invalid array shape")

        classes = getattr(self.predictor, "classes_", None)
        if classes is not None:
            classes_list = list(classes)
            if 1 not in classes_list:
                raise SimulationError("The model does not expose positive class 1")
            positive_index = classes_list.index(1)
        else:
            if probabilities.shape[1] != 2:
                raise SimulationError("Binary classifier must return exactly two probability columns")
            positive_index = 1

        if positive_index >= probabilities.shape[1]:
            raise SimulationError("Positive-class probability column is missing")
        result = probabilities[:, positive_index]
        if not np.isfinite(result).all() or ((result < 0) | (result > 1)).any():
            raise SimulationError("Model returned invalid probabilities")
        return result

    def _repair_state(
        self,
        state: MachineState,
        maintenance_type: str,
        trigger_reason: str,
        repair_mode: RepairMode,
        operator: str | None,
    ) -> dict[str, Any]:
        event = {
            "machine_id": state.machine_id,
            "maintenance_type": maintenance_type,
            "trigger_reason": trigger_reason,
            "repair_mode": repair_mode.value,
            "wear_before": float(state.wear),
            "tool_index_before": int(state.tool_index),
            "operator": operator,
        }
        state.wear = 0.0
        state.tool_index += 1
        state.status = MachineStatus.ACTIVE.value
        state.pending_maintenance = None
        state.last_alert_level = "normal"
        return event

    def _reading_dict(
        self, row: pd.Series, *, machine_id: int, risk: float,
        status: str, event: str, tool_index: int,
    ) -> dict[str, Any]:
        return {
            "machine_id": int(machine_id),
            "machine_type": str(row["Type"]),
            "torque": float(row["Torque [Nm]"]),
            "rpm": float(row["Rotational speed [rpm]"]),
            "air_temp": float(row["Air temperature [K]"]),
            "process_temp": float(row["Process temperature [K]"]),
            "wear": float(row["Tool wear [min]"]),
            "power_w": float(row["power_W"]),
            "temp_diff_k": float(row["temp_diff_K"]),
            "strain": float(row["strain"]),
            "type_code": int(row["type_code"]),
            "risk": float(risk),
            "status": status,
            "event": event,
            "data_fresh": True,
            "tool_index": int(tool_index),
        }

    def _risk_status(self, risk: float) -> str:
        if risk >= self.threshold:
            return "Critical"
        if risk >= self.warning_threshold:
            return "Warning"
        return "Normal"

    def _alert_level(self, risk: float, failed: bool, triggered: bool) -> str:
        if failed or triggered:
            return "critical"
        if risk >= self.warning_threshold:
            return "warning"
        return "normal"

    @staticmethod
    def _alert(
        machine_id: int, alert_type: str, severity: str, risk: float, message: str
    ) -> dict[str, Any]:
        return {
            "machine_id": int(machine_id), "alert_type": alert_type,
            "severity": severity, "risk": float(risk), "message": message,
        }

    @staticmethod
    def _state_dict(state: MachineState) -> dict[str, Any]:
        return asdict(state)
