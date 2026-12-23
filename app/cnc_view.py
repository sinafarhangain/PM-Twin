"""Visual layer for the CNC machines. Changes presentation only."""
from nicegui import ui

LAMPS = ("#ef6b61", "#e7ad4d", "#42bd8b")  # red, amber, green (same as dashboard)


def mill_svg(color: str, machine_type: str) -> str:
    """Enclosed vertical machining center with a three-lamp andon tower."""
    tower = "".join(
        f'<rect class="{"c-lamp" if color == c else ""}" x="242" y="{4 + i * 8}" width="14" height="7" rx="2" '
        f'fill="{c}" opacity="{1 if color == c else .2}"/>'
        for i, c in enumerate(LAMPS)
    )
    keys = "".join(
        f'<rect x="{213 + c * 11}" y="{93 + r * 8}" width="8" height="5" rx="1" fill="#41545f"/>'
        for r in range(2) for c in range(3)
    )
    chips = "".join(
        f'<circle class="c-chip" cx="121" cy="119" r="1.4" fill="#ffd27a" '
        f'style="--x:{x}px;--y:{y}px;animation-delay:{i * .11:.2f}s"/>'
        for i, (x, y) in enumerate(((-22, -10), (-16, 7), (19, -12), (24, 5), (10, -17)))
    )
    return f"""
<svg class="cnc" viewBox="0 0 320 194" role="img" aria-label="ماشین فرز CNC">
<defs>
 <linearGradient id="cncBody" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d5dde2"/><stop offset="1" stop-color="#8799a5"/></linearGradient>
 <linearGradient id="cncMetal" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#5d7380"/><stop offset=".45" stop-color="#cbd7de"/><stop offset="1" stop-color="#4c606d"/></linearGradient>
</defs>
<ellipse cx="163" cy="185" rx="145" ry="7" fill="#000" opacity=".4"/>
<path d="M34 40 60 26H288L262 40Z" fill="#e4eaee"/>
<path d="M262 40 288 26V164L262 178Z" fill="#506471"/>
<path d="M269 62 282 55M269 70 282 63M269 78 282 71M269 86 282 79" stroke="#2b3c47" stroke-width="2"/>
<path d="M249 34V27" stroke="#aab8c1" stroke-width="4"/>{tower}
<rect x="34" y="40" width="228" height="138" rx="4" fill="url(#cncBody)"/>
<rect x="34" y="40" width="228" height="13" fill="#22343f"/>
<rect x="34" y="53" width="228" height="3" fill="{color}"/>
<text x="46" y="50" fill="#dce7ed" font-size="8" font-family="sans-serif" direction="ltr">VMC · TYPE {machine_type}</text>
<rect x="44" y="62" width="154" height="92" rx="7" fill="#3c4f5b"/>
<rect x="49" y="67" width="144" height="82" rx="4" fill="#0b151d"/>
<path d="M49 80H193M49 94H193M85 67V149M157 67V149" stroke="#1b2b36"/>
<rect x="99" y="67" width="44" height="22" fill="url(#cncMetal)"/>
<rect x="108" y="89" width="26" height="10" rx="2" fill="url(#cncMetal)"/>
<path d="M113 99H129L125 106H117Z" fill="#8ea1ad"/>
<rect x="118" y="106" width="6" height="14" fill="#e6eef2"/>
<path class="c-flute" d="M121 106V120" stroke="#56707f" stroke-width="6"/>
<g class="c-table">
 <path d="M97 120H147V129H97Z" fill="#c9a867"/><path d="M97 120H147V122H97Z" fill="#ead293"/>
 <path d="M89 118H97V131H89ZM147 118H155V131H147Z" fill="#738894"/>
 <rect x="68" y="130" width="108" height="9" rx="1" fill="url(#cncMetal)"/>
 <path d="M74 133H170M74 136H170" stroke="#2f424e"/>
</g>
<path d="M96 139H148L154 149H90Z" fill="#2a3d49"/>
<path d="M176 67V84L151 98" fill="none" stroke="#8496a1" stroke-width="4" stroke-linejoin="round"/>
<path class="c-cool" d="M150 99 124 118" fill="none" stroke="#79d8e8" stroke-width="2.5" stroke-dasharray="3 3"/>
{chips}
<path d="M60 143 100 72M72 145 96 103" stroke="#fff" stroke-width="5" opacity=".06"/>
<rect x="186" y="92" width="4" height="34" rx="2" fill="#c3d0d8"/>
<rect x="206" y="62" width="48" height="92" rx="5" fill="#263944"/>
<rect x="211" y="67" width="38" height="22" rx="2" fill="#071016"/>
<path d="M215 73H237M215 78H244M215 83H230" stroke="{color}" stroke-width="1.8"/>
{keys}
<circle cx="219" cy="126" r="7" fill="#e5c13f"/><circle cx="219" cy="126" r="4.5" fill="#d8483d"/>
<circle cx="240" cy="126" r="4.5" fill="#3ea978"/>
<path d="M214 142H246" stroke="#566b78" stroke-width="3"/>
<path d="M46 161H198V172H46Z" fill="#657986"/><path d="M106 166H140" stroke="#d5dde2" stroke-width="2.5"/>
<path d="M42 178H62V185H42ZM234 178H254V185H234Z" fill="#35464f"/>
</svg>"""


