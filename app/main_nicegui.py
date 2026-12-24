from __future__ import annotations

import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from nicegui import app, ui

# Run from the project root:
# .venv\Scripts\python.exe app\main_nicegui.py
ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "plant.db"
MODEL_PATH = ROOT / "models" / "model.joblib"
STATIC = ROOT / "app" / "static"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.repository import SQLiteRepository  # noqa: E402
from services.model_loader import load_model_bundle  # noqa: E402
from services.simulation_controller import SimulationController  # noqa: E402
from services.simulation_engine import (  # noqa: E402
    RepairMode,
    SimulationEngine,
    reading_predates_repair,
)
from src.simulator import TYPES  # noqa: E402
from chart import TrendChart  # noqa: E402
from i18n import translate  # noqa: E402
from theme import CSS  # noqa: E402


# ---------------------------------------------------------------------------
# Shared server runtime
# Exactly one engine/controller is created for the whole NiceGUI process.
# Every browser tab reads and controls this same instance.
# ---------------------------------------------------------------------------
_runtime: dict[str, Any] | None = None


def get_runtime() -> dict[str, Any]:
    global _runtime
    if _runtime is None:
        bundle = load_model_bundle(MODEL_PATH)
        repository = SQLiteRepository(DB)  # creates only PM-Twin namespaced tables
        repository.close_interrupted_runs()
        engine = SimulationEngine(
            predictor=bundle["model"],
            features=bundle["features"],
            threshold=bundle["threshold"],
            repository=repository,
            n_steps=200,
            seed=1,
            repair_mode=RepairMode.MANUAL,
        )
        controller = SimulationController(engine, interval_seconds=1.0)
        _runtime = {
            "bundle": bundle,
            "repository": repository,
            "engine": engine,
            "controller": controller,
        }
    return _runtime


MACHINES = [
    {
        "id": i + 1,
        "name": f"فرز {n}",
        "type": str(TYPES[i]),
        "zone": f"ناحیه {zone}",
    }
    for i, (n, zone) in enumerate(zip(("۰۱", "۰۲", "۰۳", "۰۴"), "ABCD"))
]

DIGITS = str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫−")

# NiceGUI Select validates its selected value against the options list.
# Keep the UI values as strings and map them to numeric intervals internally.
SPEED_OPTIONS = {
    "خیلی سریع · ۰٫۲۵ ثانیه": 0.25,
    "سریع · ۰٫۵ ثانیه": 0.5,
    "استاندارد · ۱ ثانیه": 1.0,
    "آرام · ۲ ثانیه": 2.0,
}
DEFAULT_SPEED_LABEL = "استاندارد · ۱ ثانیه"
DEFAULT_TOTAL_STEPS = 200
MAX_TOTAL_STEPS = 10000


def fa_num(value: Any) -> str:
    return str(value).translate(DIGITS)


def fmt_value(value: Any, decimals: int = 1) -> str:
    if value is None:
        return "—"
    try:
        return fa_num(f"{float(value):,.{decimals}f}")
    except (TypeError, ValueError):
        return str(value)


