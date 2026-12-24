"""Trend chart for the selected machine (read-only)."""
from nicegui import ui

METRICS = {"risk": "ریسک (٪)", "torque": "گشتاور", "rpm": "سرعت چرخش", "wear": "فرسودگی ابزار", "process_temp": "دمای فرایند"}


class TrendChart:
    def __init__(self, t, repository, threshold: float) -> None:
        self.t, self.repository, self.threshold, self.key = t, repository, threshold, None
        with ui.element("section").classes("panel"):
            ui.label(t("روند دستگاه منتخب")).classes("section-title")
            self.metric = ui.toggle({k: t(v) for k, v in METRICS.items()}, value="risk").props("no-caps unelevated")
            self.chart = ui.echart({
                "backgroundColor": "transparent", "tooltip": {"trigger": "axis"},
                "grid": {"left": 55, "right": 25, "top": 20, "bottom": 30},
                "xAxis": {"type": "category", "data": []},
                "yAxis": {"type": "value", "scale": True, "splitLine": {"lineStyle": {"color": "#2E3740"}}},
                "series": [{"type": "line", "data": [], "showSymbol": False, "smooth": False,
                            "lineStyle": {"color": "#5BB8C9"}, "areaStyle": {"color": "#5BB8C922"}}],
            }).classes("w-full").style("height:270px;direction:ltr")

    def update(self, run_id: str | None, machine_id: int) -> None:
        rows = self.repository.get_machine_history(run_id, machine_id) if run_id else []
        metric = self.metric.value
        key = (run_id, machine_id, metric, rows[-1]["step"] if rows else None)
        if key == self.key:
            return
        self.key = key
        scale = 100 if metric == "risk" else 1
        series = self.chart.options["series"][0]
        series["data"] = [None if r[metric] is None else round(r[metric] * scale, 2) for r in rows]
        series["markLine"] = {"symbol": "none", "lineStyle": {"color": "#E5484D"}, "data": (
            [{"yAxis": round(self.threshold * 100, 2), "name": self.t("آستانه")}] if metric == "risk" else [])}
        self.chart.options["yAxis"].update({"min": 0, "max": 100} if metric == "risk" else {"min": None, "max": None})
        self.chart.options["xAxis"]["data"] = [r["step"] + 1 for r in rows]
        self.chart.update()
