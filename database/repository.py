"""SQLite persistence for the PM-Twin simulation runtime.

This repository creates only new, namespaced tables. It never replaces or
rewrites the legacy ``readings`` and ``maintenance`` tables.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class SQLiteRepository:
    def __init__(self, database_path: str | Path, *, timeout: float = 30.0) -> None:
        self.database_path = Path(database_path).expanduser().resolve()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.timeout = float(timeout)
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.database_path, timeout=self.timeout, isolation_level=None)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        con.execute(f"PRAGMA busy_timeout = {int(self.timeout * 1000)}")
        return con

    @contextmanager
    def _connection(self):
        con = self._connect()
        try:
            yield con
        finally:
            con.close()

    def initialize(self) -> None:
        with self._connection() as con:
            # WAL is persistent for file-backed databases and allows readers while
            # a short write transaction is in progress.
            con.execute("PRAGMA journal_mode = WAL")
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS pm_schema_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS simulation_runs (
                    run_id TEXT PRIMARY KEY,
                    started_at TEXT NOT NULL,
                    completed_at TEXT,
                    status TEXT NOT NULL CHECK(status IN
                        ('ready','running','paused','completed','stopped','error')),
                    seed INTEGER NOT NULL,
                    total_steps INTEGER NOT NULL CHECK(total_steps > 0),
                    current_step INTEGER NOT NULL DEFAULT 0 CHECK(current_step >= 0),
                    repair_mode TEXT NOT NULL CHECK(repair_mode IN ('manual','automatic')),
                    threshold REAL NOT NULL CHECK(threshold >= 0 AND threshold <= 1),
                    features_json TEXT NOT NULL,
                    error_message TEXT
                );

                CREATE TABLE IF NOT EXISTS simulation_readings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL REFERENCES simulation_runs(run_id) ON DELETE CASCADE,
                    step INTEGER NOT NULL CHECK(step >= 0),
                    machine_id INTEGER NOT NULL CHECK(machine_id BETWEEN 1 AND 4),
                    machine_type TEXT NOT NULL,
                    torque REAL,
                    rpm REAL,
                    air_temp REAL,
                    process_temp REAL,
                    wear REAL,
                    power_w REAL,
                    temp_diff_k REAL,
                    strain REAL,
                    type_code INTEGER,
                    risk REAL CHECK(risk IS NULL OR (risk >= 0 AND risk <= 1)),
                    status TEXT NOT NULL,
                    event TEXT NOT NULL DEFAULT '',
                    data_fresh INTEGER NOT NULL DEFAULT 1 CHECK(data_fresh IN (0,1)),
                    tool_index INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    UNIQUE(run_id, step, machine_id)
                );

                CREATE TABLE IF NOT EXISTS machine_states (
                    run_id TEXT NOT NULL REFERENCES simulation_runs(run_id) ON DELETE CASCADE,
                    machine_id INTEGER NOT NULL CHECK(machine_id BETWEEN 1 AND 4),
                    machine_type TEXT NOT NULL,
                    wear REAL NOT NULL,
                    tool_index INTEGER NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('active','stopped')),
                    pending_maintenance TEXT CHECK(pending_maintenance IS NULL OR
                        pending_maintenance IN ('preventive','corrective')),
                    last_risk REAL NOT NULL CHECK(last_risk >= 0 AND last_risk <= 1),
                    last_alert_level TEXT NOT NULL DEFAULT 'normal' CHECK(last_alert_level IN ('normal','warning','critical')),
                    last_reading_json TEXT,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(run_id, machine_id)
                );

                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL REFERENCES simulation_runs(run_id) ON DELETE CASCADE,
                    step INTEGER NOT NULL,
                    machine_id INTEGER NOT NULL CHECK(machine_id BETWEEN 1 AND 4),
                    alert_type TEXT NOT NULL,
                    severity TEXT NOT NULL CHECK(severity IN ('info','warning','critical')),
                    risk REAL,
                    message TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','acknowledged','resolved')),
                    created_at TEXT NOT NULL,
                    acknowledged_at TEXT,
                    UNIQUE(run_id, step, machine_id, alert_type)
                );

                CREATE TABLE IF NOT EXISTS maintenance_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL REFERENCES simulation_runs(run_id) ON DELETE CASCADE,
                    step INTEGER NOT NULL,
                    machine_id INTEGER NOT NULL CHECK(machine_id BETWEEN 1 AND 4),
                    maintenance_type TEXT NOT NULL CHECK(maintenance_type IN ('preventive','corrective')),
                    trigger_reason TEXT NOT NULL,
                    repair_mode TEXT NOT NULL CHECK(repair_mode IN ('manual','automatic')),
                    wear_before REAL NOT NULL,
                    tool_index_before INTEGER NOT NULL,
                    operator TEXT,
                    created_at TEXT NOT NULL,
                    UNIQUE(run_id, step, machine_id, maintenance_type)
                );

                CREATE TABLE IF NOT EXISTS simulation_settings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL REFERENCES simulation_runs(run_id) ON DELETE CASCADE,
                    effective_step INTEGER NOT NULL,
                    setting_key TEXT NOT NULL,
                    setting_value TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_pm_readings_run_step
                    ON simulation_readings(run_id, step);
                CREATE INDEX IF NOT EXISTS idx_pm_readings_machine_step
                    ON simulation_readings(run_id, machine_id, step);
                CREATE INDEX IF NOT EXISTS idx_pm_alerts_open
                    ON alerts(run_id, status, severity);
                CREATE INDEX IF NOT EXISTS idx_pm_maintenance_machine
                    ON maintenance_events(run_id, machine_id, step);
                CREATE INDEX IF NOT EXISTS idx_pm_runs_status
                    ON simulation_runs(status, started_at);
                """
            )
            con.execute(
                "INSERT INTO pm_schema_meta(key, value) VALUES('schema_version', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (str(SCHEMA_VERSION),),
            )

    @staticmethod
    def _begin(con: sqlite3.Connection) -> None:
        con.execute("BEGIN IMMEDIATE")

    def create_run(
        self,
        *,
        run_id: str,
        seed: int,
        total_steps: int,
        repair_mode: str,
        threshold: float,
        features: list[str],
    ) -> None:
        now = utc_now()
        with self._connection() as con:
            self._begin(con)
            try:
                con.execute(
                    """INSERT INTO simulation_runs
                    (run_id, started_at, status, seed, total_steps, current_step,
                     repair_mode, threshold, features_json)
                    VALUES (?, ?, 'running', ?, ?, 0, ?, ?, ?)""",
                    (run_id, now, int(seed), int(total_steps), repair_mode,
                     float(threshold), json.dumps(features, ensure_ascii=False)),
                )
                con.execute(
                    """INSERT INTO simulation_settings
                    (run_id, effective_step, setting_key, setting_value, created_at)
                    VALUES (?, 0, 'repair_mode', ?, ?)""",
                    (run_id, repair_mode, now),
                )
                con.commit()
            except Exception:
                con.rollback()
                raise

    def save_step(
        self,
        *,
        run_id: str,
        step: int,
        readings: list[dict[str, Any]],
        states: list[dict[str, Any]],
        alerts: list[dict[str, Any]],
        maintenance_events: list[dict[str, Any]],
    ) -> None:
        now = utc_now()
        with self._connection() as con:
            self._begin(con)
            try:
                for row in readings:
                    con.execute(
                        """INSERT INTO simulation_readings
                        (run_id, step, machine_id, machine_type, torque, rpm, air_temp,
                         process_temp, wear, power_w, temp_diff_k, strain, type_code,
                         risk, status, event, data_fresh, tool_index, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (run_id, step, row["machine_id"], row["machine_type"],
                         row.get("torque"), row.get("rpm"), row.get("air_temp"),
                         row.get("process_temp"), row.get("wear"), row.get("power_w"),
                         row.get("temp_diff_k"), row.get("strain"), row.get("type_code"),
                         row.get("risk"), row["status"], row.get("event", ""),
                         int(row.get("data_fresh", True)), row.get("tool_index", 0), now),
                    )

                for state in states:
                    last_reading = state.get("last_reading")
                    con.execute(
                        """INSERT INTO machine_states
                        (run_id, machine_id, machine_type, wear, tool_index, status,
                         pending_maintenance, last_risk, last_alert_level, last_reading_json, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(run_id, machine_id) DO UPDATE SET
                            machine_type=excluded.machine_type,
                            wear=excluded.wear,
                            tool_index=excluded.tool_index,
                            status=excluded.status,
                            pending_maintenance=excluded.pending_maintenance,
                            last_risk=excluded.last_risk,
                            last_alert_level=excluded.last_alert_level,
                            last_reading_json=excluded.last_reading_json,
                            updated_at=excluded.updated_at""",
                        (run_id, state["machine_id"], state["machine_type"],
                         state["wear"], state["tool_index"], state["status"],
                         state.get("pending_maintenance"), state["last_risk"],
                         state.get("last_alert_level", "normal"),
                         json.dumps(last_reading, ensure_ascii=False, allow_nan=False)
                         if last_reading is not None else None, now),
                    )

                # A repair made before this step's sensor reading closes only the
                # older alerts; alerts raised for the new tool must stay open.
                repaired_before_reading = {
                    event["machine_id"] for event in maintenance_events
                    if event["trigger_reason"] == "repair_mode_changed_to_automatic"
                }
                for machine_id in repaired_before_reading:
                    self._resolve_alerts(con, run_id, machine_id)

                for alert in alerts:
                    con.execute(
                        """INSERT INTO alerts
                        (run_id, step, machine_id, alert_type, severity, risk,
                         message, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                        (run_id, step, alert["machine_id"], alert["alert_type"],
                         alert["severity"], alert.get("risk"), alert["message"], now),
                    )

                for event in maintenance_events:
                    con.execute(
                        """INSERT INTO maintenance_events
                        (run_id, step, machine_id, maintenance_type, trigger_reason,
                         repair_mode, wear_before, tool_index_before, operator, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (run_id, step, event["machine_id"], event["maintenance_type"],
                         event["trigger_reason"], event["repair_mode"], event["wear_before"],
                         event["tool_index_before"], event.get("operator"), now),
                    )
                    if event["trigger_reason"] != "repair_mode_changed_to_automatic":
                        self._resolve_alerts(con, run_id, event["machine_id"])

                cur = con.execute(
                    "UPDATE simulation_runs SET current_step=?, status='running' WHERE run_id=?",
                    (step + 1, run_id),
                )
                if cur.rowcount != 1:
                    raise RuntimeError(f"Unknown simulation run: {run_id}")
                con.commit()
            except Exception:
                con.rollback()
                raise

    def set_run_status(self, run_id: str, status: str, error_message: str | None = None) -> None:
        allowed = {"running", "paused", "completed", "stopped", "error"}
        if status not in allowed:
            raise ValueError(f"Unsupported run status: {status}")
        terminal = status in {"completed", "stopped", "error"}
        with self._connection() as con:
            self._begin(con)
            try:
                cur = con.execute(
                    """UPDATE simulation_runs
                    SET status=?, error_message=?,
                        completed_at=CASE WHEN ? THEN COALESCE(completed_at, ?) ELSE completed_at END
                    WHERE run_id=?""",
                    (status, error_message, int(terminal), utc_now(), run_id),
                )
                if cur.rowcount != 1:
                    raise RuntimeError(f"Unknown simulation run: {run_id}")
                con.commit()
            except Exception:
                con.rollback()
                raise

    @staticmethod
    def _resolve_alerts(con: sqlite3.Connection, run_id: str, machine_id: int) -> None:
        """Close a repaired machine's alerts inside the caller's transaction."""
        con.execute(
            "UPDATE alerts SET status='resolved' "
            "WHERE run_id=? AND machine_id=? AND status!='resolved'",
            (run_id, machine_id),
        )

    def close_interrupted_runs(self) -> int:
        """Mark runs left unfinished by a previous process as stopped.

        Call once at application startup, before any new run is created.
        """
        with self._connection() as con:
            self._begin(con)
            try:
                cur = con.execute(
                    """UPDATE simulation_runs
                    SET status='stopped', completed_at=?,
                        error_message='interrupted: application restarted'
                    WHERE status IN ('running','paused')""",
                    (utc_now(),),
                )
                con.commit()
            except Exception:
                con.rollback()
                raise
            return cur.rowcount

    def record_setting(self, run_id: str, effective_step: int, key: str, value: str) -> None:
        now = utc_now()
        with self._connection() as con:
            self._begin(con)
            try:
                con.execute(
                    """INSERT INTO simulation_settings
                    (run_id, effective_step, setting_key, setting_value, created_at)
                    VALUES (?, ?, ?, ?, ?)""",
                    (run_id, int(effective_step), key, str(value), now),
                )
                if key == "repair_mode":
                    con.execute("UPDATE simulation_runs SET repair_mode=? WHERE run_id=?", (str(value), run_id))
                con.commit()
            except Exception:
                con.rollback()
                raise

    def record_manual_maintenance(
        self,
        *,
        run_id: str,
        step: int,
        event: dict[str, Any],
        state: dict[str, Any],
    ) -> None:
        now = utc_now()
        with self._connection() as con:
            self._begin(con)
            try:
                con.execute(
                    """INSERT INTO maintenance_events
                    (run_id, step, machine_id, maintenance_type, trigger_reason,
                     repair_mode, wear_before, tool_index_before, operator, created_at)
                    VALUES (?, ?, ?, ?, ?, 'manual', ?, ?, ?, ?)""",
                    (run_id, step, event["machine_id"], event["maintenance_type"],
                     event["trigger_reason"], event["wear_before"], event["tool_index_before"],
                     event.get("operator"), now),
                )
                cur = con.execute(
                    """UPDATE machine_states SET wear=?, tool_index=?, status=?,
                       pending_maintenance=NULL, last_alert_level='normal', updated_at=?
                       WHERE run_id=? AND machine_id=?""",
                    (state["wear"], state["tool_index"], state["status"], now,
                     run_id, state["machine_id"]),
                )
                if cur.rowcount != 1:
                    raise RuntimeError("Machine state is missing; maintenance was not committed")
                self._resolve_alerts(con, run_id, state["machine_id"])
                con.commit()
            except Exception:
                con.rollback()
                raise

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._connection() as con:
            row = con.execute("SELECT * FROM simulation_runs WHERE run_id=?", (run_id,)).fetchone()
            return dict(row) if row else None

    def get_machine_states(self, run_id: str) -> list[dict[str, Any]]:
        with self._connection() as con:
            rows = con.execute(
                "SELECT * FROM machine_states WHERE run_id=? ORDER BY machine_id", (run_id,)
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["last_reading"] = json.loads(item.pop("last_reading_json")) if item.get("last_reading_json") else None
            result.append(item)
        return result

    def get_machine_history(self, run_id: str, machine_id: int, limit: int = 200) -> list[dict[str, Any]]:
        """Latest readings of one machine, oldest first. Read-only."""
        with self._connection() as con:
            rows = con.execute(
                """SELECT step, risk, torque, rpm, wear, process_temp FROM simulation_readings
                   WHERE run_id=? AND machine_id=? ORDER BY step DESC LIMIT ?""",
                (run_id, machine_id, limit),
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def counts(self) -> dict[str, int]:
        tables = ("simulation_runs", "simulation_readings", "machine_states", "alerts", "maintenance_events")
        with self._connection() as con:
            return {table: int(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]) for table in tables}

    def integrity_check(self) -> str:
        with self._connection() as con:
            return str(con.execute("PRAGMA integrity_check").fetchone()[0])

    def close(self) -> None:
        """Compatibility no-op: connections are scoped to individual operations."""
        return None