def jalali(d: datetime) -> str:
    y = d.year + 1 if d.month > 2 else d.year
    days = (
        355666 + 365 * d.year + (y + 3) // 4 - (y + 99) // 100
        + (y + 399) // 400 + d.day
        + [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334][d.month - 1]
    )
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    jm, jd = (
        (1 + days // 31, 1 + days % 31)
        if days < 186
        else (7 + (days - 186) // 30, 1 + (days - 186) % 30)
    )
    return f"{fa_num(jy)}/{fa_num(f'{jm:02d}')}/{fa_num(f'{jd:02d}')}  {fa_num(d.strftime('%H:%M'))}"


def format_timestamp(value: str | None) -> str:
    if not value:
        return "—"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone()
        return jalali(parsed)
    except (TypeError, ValueError):
        return value


def read_run_history(run_id: str | None, limit: int = 8) -> tuple[list[dict], list[dict], int]:
    """Read only the new PM-Twin tables; legacy tables are not touched."""
    if not run_id:
        return [], [], 0

    con = sqlite3.connect(DB, timeout=5.0)
    con.row_factory = sqlite3.Row
    try:
        alerts = [
            dict(row)
            for row in con.execute(
                """SELECT id, step, machine_id, severity, message, status, created_at
                   FROM alerts WHERE run_id=?
                   ORDER BY id DESC LIMIT ?""",
                (run_id, limit),
            ).fetchall()
        ]
        maintenance = [
            dict(row)
            for row in con.execute(
                """SELECT step, machine_id, maintenance_type, repair_mode,
                          wear_before, created_at
                   FROM maintenance_events WHERE run_id=?
                   ORDER BY id DESC LIMIT ?""",
                (run_id, limit),
            ).fetchall()
        ]
        open_alerts = int(
            con.execute(
                "SELECT COUNT(*) FROM alerts WHERE run_id=? AND status='open'",
                (run_id,),
            ).fetchone()[0]
        )
        return alerts, maintenance, open_alerts
    finally:
        con.close()


def machine_status(state: dict | None, threshold: float) -> tuple[str, str]:
    if not state:
        return "در انتظار شروع", "#8293a5"
    pending = state.get("pending_maintenance")
    if state.get("status") == "stopped":
        return "متوقف؛ نیازمند تعمیر", "#E5484D"
    if pending == "preventive":
        return "تعمیر پیشگیرانه در انتظار تأیید", "#F2B134"
    if pending == "corrective":
        return "تعمیر اصلاحی در انتظار تأیید", "#E5484D"
    if reading_predates_repair(state):
        return "تعمیر شد؛ منتظر قرائت جدید", "#8293a5"
    risk = float(state.get("last_risk") or 0.0)
    if risk >= threshold:
        return "بحرانی", "#E5484D"
    if risk >= 0.10:
        return "نیازمند بررسی", "#F2B134"
    return "عادی", "#9AA7B2"


class Dashboard:
    """A per-browser view over the single server-wide simulation controller."""

    def t(self, text: str) -> str:
        return translate(text, self.lang)

    def num(self, value: Any) -> str:
        return self.t(fa_num(value))

    def val(self, value: Any, decimals: int = 1) -> str:
        return self.t(fmt_value(value, decimals))

    def __init__(self, lang: str = "fa") -> None:
        self.lang = lang
        self.runtime = get_runtime()
        self.controller: SimulationController = self.runtime["controller"]
        self.engine: SimulationEngine = self.runtime["engine"]
        self.bundle = self.runtime["bundle"]
        self.selected = 1
        self.cards: dict[int, dict[str, Any]] = {}
        self.kpis: dict[str, Any] = {}
        self.build()
        self.refresh()
        self.timer = ui.timer(1.0, self.refresh)

    def build(self) -> None:
        with ui.element("div").classes("shell"):
            with ui.element("header").classes("topbar"):
                with ui.element("div").classes("brand"):
                    raw_html('<div class="brand-mark">PM</div>')
                    with ui.element("div"):
                        raw_html(self.t("<h1>مرکز پایش و نگهداری هوشمند</h1>"))
                        ui.label(self.t("دوقلوی دیجیتال سلول ماشین‌کاری · چهار دستگاه فرز")).classes("muted")
                with ui.element("div").classes("top-meta"):
                    ui.label(self.t("حالت شبیه‌سازی · داده مصنوعی")).classes("sim-pill")
                    ui.link("English" if self.lang == "fa" else "فارسی", "/en" if self.lang == "fa" else "/fa").classes("lang-link")
                    self.run_badge = ui.label(self.t("● آماده به کار")).classes("live-pill")
                    self.clock = ui.label().classes("muted")

            self.build_controls()
            self.build_kpis()

            with ui.element("div").classes("main-grid"):
                with ui.element("section").classes("panel"):
                    with ui.element("div"):
                        ui.label(self.t("نمای ترکیبی کارگاه")).classes("section-title")
                        ui.label(self.t("برای مشاهده جزئیات هر دستگاه، کارت آن را انتخاب کنید.")).classes("section-sub")
                    with ui.element("div").classes("machine-grid"):
                        for machine in MACHINES:
                            self.build_machine_card(machine)

                with ui.element("section").classes("panel"):
                    self.build_machine_detail()

            self.trend = TrendChart(self.t, self.runtime["repository"], self.bundle["threshold"])

            with ui.element("div").classes("history-grid"):
                with ui.element("section").classes("panel"):
                    ui.label(self.t("هشدارهای اجرای جاری")).classes("section-title")
                    ui.label(self.t("رخدادهای ثبت‌شده توسط موتور پیش‌بینی و تشخیص خرابی")).classes("section-sub")
                    self.alert_table = ui.table(
                        columns=[
                            {"name": "step", "label": self.t("گام"), "field": "step", "align": "right"},
                            {"name": "machine", "label": self.t("دستگاه"), "field": "machine", "align": "right"},
                            {"name": "severity", "label": self.t("شدت"), "field": "severity", "align": "right"},
                            {"name": "message", "label": self.t("شرح هشدار"), "field": "message", "align": "right"},
                        ],
                        rows=[],
                    ).props(self.t('flat wrap-cells hide-pagination no-data-label="هشداری ثبت نشده است"')).classes("w-full")

                with ui.element("section").classes("panel"):
                    ui.label(self.t("سوابق تعمیرات اجرای جاری")).classes("section-title")
                    ui.label(self.t("تعمیرات پیشگیرانه و اصلاحی، دستی و خودکار")).classes("section-sub")
                    self.maintenance_table = ui.table(
                        columns=[
                            {"name": "step", "label": self.t("گام"), "field": "step", "align": "right"},
                            {"name": "machine", "label": self.t("دستگاه"), "field": "machine", "align": "right"},
                            {"name": "kind", "label": self.t("نوع تعمیر"), "field": "kind", "align": "right"},
                            {"name": "mode", "label": self.t("روش"), "field": "mode", "align": "right"},
                            {"name": "wear", "label": self.t("فرسودگی"), "field": "wear", "align": "right"},
                        ],
                        rows=[],
                    ).props(self.t('flat wrap-cells hide-pagination no-data-label="هنوز تعمیری ثبت نشده است"')).classes("w-full")

        with ui.dialog() as self.stop_dialog, ui.card().classes("bg-slate-900 text-white"):
            ui.label(self.t("توقف کامل اجرای جاری؟")).classes("text-lg font-bold")
            ui.label(self.t("اجرای فعلی با وضعیت توقف در تاریخچه ذخیره می‌شود؛ برای ادامه باید اجرای جدیدی آغاز کنید.")).classes("text-sm text-slate-300")
            with ui.row().classes("w-full justify-end"):
                ui.button(self.t("بازگشت"), on_click=self.stop_dialog.close).props("flat")
                ui.button(self.t("توقف کامل"), on_click=self.stop_run, color="negative")

    def build_controls(self) -> None:
        with ui.element("section").classes("panel control-panel"):
            with ui.element("div").classes("control-group"):
                ui.label(self.t("کنترل شبیه‌سازی")).classes("section-title")
                self.run_config_label = ui.label(self.t("اجرای کنترل‌شده · تعداد گام قابل انتخاب · Seed = ۱")).classes("section-sub")
                self.progress_text = ui.label(self.t("هنوز اجرایی آغاز نشده است")).classes("muted")
                self.progress_bar = raw_html(
                    '<div class="progress-track" style="margin-top:7px">'
                    '<div class="progress-fill" style="width:0%"></div></div>'
                )
            with ui.element("div").classes("control-group"):
                ui.label(self.t("سیاست تعمیرات")).classes("section-title")
                self.mode_select = ui.radio(
                    {"manual": self.t("دستی با تأیید اپراتور"), "automatic": self.t("تعمیر خودکار")},
                    value="manual",
                    on_change=self.change_mode,
                ).props("inline color=teal")
            with ui.element("div").classes("control-group"):
                ui.label(self.t("تعداد گام‌های شبیه‌سازی")).classes("section-title")
                self.steps_input = ui.number(
                    label=self.t("تعداد گام برای اجرای جدید"),
                    value=DEFAULT_TOTAL_STEPS,
                    min=1,
                    max=MAX_TOTAL_STEPS,
                    step=1,
                ).props("outlined dense").classes("w-full")
                ui.label(self.t("محدوده مجاز: ۱ تا ۱۰٬۰۰۰ گام")).classes("muted")
            with ui.element("div").classes("control-group"):
                ui.label(self.t("فاصله زمانی هر گام")).classes("section-title")
                self.speed_select = ui.select(
                    options={key: self.t(key) for key in SPEED_OPTIONS},
                    value=DEFAULT_SPEED_LABEL,
                    on_change=self.change_speed,
                ).props("outlined dense options-dense").classes("w-full")
            with ui.element("div").classes("control-actions"):
                self.start_button = ui.button(self.t("شروع اجرای جدید"), icon="play_arrow", on_click=self.start_run, color="positive")
                self.pause_button = ui.button(self.t("توقف موقت"), icon="pause", on_click=self.pause_run).props("outline")
                self.resume_button = ui.button(self.t("ادامه اجرا"), icon="play_circle", on_click=self.resume_run).props("outline")
                self.stop_button = ui.button(self.t("توقف کامل"), icon="stop", on_click=self.ask_stop).props("outline color=negative")

    def build_kpis(self) -> None:
        definitions = [
            ("total", self.t("تعداد دستگاه‌ها"), "#57c4cc"),
            ("active", self.t("دستگاه‌های فعال"), "#9AA7B2"),
            ("stopped", self.t("دستگاه‌های متوقف"), "#E5484D"),
            ("alerts", self.t("هشدارهای باز"), "#F2B134"),
            ("risk", self.t("میانگین ریسک"), "#d4e4ee"),
        ]
        with ui.element("div").classes("kpis"):
            for key, label, color in definitions:
                with ui.element("div").classes("kpi").style(f"--kpi:{color}"):
                    ui.label(label).classes("kpi-label")
                    self.kpis[key] = ui.label("—").classes("kpi-value")

    def build_machine_card(self, machine: dict) -> None:
        card = ui.element("div").classes("machine-card")
        card.on("click", lambda _, machine_id=machine["id"]: self.select_machine(machine_id))
        with card:
            with ui.element("div").classes("machine-head"):
                with ui.element("div"):
                    ui.label(self.t(machine["name"])).classes("machine-name")
                    ui.label(self.t(f'{self.t(machine["zone"])} · تیپ {machine["type"]}')).classes("machine-zone")
                status = ui.label(self.t("در انتظار شروع")).classes("machine-status")
            image = raw_html(mill_svg("#8293a5", machine["type"]))
            with ui.element("div").classes("machine-risk"):
                ui.label(self.t("احتمال خرابی")).classes("muted")
                risk = ui.label("—").classes("risk-number")
            track = raw_html('<div class="risk-track"><div class="risk-fill" style="width:0%;background:#8293a5"></div></div>')
            foot = ui.label(self.t("داده سنسوری هنوز دریافت نشده است")).classes("machine-foot")
        self.cards[machine["id"]] = {
            "card": card, "status": status, "image": image,
            "risk": risk, "track": track, "foot": foot,
        }

    def build_machine_detail(self) -> None:
        with ui.element("div").classes("detail-top"):
            with ui.element("div"):
                self.detail_name = ui.label(self.t("فرز ۰۱")).classes("section-title")
                self.detail_meta = ui.label(self.t("ناحیه A · تیپ دستگاه")).classes("section-sub")
            self.detail_status = ui.label(self.t("در انتظار شروع")).classes("machine-status")
        with ui.element("div").classes("line").style("display:flex;justify-content:space-between;align-items:center;margin-top:14px"):
            ui.label(self.t("احتمال خرابی")).classes("muted")
            self.detail_risk = ui.label("—").classes("detail-risk")
        self.detail_track = raw_html('<div class="risk-track"><div class="risk-fill" style="width:0%;background:#8293a5"></div></div>')
        self.detail_pending = ui.label(self.t("با شروع شبیه‌سازی، داده‌های واقعی موتور در این بخش نمایش داده می‌شوند.")).classes("section-sub")
        self.sensor_values: dict[str, Any] = {}
        sensor_defs = [
            ("rpm", self.t("سرعت چرخش"), "rpm", 0),
            ("torque", self.t("گشتاور"), "Nm", 1),
            ("wear", self.t("فرسودگی ابزار"), "min", 1),
            ("power_w", self.t("توان"), "W", 0),
            ("air_temp", self.t("دمای محیط"), "K", 1),
            ("process_temp", self.t("دمای فرایند"), "K", 1),
            ("temp_diff_k", self.t("اختلاف دما"), "K", 1),
            ("strain", self.t("تنش ابزار"), "—", 1),
        ]
        with ui.element("div").classes("sensor-grid"):
            for key, label, unit, decimals in sensor_defs:
                with ui.element("div").classes("sensor"):
                    ui.label(label).classes("sensor-label")
                    self.sensor_values[key] = ui.label("—").classes("sensor-value")
        self.approve_button = ui.button(
            self.t("تأیید تعمیر دستگاه"), icon="build", on_click=self.approve_selected_maintenance,
            color="warning",
        ).classes("w-full mt-3")
        self.approve_button.set_visibility(False)
        self.resume_hint = ui.label("").classes("section-sub")

    def select_machine(self, machine_id: int) -> None:
        self.selected = machine_id
        self.refresh()

    def ask_stop(self) -> None:
        self.stop_dialog.open()

    async def start_run(self) -> None:
        try:
            raw_steps = self.steps_input.value
            if raw_steps is None:
                raise ValueError(self.t("تعداد گام‌ها را مشخص کنید."))
            numeric_steps = float(raw_steps)
            if not numeric_steps.is_integer():
                raise ValueError(self.t("تعداد گام باید عدد صحیح باشد."))
            total_steps = int(numeric_steps)
            if not 1 <= total_steps <= MAX_TOTAL_STEPS:
                raise ValueError(self.t(f"تعداد گام باید بین ۱ و {self.num(MAX_TOTAL_STEPS)} باشد."))

            await self.controller.start_new_run(total_steps=total_steps)
            self.run_config_label.text = (
                self.t(f"اجرای کنترل‌شده · {self.num(total_steps)} گام · Seed = ۱")
            )
            ui.notify(self.t(f"اجرای جدید با {self.num(total_steps)} گام آغاز شد."), type="positive")
            self.refresh()
        except Exception as exc:
            ui.notify(self.t(f"شروع شبیه‌سازی ناموفق بود: {exc}"), type="negative")

    async def pause_run(self) -> None:
        try:
            await self.controller.pause()
            ui.notify(self.t("شبیه‌سازی متوقف شد."), type="info")
            self.refresh()
        except Exception as exc:
            ui.notify(self.t(f"توقف موقت انجام نشد: {exc}"), type="warning")

    async def resume_run(self) -> None:
        try:
            await self.controller.resume()
            ui.notify(self.t("ادامه شبیه‌سازی آغاز شد."), type="positive")
            self.refresh()
        except Exception as exc:
            ui.notify(self.t(f"ادامه اجرا ممکن نیست: {exc}"), type="warning")

    async def stop_run(self) -> None:
        self.stop_dialog.close()
        try:
            await self.controller.stop()
            ui.notify(self.t("اجرای جاری متوقف و در تاریخچه ثبت شد."), type="info")
            self.refresh()
        except Exception as exc:
            ui.notify(self.t(f"توقف کامل انجام نشد: {exc}"), type="negative")

    async def change_mode(self, event) -> None:
        try:
            await self.controller.set_repair_mode(event.value)
            mode_text = self.t("دستی") if event.value == "manual" else self.t("خودکار")
            ui.notify(self.t(f"سیاست تعمیرات به حالت {mode_text} تغییر کرد."), type="info")
            self.refresh()
        except Exception as exc:
            ui.notify(self.t(f"تغییر سیاست تعمیرات انجام نشد: {exc}"), type="negative")

    async def change_speed(self, event) -> None:
        try:
            interval = SPEED_OPTIONS.get(event.value)
            if interval is None:
                raise ValueError(self.t(f"سرعت انتخاب‌شده نامعتبر است: {event.value}"))
            await self.controller.set_interval(interval)
            ui.notify(self.t("سرعت اجرای شبیه‌سازی تغییر کرد."), type="info")
        except Exception as exc:
            ui.notify(self.t(f"تغییر سرعت انجام نشد: {exc}"), type="negative")

    async def approve_selected_maintenance(self) -> None:
        snapshot = self.controller.snapshot()
        state = next(
            (item for item in snapshot["machines"] if item["machine_id"] == self.selected),
            None,
        )
        if not state or not state.get("pending_maintenance"):
            ui.notify(self.t("برای این دستگاه تعمیر در انتظار تأیید وجود ندارد."), type="warning")
            return
        try:
            await self.controller.approve_maintenance(self.selected, operator=self.t("اپراتور"))
            ui.notify(self.t(f"تعمیر دستگاه فرز {self.num(f'{self.selected:02d}')} تأیید و ثبت شد."), type="positive")
            self.refresh()
        except Exception as exc:
            ui.notify(self.t(f"ثبت تعمیر انجام نشد: {exc}"), type="negative")

    def refresh(self) -> None:
        try:
            snapshot = self.controller.snapshot()
            machines = {item["machine_id"]: item for item in snapshot.get("machines", [])}
            threshold = float(snapshot.get("threshold", self.bundle["threshold"]))
            controller_state = snapshot.get("controller_state", "idle")
            step_index = int(snapshot.get("step_index", 0))
            total_steps = int(snapshot.get("total_steps", DEFAULT_TOTAL_STEPS))
            run_id = snapshot.get("run_id")
            if run_id:
                self.run_config_label.text = (
                    self.t(f"اجرای کنترل‌شده · {self.num(total_steps)} گام · Seed = ۱")
                )

            active_count = sum(1 for item in machines.values() if item.get("status") == "active")
            stopped_count = sum(1 for item in machines.values() if item.get("status") == "stopped")
            risks = [float(item.get("last_risk", 0.0)) for item in machines.values()]
            average_risk = sum(risks) / len(risks) if risks else None

            alerts, maintenance, open_alerts = read_run_history(run_id)
            self.kpis["total"].text = self.num("4")
            self.kpis["active"].text = self.num(str(active_count)) if machines else "—"
            self.kpis["stopped"].text = self.num(str(stopped_count)) if machines else "—"
            self.kpis["alerts"].text = self.num(str(open_alerts)) if run_id else self.t("۰")
            self.kpis["risk"].text = self.t(f"{self.val(average_risk * 100, 1)}٪") if average_risk is not None else "—"

            progress = min(100.0, 100.0 * step_index / total_steps) if total_steps else 0.0
            self.progress_text.text = (
                self.t(f"گام {self.num(step_index)} از {self.num(total_steps)} · "
                f"{self.num(f'{progress:.1f}')}٪")
                if run_id else self.t("هنوز اجرایی آغاز نشده است")
            )
            self.progress_bar.set_content(
                f'<div class="progress-track" style="margin-top:7px">'
                f'<div class="progress-fill" style="width:{progress:.2f}%"></div></div>'
            )

            state_labels = {
                "idle": (self.t("● آماده به کار"), "live-pill"),
                "running": (self.t("● شبیه‌سازی در حال اجرا"), "live-pill"),
                "paused": (self.t("● شبیه‌سازی متوقف"), "live-pill"),
                "completed": (self.t("● اجرا تکمیل شد"), "live-pill"),
                "stopped": (self.t("● اجرا متوقف شد"), "live-pill"),
                "error": (self.t("● خطا در اجرا"), "live-pill"),
            }
            badge_text, _ = state_labels.get(controller_state, (self.t("● وضعیت نامشخص"), "live-pill"))
            if controller_state == "paused" and self.engine.all_machines_stopped:
                badge_text = self.t("● توقف؛ منتظر تأیید تعمیر اپراتور")
            self.run_badge.text = badge_text
            self.run_badge.classes(replace=f"live-pill {controller_state}")
            self.clock.text = (jalali(datetime.now()) if self.lang == "fa" else f"{datetime.now():%Y-%m-%d  %H:%M}")

            for machine in MACHINES:
                mid = machine["id"]
                state = machines.get(mid)
                card = self.cards[mid]
                status_text, color = machine_status(state, threshold)
                status_text = self.t(status_text)
                card["status"].text = status_text
                card["status"].style(
                    f"color:{color};background:{color}18;border:1px solid {color}55"
                )
                risk = float(state.get("last_risk", 0.0)) if state else None
                card["risk"].text = self.t(f"{self.val(risk * 100, 1)}٪") if risk is not None else "—"
                fill = min(100.0, max(0.0, (risk or 0.0) * 100.0))
                card["track"].set_content(
                    f'<div class="risk-track"><div class="risk-fill" style="width:{fill:.1f}%;background:{color}"></div>'
                    f'<div class="risk-threshold" style="inset-inline-start:{threshold*100:.1f}%"></div></div>'
                )
                card["image"].set_content(mill_svg(color, machine["type"]))
                card["foot"].text = (
                    self.t(f"فرسودگی: {self.val(state.get('wear'), 1)} دقیقه · "
                    f"شماره ابزار: {self.num(state.get('tool_index', 0))}")
                    if state else self.t("داده سنسوری هنوز دریافت نشده است")
                )
                card["card"].classes(
                    add="selected" if mid == self.selected else "",
                    remove="" if mid == self.selected else "selected",
                )

            self.update_detail(machines.get(self.selected), threshold)
            self.update_tables(alerts, maintenance)
            self.trend.update(run_id, self.selected)

            self.start_button.set_visibility(controller_state in {"idle", "completed", "stopped", "error"})
            self.pause_button.set_visibility(controller_state == "running")
            self.resume_button.set_visibility(controller_state == "paused")
            self.stop_button.set_visibility(controller_state in {"running", "paused"})
            self.mode_select.value = snapshot.get("repair_mode", "manual")
            current_interval = float(snapshot.get("interval_seconds", 1.0))
            self.speed_select.value = next(
                (
                    label for label, seconds in SPEED_OPTIONS.items()
                    if abs(seconds - current_interval) < 1e-9
                ),
                DEFAULT_SPEED_LABEL,
            )
        except Exception as exc:
            self.run_badge.classes(replace="live-pill error")
            # A transient refresh error must not kill the browser's timer.
            self.run_badge.text = self.t("● خطا در به‌روزرسانی")
            print(f"[PM-Twin UI refresh] {type(exc).__name__}: {exc}")

    def update_detail(self, state: dict | None, threshold: float) -> None:
        machine = MACHINES[self.selected - 1]
        status_text, color = machine_status(state, threshold)
        status_text = self.t(status_text)
        self.detail_name.text = self.t(machine["name"])
        self.detail_meta.text = self.t(f'{self.t(machine["zone"])} · تیپ {machine["type"]}')
        self.detail_status.text = status_text
        self.detail_status.style(f"color:{color};background:{color}18;border:1px solid {color}55")
        risk = float(state.get("last_risk", 0.0)) if state else None
        self.detail_risk.text = self.t(f"{self.val(risk * 100, 1)}٪") if risk is not None else "—"
        fill = min(100.0, max(0.0, (risk or 0.0) * 100.0))
        self.detail_track.set_content(
            f'<div class="risk-track"><div class="risk-fill" style="width:{fill:.1f}%;background:{color}"></div>'
            f'<div class="risk-threshold" style="inset-inline-start:{threshold*100:.1f}%"></div></div>'
        )

        reading = state.get("last_reading") if state else None
        units = {
            "rpm": "rpm", "torque": "Nm", "wear": "min", "power_w": "W",
            "air_temp": "K", "process_temp": "K", "temp_diff_k": "K", "strain": "",
        }
        decimals = {
            "rpm": 0, "torque": 1, "wear": 1, "power_w": 0,
            "air_temp": 1, "process_temp": 1, "temp_diff_k": 1, "strain": 1,
        }
        for key, label in self.sensor_values.items():
            value = reading.get(key) if reading else None
            label.text = f"{self.val(value, decimals[key])} {units[key]}".strip() if value is not None else "—"

        run_open = self.controller.snapshot().get("controller_state") in {"running", "paused"}
        if state and state.get("pending_maintenance") and not run_open:
            self.detail_pending.text = self.t("این اجرا بسته شده است؛ تعمیر معطل‌مانده دیگر قابل ثبت نیست.")
            self.approve_button.set_visibility(False)
        elif state and state.get("pending_maintenance"):
            kind = self.t("پیشگیرانه") if state["pending_maintenance"] == "preventive" else self.t("اصلاحی")
            self.detail_pending.text = self.t(f"تعمیر {kind} برای این دستگاه در انتظار تأیید اپراتور است.")
            self.approve_button.set_visibility(True)
        elif state and reading_predates_repair(state):
            self.detail_pending.text = self.t("ریسک و داده‌های نمایش‌داده‌شده مربوط به قبل از تعمیر هستند.")
            self.approve_button.set_visibility(False)
        elif state and state.get("status") == "stopped":
            self.detail_pending.text = self.t("دستگاه متوقف است؛ تعمیر آن باید توسط اپراتور تأیید شود.")
            self.approve_button.set_visibility(False)
        elif reading:
            self.detail_pending.text = self.t(f"آخرین داده مربوط به گام {self.num(self.engine.step_index)} است.")
            self.approve_button.set_visibility(False)
        else:
            self.detail_pending.text = self.t("با شروع شبیه‌سازی، داده‌های سنسوری و ریسک پیش‌بینی‌شده نمایش داده می‌شوند.")
            self.approve_button.set_visibility(False)

        if self.controller.snapshot().get("controller_state") == "paused" and self.engine.all_machines_stopped:
            self.resume_hint.text = self.t("همه دستگاه‌ها متوقف‌اند؛ پس از تأیید تعمیر دستگاه‌های معطل، اجرا را ادامه دهید.")
        else:
            self.resume_hint.text = ""

    def update_tables(self, alerts: list[dict], maintenance: list[dict]) -> None:
        alert_rows = []
        for row in alerts:
            severity_map = {"critical": self.t("بحرانی"), "warning": self.t("هشدار"), "info": self.t("اطلاع")}
            alert_rows.append({
                "step": self.num(row["step"] + 1),
                "machine": self.t("فرز ") + self.num(f"{row['machine_id']:02d}"),
                "severity": severity_map.get(row["severity"], row["severity"]),
                "message": self.t(row["message"]),
            })
        self.alert_table.rows = alert_rows
        self.alert_table.update()

        maintenance_rows = []
        for row in maintenance:
            kind = self.t("پیشگیرانه") if row["maintenance_type"] == "preventive" else self.t("اصلاحی")
            mode = self.t("خودکار") if row["repair_mode"] == "automatic" else self.t("دستی")
            maintenance_rows.append({
                "step": self.num(row["step"] + 1),
                "machine": self.t("فرز ") + self.num(f"{row['machine_id']:02d}"),
                "kind": kind,
                "mode": mode,
                "wear": self.val(row["wear_before"], 1),
            })
        self.maintenance_table.rows = maintenance_rows
        self.maintenance_table.update()


def raw_html(content: str):
    try:
        return ui.html(content, sanitize=False)
    except TypeError:
        return ui.html(content)


if STATIC.exists():
    app.add_static_files("/static", STATIC)

from cnc_view import mill_svg, CNC_CSS, upgrade
CSS += CNC_CSS
upgrade(Dashboard)

def render(lang: str) -> None:
    ui.add_head_html(CSS)
    if lang == "en":
        ui.add_head_html("<style>html,body,.q-table__container{direction:ltr}</style>")
    ui.colors(primary="#2F7D8C", positive="#2F7D8C", negative="#E5484D", warning="#F2B134")


@ui.page("/")
def choose_language() -> None:
    render("fa")
    with ui.element("div").classes("chooser"):
        raw_html('<div class="brand-mark">PM</div>')
        ui.label("PM-Twin · Digital Twin (Simulation Mode)").classes("section-title")
        ui.label("زبان داشبورد را انتخاب کنید · Choose your language").classes("muted")
        with ui.row():
            ui.button("فارسی", on_click=lambda: ui.navigate.to("/fa")).props("size=lg no-caps")
            ui.button("English", on_click=lambda: ui.navigate.to("/en")).props("size=lg no-caps outline")


@ui.page("/fa", language="fa-IR")
def persian_page() -> None:
    render("fa")
    Dashboard("fa")


@ui.page("/en", language="en-US")
def english_page() -> None:
    render("en")
    Dashboard("en")


ui.run(
    title="مرکز پایش و نگهداری هوشمند | PM-Twin",
    host="127.0.0.1",
    port=8081,
    reload=False,
    show=True,
    dark=True,
    language="fa-IR",
)
