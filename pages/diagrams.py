"""Diagrams for the Westmarra Iron Pages and wikis (PNG, one palette), uploaded to the media volume.

Usage: python pages/diagrams.py [--no-upload]
Numbers come from model/westmarra.yaml so the diagrams stay consistent with the data.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle  # noqa: E402
import yaml  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402

M = yaml.safe_load((ROOT / "model" / "westmarra.yaml").read_text())
OUT = ROOT / "output" / "diagrams"
VOL = f"{C.MEDIA}/diagrams"

NAVY, LAVA, G1, G2, G3, WHITE = "#0B2026", "#FF3621", "#5A6B75", "#A7B1B7", "#E8ECEE", "#FFFFFF"
TEAL, GOLD, OAK = "#1B7F8C", "#C98A1B", "#7A4E2D"
NODE_COL = {"Geology": OAK, "Mining Operations": GOLD, "Processing": TEAL, "Supply Chain": NAVY, "Mining": LAVA}
plt.rcParams.update({"font.family": ["DM Sans", "Helvetica Neue", "Arial", "DejaVu Sans"], "font.size": 10,
                     "axes.edgecolor": G2, "savefig.facecolor": WHITE})


def canvas(w, h, title, subtitle=None):
    fig, ax = plt.subplots(figsize=(w, h), dpi=150)
    ax.set_xlim(0, w * 10)
    ax.set_ylim(0, h * 10)
    ax.axis("off")
    ax.text(2, h * 10 - 3.2, title, fontsize=15, fontweight="bold", color=NAVY, va="top")
    if subtitle:
        ax.text(2, h * 10 - 7.2, subtitle, fontsize=9.5, color=G1, va="top")
    ax.add_patch(Rectangle((2, h * 10 - 1.2), 14, 0.6, color=LAVA, lw=0))
    ax.text(w * 10 - 2, 1.2, "Westmarra Iron (fictional) | synthetic demo data", fontsize=7.5, color=G2, ha="right")
    return fig, ax


def box(ax, x, y, w, h, text, fc=NAVY, tc=WHITE, fs=9, bold=True, ec=None, r=0.8):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}", fc=fc, ec=ec or fc, lw=1.2))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", color=tc, fontsize=fs, fontweight="bold" if bold else "normal", wrap=True)


def pile(ax, x, y, w, h, text, fc=G3, tc=NAVY, fs=8):
    ax.add_patch(Polygon([(x, y), (x + w, y), (x + w / 2, y + h)], closed=True, fc=fc, ec=G2, lw=1))
    ax.text(x + w / 2, y - 1.6, text, ha="center", va="top", color=tc, fontsize=fs)


def arrow(ax, x1, y1, x2, y2, col=G1, lw=1.6, style="-|>", ms=12, ls="-"):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style, mutation_scale=ms, color=col, lw=lw, linestyle=ls))


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.png", bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)
    return OUT / f"{name}.png"


# ----------------------------------------------------------------------------- 1 value chain
def value_chain():
    fig, ax = canvas(16, 6.2, "Westmarra Iron Value Chain: mine to ship",
                     "Each stage hands ore to the next through an inventory buffer. Lineage keys link every tonne from dig block to cargo.")
    y, h = 26, 11
    stages = [("Pits\n(4 sites)", "Mining Operations"), ("Plants\ncrush, screen,\nbeneficiate", "Processing"), ("Train\nLoad-Out", "Processing"),
              ("Westmarra\nRailway\n6 rakes", "Supply Chain"), ("Car dumpers\nCD1, CD2", "Supply Chain"), ("Shiploaders\nB1, B2", "Supply Chain")]
    xs = [6, 30, 54, 76, 100, 128]
    for (t, node), x in zip(stages, xs):
        box(ax, x, y, 16, h, t, fc=NODE_COL[node], fs=8.8)
    buffers = [(23.5, "ROM pads"), (47.5, "Mine product\nstockpiles"), (117.5, "Port stockyard\n(blend stacks)")]
    for x, t in buffers:
        pile(ax, x, y + 2, 5.5, 6.5, t)
    for a, b in [(22, 23.5), (29, 30), (46, 47.5), (53, 54), (70, 76), (92, 100), (116, 117.5), (123, 128)]:
        arrow(ax, a, y + h / 2, b, y + h / 2)
    box(ax, 150, y, 8, h, "Vessels", fc=G1, fs=8.5)
    arrow(ax, 144, y + h / 2, 150, y + h / 2)
    ax.text(6, y + h + 3, "Geology: block model and grade control set the planned grade of every dig block", color=OAK, fontsize=8.5)
    keys = ["dig_block_id", "mine_stockpile_lot_id", "tlo_event_id", "train_trip_id", "port_stack_id", "cargo_id"]
    kx = [6, 30, 54, 78, 106, 134]
    for i, (k, x) in enumerate(zip(keys, kx)):
        box(ax, x, 9, 20, 5, k, fc=G3, tc=NAVY, fs=8, bold=False)
        if i:
            arrow(ax, kx[i - 1] + 20, 11.5, x, 11.5, col=G2, lw=1)
    ax.text(6, 17, "Lineage keys (shared column names, every table)", color=G1, fontsize=8.5, fontweight="bold")
    for node, col in NODE_COL.items():
        pass
    lx = 92
    for i, (node, col) in enumerate([(k, v) for k, v in NODE_COL.items() if k != "Mining"]):
        ax.add_patch(Rectangle((lx + i * 16, 52.5), 2.2, 2.2, color=col))
        ax.text(lx + i * 16 + 3, 53.6, node, fontsize=7.8, va="center", color=G1)
    return save(fig, "value_chain")


# ----------------------------------------------------------------------------- 2 rail network
def rail_network():
    fig, ax = canvas(16, 6.6, "Westmarra Railway network schematic",
                     f"{M['rail']['mainline_km']} km single-track heavy-haul mainline with crossing loops; the Bindarra Spur leaves the mainline at Wanbirri Junction.")
    x0, x1, y = 8, 152, 42
    sc = (x1 - x0) / M["rail"]["mainline_km"]
    X = lambda km: x0 + km * sc
    ax.plot([x0, x1], [y, y], color=NAVY, lw=4, solid_capstyle="round")
    main = [s for s in M["rail"]["sections"] if not s["id"].startswith("SP")]
    for s in main:
        a, b = s["km"]
        ax.text(X((a + b) / 2), y + 2.2, s["id"], ha="center", fontsize=7.5, color=G1)
    stops = {0: ("Port Calder", LAVA), 205: ("Wanbirri Jn\ncrew depot", TEAL), 288: ("Mt Tallis\nTLO", GOLD), 412: ("Kurra Downs\nTLO", GOLD)}
    loops = sorted({s["km"][0] for s in main} | {main[-1]["km"][1]})
    for km in loops:
        if km in stops:
            continue
        ax.add_patch(Rectangle((X(km) - 0.9, y - 1.1), 1.8, 2.2, fc=WHITE, ec=NAVY, lw=1.4))
    for s in main:
        name = s["to"]
        km = s["km"][1]
        if km in stops:
            continue
        ax.text(X(km), y - 3.2, name.replace(" Loop", "\nLoop"), ha="center", va="top", fontsize=6.8, color=G1)
    for km, (name, col) in stops.items():
        ax.add_patch(plt.Circle((X(km), y), 1.9, color=col, zorder=5))
        ax.text(X(km), y + 5.2, name, ha="center", va="bottom", fontsize=8.5, color=NAVY, fontweight="bold")
        ax.text(X(km) - (5 if km == 205 else 0), y - 7.5, f"km {km}", ha="center", fontsize=7.5, color=G1)
    # spur
    wx = X(205)
    sy1, sy2 = 16, 8
    ax.plot([wx, wx + 10, wx + 32], [y, sy1 + 6, sy1 + 6], color=NAVY, lw=3)
    ax.plot([wx + 32, wx + 52], [sy1 + 6, sy1 + 6], color=NAVY, lw=3)
    for dx, name, km in [(32, "Bindarra TLO\n(spur km 58)", 58), (52, "Yelgan Creek TLO\n(spur km 74)", 74)]:
        ax.add_patch(plt.Circle((wx + dx, sy1 + 6), 1.7, color=GOLD, zorder=5))
        ax.text(wx + dx, sy1 + 3, name, ha="center", va="top", fontsize=7.8, color=NAVY)
    ax.text(wx + 14, sy1 + 8.2, "Bindarra Spur (SP1, SP2): single train at a time", fontsize=7.5, color=G1, ha="left")
    ax.add_patch(Rectangle((8, 9), 1.8, 2.2, fc=WHITE, ec=NAVY, lw=1.4))
    ax.text(11, 10.1, "crossing loop", fontsize=7.5, va="center", color=G1)
    ax.add_patch(plt.Circle((30, 10.1), 1.3, color=GOLD))
    ax.text(32, 10.1, "train load-out (TLO)", fontsize=7.5, va="center", color=G1)
    r = M["rail"]
    ax.text(152, 4.5, f"{r['rakes']} rakes x {r['cars_per_rake']} cars x {r['car_payload_t']} t, {r['locos_per_rake']} locos each | "
            f"target payload {r['tlo_target_t']:,} t | speeds {r['speed_kmh']['loaded']} km/h loaded, {r['speed_kmh']['empty']} km/h empty",
            ha="right", fontsize=7.8, color=G1)
    return save(fig, "rail_network")


# ----------------------------------------------------------------------------- 3 port layout
def port_layout():
    p = M["port"]
    fig, ax = canvas(15, 6.4, "Port Calder layout", "Trains are dumped, stacked into product stacks to a Blend Recipe, reclaimed and loaded to ships at two berths.")
    ax.add_patch(FancyBboxPatch((6, 12), 24, 36, boxstyle="round,pad=0,rounding_size=6", fc=WHITE, ec=NAVY, lw=3))
    ax.text(18, 30, "rail loop\nfrom the\nWestmarra\nRailway", ha="center", va="center", fontsize=8, color=G1)
    for i, d in enumerate(p["car_dumpers"]):
        box(ax, 33, 34 - i * 14, 13, 8, f"{d}\ncar dumper", fc=NAVY, fs=8)
        arrow(ax, 30, 38 - i * 14, 33, 38 - i * 14)
        arrow(ax, 46, 38 - i * 14, 52, 31)
    box(ax, 52, 26, 12, 10, "stackers\n" + ", ".join(p["stackers"]), fc=TEAL, fs=8)
    yard = p["stockyard_kt"]
    for i, (prod, kt) in enumerate(yard.items()):
        yy = 44 - i * 13
        ax.add_patch(Rectangle((68, yy), 38, 8, fc=G3, ec=G2))
        for k in range(4):
            ax.add_patch(Polygon([(70 + k * 9, yy + 0.8), (77 + k * 9, yy + 0.8), (73.5 + k * 9, yy + 7)], fc=WHITE if k == 3 else G2, ec=G1, lw=0.7))
        ax.text(107, yy + 4, f"{prod}\n{kt:,} kt", fontsize=8, va="center", color=NAVY, fontweight="bold")
        arrow(ax, 64, 31, 68, yy + 4, col=G2, lw=1)
        arrow(ax, 116, yy + 4, 120, 31, col=G2, lw=1)
    box(ax, 120, 26, 12, 10, "reclaimers\n" + ", ".join(p["reclaimers"]), fc=TEAL, fs=8)
    for i, (b, v) in enumerate(p["berths"].items()):
        box(ax, 136, 34 - i * 14, 12, 8, f"{v['shiploader']}\nberth {b}", fc=LAVA, fs=8)
        arrow(ax, 132, 31, 136, 38 - i * 14)
    ax.text(142, 7, f"shiploaders {p['shiploader_tph']:,} t/h nominal | Newcastlemax departures inside +/- {p['tide']['window_h']:.0f} h of high water",
            ha="right", fontsize=7.8, color=G1)
    ax.text(6, 7, f"Minimum Stockyard Days of Cover: {p['min_days_of_cover']:.0f} days per product", fontsize=7.8, color=G1)
    return save(fig, "port_layout")


# ----------------------------------------------------------------------------- 4 plant flowsheets
def flowsheets():
    fig, ax = canvas(15, 6.6, "Processing flowsheets", "Dry crush and screen (Kurra Downs, Mt Tallis, Yelgan Creek) and wet beneficiation (Bindarra).")
    def chain(y, steps, col, label):
        ax.text(4, y + 9.5, label, fontsize=9.5, fontweight="bold", color=col)
        x = 4
        for i, s in enumerate(steps):
            w = 15.5
            box(ax, x, y, w, 7, s, fc=col if i not in (0, len(steps) - 1) else G3, tc=WHITE if i not in (0, len(steps) - 1) else NAVY, fs=7.8)
            if i:
                arrow(ax, x - 3, y + 3.5, x, y + 3.5)
            x += w + 3
    chain(38, ["ROM pad", "Primary\ncrusher", "Secondary &\ntertiary crushing", "Screens", "Lump and fines\nstockpiles", "Train\nLoad-Out", "Rail"], TEAL, "Dry crush and screen")
    chain(14, ["ROM pad", "Primary\ncrusher", "Scrubber", "Jigs and\ncyclones", "Dewatering", "Fines product\nstockpile", "Train\nLoad-Out"], NAVY, "Bindarra wet beneficiation")
    b = M["beneficiation_upgrade"]
    ax.text(4, 8, f"Bindarra mass yield {M['sites']['BIN']['plant']['yield'] * 100:.0f}%. Typical upgrade: Fe +{b['Fe']}, SiO2 {b['SiO2']}, Al2O3 {b['Al2O3']}, LOI {b['LOI']} (percentage points); rejects go to tailings.",
            fontsize=8, color=G1)
    ax.text(4, 33, "Lump fraction: Kurra Downs {:.0f}%, Mt Tallis {:.0f}%; when the lump pad is full, lump is crushed to fines.".format(
        M["sites"]["KUR"]["plant"]["lump_fraction"] * 100, M["sites"]["TAL"]["plant"]["lump_fraction"] * 100), fontsize=8, color=G1)
    return save(fig, "plant_flowsheets")


# ----------------------------------------------------------------------------- 5 time usage model
def time_usage():
    fig, ax = canvas(14, 5.6, "Equipment Time Usage Model", "How calendar time breaks down for mining fleet and plants, and the KPIs built on it.")
    rows = [("Calendar time", [(100, NAVY, "Calendar time (24 h x days)")]),
            ("", [(88, TEAL, "Available time"), (12, G2, "Unavailable")]),
            ("", [(74, GOLD, "Operating time"), (14, G3, "Standby / idle"), (12, WHITE, "")]),
            ("", [(66, LAVA, "Productive time"), (8, "#F7B3A8", "Delays"), (26, WHITE, "")])]
    y = 40
    for _, segs in rows:
        x = 6
        for w, col, lab in segs:
            if col != WHITE:
                ax.add_patch(Rectangle((x, y), w * 1.2, 6, fc=col, ec=WHITE, lw=1.5))
                ax.text(x + w * 0.6, y + 3, lab, ha="center", va="center", fontsize=7.8, color=WHITE if col in (NAVY, TEAL, LAVA, GOLD) else NAVY)
            x += w * 1.2
        y -= 8.5
    ax.text(6, 12.5, "Unavailable = planned maintenance + breakdown. Standby = available but not operating (no operator, waiting on feed or blocked). Delays = operating but not productive.", fontsize=8, color=G1)
    ax.text(6, 7.5, "Physical Availability = available / calendar     Use of Availability = operating / available     "
            "Utilisation = operating / calendar", fontsize=8.5, color=NAVY)
    return save(fig, "time_usage_model")


# ----------------------------------------------------------------------------- 6 cycle time components
def cycle_components():
    r = M["rail"]
    km = 412
    comps = [("Empty transit", km / r["speed_kmh"]["empty"]), ("Crew change", 0.5), ("Crossings", 0.6), ("TLO queue", 0.4),
             ("Loading", r["tlo_load_hours"]), ("Loaded transit", km / r["speed_kmh"]["loaded"]), ("Crew change ", 0.5),
             ("Crossings ", 0.6), ("Port queue", 0.6), ("Dumping", r["port_dump_hours"]), ("Turnaround", 0.5)]
    fig, ax = plt.subplots(figsize=(12, 4.6), dpi=150)
    cum = 0
    for i, (lab, h) in enumerate(comps):
        col = NAVY if "transit" in lab else (LAVA if lab.strip() in ("Crew change", "Crossings", "TLO queue", "Port queue") else TEAL)
        ax.bar(i, h, bottom=cum, color=col, width=0.62)
        ax.text(i, cum + h + 0.25, f"{h:.1f}", ha="center", fontsize=8, color=NAVY)
        cum += h
    ax.bar(len(comps), cum, color=G1, width=0.62)
    ax.text(len(comps), cum + 0.25, f"{cum:.1f} h", ha="center", fontsize=9, fontweight="bold", color=NAVY)
    ax.set_xticks(range(len(comps) + 1), [c[0].strip() for c in comps] + ["Cycle"], rotation=35, ha="right", fontsize=8.5)
    ax.set_ylabel("hours", color=G1)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_title("Train Cycle Time components: illustrative Kurra Downs cycle (no disruptions)", loc="left", fontsize=12, fontweight="bold", color=NAVY)
    ax.text(0, -0.36, "Navy: running time | teal: load, dump, turnaround | lava: waiting (crew, crossings, queues). Delays add to the lava segments.",
            transform=ax.transAxes, fontsize=8, color=G1)
    return save(fig, "cycle_time_components")


# ----------------------------------------------------------------------------- 7 product specs
def product_specs():
    pr = M["products"]
    codes = ["WMF", "WML", "BBF", "WMG"]
    fig, axs = plt.subplots(1, 4, figsize=(13, 3.8), dpi=150)
    for ax, (key, lab) in zip(axs, [("Fe_target", "Fe target %"), ("SiO2_max", "SiO2 max %"), ("Al2O3_max", "Al2O3 max %"), ("P_max", "P max %")]):
        vals = [pr[c]["spec"][key] for c in codes]
        cols = [NAVY, TEAL, GOLD, G2]
        ax.bar(codes, vals, color=cols, width=0.6)
        for i, v in enumerate(vals):
            ax.text(i, v, f"{v:g}", ha="center", va="bottom", fontsize=8.5, color=NAVY)
        ax.set_title(lab, fontsize=10, color=NAVY, loc="left")
        lo = min(vals) * (0.95 if key == "Fe_target" else 0)
        ax.set_ylim(lo, max(vals) * 1.12)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    fig.suptitle("Product Specification comparison (WMG is proposed, not yet sold)", x=0.01, ha="left", fontsize=12, fontweight="bold", color=NAVY)
    fig.tight_layout()
    return save(fig, "product_specs")


# ----------------------------------------------------------------------------- 8 reconciliation
def reconciliation():
    fig, ax = canvas(14, 4.6, "Grade Reconciliation: F1, F2 and F3", "Compare grades at each step from model to mill. Tonnage-weighted, by site, month and element.")
    box(ax, 8, 16, 26, 12, "Block model\n(planning basis)", fc=OAK)
    box(ax, 56, 16, 26, 12, "Grade control\n(blast-hole samples)", fc=GOLD)
    box(ax, 104, 16, 26, 12, "Plant feed\n(measured)", fc=TEAL)
    arrow(ax, 34, 22, 56, 22, col=NAVY, lw=2)
    arrow(ax, 82, 22, 104, 22, col=NAVY, lw=2)
    ax.text(45, 25, "F1 = GC / BM", ha="center", fontsize=10, fontweight="bold", color=NAVY)
    ax.text(93, 25, "F2 = Plant / GC", ha="center", fontsize=10, fontweight="bold", color=NAVY)
    ax.annotate("", xy=(117, 31), xytext=(21, 31), arrowprops=dict(arrowstyle="-|>", color=LAVA, lw=1.8, connectionstyle="arc3,rad=-0.18"))
    ax.text(69, 40, "F3 = F1 x F2 = Plant / BM", ha="center", fontsize=10, fontweight="bold", color=LAVA)
    ax.text(8, 8, "F above 1: the later measurement is higher than the earlier estimate (for a deleterious element, the model under-calls it).", fontsize=8.5, color=G1)
    return save(fig, "grade_reconciliation")


# ----------------------------------------------------------------------------- 9 planning cycle
def planning_cycle():
    fig, ax = canvas(15, 4.8, "Short-Term Planning Cycle (24h Integrated Operations Plan)", "One plan per Production Day; actuals are always compared with the Plan of Record.")
    y = 20
    ax.plot([8, 146], [y, y], color=G2, lw=2)
    marks = [(8, "05:00", "Rev A issued\n(Plan of Record)", LAVA), (20, "06:00", "Production Day\nstarts", NAVY), (60, "any time", "Rev B, C re-issued\nafter a disruption", TEAL),
             (80, "18:00", "Night shift\nstarts", G1), (110, "06:00", "Production Day\nends", NAVY), (134, "weekly", "Supply Chain\nCoordination Meeting", GOLD)]
    for x, t, lab, col in marks:
        ax.add_patch(plt.Circle((x, y), 1.6, color=col, zorder=4))
        ax.text(x, y + 3.5, t, ha="center", fontsize=8.5, fontweight="bold", color=col)
        ax.text(x, y - 3.5, lab, ha="center", va="top", fontsize=8, color=NAVY)
    ax.text(8, 5.5, "Inputs: stockpiles at 05:00, rakes available, possessions, maintenance, vessel stem, forecasts. Outputs: mine, plant, Train Slots, port, vessels, risks.",
            fontsize=8, color=G1)
    return save(fig, "planning_cycle")


ALL = [value_chain, rail_network, port_layout, flowsheets, time_usage, cycle_components, product_specs, reconciliation, planning_cycle]


def url(name: str) -> str:
    return f"{C.HOST}/ajax-api/2.0/fs/files{VOL}/{name}.png"


def main(upload=True):
    files = [f() for f in ALL]
    print("diagrams:", ", ".join(p.name for p in files))
    if upload:
        subprocess.run(["databricks", "fs", "mkdirs", f"dbfs:{VOL}", "--profile", C.PROFILE], capture_output=True)
        for p in files:
            r = subprocess.run(["databricks", "fs", "cp", "--overwrite", str(p), f"dbfs:{VOL}/{p.name}", "--profile", C.PROFILE], capture_output=True, text=True)
            if r.returncode:
                print("upload failed", p.name, r.stderr[:200])
        print("uploaded to", VOL)


if __name__ == "__main__":
    main("--no-upload" not in sys.argv)
