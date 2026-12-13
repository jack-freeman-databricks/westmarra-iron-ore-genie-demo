"""Render every 24h Integrated Operations Plan (IOP) JSON to a planner Excel workbook and a PDF.

Inputs : output/plans/IOP-*.json (from sim/build_tables.py), model/westmarra.yaml
Outputs: output/docs/iop/xlsx/<plan_id>.xlsx   (openpyxl, 7 tabs)
         output/docs/iop/pdf/<plan_id>.pdf     (reportlab, landscape A4, printed-spreadsheet look)

Re-runnable: overwrites outputs. Text in the PDF is real text (extractable for ai_parse_document).
Usage: python3 docs/render_iop.py [plan_id ...]
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import yaml
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

ROOT = Path(__file__).resolve().parent.parent
PLANS = ROOT / "output" / "plans"
OUT = ROOT / "output" / "docs" / "iop"
M = yaml.safe_load((ROOT / "model" / "westmarra.yaml").read_text())
SITES = {k: v["name"] for k, v in M["sites"].items()}
CUST = {k: v["name"] for k, v in M["customers"].items()}
PROD = {k: v["name"] for k, v in M["products"].items()}
PEOPLE = M["people"]

NAVY = "0B2026"
LAVA = "FF3621"
RED_FILL = "FBD5D0"
AMBER_FILL = "FCE8C3"
GREY_FILL = "EEF0F2"


# ----------------------------------------------------------------------------- formatting helpers
def t_(x):
    return "" if x is None or x == "" else f"{float(x):,.0f}"


def h_(x):
    return "" if x is None or x == "" else f"{float(x):,.1f}"


def g_(x, n=2):
    return "" if x is None or x == "" else f"{float(x):.{n}f}"


def nice_date(iso: str) -> str:
    d = dt.date.fromisoformat(iso)
    return d.strftime("%a %d %b %Y")


def plan_status(p) -> str:
    return "Plan of Record" if p["revision"] == "A" else "Execution revision (not the Plan of Record)"


def summary_rows(p):
    s = p["summary"]
    return [
        ("Plan ID", p["plan_id"]),
        ("Production day", f"{nice_date(p['production_date'])}, 06:00 to 06:00 AWST"),
        ("Revision", f"Rev {p['revision']}: {plan_status(p)}"),
        ("Issued", f"{p['issued_ts']} AWST"),
        ("Revision trigger", p["trigger"] or "Scheduled daily issue"),
        ("Planned ROM tonnes (t)", t_(s["planned_rom_t"])),
        ("Planned product tonnes (t)", t_(s["planned_product_t"])),
        ("Planned trains (Train Slots)", str(s["planned_trains"])),
        ("Planned railed tonnes (t)", t_(s["planned_railed_t"])),
        ("Planned car dumper unloads", str(s["planned_dumps"])),
        ("Planned shipped tonnes (t)", t_(s["planned_shipped_t"])),
        ("Rakes available", str(s["rakes_available"])),
        ("Open risks and constraints", str(s["open_risks"])),
    ]


def sections(p):
    """Return ordered list of (title, header, rows, row_flags) for every table in the plan."""
    out = []
    risks = [[r["category"], r["severity"], r["note"]] for r in p["risks"]]
    out.append(("Risks & Constraints: planner notes", ["Category", "Severity", "Note"], risks,
                ["red" if r[1] == "High" else ("amber" if r[1] == "Medium" else None) for r in risks]))
    cons = []
    for c in p["rail_constraints"]:
        typ = c["constraint_type"]
        cons.append([c.get("section_id") or "", typ, c.get("start") or "", c.get("end") or "",
                     h_(c.get("hours")) if c.get("hours") is not None else "",
                     "Yes" if c.get("extended") else "No", c.get("detail", "")])
    out.append(("Rail constraints (Track Possessions and rakes out of service)",
                ["Section", "Constraint", "Start", "End", "Hours", "Extended", "Detail"], cons, ["amber"] * len(cons)))
    mine = [[f"{SITES[x['site_code']]} ({x['site_code']})", x["pit_id"], x["pit_name"], x["shift"], t_(x["planned_rom_t"]),
             t_(x["planned_waste_t"]), x["dig_blocks"], str(x["excavators"]), str(x["trucks"])] for x in p["mine"]]
    out.append(("Mine plan (Planned ROM Tonnes by pit and shift)",
                ["Site", "Pit", "Pit name", "Shift", "Planned ROM t", "Planned waste t", "Dig blocks", "Excavators", "Trucks"], mine, [None] * len(mine)))
    plant = [[f"{SITES[x['site_code']]} ({x['site_code']})", x["plant_id"], x["plant_name"], h_(x["planned_run_h"]), t_(x["planned_feed_tph"]),
              t_(x["planned_feed_t"]), t_(x["planned_fines_t"]), t_(x["planned_lump_t"]), x["maintenance"]] for x in p["plant"]]
    out.append(("Plant & TLO plan",
                ["Site", "Plant", "Plant name", "Planned run h", "Planned feed t/h", "Planned feed t", "Planned fines t", "Planned lump t", "Maintenance"],
                plant, ["amber" if x[8] else None for x in plant]))
    rail = [[x["train_no"], x["rake_id"], f"{SITES[x['origin_site_code']]} ({x['origin_site_code']})", x["product_type"].title(),
             x["planned_depart_port"], x["planned_load_start"], x["planned_load_end"], x["planned_port_arrive"], t_(x["planned_t"])] for x in p["rail"]]
    if not rail:
        rail = [["No Train Slots planned", "", "", "", "", "", "", "", ""]]
    out.append(("Rail schedule (Train Slots)",
                ["Train no", "Rake", "Origin TLO", "Product", "Depart port", "Load start", "Load end", "Arrive port", "Planned t"],
                rail, ["amber" if r[0].startswith("No ") else None for r in rail]))
    dmp = [[d["dumper"], h_(d["planned_hours_available"]), str(d["planned_dumps"])] for d in p["port"]["dumpers"]]
    out.append(("Port: car dumpers", ["Car dumper", "Planned hours available", "Planned unloads"], dmp,
                ["red" if float(d[1].replace(",", "")) < 24 else None for d in dmp]))
    yard = [[f"{PROD[y['product_code']]} ({y['product_code']})", t_(y["opening_t"]), t_(y["planned_in_t"]), t_(y["planned_out_t"]),
             t_(y["planned_closing_t"]), h_(y["days_of_cover"]) if y["days_of_cover"] is not None else ""] for y in p["port"]["stockyard"]]
    out.append(("Port: stockyard plan (Stockyard Days of Cover, 3-day minimum)",
                ["Product", "Opening t", "Planned in t", "Planned out t", "Planned closing t", "Days of cover"], yard,
                ["red" if y[5] and float(y[5]) < 3 else None for y in yard]))
    stk = [[x["port_stack_id"], x["product_code"], x["vessel_call_id"], t_(x["target_t"]), t_(x["current_t"]), x["status"], x["recipe"],
            g_(x["predicted_Fe"]), g_(x["predicted_SiO2"]), g_(x["predicted_Al2O3"]), g_(x["predicted_P"], 3)] for x in p["port"]["stacks"]]
    out.append(("Port: stacks and Blend Recipe (predicted grades on block-model basis)",
                ["Stack", "Product", "Vessel call", "Target t", "Built t", "Status", "Blend Recipe", "Pred Fe %", "Pred SiO2 %", "Pred Al2O3 %", "Pred P %"],
                stk, ["red" if x[8] and float(x[8]) > 4.4 and x[1] == "WMF" else None for x in stk]))
    ves = [[x["vessel_call_id"], x["vessel_name"], x["vessel_class"], x["product_code"], CUST.get(x["customer_code"], x["customer_code"]),
            t_(x["cargo_t"]), x["eta"], x["laycan"].replace(" - ", " to "), x["status"], x["port_stack_id"], f"{x['stack_progress_pct']}%",
            x["planned_load_complete"], h_(x["days_waiting"])] for x in p["vessels"]]
    out.append(("Vessels (Shipping Stem, next 48 h)",
                ["Call", "Vessel", "Class", "Product", "Customer", "Cargo t", "ETA", "Laycan", "Status", "Stack", "Stack %", "Planned load complete", "Days waiting"],
                ves, ["red" if x[12] and float(x[12]) > 0.8 else None for x in ves]))
    return out


# ----------------------------------------------------------------------------- Excel
THIN = Side(style="thin", color="B7BEC6")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _band(ws, p, ncols):
    title = f"Westmarra Iron | 24h Integrated Operations Plan | {nice_date(p['production_date'])} | Rev {p['revision']}"
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(ncols, 4))
    c = ws.cell(row=1, column=1, value=title)
    c.font = Font(bold=True, color="FFFFFF", size=13)
    c.fill = PatternFill("solid", fgColor=NAVY)
    c.alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 24
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max(ncols, 4))
    c = ws.cell(row=2, column=1, value=f"{p['plan_id']} | {plan_status(p)} | Issued {p['issued_ts']} AWST | Production day 06:00 to 06:00 AWST")
    c.font = Font(italic=True, color=NAVY, size=9)
    c.fill = PatternFill("solid", fgColor=GREY_FILL)


def _table(ws, start_row, header, rows, flags, numeric_cols=()):
    for j, h in enumerate(header, 1):
        c = ws.cell(row=start_row, column=j, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1B3139")
        c.border = BORDER
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for i, (r, f) in enumerate(zip(rows, flags), 1):
        for j, v in enumerate(r, 1):
            val = v
            if j - 1 in numeric_cols and isinstance(v, str) and v.replace(",", "").replace(".", "").replace("-", "").isdigit():
                val = float(v.replace(",", ""))
            c = ws.cell(row=start_row + i, column=j, value=val)
            c.border = BORDER
            c.alignment = Alignment(wrap_text=True, vertical="top")
            if isinstance(val, float):
                c.number_format = "#,##0" if abs(val) >= 100 else "0.00"
            if f == "red":
                c.fill = PatternFill("solid", fgColor=RED_FILL)
            elif f == "amber":
                c.fill = PatternFill("solid", fgColor=AMBER_FILL)
    return start_row + len(rows) + 2


def write_xlsx(p, path: Path):
    wb = Workbook()
    secs = {s[0]: s for s in sections(p)}
    ws = wb.active
    ws.title = "Summary"
    _band(ws, p, 6)
    ws.cell(row=4, column=1, value="Summary KPIs").font = Font(bold=True, size=11, color=NAVY)
    for i, (k, v) in enumerate(summary_rows(p), 5):
        a = ws.cell(row=i, column=1, value=k)
        a.font = Font(bold=True)
        a.border = BORDER
        a.fill = PatternFill("solid", fgColor=GREY_FILL)
        val = v
        if v and v.replace(",", "").isdigit():
            val = float(v.replace(",", ""))
        b = ws.cell(row=i, column=2, value=val)
        b.border = BORDER
        if isinstance(val, float):
            b.number_format = "#,##0"
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 70
    ws.freeze_panes = "A4"
    tabs = [("Mine", ["Mine plan (Planned ROM Tonnes by pit and shift)"], {4, 5, 7, 8}),
            ("Plant & TLO", ["Plant & TLO plan"], {3, 4, 5, 6, 7}),
            ("Rail Schedule", ["Rail schedule (Train Slots)", "Rail constraints (Track Possessions and rakes out of service)"], {4, 8}),
            ("Port & Vessels", ["Port: car dumpers", "Port: stockyard plan (Stockyard Days of Cover, 3-day minimum)",
                                "Port: stacks and Blend Recipe (predicted grades on block-model basis)", "Vessels (Shipping Stem, next 48 h)"],
             {1, 2, 3, 4, 5, 7, 8, 9, 10, 12}),
            ("Risks & Constraints", ["Risks & Constraints: planner notes"], set())]
    for name, keys, num in tabs:
        ws = wb.create_sheet(name)
        width = max(len(secs[k][1]) for k in keys)
        _band(ws, p, width)
        row = 4
        for k in keys:
            title, header, rows, flags = secs[k]
            ws.cell(row=row, column=1, value=title).font = Font(bold=True, size=11, color=NAVY)
            row = _table(ws, row + 1, header, rows, flags, numeric_cols=num)
        for j in range(1, width + 1):
            ws.column_dimensions[get_column_letter(j)].width = 16
        if name == "Risks & Constraints":
            ws.column_dimensions["A"].width = 14
            ws.column_dimensions["B"].width = 10
            ws.column_dimensions["C"].width = 120
        ws.freeze_panes = "A6"
    ws = wb.create_sheet("Sign-off")
    _band(ws, p, 4)
    rows = [("Prepared", p["prepared_by"], "Short-Term Planner"), ("Reviewed", p["reviewed_by"], "Train Control Superintendent"),
            ("Approved", p["approved_by"], "Integrated Operations Manager")]
    for j, h in enumerate(["Step", "Name", "Role", "Signed"], 1):
        c = ws.cell(row=4, column=j, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1B3139")
        c.border = BORDER
    for i, (a, b, r) in enumerate(rows, 5):
        for j, v in enumerate([a, b, r, f"{p['issued_ts']} AWST"], 1):
            ws.cell(row=i, column=j, value=v).border = BORDER
    for j, w in enumerate([12, 22, 32, 22], 1):
        ws.column_dimensions[get_column_letter(j)].width = w
    ws.freeze_panes = "A5"
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


# ----------------------------------------------------------------------------- PDF
PAGE = landscape(A4)
ST_CELL = ParagraphStyle("cell", fontName="Helvetica", fontSize=7.2, leading=8.6, alignment=TA_LEFT)
ST_HEAD = ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=7.2, leading=8.6, textColor=colors.white)
ST_H2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=10.5, leading=13, textColor=colors.HexColor("#" + NAVY), spaceBefore=6, spaceAfter=3)


class NumberedCanvas(rl_canvas.Canvas):
    """Canvas that knows the total page count (for 'Page n of m')."""

    def __init__(self, *args, plan=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved = []
        self.plan = plan

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        n = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            self._decorate(n)
            super().showPage()
        super().save()

    def _decorate(self, total):
        p = self.plan
        w, h = PAGE
        self.setFillColor(colors.HexColor("#" + NAVY))
        self.rect(0, h - 16 * mm, w, 16 * mm, stroke=0, fill=1)
        self.setFillColor(colors.HexColor("#" + LAVA))
        self.rect(0, h - 17 * mm, w, 1 * mm, stroke=0, fill=1)
        self.setFillColor(colors.white)
        self.setFont("Helvetica-Bold", 12.5)
        self.drawString(10 * mm, h - 9 * mm,
                        f"Westmarra Iron | 24h Integrated Operations Plan | {nice_date(p['production_date'])} | Rev {p['revision']}")
        self.setFont("Helvetica", 8)
        self.drawString(10 * mm, h - 13.6 * mm, f"{p['plan_id']}  |  {plan_status(p)}  |  Issued {p['issued_ts']} AWST  |  Production day 06:00 to 06:00 AWST")
        self.setFillColor(colors.HexColor("#5F6B73"))
        self.setFont("Helvetica", 7.5)
        self.drawString(10 * mm, 7 * mm, f"Prepared: {p['prepared_by']} (Short-Term Planner) | Reviewed: {p['reviewed_by']} (Train Control Superintendent) | "
                                         f"Approved: {p['approved_by']} (Integrated Operations Manager) | Page {self._pageNumber} of {total}")
        self.drawRightString(w - 10 * mm, 7 * mm, "WESTMARRA IRON INTERNAL | OPERATIONAL")


def _pdf_table(header, rows, flags, col_widths):
    data = [[Paragraph(h, ST_HEAD) for h in header]]
    for r in rows:
        data.append([Paragraph(str(v).replace("&", "&amp;").replace("<", "&lt;"), ST_CELL) for v in r])
    t = Table(data, colWidths=col_widths, repeatRows=1)
    style = [("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#B7BEC6")),
             ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B3139")),
             ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("TOPPADDING", (0, 0), (-1, -1), 1.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.6),
             ("LEFTPADDING", (0, 0), (-1, -1), 2.5), ("RIGHTPADDING", (0, 0), (-1, -1), 2.5)]
    for i, f in enumerate(flags, 1):
        if f == "red":
            style.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#" + RED_FILL)))
        elif f == "amber":
            style.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#" + AMBER_FILL)))
        elif i % 2 == 0:
            style.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#F7F8F9")))
    t.setStyle(TableStyle(style))
    return t


def write_pdf(p, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    W = PAGE[0] - 20 * mm
    doc = SimpleDocTemplate(str(path), pagesize=PAGE, leftMargin=10 * mm, rightMargin=10 * mm, topMargin=21 * mm, bottomMargin=13 * mm,
                            title=f"{p['plan_id']} 24h Integrated Operations Plan", author=p["prepared_by"],
                            subject="Westmarra Iron 24h Integrated Operations Plan")
    secs = sections(p)
    story = [Paragraph("Summary KPIs", ST_H2)]
    sr = summary_rows(p)
    half = (len(sr) + 1) // 2
    left, right = sr[:half], sr[half:] + [("", "")] * (2 * half - len(sr))
    rows = [[a, b, c, d] for (a, b), (c, d) in zip(left, right)]
    story.append(_pdf_table(["KPI", "Value", "KPI", "Value"], rows, [None] * len(rows), [W * .18, W * .32, W * .18, W * .32]))
    widths = {
        "Risks & Constraints: planner notes": [W * .1, W * .07, W * .83],
        "Rail constraints (Track Possessions and rakes out of service)": [W * .07, W * .17, W * .12, W * .12, W * .06, W * .07, W * .39],
        "Mine plan (Planned ROM Tonnes by pit and shift)": [W * .14, W * .07, W * .16, W * .06, W * .1, W * .1, W * .23, W * .07, W * .07],
        "Plant & TLO plan": [W * .13, W * .08, W * .25, W * .08, W * .08, W * .09, W * .09, W * .08, W * .12],
        "Rail schedule (Train Slots)": [W * .08, W * .06, W * .15, W * .07, W * .13, W * .13, W * .13, W * .13, W * .12],
        "Port: car dumpers": [W * .2, W * .2, W * .2],
        "Port: stockyard plan (Stockyard Days of Cover, 3-day minimum)": [W * .24, W * .14, W * .14, W * .14, W * .14, W * .12],
        "Port: stacks and Blend Recipe (predicted grades on block-model basis)": [W * .09, W * .06, W * .07, W * .08, W * .08, W * .07, W * .25, W * .075, W * .075, W * .075, W * .075],
        "Vessels (Shipping Stem, next 48 h)": [W * .05, W * .1, W * .08, W * .05, W * .12, W * .06, W * .1, W * .09, W * .08, W * .07, W * .05, W * .1, W * .05],
    }
    breaks_before = {"Mine plan (Planned ROM Tonnes by pit and shift)", "Rail schedule (Train Slots)", "Port: car dumpers"}
    for title, header, rows, flags in secs:
        if title in breaks_before:
            story.append(PageBreak())
        if not rows:
            rows, flags = [["None"] + [""] * (len(header) - 1)], [None]
        block = [Paragraph(title, ST_H2), _pdf_table(header, rows, flags, widths[title])]
        story.append(KeepTogether(block) if len(rows) < 14 else block[0])
        if len(rows) >= 14:
            story.append(block[1])
        story.append(Spacer(1, 3 * mm))
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(f"Sign-off: Prepared by {p['prepared_by']} (Short-Term Planner); reviewed by {p['reviewed_by']} "
                           f"(Train Control Superintendent); approved by {p['approved_by']} (Integrated Operations Manager). "
                           f"Rev A is the Plan of Record for the production day; later revisions are execution plans only.", ST_CELL))
    doc.build(story, canvasmaker=lambda *a, **k: NumberedCanvas(*a, plan=p, **k))


def main(ids=None):
    files = sorted(PLANS.glob("IOP-*.json"))
    if ids:
        files = [f for f in files if f.stem in ids]
    n = 0
    for f in files:
        p = json.loads(f.read_text())
        write_xlsx(p, OUT / "xlsx" / f"{p['plan_id']}.xlsx")
        write_pdf(p, OUT / "pdf" / f"{p['plan_id']}.pdf")
        n += 1
    print(f"rendered {n} plans to {OUT}")


if __name__ == "__main__":
    main(sys.argv[1:] or None)
