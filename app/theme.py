"""Dashboard stylesheet."""
CSS = """
<style>
@font-face{font-family:VazirLocal;src:url('/static/Vazirmatn.woff2') format('woff2');font-display:swap}
:root{
 --bg:#12161A;--surface:#1B2127;--surface2:#222A32;--line:#2E3740;
 --text:#edf3f7;--muted:#9AA7B2;--accent:#5BB8C9;--good:#9AA7B2;
 --warn:#F2B134;--bad:#E5484D;--radius:15px;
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
.kpi:before{content:'';position:absolute;inset-inline-start:0;top:13px;bottom:13px;width:3px;background:var(--kpi)}
.kpi-label{font-size:11px;color:var(--muted)}
.kpi-value{font-size:25px;font-weight:850;line-height:1.6;color:var(--kpi);font-variant-numeric:tabular-nums}
.main-grid{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(360px,.85fr);gap:16px;align-items:start}
.machine-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:14px}
.machine-card{background:#111c26;border:1px solid #2a3b49;border-radius:13px;padding:12px;cursor:pointer;min-width:0;transition:border-color .15s,background .15s,transform .15s}
.machine-card:hover{border-color:#4b98a1;transform:translateY(-1px)}
.machine-card.selected{border:1.5px solid var(--accent);background:#142832;box-shadow:inset 0 0 0 1px #5BB8C922}
.machine-head{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
.machine-name{font-size:14px;font-weight:800}
.machine-zone{font-size:11px;color:var(--muted);margin-top:2px}
.machine-status{font-size:11px;font-weight:700;border-radius:30px;padding:3px 8px;white-space:nowrap}
.machine-risk{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:3px}
.risk-number{font-size:20px;font-weight:850;direction:ltr;unicode-bidi:isolate}
.risk-track{height:6px;border-radius:20px;background:#2b3b48;overflow:hidden;margin-top:7px;position:relative}
.risk-fill{height:100%;border-radius:20px;position:absolute;inset-inline-start:0;top:0}
.risk-threshold{position:absolute;top:-2px;bottom:-2px;width:2px;background:#fff;z-index:2;opacity:.85}
.machine-foot{display:flex;justify-content:space-between;gap:8px;color:var(--muted);font-size:11px;margin-top:5px}
.detail-top{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}
.detail-risk{font-size:34px;font-weight:900;line-height:1.4;direction:ltr;unicode-bidi:isolate}
.sensor-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-top:14px}
.sensor{background:#101a23;border:1px solid #263846;border-radius:10px;padding:9px 11px;min-width:0}
.sensor-label{font-size:10px;color:var(--muted)}
.sensor-value{font-size:15px;font-weight:750;margin-top:2px;direction:ltr;unicode-bidi:isolate;text-align:start}
.sensor-value small{font-size:10px;color:var(--muted);font-weight:500}
.progress-wrap{display:flex;justify-content:space-between;gap:12px;align-items:center;margin-top:10px}
.progress-track{height:8px;background:#293b49;border-radius:20px;overflow:hidden;flex:1}
.progress-fill{height:100%;background:linear-gradient(90deg,#2d929d,#67d3cc);border-radius:20px;transition:width .2s}
.history-grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.q-table__container{background:transparent!important;box-shadow:none!important;direction:rtl}
.q-table{background:transparent!important;color:var(--text)!important}
.q-table th,.q-table td{text-align:start!important;font-size:12px!important}
.q-table thead tr{background:#172632}
.q-table tbody tr{background:transparent!important}
.q-table tbody td{border-color:#2E3740!important}
.q-btn{border-radius:9px;font-weight:700;letter-spacing:0;min-height:40px}
.q-field--outlined .q-field__control:before{border-color:#354958}
.q-field__native,.q-field__input,.q-field__label{color:var(--text)!important}
.q-radio__label{font-size:12px}
.alert-critical{color:#ffaaa3}.alert-warning{color:#f1ca7d}.alert-info{color:#8bd5dc}
.empty-state{color:var(--muted);font-size:12px;padding:14px 4px;text-align:center}
@media(max-width:1100px){.main-grid{grid-template-columns:1fr}.control-panel{grid-template-columns:1fr 1fr}.control-actions{grid-column:1/-1}}
@media(max-width:760px){.shell{padding:13px}.kpis{grid-template-columns:repeat(3,minmax(0,1fr))}.control-panel{grid-template-columns:1fr}.history-grid{grid-template-columns:1fr}}
@media(max-width:520px){.machine-grid{grid-template-columns:1fr}.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.brand h1{font-size:17px}.panel{padding:13px}}
.kpi,.panel{box-shadow:0 10px 30px #0004}.panel{background:linear-gradient(160deg,#1E252C,#181D23)}
.live-pill{border-color:#5BB8C966;background:#5BB8C91a;color:#9fe0ea}.live-pill.paused{border-color:#F2B13466;background:#F2B1341a;color:#F2B134}
.live-pill.error{border-color:#E5484D66;background:#E5484D1a;color:#ff9a9d}.sim-pill{border:1px dashed #F2B134;color:#F2B134;border-radius:30px;padding:4px 12px;font-size:12px}
.lang-link{color:#5BB8C9;font-size:12px}.chooser{min-height:100vh;width:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:20px;text-align:center}
.q-btn:focus-visible,.lang-link:focus-visible{outline:2px solid #5BB8C9}
</style>
"""
