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
        return "متوقف؛ نیازمند تعمیر", "#ef6b61"
    if pending == "preventive":
        return "تعمیر پیشگیرانه در انتظار تأیید", "#e7ad4d"
    if pending == "corrective":
        return "تعمیر اصلاحی در انتظار تأیید", "#ef6b61"
    if reading_predates_repair(state):
        return "تعمیر شد؛ منتظر قرائت جدید", "#8293a5"
    risk = float(state.get("last_risk") or 0.0)
    if risk >= threshold:
        return "بحرانی", "#ef6b61"
    if risk >= 0.10:
        return "نیازمند بررسی", "#e7ad4d"
    return "عادی", "#42bd8b"


def mill_svg(color: str, machine_type: str) -> str:
    """Compact 2.5D milling-machine illustration; all text stays outside the SVG."""
    return f"""
    <svg viewBox="0 0 240 150" width="100%" height="132" role="img"
         aria-label="نمای شماتیک دستگاه فرز" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <linearGradient id="bodyTop" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stop-color="#647f91"/>
          <stop offset="1" stop-color="#344b5c"/>
        </linearGradient>
        <linearGradient id="bodySide" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stop-color="#263845"/>
          <stop offset="1" stop-color="#182630"/>
        </linearGradient>
        <linearGradient id="baseTop" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stop-color="#536c7d"/>
          <stop offset="1" stop-color="#2e4352"/>
        </linearGradient>
      </defs>
      <ellipse cx="119" cy="132" rx="91" ry="10" fill="#071018" opacity=".42"/>
      <path d="M22 104 119 78 218 105 120 137Z" fill="url(#baseTop)" stroke="#8195a3" stroke-width="1"/>
      <path d="M22 104 120 137 120 146 22 113Z" fill="#1e303c"/>
      <path d="M120 137 218 105 218 114 120 146Z" fill="#172630"/>
      <path d="M139 27 173 18 198 31 164 42Z" fill="#8196a4"/>
      <path d="M139 27 164 42 164 97 139 83Z" fill="#263a47"/>
      <path d="M164 42 198 31 198 88 164 97Z" fill="url(#bodySide)"/>
      <path d="M58 34 145 34 164 45 77 45Z" fill="#91a5b2"/>
      <path d="M58 34 77 45 77 78 58 67Z" fill="#334b5b"/>
      <path d="M77 45 164 45 164 78 77 78Z" fill="url(#bodyTop)"/>
      <path d="M92 78 113 78 113 96 92 96Z" fill="#a4b7c1"/>
      <path d="M99 96 106 96 106 112 102.5 118 99 112Z" fill="#d7e1e6"/>
      <path d="M64 91 119 76 157 88 102 104Z" fill="#9aafbb" stroke="#718a99"/>
      <path d="M64 91 102 104 102 111 64 98Z" fill="#334957"/>
      <path d="M102 104 157 88 157 96 102 111Z" fill="#243946"/>
      <path d="M76 88 117 77 144 85 103 97Z" fill="#c2a56d"/>
      <path d="M183 31V13" stroke="#b7c5ce" stroke-width="3" stroke-linecap="round"/>
      <circle cx="183" cy="11" r="7" fill="{color}" stroke="#f4f7f9" stroke-width="2"/>
      <path d="M29 119 47 125M51 112 69 119M174 122 194 115" stroke="#8da2af" stroke-width="1.5" opacity=".55"/>
      <text x="30" y="24" fill="#9eb1be" font-size="9" font-family="sans-serif">CNC / {machine_type}</text>
    </svg>
    """


