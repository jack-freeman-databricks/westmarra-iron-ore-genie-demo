"""Build the content of the Google-native Drive documents (plus PDF copies for the volume).

Every number comes from model/westmarra.yaml or output/tables (never invented).
Outputs: output/docs/drive/<slug>.html   -> imported as a native Google Doc
         output/docs/drive/<slug>.xlsx   -> imported as a native Google Sheet
         output/docs/drive/<slug>.pdf    -> PDF copy (minutes + incident report go to the UC volume)
         output/docs/drive/index.json    -> name, kind, drive folder, local files (read by publish.py)
Writing style: plain business English, Australian spelling, no em or en dashes.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import sys
from collections import defaultdict
from pathlib import Path

import polars as pl
import yaml
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TB = ROOT / "output" / "tables"
OUT = ROOT / "output" / "docs" / "drive"
M = yaml.safe_load((ROOT / "model" / "westmarra.yaml").read_text())
PEOPLE = M["people"]
SITES = {k: v["name"] for k, v in M["sites"].items()}
CUST = {k: v["name"] for k, v in M["customers"].items()}
PROD = {k: v["name"] for k, v in M["products"].items()}
F_RAIL, F_PORT, F_CUST, F_MEET, F_OPS = "Rail", "Port & Marketing", "Customer Correspondence", "Operations Planning/Coordination Meetings", "Operations Planning"


def R(schema, table):
    return pl.read_parquet(TB / schema / f"{table}.parquet")


def n0(x):
    return f"{float(x):,.0f}"


def n1(x):
    return f"{float(x):,.1f}"


def d_(d):
    return d.strftime("%d %b %Y")


# ----------------------------------------------------------------------------- block renderers
def to_html(title, blocks):
    out = [f"<html><head><meta charset='utf-8'><title>{html.escape(title)}</title></head><body style='font-family:Arial'>",
           f"<h1>{html.escape(title)}</h1>"]
    for b in blocks:
        k = b[0]
        if k in ("h2", "h3"):
            out.append(f"<{k}>{html.escape(b[1])}</{k}>")
        elif k == "p":
            out.append(f"<p>{html.escape(b[1])}</p>")
        elif k == "meta":
            out.append(f"<p><i>{html.escape(b[1])}</i></p>")
        elif k == "bullets":
            out.append("<ul>" + "".join(f"<li>{html.escape(x)}</li>" for x in b[1]) + "</ul>")
        elif k == "table":
            hdr, rows = b[1], b[2]
            out.append("<table border='1' cellpadding='4' style='border-collapse:collapse'>")
            out.append("<tr>" + "".join(f"<th style='background:#1B3139;color:#ffffff'>{html.escape(str(h))}</th>" for h in hdr) + "</tr>")
            for r in rows:
                out.append("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in r) + "</tr>")
            out.append("</table><p></p>")
    out.append("</body></html>")
    return "\n".join(out)


ST = {
    "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=15, leading=19, textColor=colors.HexColor("#0B2026"), spaceAfter=6),
    "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=11.5, leading=15, textColor=colors.HexColor("#0B2026"), spaceBefore=8, spaceAfter=3),
    "h3": ParagraphStyle("h3", fontName="Helvetica-Bold", fontSize=10, leading=13, spaceBefore=5, spaceAfter=2),
    "p": ParagraphStyle("p", fontName="Helvetica", fontSize=9, leading=12, spaceAfter=4),
    "meta": ParagraphStyle("meta", fontName="Helvetica-Oblique", fontSize=8.5, leading=11, textColor=colors.HexColor("#5F6B73"), spaceAfter=4),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=7.5, leading=9),
    "head": ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=7.5, leading=9, textColor=colors.white),
}


def esc(s):
    return html.escape(str(s))


def to_pdf(title, blocks, path: Path):
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=title, author="Westmarra Iron")
    W = A4[0] - 32 * mm
    story = [Paragraph(esc(title), ST["h1"])]
    for b in blocks:
        k = b[0]
        if k in ("h2", "h3", "p", "meta"):
            story.append(Paragraph(esc(b[1]), ST[k]))
        elif k == "bullets":
            for x in b[1]:
                story.append(Paragraph("&bull; " + esc(x), ST["p"]))
        elif k == "table":
            hdr, rows = b[1], b[2]
            data = [[Paragraph(esc(h), ST["head"]) for h in hdr]] + [[Paragraph(esc(c), ST["cell"]) for c in r] for r in rows]
            t = Table(data, colWidths=[W / len(hdr)] * len(hdr), repeatRows=1)
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#B7BEC6")),
                                   ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B3139")),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            story.append(t)
            story.append(Spacer(1, 3 * mm))
    doc.build(story)


THIN = Side(style="thin", color="B7BEC6")


def to_xlsx(title, tabs, path: Path):
    """tabs = [(tab_name, header, rows)]"""
    wb = Workbook()
    wb.remove(wb.active)
    for name, hdr, rows in tabs:
        ws = wb.create_sheet(name[:31])
        ws.cell(row=1, column=1, value=title).font = Font(bold=True, size=12, color="0B2026")
        for j, h in enumerate(hdr, 1):
            c = ws.cell(row=3, column=j, value=h)
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1B3139")
            c.alignment = Alignment(wrap_text=True)
        for i, r in enumerate(rows, 4):
            for j, v in enumerate(r, 1):
                c = ws.cell(row=i, column=j, value=v)
                c.border = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
                c.alignment = Alignment(wrap_text=True, vertical="top")
        for j, h in enumerate(hdr, 1):
            w = max([len(str(h))] + [len(str(r[j - 1])) for r in rows if j - 1 < len(r)])
            ws.column_dimensions[get_column_letter(j)].width = min(60, max(10, w + 2))
        ws.freeze_panes = "A4"
    wb.save(path)


# ----------------------------------------------------------------------------- (a) network operating rules
def network_rules():
    rail = M["rail"]
    sec = R("wmi_supply_chain", "sc_rail_section")
    causes = R("wmi_supply_chain", "sc_delay_cause")
    loops = []
    for s in rail["sections"]:
        for loc in (s["from"], s["to"]):
            if loc not in loops:
                loops.append(loc)
    km = sum(l for _, l in [(0, 0)])
    blocks = [
        ("meta", "Document WMI-RAIL-STD-001 | Owner: " + PEOPLE["train_control_superintendent"] + ", Train Control Superintendent | Revision 7 | Effective 1 July 2026"),
        ("h2", "1. Purpose and scope"),
        ("p", f"These rules govern train operations on the {rail['name']}, a {rail['gauge']} line of {rail['mainline_km']} km from Port Calder to Kurra Downs, "
              f"with the {rail['spur']['name']} ({rail['spur']['length_km']} km) branching at {rail['wanbirri']['name']} (km {rail['wanbirri']['km']}). "
              "They apply to all Westmarra train crews, Train Control and maintenance contractors working inside the rail corridor."),
        ("h2", "2. Network and sections"),
        ("p", "The network is divided into the sections below. Each section boundary is a crossing loop or a load-out where trains can pass."),
        ("table", ["Section", "From", "To", "km from", "km to", "Length km", "Line", "Serves"],
         [[r["section_id"], r["from_location"], r["to_location"], r["km_from"], r["km_to"], r["length_km"], r["line"].replace("_", " "), r["serves_sites"]]
          for r in sec.iter_rows(named=True)]),
        ("h2", "3. Crossing loops"),
        ("p", "Trains may only cross (meet) at the following locations: " + ", ".join(loops) + ". "
              "Train Control sequences crossings; a train held for a crossing records delay cause CRX."),
        ("h2", "4. Trains, rakes and load-out"),
        ("bullets", [f"The fleet is {rail['rakes']} rakes. A rake is {rail['locos_per_rake']} locomotives and {rail['cars_per_rake']} ore cars of {rail['car_payload_t']} t each.",
                     f"Train load-out (TLO) target payload is {rail['tlo_target_t']:,} wet tonnes per train. A train loaded more than 3% below target is an underload.",
                     f"Standard TLO load time is {rail['tlo_load_hours']:.1f} h. Standard car dumper time at Port Calder is {rail['port_dump_hours']:.1f} h per train including positioning.",
                     f"Line speed is {rail['speed_kmh']['loaded']} km/h loaded and {rail['speed_kmh']['empty']} km/h empty. When the forecast maximum exceeds 43 degrees C a heat speed restriction of 15% applies (delay cause WX).",
                     "The standard cycle used for rail capacity planning is 25 hours (port to TLO and return, including load and dump)."]),
        ("h2", f"5. Crew changeover at {rail['wanbirri']['name']}"),
        ("p", f"Every train changes crew at {rail['wanbirri']['name']} in both directions. The depot must roster {rail['wanbirri']['crew_required_per_shift']} drivers per 12-hour shift "
              f"(day 06:00 to 18:00, night 18:00 to 06:00). If fewer drivers are rostered, Train Control holds trains at Wanbirri until a crew is available and records delay cause CRW. "
              "Shortfalls must be reported in the 24h Integrated Operations Plan under Risks & Constraints."),
        ("h2", f"6. {rail['spur']['name']} single occupancy"),
        ("p", "Sections SP1 (Wanbirri Junction to Bindarra) and SP2 (Bindarra to Yelgan Creek) are single occupancy: only one moving train is permitted in each section at a time. "
              "A train waiting at Wanbirri for the spur to clear records delay cause SPR. Bindarra and Yelgan Creek trains share the spur, so spur trains should be sequenced to avoid opposing moves."),
        ("h2", "7. Track possessions"),
        ("bullets", ["Planned possessions are booked in the quarterly Track Possession Plan at least 14 days ahead and appear in the 24h plan as constraints.",
                     "A possession on any of sections S1 to S6 closes the line to all traffic, because every train passes through them.",
                     "The possession owner must advise Train Control of any expected overrun at least 2 hours before the planned end. Train Control then re-issues the 24h plan (Rev B).",
                     "Emergency closures (for example a track washout) are recorded as possession type Emergency with no planned window.",
                     "Trains held at a possession boundary record delay cause POS."]),
        ("h2", "8. Delay cause codes"),
        ("table", ["Code", "Meaning"], [[r["cause_code"], r["cause_name"]] for r in causes.iter_rows(named=True)]),
        ("h2", "9. Records"),
        ("p", "Every train trip, delay event and possession is recorded in the Rail Traffic Management System and replicated to the Westmarra lakehouse (schema wmi_supply_chain)."),
    ]
    return "Westmarra Network Operating Rules", blocks


# ----------------------------------------------------------------------------- (b) stockyard and blending standard
def stockyard_standard():
    port = M["port"]
    prods = R("wmi_ref", "dim_product")
    rec = R("wmi_supply_chain", "sc_port_blend_recipe")
    blocks = [
        ("meta", "Document WMI-PORT-STD-004 | Owner: " + PEOPLE["port_superintendent"] + ", Port Superintendent | Revision 3 | Effective 1 August 2026"),
        ("h2", "1. Purpose"),
        ("p", "This standard sets how Port Calder receives, stacks, blends and reclaims ore so every cargo meets its product specification and every nominated vessel is loaded within laycan."),
        ("h2", "2. Equipment"),
        ("bullets", [f"Car dumpers: {', '.join(f'{k} ({v['rate_tph']:,} t/h nominal)' for k, v in port['car_dumpers'].items())}. One train is dumped at a time per car dumper.",
                     f"Stackers {', '.join(port['stackers'])}; reclaimers {', '.join(port['reclaimers'])}.",
                     f"Berths {', '.join(port['berths'])} with shiploaders {', '.join(b['shiploader'] for b in port['berths'].values())} at {port['shiploader_tph']:,} t/h nominal.",
                     f"Tide: Newcastlemax vessels may only sail within {port['tide']['window_h']:.0f} hours of high water (draft limited)."]),
        ("h2", "3. Stockyard capacity"),
        ("table", ["Product", "Yard capacity t", "Overflow pad"], [[f"{PROD[k]} ({k})", f"{v * 1000:,}", "15% above capacity, emergency use only"] for k, v in port["stockyard_kt"].items()]),
        ("p", "When a product yard is full, car dumpers must not dump trains destined for that product. Train Control is told to stop dispatching for that product."),
        ("h2", "4. Stockyard Days of Cover"),
        ("p", f"Days of cover for a product = tonnes in the yard (complete and building stacks) divided by the average daily tonnes of that product on the shipping stem over the next 14 days. "
              f"The minimum is {port['min_days_of_cover']:.0f} days. Below the minimum the product is reported as a High risk in the 24h plan and Marketing is asked to review laycans."),
        ("h2", "5. Stacks"),
        ("p", "Each stack is built for one nominated vessel and its target tonnes equal the nominated cargo. Stacks are built and reclaimed in vessel order. "
              "A vessel is berthed only when its stack is complete and a berth is free."),
        ("h2", "6. Standard blend recipes"),
        ("table", ["Product", "Name", "Standard recipe", "Fe target %", "SiO2 max %", "Al2O3 max %", "P max %"],
         [[r["product_code"], r["product_name"], r["standard_recipe"], r["fe_target_pct"], r["sio2_max_pct"], r["al2o3_max_pct"], r["p_max_pct"]] for r in prods.iter_rows(named=True)]),
        ("p", "For Westmarra Fines the Yelgan Creek share steps up as the satellite ramps up. Recipes in force during the quarter:"),
        ("table", ["Recipe", "Product", "From", "To", "KUR %", "TAL %", "BIN %", "YEL %", "Approved by"],
         [[r["recipe_id"], r["product_code"], d_(r["effective_from"]), d_(r["effective_to"]), r["kur_pct"], r["tal_pct"], r["bin_pct"], r["yel_pct"], r["approved_by"]]
          for r in rec.iter_rows(named=True)]),
        ("h2", "7. Grade prediction basis"),
        ("p", "Predicted stack and cargo grades are the recipe-weighted block-model grades of each source hub's product. Block-model grades are published by Geology each quarter. "
              "Load-port assays of completed cargoes are the final measure of quality; any difference between predicted and assayed grade is reviewed in the monthly reconciliation."),
        ("h2", "8. Recipe changes and approval"),
        ("bullets", ["Any change of more than 5 percentage points to a source share of a standard recipe is a recipe override.",
                     f"Recipe overrides must be approved by the Integrated Operations Manager ({PEOPLE['integrated_ops_manager']}), recorded as a new recipe in the blend recipe register and noted in the 24h plan under Risks & Constraints.",
                     "A Westmarra Fines override may only be approved if the predicted SiO2 on the block-model basis is at or below 4.45%, which keeps a 0.05% margin under the 4.50% contract limit.",
                     "Marketing must be told of any override on a stack nominated to a customer with tighter terms (see the contract penalty schedule)."]),
    ]
    return "Port Calder Stockyard & Blending Standard", blocks


# ----------------------------------------------------------------------------- (c) product spec + penalty sheet
def spec_sheet():
    prods = R("wmi_ref", "dim_product")
    con = R("wmi_supply_chain", "sc_sales_contract")
    cust = R("wmi_ref", "dim_customer")
    t1 = ("Product Specifications", ["Product code", "Product name", "Type", "Status", "Fe target %", "Fe min %", "SiO2 max %", "Al2O3 max %", "P max %",
                                     "LOI typical %", "Moisture typical %", "Premium USD/dmt", "Standard recipe"],
          [[r["product_code"], r["product_name"], r["product_type"], r["status"], r["fe_target_pct"], r["fe_min_pct"], r["sio2_max_pct"], r["al2o3_max_pct"],
            r["p_max_pct"], r["loi_typical_pct"], r["moisture_typical_pct"], r["premium_usd_per_dmt"], r["standard_recipe"]] for r in prods.iter_rows(named=True)])
    cm = {r["customer_code"]: r for r in cust.iter_rows(named=True)}
    t2 = ("Contract Penalty Schedule", ["Contract", "Customer", "Country", "Products", "Annual tonnes (Mt)", "SiO2 threshold %", "SiO2 penalty USD/dmt per 1%",
                                        "SiO2 reject %", "Al2O3 threshold %", "Al2O3 penalty USD/dmt per 1%", "Al2O3 reject %", "P threshold %",
                                        "P penalty USD/dmt per 0.01%", "P reject %", "Laytime t/day", "NOR turn time h", "Note"],
          [[r["contract_id"], cm[r["customer_code"]]["customer_name"], cm[r["customer_code"]]["country"], r["products"], r["annual_tonnes_mt"],
            r["sio2_threshold_pct"], r["sio2_penalty_usd_per_dmt_per_pct"], r["sio2_reject_pct"], r["al2o3_threshold_pct"],
            r["al2o3_penalty_usd_per_dmt_per_pct"], r["al2o3_reject_pct"], r["p_threshold_pct"], r["p_penalty_usd_per_dmt_per_001pct"], r["p_reject_pct"],
            r["laytime_t_per_day"], r["nor_turn_time_h"], r["note"] or ""] for r in con.iter_rows(named=True)])
    pst = M["contracts"]["product_specific_thresholds"]
    t3 = ("Product Thresholds", ["Product", "SiO2 threshold %", "Al2O3 threshold %", "P threshold %", "Applies to"],
          [[k, v["SiO2"], v["Al2O3"], v["P"], "All customers except Setouchi Steel Works (contract terms apply)"] for k, v in pst.items()])
    c0 = con.row(0, named=True)
    t4 = ("Terms and Notes", ["Term", "Wording"],
          [["Assay basis", c0["assay_basis"]], ["Consequential loss", c0["consequential_loss"]],
           ["Penalty calculation", "Penalty = (load-port assay minus threshold, pro rata) x rate x dry metric tonnes. No penalty at or below the threshold."],
           ["Price basis", f"Index: {M['market']['index_name']}. Fe adjustment USD {M['market']['fe_unit_adjust_usd_per_pct']:.2f} per 1% Fe from 62.0%, plus product premium or discount."],
           ["Laytime", f"Laytime allowed = cargo tonnes / {c0['laytime_t_per_day']:,} t per day, starting {c0['nor_turn_time_h']} hours after Notice of Readiness. Demurrage at the vessel class rate; despatch at half the demurrage rate."]])
    return "Product Specifications & Contract Penalty Schedule", [t1, t2, t3, t4]


# ----------------------------------------------------------------------------- (d) possession plan (planned only)
def possession_plan():
    secs = {s["id"]: s for s in M["rail"]["sections"]}
    start = dt.date.fromisoformat(str(M["time"]["as_of"])) - dt.timedelta(days=M["time"]["history_days"] - 1)
    work = {e["section"]: e["title"] for e in M["events"] if e["type"] == "possession"}
    rows = []
    for i, p in enumerate(M["planned_possessions"]):
        s = dt.datetime.combine(start + dt.timedelta(days=p["day"]), dt.time(p["hour"]))
        e = s + dt.timedelta(hours=p["hours"])
        closes = "Whole line closed (all trains)" if p["section"] in ("S1", "S2", "S3", "S4", "S5", "S6") else (
            "Bindarra and Yelgan Creek trains" if p["section"].startswith("SP") else "Trains to sites beyond this section")
        rows.append([f"POS-{p['section']}-{s:%Y%m%d}", p["section"], secs[p["section"]]["from"], secs[p["section"]]["to"], s.strftime("%Y-%m-%d %H:%M"),
                     e.strftime("%Y-%m-%d %H:%M"), p["hours"], work.get(p["section"], "Routine maintenance (rail grinding, resleepering, signalling)") if p["day"] == 41 or p["section"] not in work else "Routine maintenance",
                     closes, "Booked"])
    as_of = dt.date.fromisoformat(str(M["time"]["as_of"]))
    for fm in M["forward_maintenance"]:
        if fm["type"] == "possession":
            s = dt.datetime.combine(as_of + dt.timedelta(days=1 + fm["day"]), dt.time(fm["hour"]))
            rows.append([f"POS-{fm['section']}-{s:%Y%m%d}", fm["section"], secs[fm["section"]]["from"], secs[fm["section"]]["to"], s.strftime("%Y-%m-%d %H:%M"),
                         (s + dt.timedelta(hours=fm["hours"])).strftime("%Y-%m-%d %H:%M"), fm["hours"], "Routine maintenance (rail grinding)",
                         "Whole line closed (all trains)" if fm["section"] in ("S1", "S2", "S3", "S4", "S5", "S6") else "Trains beyond this section", "Booked"])
    return "Q4 2026 Track Possession Plan", [("Possession Plan", ["Possession ID", "Section", "From", "To", "Planned start", "Planned end", "Planned hours",
                                                                  "Work", "Traffic affected", "Status"], rows),
                                             ("Notes", ["Note"], [["Planned windows only. Actual start, end and overruns are recorded in the Rail Traffic Management System."],
                                                                  ["Owner: " + PEOPLE["train_control_superintendent"] + ", Train Control Superintendent."]])]


# ----------------------------------------------------------------------------- (e) weekly coordination minutes
def weekly_minutes():
    trips = R("wmi_supply_chain", "sc_train_trip")
    gt = R("wmi_planning", "plan_iop_ground_truth").filter(pl.col("revision") == "A")
    poss = R("wmi_supply_chain", "sc_track_possession")
    unl = R("wmi_supply_chain", "sc_port_unload")
    vc = R("wmi_supply_chain", "sc_vessel_call")
    cs = R("wmi_supply_chain", "sc_cargo_settlement")
    ca = R("wmi_supply_chain", "sc_cargo_assay").filter(pl.col("assay_type").str.starts_with("Load"))
    ms = R("wmi_processing", "pr_mine_stockpile_daily")
    ps = R("wmi_supply_chain", "sc_port_stockpile_daily")
    crew = R("wmi_ref", "ref_crew_roster")
    dtm = R("wmi_processing", "pr_plant_downtime")
    out_ = R("wmi_supply_chain", "sc_port_equipment_outage")
    wo = R("wmi_ref", "ref_maintenance_work_order")
    rec = R("wmi_supply_chain", "sc_port_blend_recipe")
    as_of = dt.date.fromisoformat(str(M["time"]["as_of"]))
    start = as_of - dt.timedelta(days=M["time"]["history_days"] - 1)
    mon0 = start - dt.timedelta(days=start.weekday())
    weeks = []
    w = mon0
    while w + dt.timedelta(days=6) <= as_of:
        weeks.append(w)
        w += dt.timedelta(days=7)
    attendees = [f"{PEOPLE['integrated_ops_manager']} (Integrated Operations Manager, chair)", f"{PEOPLE['train_control_superintendent']} (Train Control Superintendent)",
                 f"{PEOPLE['port_superintendent']} (Port Superintendent)", f"{PEOPLE['marketing_manager']} (Marketing Manager)",
                 f"{PEOPLE['geology_superintendent']} (Geology Superintendent)"] + [f"{p} (Short-Term Planner)" for p in PEOPLE["planners"]]
    cause = {"crx": "Crossing", "crw": "Crew (Wanbirri)", "pos": "Track possession", "sig": "Signal", "loc": "Locomotive", "tlo": "TLO queue",
             "prt": "Port queue", "spr": "Spur occupied", "wx": "Weather/heat"}
    crew_raised = None
    crew_carry = 0
    docs = []
    for wi, w in enumerate(weeks):
        we = w + dt.timedelta(days=6)
        inw = lambda col: (pl.col(col) >= w) & (pl.col(col) <= we)
        t = trips.filter(inw("production_date"))
        g = gt.filter(inw("production_date"))
        planned = int(g["planned_trains"].sum())
        actual = t.height
        rt = float(t["loaded_wet_t"].sum())
        prt = float(g["planned_railed_t"].sum())
        dl = {k: float(t[f"delay_{k}_h"].sum()) for k in cause}
        cyc = float(t["cycle_hours"].mean()) if actual else 0.0
        u = unl.filter(inw("production_date"))
        q_avg = float(u["queue_hours"].mean()) if u.height else 0.0
        q_max = float(u["queue_hours"].max()) if u.height else 0.0
        v = vc.filter(pl.col("production_date").is_not_null() & inw("production_date"))
        dem = float(v["demurrage_usd"].fill_null(0).sum())
        shipped = float(v.filter(pl.col("status") == "Departed")["cargo_t"].sum())
        wait = v.filter(pl.col("waiting_days") > 1.0).sort("waiting_days", descending=True)
        defer = vc.filter(inw("production_date") & (pl.col("laycan_deferral_days") > 0))
        c = cs.filter(inw("settlement_date"))
        pen = c.filter(pl.col("is_penalised")).join(ca.select("cargo_id", "sio2_pct"), on="cargo_id").join(vc.select("cargo_id", "vessel_name"), on="cargo_id")
        p_w = poss.filter(((pl.col("actual_start_ts").dt.date() >= w) & (pl.col("actual_start_ts").dt.date() <= we)))
        msw = ms.filter(inw("production_date")).group_by("site_code", "product_type").agg(pl.col("fill_pct").max().alias("max_fill")).sort("max_fill", descending=True)
        psw = ps.filter(inw("production_date")).group_by("product_code").agg(pl.col("days_of_cover").min().alias("min_cover"), pl.col("days_of_cover").mean().alias("avg_cover"))
        night = crew.filter(inw("roster_date") & (pl.col("shift") == "Night"))
        night_avg = float(night["drivers_rostered"].mean())
        night_short = night.filter(pl.col("drivers_rostered") < 7).height
        blocked = dtm.filter((pl.col("start_ts").dt.date() >= w) & (pl.col("start_ts").dt.date() <= we) & (pl.col("downtime_category") == "Blocked")).group_by("site_code").agg(pl.col("duration_h").sum())
        outages = out_.filter((pl.col("start_ts").dt.date() >= w) & (pl.col("start_ts").dt.date() <= we) & ~pl.col("is_forward"))
        rk = wo.filter((pl.col("asset_type").str.starts_with("Rake")) & (pl.col("start_ts").dt.date() >= w) & (pl.col("start_ts").dt.date() <= we))
        recw = rec.filter((pl.col("product_code") == "WMF") & (pl.col("effective_from") >= w) & (pl.col("effective_from") <= we))
        held = we + dt.timedelta(days=1)
        top_delay = sorted(dl.items(), key=lambda x: -x[1])[:4]

        review = [f"Railed trains: {actual} loaded against {planned} Train Slots in the Plan of Record ({actual / planned * 100:.0f}% Train Plan Compliance)." if planned else f"Railed trains: {actual} loaded; no Train Slots planned.",
                  f"Railed tonnes: {n0(rt)} t against {n0(prt)} t planned. Average train cycle {cyc:.1f} h.",
                  "Largest delay causes: " + "; ".join(f"{cause[k]} {h:.0f} h" for k, h in top_delay if h > 0) + ".",
                  f"Port Calder: average car dumper queue {q_avg:.1f} h per train (worst {q_max:.1f} h). Shipped {n0(shipped)} t.",
                  f"Demurrage incurred this week: USD {n0(dem)}." + (" Vessels waiting more than a day: " + ", ".join(f"{r['vessel_name']} {r['waiting_days']:.1f} d" for r in wait.iter_rows(named=True)) + "." if wait.height else ""),
                  "Port cover: " + ", ".join(f"{r['product_code']} min {r['min_cover']:.1f} d (avg {r['avg_cover']:.1f} d)" for r in psw.sort("product_code").iter_rows(named=True)) + ".",
                  "Mine product stockpiles, highest fill: " + ", ".join(f"{SITES[r['site_code']]} {r['product_type']} {r['max_fill']:.0f}%" for r in msw.head(3).iter_rows(named=True)) + "."]
        if blocked.height:
            review.append("Plant blocked by full product stockpiles: " + ", ".join(f"{SITES[r['site_code']]} {r['duration_h']:.0f} h" for r in blocked.iter_rows(named=True)) + ".")
        if pen.height:
            review.append("Penalised cargoes settled this week: " + "; ".join(f"{r['cargo_id']} {r['vessel_name']} ({CUST[r['customer_code']]}) load-port SiO2 {r['sio2_pct']:.2f}%, penalty USD {n0(r['total_penalty_usd'])}"
                                                                        for r in pen.iter_rows(named=True)) + ".")
        review.append(f"Wanbirri night roster averaged {night_avg:.1f} of 7 drivers; short on {night_short} of {night.height} nights. Crew delays {dl['crw']:.0f} h.")

        decisions, actions = [], []
        for r in p_w.iter_rows(named=True):
            if r["overrun_hours"] > 0 and r["possession_type"] == "Planned":
                decisions.append(f"{r['section_id']} possession overran by {r['overrun_hours']:.0f} h ({r['planned_hours']:.0f} h planned, {r['actual_hours']:.0f} h actual). Line closed to all traffic. Recovery plan: run every available rake on the shortest cycles (Bindarra, Yelgan Creek, Mt Tallis) first to relieve full mine stockpiles.")
                actions.append([f"Possession contractor to provide an overrun report for {r['section_id']} including the ballast train failure and sleeper supply.", PEOPLE["train_control_superintendent"], d_(held + dt.timedelta(days=7)), "Open"])
            elif r["possession_type"] == "Emergency":
                decisions.append(f"Emergency closure of {r['section_id']} for {r['actual_hours']:.0f} h: {r['reason'].replace('Emergency closure: ', '')}. No trains to Mt Tallis or Kurra Downs while closed.")
                actions.append([f"Track inspection and drainage review for {r['section_id']} before the wet season.", PEOPLE["train_control_superintendent"], d_(held + dt.timedelta(days=14)), "Open"])
        for r in rk.iter_rows(named=True):
            decisions.append(f"{r['asset_id']} out of service from {r['start_ts']:%d %b %H:%M} for {r['duration_h'] / 24:.0f} days: {r['description']}. Fleet reduced to {M['rail']['rakes'] - 1} rakes.")
            actions.append([f"Expedite the replacement traction motor for {r['asset_id']} and confirm return to service date.", PEOPLE["train_control_superintendent"], d_(held + dt.timedelta(days=3)), "Open"])
            actions.append(["Review holding a spare traction motor at Port Calder workshop.", PEOPLE["train_control_superintendent"], d_(held + dt.timedelta(days=28)), "Open"])
        for r in outages.iter_rows(named=True):
            decisions.append(f"{r['asset_id']} out of service for {r['duration_h']:.0f} h from {r['start_ts']:%d %b %H:%M} ({r['description']}). Single car dumper operation; trains queued at Port Calder (worst queue {q_max:.1f} h).")
            actions.append([f"Issue incident report for the {r['asset_id']} failure with root cause and spares review.", PEOPLE["port_superintendent"], d_(held + dt.timedelta(days=7)), "Open"])
        for r in recw.iter_rows(named=True):
            decisions.append(f"Westmarra Fines recipe override {r['recipe_id']} approved by {r['approved_by']} from {d_(r['effective_from'])} to {d_(r['effective_to'])}: KUR {r['kur_pct']:.0f}%, TAL {r['tal_pct']:.0f}%, BIN {r['bin_pct']:.0f}%, YEL {r['yel_pct']:.0f}%. Reason: {r['reason']}. Predicted SiO2 on block-model grades within the 4.45% approval limit; quality risk accepted to protect nominated laycans.")
            actions.append(["Marketing to advise affected customers of the temporary WMF recipe change.", PEOPLE["marketing_manager"], d_(held + dt.timedelta(days=2)), "Open"])
        if pen.height:
            actions.append(["Geology to compare Yelgan Creek grade control and block-model silica against the penalised cargo assays and report at the next meeting.", PEOPLE["geology_superintendent"], d_(held + dt.timedelta(days=7)), "Open"])
            actions.append(["Marketing to prepare customer communication on the penalised cargoes.", PEOPLE["marketing_manager"], d_(held + dt.timedelta(days=5)), "Open"])
        if defer.height:
            decisions.append(f"Marketing re-nominated laycans for {defer.height} vessel(s) because port cover was below the minimum: " + ", ".join(f"{r['vessel_name']} (+{r['laycan_deferral_days']:.0f} d)" for r in defer.iter_rows(named=True)) + ".")
        if we >= dt.date(2026, 11, 23):
            decisions.append("Setouchi Steel Works quality claim letter received 27 Nov 2026 (two WMF cargoes). Marketing to lead the response with Geology and Port input; the contract basis is the load-port assay.")
            actions.append(["Draft response to the Setouchi Steel Works claim, covering contract position, root cause and corrective actions.", PEOPLE["marketing_manager"], d_(held + dt.timedelta(days=4)), "Open"])
        # recurring crew shortfall action (rolls over)
        if night_short > 0:
            if crew_raised is None:
                crew_raised = w
            else:
                crew_carry += 1
            actions.append([f"Resolve Wanbirri night shift driver shortfall (averaging {night_avg:.1f} of 7 rostered this week). Raised week of {d_(crew_raised)}; carried over {crew_carry} time(s).",
                            PEOPLE["train_control_superintendent"], d_(held + dt.timedelta(days=7)), "Open (carried over)" if crew_carry else "Open"])
        if not decisions:
            decisions.append("No major disruptions. Continue standard dispatch rules and standard blend recipes.")
        actions.append(["Issue next week's 24h plans with Train Slots reflecting available rakes and booked possessions.", PEOPLE["planners"][wi % 3], d_(held + dt.timedelta(days=1)), "Open"])
        title = f"Weekly Supply Chain Coordination Meeting, week of {d_(w)}"
        blocks = [("meta", f"Held {held:%A %d %b %Y}, 08:00 AWST, Port Calder operations centre and Teams. Review period {d_(w)} to {d_(we)}. Minutes: {PEOPLE['planners'][wi % 3]}."),
                  ("h2", "Attendees"), ("bullets", attendees),
                  ("h2", "1. Performance review (actuals vs Plan of Record)"), ("bullets", review),
                  ("table", ["Measure", "Plan", "Actual"], [["Trains (Train Slots)", planned, actual], ["Railed tonnes (t)", n0(prt), n0(rt)],
                                                            ["Shipped tonnes (t)", "", n0(shipped)], ["Demurrage (USD)", "", n0(dem)]]),
                  ("h2", "2. Decisions"), ("bullets", decisions),
                  ("h2", "3. Actions"), ("table", ["Action", "Owner", "Due", "Status"], actions),
                  ("h2", "4. Look ahead"), ("p", "Planners to carry the open actions and any booked Track Possessions into next week's 24h Integrated Operations Plans.")]
        docs.append((title, blocks, w))
    return docs


# ----------------------------------------------------------------------------- (f) CD2 incident report
def cd2_incident():
    out_ = R("wmi_supply_chain", "sc_port_equipment_outage").filter((pl.col("asset_id") == "CD2") & ~pl.col("is_forward")).row(0, named=True)
    unl = R("wmi_supply_chain", "sc_port_unload")
    trips = R("wmi_supply_chain", "sc_train_trip")
    s, e = out_["start_ts"], out_["end_ts"]
    during = unl.filter((pl.col("port_arrive_ts") >= s) & (pl.col("port_arrive_ts") <= e))
    clean = trips.filter(pl.col("delay_pos_h") == 0).select("train_trip_id", "cycle_hours")
    base = unl.filter((pl.col("port_arrive_ts") >= s - dt.timedelta(days=14)) & (pl.col("port_arrive_ts") < s)).join(clean, on="train_trip_id")
    after = unl.filter((pl.col("port_arrive_ts") > e) & (pl.col("port_arrive_ts") <= e + dt.timedelta(days=2)))
    dur_d = (e - s).total_seconds() / 86400
    cyc_d = trips.filter((pl.col("port_arrive_ts") >= s) & (pl.col("port_arrive_ts") <= e + dt.timedelta(days=1)))["cycle_hours"].mean()
    cyc_b = base["cycle_hours"].mean()
    blocks = [
        ("meta", f"Incident INC-PCA-2026-0412 | Author: {PEOPLE['port_superintendent']}, Port Superintendent | Distribution: Integrated Operations, Train Control, Marketing"),
        ("h2", "1. Summary"),
        ("p", f"Car dumper CD2 at Port Calder failed at {s:%H:%M} on {s:%d %b %Y} ({out_['description']}). It was out of service for {out_['duration_h']:.0f} hours and returned to service at {e:%H:%M} on {e:%d %b %Y}. "
              "Port Calder ran on a single car dumper (CD1) for the duration."),
        ("h2", "2. Impact"),
        ("table", ["Measure", "14 days before (no possession delay)", "During outage", "2 days after"],
         [["Trains arriving at port per day", f"{base.height / 14:.1f}", f"{during.height / dur_d:.1f}", f"{after.height / 2:.1f}"],
          ["Average car dumper queue (h per train)", f"{base['queue_hours'].mean():.1f}", f"{during['queue_hours'].mean():.1f}", f"{after['queue_hours'].mean():.1f}"],
          ["Worst car dumper queue (h)", f"{base['queue_hours'].max():.1f}", f"{during['queue_hours'].max():.1f}", f"{after['queue_hours'].max():.1f}"],
          ["Average train cycle (h)", f"{cyc_b:.1f}", f"{cyc_d:.1f}", ""]]),
        ("p", "Trains queued at Port Calder rather than at the load-outs, which lengthened rake cycles and reduced railed tonnes for the week."),
        ("h2", "3. Cause"),
        ("p", "The CD2 rotary drive gearbox failed on the output stage. Vibration on the gearbox had been rising over the previous month but was below the alarm limit. No spare gearbox was held on site; a refurbished unit was brought from the Perth repair facility."),
        ("h2", "4. Corrective actions"),
        ("table", ["Action", "Owner", "Due"],
         [["Hold a spare rotary drive gearbox for CD1 and CD2 at Port Calder.", PEOPLE["port_superintendent"], "31 Jan 2027"],
          ["Lower the gearbox vibration alarm limit and add weekly trending to the condition monitoring report.", PEOPLE["port_superintendent"], "15 Dec 2026"],
          ["Agree with Train Control a single-dumper operating plan (train spacing and holding points).", PEOPLE["train_control_superintendent"], "15 Dec 2026"]]),
        ("p", f"Next planned car dumper maintenance: CD1 liner change on {R('wmi_supply_chain','sc_port_equipment_outage').filter(pl.col('is_forward')).row(0, named=True)['start_ts']:%d %b %Y}, 12 hours."),
    ]
    return "Incident Report: CD2 car dumper gearbox failure", blocks


# ----------------------------------------------------------------------------- (g) Setouchi claim letter
def setouchi_claim():
    vc = R("wmi_supply_chain", "sc_vessel_call")
    cs = R("wmi_supply_chain", "sc_cargo_settlement")
    ca = R("wmi_supply_chain", "sc_cargo_assay")
    con = R("wmi_supply_chain", "sc_sales_contract").filter(pl.col("customer_code") == "SSW").row(0, named=True)
    pen = cs.filter((pl.col("customer_code") == "SSW") & pl.col("is_penalised")).sort("cargo_id")
    assert pen.height == 2, pen
    rows, total = [], 0.0
    for r in pen.iter_rows(named=True):
        v = vc.filter(pl.col("cargo_id") == r["cargo_id"]).row(0, named=True)
        dp = ca.filter((pl.col("cargo_id") == r["cargo_id"]) & pl.col("assay_type").str.starts_with("Discharge")).row(0, named=True)
        claim = max(0.0, dp["sio2_pct"] - con["sio2_threshold_pct"]) * con["sio2_penalty_usd_per_dmt_per_pct"] * r["dry_t"]
        claim += max(0.0, dp["al2o3_pct"] - con["al2o3_threshold_pct"]) * con["al2o3_penalty_usd_per_dmt_per_pct"] * r["dry_t"]
        total += claim
        rows.append([r["cargo_id"], v["vessel_name"], f"{v['load_end_ts']:%d %b %Y}", n0(r["dry_t"]), f"{dp['assay_date']:%d %b %Y}", f"{dp['fe_pct']:.2f}",
                     f"{dp['sio2_pct']:.2f}", f"{dp['al2o3_pct']:.2f}", f"{dp['p_pct']:.3f}", n0(claim)])
    consequential = 420000
    names = " and ".join(f"{r[1]} ({r[0]})" for r in rows)
    c = M["people"]["customer_contacts"]["SSW"]
    blocks = [
        ("meta", "Setouchi Steel Works Co., Ltd. | Raw Materials Procurement Department | Ref. SSW-RM-2026-1127"),
        ("p", "27 November 2026"),
        ("p", f"To: Mr {PEOPLE['marketing_manager']}, Marketing Manager, Westmarra Iron Pty Ltd"),
        ("p", f"Subject: Quality claim for Westmarra Fines cargoes {names} under contract {con['contract_id']}"),
        ("p", f"Dear Mr {PEOPLE['marketing_manager'].split()[-1]},"),
        ("p", "Thank you for your continued support of Setouchi Steel Works. We regret that we must write to you regarding the quality of two recent Westmarra Fines cargoes."),
        ("p", "Our receiving laboratory analysed both cargoes on discharge. The silica content of both cargoes is above the contract limit of 4.50%, and the alumina is close to our limit. "
              "Our results are as follows:"),
        ("table", ["Cargo", "Vessel", "Loaded", "Dry t", "Our assay date", "Fe %", "SiO2 %", "Al2O3 %", "P %", "Penalty on our assay USD"], rows),
        ("p", f"The higher silica reduced productivity at our No. 2 sinter plant during the period these cargoes were consumed and increased flux and coke consumption at the blast furnace. "
              f"We estimate this consequential loss at USD {consequential:,}."),
        ("p", f"We therefore claim USD {n0(total)} as the contract penalty calculated on our discharge-port assays, plus USD {consequential:,} for the consequential loss, a total of USD {n0(total + consequential)}."),
        ("p", "In addition, we kindly request that Westmarra Iron:"),
        ("bullets", ["Explain the root cause of the silica increase in these cargoes, including any change to the blend of the stacks they were loaded from.",
                     "Describe the corrective actions you will take so that future Westmarra Fines cargoes meet the contract specification.",
                     "Offer a price concession on our next nominated Westmarra Fines cargo while confidence in the product is restored."]),
        ("p", "We value our long relationship with Westmarra Iron and we would appreciate your written response by 11 December 2026."),
        ("p", "Yours sincerely,"),
        ("p", f"{c['name']}"),
        ("p", f"{c['title']}, Setouchi Steel Works Co., Ltd."),
    ]
    return "Setouchi Steel Works Quality Claim (27 Nov 2026)", blocks


# ----------------------------------------------------------------------------- (h) tomorrow's draft plan
def draft_iop():
    from sim.build_tables import build
    s, _ = build()
    p = s.make_plan(s.ndays, s.H_END - 1.0, "A")
    p["plan_id"] = p["plan_id"].replace("RevA", "Draft")
    return p


# ----------------------------------------------------------------------------- main
def main():
    OUT.mkdir(parents=True, exist_ok=True)
    index = []

    def doc(title, blocks, folder, slug, pdf=False):
        (OUT / f"{slug}.html").write_text(to_html(title, blocks))
        files = {"html": str(OUT / f"{slug}.html")}
        if pdf:
            to_pdf(title, blocks, OUT / f"{slug}.pdf")
            files["pdf"] = str(OUT / f"{slug}.pdf")
        index.append(dict(name=title, kind="doc", folder=folder, slug=slug, files=files))

    def sheet(title, tabs, folder, slug):
        to_xlsx(title, tabs, OUT / f"{slug}.xlsx")
        index.append(dict(name=title, kind="sheet", folder=folder, slug=slug, files={"xlsx": str(OUT / f"{slug}.xlsx")}))

    t, b = network_rules(); doc(t, b, F_RAIL, "network_operating_rules")
    t, tabs = possession_plan(); sheet(t, tabs, F_RAIL, "q4_possession_plan")
    t, b = stockyard_standard(); doc(t, b, F_PORT, "stockyard_blending_standard")
    t, tabs = spec_sheet(); sheet(t, tabs, F_PORT, "product_spec_penalty_schedule")
    t, b = cd2_incident(); doc(t, b, F_PORT, "incident_cd2_gearbox", pdf=True)
    for title, blocks, w in weekly_minutes():
        doc(title, blocks, F_MEET, f"coordination_meeting_{w:%Y%m%d}", pdf=True)
    t, b = setouchi_claim(); doc(t, b, F_CUST, "setouchi_quality_claim")
    p = draft_iop()
    sys.path.insert(0, str(ROOT / "docs"))
    from render_iop import write_xlsx
    d = dt.date.fromisoformat(p["production_date"])
    title = f"Draft 24h IOP for {d:%d %b %Y}"
    write_xlsx(p, OUT / "draft_iop.xlsx")
    (OUT / "draft_iop.json").write_text(json.dumps(p, indent=1, default=str))
    index.append(dict(name=title, kind="sheet", folder=F_OPS, slug="draft_iop", files={"xlsx": str(OUT / "draft_iop.xlsx")}))
    (OUT / "index.json").write_text(json.dumps(index, indent=1))
    bad = [x["name"] for x in index for f in x["files"].values() if f.endswith(".html") and ("—" in Path(f).read_text() or "–" in Path(f).read_text())]
    print(f"built {len(index)} Drive items in {OUT}; dash check failures: {bad}")


if __name__ == "__main__":
    main()