CNC_CSS = """
<style>
.cnc{display:block;width:100%;height:auto;max-height:235px;margin:8px 0;direction:ltr}
.machine-card .cnc{background:radial-gradient(ellipse at 50% 90%,#27414f 0,transparent 70%);border-radius:10px}
.c-chip,.c-cool{opacity:0}
.run .c-table{animation:cnc-feed 2.4s ease-in-out infinite alternate}
.run .c-flute{stroke-dasharray:2 2;animation:cnc-flow .2s linear infinite}
.run .c-cool{opacity:.9;animation:cnc-flow .5s linear infinite}
.run .c-chip{animation:cnc-chip .65s ease-out infinite}
.alert .c-lamp{animation:cnc-blink 1s steps(2,start) infinite}
@keyframes cnc-feed{from{transform:translateX(-13px)}to{transform:translateX(13px)}}
@keyframes cnc-flow{to{stroke-dashoffset:-12}}
@keyframes cnc-chip{0%{opacity:1;transform:translate(0,0)}100%{opacity:0;transform:translate(var(--x),var(--y))}}
@keyframes cnc-blink{to{opacity:.2}}
@media(prefers-reduced-motion:reduce){.cnc *{animation:none!important}}
</style>
"""


def upgrade(dashboard_class) -> None:
    """Add a large view of the selected machine, plus running/alert animation."""
    build_detail = dashboard_class.build_machine_detail
    refresh = dashboard_class.refresh

    def new_build_detail(self):
        self.detail_box = ui.element("div").classes("w-full")
        with self.detail_box:
            self.detail_image = ui.html("", **_html_args()).classes("w-full")
        build_detail(self)

    def new_refresh(self):
        refresh(self)
        snapshot = self.controller.snapshot()
        running = snapshot.get("controller_state") == "running"
        states = {s["machine_id"]: s for s in snapshot.get("machines", [])}
        for mid, card in self.cards.items():
            state = states.get(mid, {})
            flags = {
                "run": running and state.get("status") == "active",
                "alert": bool(state.get("pending_maintenance")) or state.get("status") == "stopped",
            }
            targets = [card["card"]] + ([self.detail_box] if mid == self.selected else [])
            for element in targets:
                for name, on in flags.items():
                    element.classes(add=name if on else "", remove="" if on else name)
        self.detail_image.set_content(self.cards[self.selected]["image"].content)

    dashboard_class.build_machine_detail = new_build_detail
    dashboard_class.refresh = new_refresh


def _html_args() -> dict:
    """NiceGUI 3 needs sanitize=False for SVG; older versions reject the argument."""
    import inspect
    return {"sanitize": False} if "sanitize" in inspect.signature(ui.html).parameters else {}