CSS = """
<style>
@font-face{font-family:VazirLocal;src:url('/static/Vazirmatn.woff2') format('woff2');font-display:swap}
:root{
 --bg:#0b1118;--surface:#121c26;--surface2:#172431;--line:#263746;
 --text:#edf3f7;--muted:#91a4b3;--accent:#56c2c8;--good:#42bd8b;
 --warn:#e7ad4d;--bad:#ef6b61;--radius:15px;
}
html,body{background:var(--bg)!important;color:var(--text);direction:rtl;font-size:14px;line-height:1.75}
body,.q-btn,.q-field,.q-table,.q-notification,.q-menu,.q-item{
 font-family:VazirLocal,Vazirmatn,Tahoma,sans-serif!important
}
.nicegui-content{padding:0!important;align-items:stretch}
.shell{width:100%;max-width:1580px;margin:auto;padding:20px 24px 44px;display:flex;flex-direction:column;gap:17px}
.topbar{display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap;padding:4px 2px 16px;border-bottom:1px solid var(--line)}
.brand{display:flex;align-items:center;gap:13px}
.brand-mark{width:43px;height:43px;border-radius:13px;background:linear-gradient(145deg,#2c7d87,#17424e);display:grid;place-items:center;color:#eaffff;font-size:17px;font-weight:900;letter-spacing:-1px;box-shadow:0 7px 22px #0005}
.brand h1{font-size:21px;font-weight:850;margin:0;line-height:1.5}
.brand p{font-size:12px;color:var(--muted);margin:2px 0 0}
.top-meta{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.live-pill{border:1px solid #2d705e;background:#12372f;color:#83e0bb;border-radius:30px;padding:5px 12px;font-size:12px}
.muted{color:var(--muted);font-size:12px}
.section-title{font-size:15px;font-weight:800;color:var(--text)}
.section-sub{font-size:12px;color:var(--muted);margin-top:3px}
.panel{background:linear-gradient(155deg,#15212c,#101923);border:1px solid var(--line);border-radius:var(--radius);padding:17px;min-width:0;box-shadow:0 9px 26px #0002}
.control-panel{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;align-items:center}
.control-group{min-width:0}
.control-actions{display:flex;gap:8px;flex-wrap:wrap;grid-column:1/-1}
.control-actions .q-btn{min-height:42px}
.kpis{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:11px}
.kpi{background:var(--surface);border:1px solid var(--line);border-radius:13px;padding:13px 15px;min-width:0;position:relative;overflow:hidden}
.kpi:before{content:'';position:absolute;right:0;top:13px;bottom:13px;width:3px;background:var(--kpi)}
.kpi-label{font-size:11px;color:var(--muted)}
.kpi-value{font-size:25px;font-weight:850;line-height:1.6;color:var(--kpi);font-variant-numeric:tabular-nums}
.main-grid{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(360px,.85fr);gap:16px;align-items:start}
.machine-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:14px}
.machine-card{background:#111c26;border:1px solid #2a3b49;border-radius:13px;padding:12px;cursor:pointer;min-width:0;transition:border-color .15s,background .15s,transform .15s}
.machine-card:hover{border-color:#4b98a1;transform:translateY(-1px)}
.machine-card.selected{border:1.5px solid var(--accent);background:#142832;box-shadow:inset 0 0 0 1px #56c2c822}
.machine-head{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
.machine-name{font-size:14px;font-weight:800}
.machine-zone{font-size:11px;color:var(--muted);margin-top:2px}
.machine-status{font-size:11px;font-weight:700;border-radius:30px;padding:3px 8px;white-space:nowrap}
.machine-risk{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:3px}
.risk-number{font-size:20px;font-weight:850;direction:ltr;unicode-bidi:isolate}
.risk-track{height:6px;border-radius:20px;background:#2b3b48;overflow:hidden;margin-top:7px;position:relative}
.risk-fill{height:100%;border-radius:20px;position:absolute;right:0;top:0}
.risk-threshold{position:absolute;top:-2px;bottom:-2px;width:2px;background:#fff;z-index:2;opacity:.85}
.machine-foot{display:flex;justify-content:space-between;gap:8px;color:var(--muted);font-size:11px;margin-top:5px}
.detail-top{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}
.detail-risk{font-size:34px;font-weight:900;line-height:1.4;direction:ltr;unicode-bidi:isolate}
.sensor-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-top:14px}
.sensor{background:#101a23;border:1px solid #263846;border-radius:10px;padding:9px 11px;min-width:0}
.sensor-label{font-size:10px;color:var(--muted)}
.sensor-value{font-size:15px;font-weight:750;margin-top:2px;direction:ltr;unicode-bidi:isolate;text-align:right}
.sensor-value small{font-size:10px;color:var(--muted);font-weight:500}
.progress-wrap{display:flex;justify-content:space-between;gap:12px;align-items:center;margin-top:10px}
.progress-track{height:8px;background:#293b49;border-radius:20px;overflow:hidden;flex:1}
.progress-fill{height:100%;background:linear-gradient(90deg,#2d929d,#67d3cc);border-radius:20px;transition:width .2s}
.history-grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.q-table__container{background:transparent!important;box-shadow:none!important;direction:rtl}
.q-table{background:transparent!important;color:var(--text)!important}
.q-table th,.q-table td{text-align:right!important;font-size:12px!important}
.q-table thead tr{background:#172632}
.q-table tbody tr{background:transparent!important}
.q-table tbody td{border-color:#263746!important}
.q-btn{border-radius:9px;font-weight:700;letter-spacing:0;min-height:40px}
.q-field--outlined .q-field__control:before{border-color:#354958}
.q-field__native,.q-field__input,.q-field__label{color:var(--text)!important}
.q-radio__label{font-size:12px}
.alert-critical{color:#ffaaa3}.alert-warning{color:#f1ca7d}.alert-info{color:#8bd5dc}
.empty-state{color:var(--muted);font-size:12px;padding:14px 4px;text-align:center}
@media(max-width:1100px){.main-grid{grid-template-columns:1fr}.control-panel{grid-template-columns:1fr 1fr}.control-actions{grid-column:1/-1}}
@media(max-width:760px){.shell{padding:13px}.kpis{grid-template-columns:repeat(3,minmax(0,1fr))}.control-panel{grid-template-columns:1fr}.history-grid{grid-template-columns:1fr}}
@media(max-width:520px){.machine-grid{grid-template-columns:1fr}.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.brand h1{font-size:17px}.panel{padding:13px}}
</style>
"""


class Dashboard:
    """A per-browser view over the single server-wide simulation controller."""

    def __init__(self) -> None:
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
                        raw_html("<h1>مرکز پایش و نگهداری هوشمند</h1>")
                        ui.label("دوقلوی دیجیتال سلول ماشین‌کاری · چهار دستگاه فرز").classes("muted")
                with ui.element("div").classes("top-meta"):
                    self.run_badge = ui.label("● آماده به کار").classes("live-pill")
                    self.clock = ui.label().classes("muted")

            self.build_controls()
            self.build_kpis()

            with ui.element("div").classes("main-grid"):
                with ui.element("section").classes("panel"):
                    with ui.element("div"):
                        ui.label("نمای ترکیبی کارگاه").classes("section-title")
                        ui.label("برای مشاهده جزئیات هر دستگاه، کارت آن را انتخاب کنید.").classes("section-sub")
                    with ui.element("div").classes("machine-grid"):
                        for machine in MACHINES:
                            self.build_machine_card(machine)

                with ui.element("section").classes("panel"):
                    self.build_machine_detail()

            with ui.element("div").classes("history-grid"):
                with ui.element("section").classes("panel"):
                    ui.label("هشدارهای اجرای جاری").classes("section-title")
                    ui.label("رخدادهای ثبت‌شده توسط موتور پیش‌بینی و تشخیص خرابی").classes("section-sub")
                    self.alert_table = ui.table(
                        columns=[
                            {"name": "step", "label": "گام", "field": "step", "align": "right"},
                            {"name": "machine", "label": "دستگاه", "field": "machine", "align": "right"},
                            {"name": "severity", "label": "شدت", "field": "severity", "align": "right"},
                            {"name": "message", "label": "شرح هشدار", "field": "message", "align": "right"},
                        ],
                        rows=[],
                    ).props('flat wrap-cells hide-pagination no-data-label="هشداری ثبت نشده است"').classes("w-full")

                with ui.element("section").classes("panel"):
                    ui.label("سوابق تعمیرات اجرای جاری").classes("section-title")
                    ui.label("تعمیرات پیشگیرانه و اصلاحی، دستی و خودکار").classes("section-sub")
                    self.maintenance_table = ui.table(
                        columns=[
                            {"name": "step", "label": "گام", "field": "step", "align": "right"},
                            {"name": "machine", "label": "دستگاه", "field": "machine", "align": "right"},
                            {"name": "kind", "label": "نوع تعمیر", "field": "kind", "align": "right"},
                            {"name": "mode", "label": "روش", "field": "mode", "align": "right"},
                            {"name": "wear", "label": "فرسودگی", "field": "wear", "align": "right"},
                        ],
                        rows=[],
                    ).props('flat wrap-cells hide-pagination no-data-label="هنوز تعمیری ثبت نشده است"').classes("w-full")

        with ui.dialog() as self.stop_dialog, ui.card().classes("bg-slate-900 text-white"):
            ui.label("توقف کامل اجرای جاری؟").classes("text-lg font-bold")
            ui.label("اجرای فعلی با وضعیت توقف در تاریخچه ذخیره می‌شود؛ برای ادامه باید اجرای جدیدی آغاز کنید.").classes("text-sm text-slate-300")
            with ui.row().classes("w-full justify-end"):
                ui.button("بازگشت", on_click=self.stop_dialog.close).props("flat")
                ui.button("توقف کامل", on_click=self.stop_run, color="negative")

    def build_controls(self) -> None:
        with ui.element("section").classes("panel control-panel"):
            with ui.element("div").classes("control-group"):
                ui.label("کنترل شبیه‌سازی").classes("section-title")
                self.run_config_label = ui.label("اجرای کنترل‌شده · تعداد گام قابل انتخاب · Seed = ۱").classes("section-sub")
                self.progress_text = ui.label("هنوز اجرایی آغاز نشده است").classes("muted")
                self.progress_bar = raw_html(
                    '<div class="progress-track" style="margin-top:7px">'
                    '<div class="progress-fill" style="width:0%"></div></div>'
                )
            with ui.element("div").classes("control-group"):
                ui.label("سیاست تعمیرات").classes("section-title")
                self.mode_select = ui.radio(
                    {"manual": "دستی با تأیید اپراتور", "automatic": "تعمیر خودکار"},
                    value="manual",
                    on_change=self.change_mode,
                ).props("inline color=teal")
            with ui.element("div").classes("control-group"):
                ui.label("تعداد گام‌های شبیه‌سازی").classes("section-title")
                self.steps_input = ui.number(
                    label="تعداد گام برای اجرای جدید",
                    value=DEFAULT_TOTAL_STEPS,
                    min=1,
                    max=MAX_TOTAL_STEPS,
                    step=1,
                ).props("outlined dense").classes("w-full")
                ui.label("محدوده مجاز: ۱ تا ۱۰٬۰۰۰ گام").classes("muted")
            with ui.element("div").classes("control-group"):
                ui.label("فاصله زمانی هر گام").classes("section-title")
                self.speed_select = ui.select(
                    options=list(SPEED_OPTIONS.keys()),
                    value=DEFAULT_SPEED_LABEL,
                    on_change=self.change_speed,
                ).props("outlined dense options-dense").classes("w-full")
            with ui.element("div").classes("control-actions"):
                self.start_button = ui.button("شروع اجرای جدید", icon="play_arrow", on_click=self.start_run, color="positive")
                self.pause_button = ui.button("توقف موقت", icon="pause", on_click=self.pause_run).props("outline")
                self.resume_button = ui.button("ادامه اجرا", icon="play_circle", on_click=self.resume_run).props("outline")
                self.stop_button = ui.button("توقف کامل", icon="stop", on_click=self.ask_stop).props("outline color=negative")

    def build_kpis(self) -> None:
        definitions = [
            ("total", "تعداد دستگاه‌ها", "#57c4cc"),
            ("active", "دستگاه‌های فعال", "#42bd8b"),
            ("stopped", "دستگاه‌های متوقف", "#ef6b61"),
            ("alerts", "هشدارهای باز", "#e7ad4d"),
            ("risk", "میانگین ریسک", "#d4e4ee"),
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
                    ui.label(machine["name"]).classes("machine-name")
                    ui.label(f'{machine["zone"]} · تیپ {machine["type"]}').classes("machine-zone")
                status = ui.label("در انتظار شروع").classes("machine-status")
            image = raw_html(mill_svg("#8293a5", machine["type"]))
            with ui.element("div").classes("machine-risk"):
                ui.label("احتمال خرابی").classes("muted")
                risk = ui.label("—").classes("risk-number")
            track = raw_html('<div class="risk-track"><div class="risk-fill" style="width:0%;background:#8293a5"></div></div>')
            foot = ui.label("داده سنسوری هنوز دریافت نشده است").classes("machine-foot")
        self.cards[machine["id"]] = {
            "card": card, "status": status, "image": image,
            "risk": risk, "track": track, "foot": foot,
        }

    def build_machine_detail(self) -> None:
        with ui.element("div").classes("detail-top"):
            with ui.element("div"):
                self.detail_name = ui.label("فرز ۰۱").classes("section-title")
                self.detail_meta = ui.label("ناحیه A · تیپ دستگاه").classes("section-sub")
            self.detail_status = ui.label("در انتظار شروع").classes("machine-status")
        with ui.element("div").classes("line").style("display:flex;justify-content:space-between;align-items:center;margin-top:14px"):
            ui.label("احتمال خرابی").classes("muted")
            self.detail_risk = ui.label("—").classes("detail-risk")
        self.detail_track = raw_html('<div class="risk-track"><div class="risk-fill" style="width:0%;background:#8293a5"></div></div>')
        self.detail_pending = ui.label("با شروع شبیه‌سازی، داده‌های واقعی موتور در این بخش نمایش داده می‌شوند.").classes("section-sub")
        self.sensor_values: dict[str, Any] = {}
        sensor_defs = [
            ("rpm", "سرعت چرخش", "rpm", 0),
            ("torque", "گشتاور", "Nm", 1),
            ("wear", "فرسودگی ابزار", "min", 1),
            ("power_w", "توان", "W", 0),
            ("air_temp", "دمای محیط", "K", 1),
            ("process_temp", "دمای فرایند", "K", 1),
            ("temp_diff_k", "اختلاف دما", "K", 1),
            ("strain", "تنش ابزار", "—", 1),
        ]
        with ui.element("div").classes("sensor-grid"):
            for key, label, unit, decimals in sensor_defs:
                with ui.element("div").classes("sensor"):
                    ui.label(label).classes("sensor-label")
                    self.sensor_values[key] = ui.label("—").classes("sensor-value")
        self.approve_button = ui.button(
            "تأیید تعمیر دستگاه", icon="build", on_click=self.approve_selected_maintenance,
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
                raise ValueError("تعداد گام‌ها را مشخص کنید.")
            numeric_steps = float(raw_steps)
            if not numeric_steps.is_integer():
                raise ValueError("تعداد گام باید عدد صحیح باشد.")
            total_steps = int(numeric_steps)
            if not 1 <= total_steps <= MAX_TOTAL_STEPS:
                raise ValueError(f"تعداد گام باید بین ۱ و {fa_num(MAX_TOTAL_STEPS)} باشد.")

            await self.controller.start_new_run(total_steps=total_steps)
            self.run_config_label.text = (
                f"اجرای کنترل‌شده · {fa_num(total_steps)} گام · Seed = ۱"
            )
            ui.notify(f"اجرای جدید با {fa_num(total_steps)} گام آغاز شد.", type="positive")
            self.refresh()
        except Exception as exc:
            ui.notify(f"شروع شبیه‌سازی ناموفق بود: {exc}", type="negative")

    async def pause_run(self) -> None:
        try:
            await self.controller.pause()
            ui.notify("شبیه‌سازی متوقف شد.", type="info")
            self.refresh()
        except Exception as exc:
            ui.notify(f"توقف موقت انجام نشد: {exc}", type="warning")

    async def resume_run(self) -> None:
        try:
            await self.controller.resume()
            ui.notify("ادامه شبیه‌سازی آغاز شد.", type="positive")
            self.refresh()
        except Exception as exc:
            ui.notify(f"ادامه اجرا ممکن نیست: {exc}", type="warning")

    async def stop_run(self) -> None:
        self.stop_dialog.close()
        try:
            await self.controller.stop()
            ui.notify("اجرای جاری متوقف و در تاریخچه ثبت شد.", type="info")
            self.refresh()
        except Exception as exc:
            ui.notify(f"توقف کامل انجام نشد: {exc}", type="negative")

    async def change_mode(self, event) -> None:
        try:
            await self.controller.set_repair_mode(event.value)
            mode_text = "دستی" if event.value == "manual" else "خودکار"
            ui.notify(f"سیاست تعمیرات به حالت {mode_text} تغییر کرد.", type="info")
            self.refresh()
        except Exception as exc:
            ui.notify(f"تغییر سیاست تعمیرات انجام نشد: {exc}", type="negative")

    async def change_speed(self, event) -> None:
        try:
            interval = SPEED_OPTIONS.get(event.value)
            if interval is None:
                raise ValueError(f"سرعت انتخاب‌شده نامعتبر است: {event.value}")
            await self.controller.set_interval(interval)
            ui.notify("سرعت اجرای شبیه‌سازی تغییر کرد.", type="info")
        except Exception as exc:
            ui.notify(f"تغییر سرعت انجام نشد: {exc}", type="negative")

    async def approve_selected_maintenance(self) -> None:
        snapshot = self.controller.snapshot()
        state = next(
            (item for item in snapshot["machines"] if item["machine_id"] == self.selected),
            None,
        )
        if not state or not state.get("pending_maintenance"):
            ui.notify("برای این دستگاه تعمیر در انتظار تأیید وجود ندارد.", type="warning")
            return
        try:
            await self.controller.approve_maintenance(self.selected, operator="اپراتور")
            ui.notify(f"تعمیر دستگاه فرز {fa_num(f'{self.selected:02d}')} تأیید و ثبت شد.", type="positive")
            self.refresh()
        except Exception as exc:
            ui.notify(f"ثبت تعمیر انجام نشد: {exc}", type="negative")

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
                    f"اجرای کنترل‌شده · {fa_num(total_steps)} گام · Seed = ۱"
                )

            active_count = sum(1 for item in machines.values() if item.get("status") == "active")
            stopped_count = sum(1 for item in machines.values() if item.get("status") == "stopped")
            risks = [float(item.get("last_risk", 0.0)) for item in machines.values()]
            average_risk = sum(risks) / len(risks) if risks else None

            alerts, maintenance, open_alerts = read_run_history(run_id)
            self.kpis["total"].text = fa_num("4")
            self.kpis["active"].text = fa_num(str(active_count)) if machines else "—"
            self.kpis["stopped"].text = fa_num(str(stopped_count)) if machines else "—"
            self.kpis["alerts"].text = fa_num(str(open_alerts)) if run_id else "۰"
            self.kpis["risk"].text = f"{fmt_value(average_risk * 100, 1)}٪" if average_risk is not None else "—"

            progress = min(100.0, 100.0 * step_index / total_steps) if total_steps else 0.0
            self.progress_text.text = (
                f"گام {fa_num(step_index)} از {fa_num(total_steps)} · "
                f"{fa_num(f'{progress:.1f}')}٪"
                if run_id else "هنوز اجرایی آغاز نشده است"
            )
            self.progress_bar.set_content(
                f'<div class="progress-track" style="margin-top:7px">'
                f'<div class="progress-fill" style="width:{progress:.2f}%"></div></div>'
            )

            state_labels = {
                "idle": ("● آماده به کار", "live-pill"),
                "running": ("● شبیه‌سازی در حال اجرا", "live-pill"),
                "paused": ("● شبیه‌سازی متوقف", "live-pill"),
                "completed": ("● اجرا تکمیل شد", "live-pill"),
                "stopped": ("● اجرا متوقف شد", "live-pill"),
                "error": ("● خطا در اجرا", "live-pill"),
            }
            badge_text, _ = state_labels.get(controller_state, ("● وضعیت نامشخص", "live-pill"))
            if controller_state == "paused" and self.engine.all_machines_stopped:
                badge_text = "● توقف؛ منتظر تأیید تعمیر اپراتور"
            self.run_badge.text = badge_text
            self.clock.text = jalali(datetime.now())

            for machine in MACHINES:
                mid = machine["id"]
                state = machines.get(mid)
                card = self.cards[mid]
                status_text, color = machine_status(state, threshold)
                card["status"].text = status_text
                card["status"].style(
                    f"color:{color};background:{color}18;border:1px solid {color}55"
                )
                risk = float(state.get("last_risk", 0.0)) if state else None
                card["risk"].text = f"{fmt_value(risk * 100, 1)}٪" if risk is not None else "—"
                fill = min(100.0, max(0.0, (risk or 0.0) * 100.0))
                card["track"].set_content(
                    f'<div class="risk-track"><div class="risk-fill" style="width:{fill:.1f}%;background:{color}"></div>'
                    f'<div class="risk-threshold" style="right:{threshold*100:.1f}%"></div></div>'
                )
                card["image"].set_content(mill_svg(color, machine["type"]))
                card["foot"].text = (
                    f"فرسودگی: {fmt_value(state.get('wear'), 1)} دقیقه · "
                    f"شماره ابزار: {fa_num(state.get('tool_index', 0))}"
                    if state else "داده سنسوری هنوز دریافت نشده است"
                )
                card["card"].classes(
                    add="selected" if mid == self.selected else "",
                    remove="" if mid == self.selected else "selected",
                )

            self.update_detail(machines.get(self.selected), threshold)
            self.update_tables(alerts, maintenance)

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
            # A transient refresh error must not kill the browser's timer.
            self.run_badge.text = "● خطا در به‌روزرسانی"
            print(f"[PM-Twin UI refresh] {type(exc).__name__}: {exc}")

    def update_detail(self, state: dict | None, threshold: float) -> None:
        machine = MACHINES[self.selected - 1]
        status_text, color = machine_status(state, threshold)
        self.detail_name.text = machine["name"]
        self.detail_meta.text = f'{machine["zone"]} · تیپ {machine["type"]}'
        self.detail_status.text = status_text
        self.detail_status.style(f"color:{color};background:{color}18;border:1px solid {color}55")
        risk = float(state.get("last_risk", 0.0)) if state else None
        self.detail_risk.text = f"{fmt_value(risk * 100, 1)}٪" if risk is not None else "—"
        fill = min(100.0, max(0.0, (risk or 0.0) * 100.0))
        self.detail_track.set_content(
            f'<div class="risk-track"><div class="risk-fill" style="width:{fill:.1f}%;background:{color}"></div>'
            f'<div class="risk-threshold" style="right:{threshold*100:.1f}%"></div></div>'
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
            label.text = f"{fmt_value(value, decimals[key])} {units[key]}".strip() if value is not None else "—"

        run_open = self.controller.snapshot().get("controller_state") in {"running", "paused"}
        if state and state.get("pending_maintenance") and not run_open:
            self.detail_pending.text = "این اجرا بسته شده است؛ تعمیر معطل‌مانده دیگر قابل ثبت نیست."
            self.approve_button.set_visibility(False)
        elif state and state.get("pending_maintenance"):
            kind = "پیشگیرانه" if state["pending_maintenance"] == "preventive" else "اصلاحی"
            self.detail_pending.text = f"تعمیر {kind} برای این دستگاه در انتظار تأیید اپراتور است."
            self.approve_button.set_visibility(True)
        elif state and reading_predates_repair(state):
            self.detail_pending.text = "ریسک و داده‌های نمایش‌داده‌شده مربوط به قبل از تعمیر هستند."
            self.approve_button.set_visibility(False)
        elif state and state.get("status") == "stopped":
            self.detail_pending.text = "دستگاه متوقف است؛ تعمیر آن باید توسط اپراتور تأیید شود."
            self.approve_button.set_visibility(False)
        elif reading:
            self.detail_pending.text = f"آخرین داده مربوط به گام {fa_num(self.engine.step_index)} است."
            self.approve_button.set_visibility(False)
        else:
            self.detail_pending.text = "با شروع شبیه‌سازی، داده‌های سنسوری و ریسک پیش‌بینی‌شده نمایش داده می‌شوند."
            self.approve_button.set_visibility(False)

        if self.controller.snapshot().get("controller_state") == "paused" and self.engine.all_machines_stopped:
            self.resume_hint.text = "همه دستگاه‌ها متوقف‌اند؛ پس از تأیید تعمیر دستگاه‌های معطل، اجرا را ادامه دهید."
        else:
            self.resume_hint.text = ""

    def update_tables(self, alerts: list[dict], maintenance: list[dict]) -> None:
        alert_rows = []
        for row in alerts:
            severity_map = {"critical": "بحرانی", "warning": "هشدار", "info": "اطلاع"}
            alert_rows.append({
                "step": fa_num(row["step"] + 1),
                "machine": "فرز " + fa_num(f"{row['machine_id']:02d}"),
                "severity": severity_map.get(row["severity"], row["severity"]),
                "message": row["message"],
            })
        self.alert_table.rows = alert_rows
        self.alert_table.update()

        maintenance_rows = []
        for row in maintenance:
            kind = "پیشگیرانه" if row["maintenance_type"] == "preventive" else "اصلاحی"
            mode = "خودکار" if row["repair_mode"] == "automatic" else "دستی"
            maintenance_rows.append({
                "step": fa_num(row["step"] + 1),
                "machine": "فرز " + fa_num(f"{row['machine_id']:02d}"),
                "kind": kind,
                "mode": mode,
                "wear": fmt_value(row["wear_before"], 1),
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

@ui.page("/")
def main_page() -> None:
    ui.add_head_html(CSS)
    ui.colors(primary="#56c2c8", positive="#42bd8b", negative="#ef6b61", warning="#e7ad4d")
    Dashboard()


ui.run(
    title="مرکز پایش و نگهداری هوشمند | PM-Twin",
    host="127.0.0.1",
    port=8081,
    reload=False,
    show=True,
    dark=True,
    language="fa-IR",
)
