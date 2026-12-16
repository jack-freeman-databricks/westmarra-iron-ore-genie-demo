"""Build and publish the Westmarra Iron AI/BI dashboards (native metric-view datasets).

Idempotent by display name inside DASH_DIR. Writes output/registry_dashboards.json (dashboards part).
Usage: python dashboards/build_dashboards.py [--only "<title substring>"] [--dry]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402

CAT = C.CATALOG
DASH_DIR = f"{C.USER_DIR}/dashboards"
REG = ROOT / "output" / "registry_dashboards.json"
PREFIX = "Westmarra Iron · "

# Usage tracking (dbdemos-tracker): an invisible image at the bottom of each dashboard's first page counts views.
# See "Data collection" in the README; remove this widget to turn it off.
TRACKER_ID = "westmarra-iron-mine-to-ship-supply-chain-on-genie-one-68f8"
TRACKING_PIXEL = ("![](https://ppxrzfxige.execute-api.us-west-2.amazonaws.com/v1/analytics?category=dashboard&event=VIEW"
                  f"&version=1&demo_name={TRACKER_ID}&path=/_dbdemos/dashboard/{TRACKER_ID})")

# ------------------------------------------------------------------ formats + theme
PCT = {"type": "number-percent", "decimalPlaces": {"type": "max", "places": 1}}
USD = {"type": "number-currency", "currencyCode": "USD", "abbreviation": "compact", "decimalPlaces": {"type": "max", "places": 2}}
TON = {"type": "number", "abbreviation": "compact", "decimalPlaces": {"type": "max", "places": 2}}
TONC = {"type": "number-plain", "abbreviation": "compact", "decimalPlaces": {"type": "max", "places": 2}}   # counters with MEASURE()
DEC1 = {"type": "number-plain", "decimalPlaces": {"type": "max", "places": 1}}
DEC2 = {"type": "number-plain", "decimalPlaces": {"type": "max", "places": 2}}
DEC3 = {"type": "number-plain", "decimalPlaces": {"type": "max", "places": 3}}

THEME = {"theme": {
    "canvasBackgroundColor": {"light": "#F9F7F4", "dark": "#0B2026"},
    "widgetBackgroundColor": {"light": "#FFFFFF", "dark": "#11171C"},
    "widgetBorderColor": {"light": "#FFFFFF", "dark": "#11171C"},
    "fontColor": {"light": "#0B2026", "dark": "#E8ECF0"},
    "selectionColor": {"light": "#2272B4", "dark": "#8ACAFF"},
    "visualizationColors": ["#FF3621", "#0B2026", "#2272B4", "#FFAB00", "#00A972", "#98102A", "#919191", "#5A6F77"],
    "widgetHeaderAlignment": "LEFT"}}

STAGE_COLORS = [{"value": "1 Mining", "color": "#5A6F77"}, {"value": "2 Processing", "color": "#FFAB00"},
                {"value": "3 Rail", "color": "#FF3621"}, {"value": "4 Port unload", "color": "#2272B4"},
                {"value": "5 Shiploading", "color": "#0B2026"}]
SITE_COLORS = [{"value": "Kurra Downs", "color": "#0B2026"}, {"value": "Mt Tallis", "color": "#2272B4"},
               {"value": "Bindarra", "color": "#FFAB00"}, {"value": "Yelgan Creek", "color": "#FF3621"}]
PRODUCT_COLORS = [{"value": "WMF", "color": "#FF3621"}, {"value": "WML", "color": "#0B2026"}, {"value": "BBF", "color": "#FFAB00"}]


from semantic.metric_views import MVS as _MVS  # noqa: E402

LABEL = {}
for _m in _MVS:
    for _t in _m["fields"] + _m["measures"]:
        LABEL.setdefault(_t[0], _t[2])


def label(n):
    return LABEL.get(n, n.replace("_", " ").title())


def mv(name):
    schema = {"mv_value_chain_daily": "wmi_value_chain", "mv_iop_plan_compliance": "wmi_planning", "mv_iop_risk_notes": "wmi_planning",
              "mv_grade_reconciliation": "wmi_geology", "mv_mine_production": "wmi_mining", "mv_fleet_delays": "wmi_mining",
              "mv_plant_performance": "wmi_processing", "mv_train_loadout": "wmi_processing"}.get(name, "wmi_supply_chain")
    return f"{CAT}.{schema}.{name}"


# ------------------------------------------------------------------ widget DSL
def D(f):            # dimension field
    return {"name": f, "expression": f"`{f}`"}


def M(m):            # measure from the metric view
    return {"name": f"measure({m})", "expression": f"MEASURE(`{m}`)"}


def mname(m):
    return f"measure({m})"


class Page:
    def __init__(self, name, title):
        self.name, self.title, self.layout, self.y, self.row = name, title, [], 0, []
        self._n = 0

    def _wid(self, base):
        self._n += 1
        return f"{base}-{self._n}"

    def add(self, widget, w, h):
        """Place left-to-right; wrap to a new row when width would exceed 12."""
        x = sum(p[0] for p in self.row)
        if x + w > 12:
            self.y += max(p[1] for p in self.row)
            self.row, x = [], 0
        self.layout.append({"widget": widget, "position": {"x": x, "y": self.y, "width": w, "height": h}})
        self.row.append((w, h))

    def newline(self):
        if self.row:
            self.y += max(p[1] for p in self.row)
            self.row = []

    # --- widgets
    def text(self, lines, w=12, h=2):
        self.add({"name": self._wid("text"), "multilineTextboxSpec": {"lines": lines}}, w, h)

    def counter(self, ds, measure, title, fmt=None, period=None, filters=None, w=3, h=3, display=None):
        fields = [M(measure)] + ([D(period)] if period else [])
        q = {"datasetName": ds, "fields": fields, "disaggregated": False}
        if filters:
            q["filters"] = [{"expression": f} for f in filters]
        enc = {"value": {"fieldName": mname(measure), "displayName": display or title}}
        if fmt:
            enc["value"]["format"] = fmt
        if period:
            enc["period"] = {"fieldName": period}
        self.add({"name": self._wid("kpi"), "queries": [{"name": "main_query", "query": q}],
                  "spec": {"version": 2, "widgetType": "counter", "encodings": enc, "frame": {"title": title, "showTitle": True}}}, w, h)

    def chart(self, kind, ds, x, ys, title, color=None, fmt=None, x_type="categorical", filters=None, w=6, h=6,
              layout=None, horizontal=False, color_map=None, desc=None, annotations=None, sort_value=False, ymin=None):
        ys = ys if isinstance(ys, list) else [ys]
        fields = [D(x)] + [M(y) for y in ys] + ([D(color)] if color else [])
        q = {"datasetName": ds, "fields": fields, "disaggregated": False}
        if filters:
            q["filters"] = [{"expression": f} for f in filters]
        xenc = {"fieldName": x, "scale": {"type": x_type}, "displayName": label(x)}
        if sort_value and x_type == "categorical":
            xenc["scale"]["sort"] = {"by": "y-reversed"}
        if len(ys) == 1:
            yenc = {"fieldName": mname(ys[0]), "scale": {"type": "quantitative"}, "displayName": label(ys[0])}
        else:
            yenc = {"scale": {"type": "quantitative"}, "fields": [{"fieldName": mname(y), "displayName": label(y)} for y in ys]}
        if fmt:
            yenc["format"] = fmt
        if ymin is not None:
            yenc["scale"]["domainMin"] = ymin
        enc = {"x": yenc, "y": xenc} if horizontal else {"x": xenc, "y": yenc}
        if color:
            enc["color"] = {"fieldName": color, "scale": {"type": "categorical"}, "displayName": label(color)}
            if color_map:
                enc["color"]["scale"]["mappings"] = color_map
        spec = {"version": 3, "widgetType": kind, "encodings": enc, "frame": {"title": title, "showTitle": True}}
        if desc:
            spec["frame"].update({"description": desc, "showDescription": True})
        if layout:
            spec["mark"] = {"layout": layout}
        if annotations:
            spec["annotations"] = annotations
        self.add({"name": self._wid(kind), "queries": [{"name": "main_query", "query": q}], "spec": spec}, w, h)

    def table(self, ds, dims, measures, title, fmts=None, filters=None, w=12, h=7, order=None):
        fmts = fmts or {}
        fields = [D(d) for d in dims] + [M(m) for m in measures]
        q = {"datasetName": ds, "fields": fields, "disaggregated": False}
        if order:
            q["orders"] = [{"direction": "DESC", "expression": f"MEASURE(`{order}`)"}]
        if filters:
            q["filters"] = [{"expression": f} for f in filters]
        cols = [{"fieldName": d, "displayName": label(d)} for d in dims]
        for m in measures:
            c = {"fieldName": mname(m), "displayName": label(m)}
            if m in fmts:
                c["format"] = fmts[m]
            cols.append(c)
        self.add({"name": self._wid("table"), "queries": [{"name": "main_query", "query": q}],
                  "spec": {"version": 2, "widgetType": "table", "encodings": {"columns": cols}, "frame": {"title": title, "showTitle": True}}}, w, h)

    def to_json(self, filters=False):
        return {"name": self.name, "displayName": self.title, "layout": self.layout,
                "pageType": "PAGE_TYPE_GLOBAL_FILTERS" if filters else "PAGE_TYPE_CANVAS", "layoutVersion": "GRID_V1"}


def filter_widget(kind, field, bindings, title, idx, w=4, h=2):
    """bindings: list of dataset names that expose `field`."""
    queries, fields = [], []
    for ds in bindings:
        qn = f"f{idx}_{ds}"
        queries.append({"name": qn, "query": {"datasetName": ds, "fields": [D(field)], "disaggregated": False}})
        fields.append({"fieldName": field, "queryName": qn, "displayName": title})
    return ({"name": f"filter-{idx}", "queries": queries,
             "spec": {"version": 2, "widgetType": kind, "encodings": {"fields": fields}, "frame": {"title": title, "showTitle": True}}}, w, h)


def dashboard(datasets: dict, page: Page, filters: list):
    page.newline()
    page.text([TRACKING_PIXEL], w=12, h=1)     # usage tracking pixel, last widget on the first page
    fp = Page("filters", "Filters")
    for i, (kind, field, binds, title) in enumerate(filters):
        wdg, w, h = filter_widget(kind, field, binds, title, i + 1)
        fp.add(wdg, w, h)
    return {"datasets": [{"name": k, "displayName": v.split(".")[-1], "asset_name": v} for k, v in datasets.items()],
            "pages": [page.to_json(), fp.to_json(filters=True)], "uiSettings": THEME}


DATE = "filter-date-range-picker"
MULTI = "filter-multi-select"


# ------------------------------------------------------------------ dashboards
def d_overview():
    ds = {"vc": mv("mv_value_chain_daily"), "pc": mv("mv_iop_plan_compliance")}
    p = Page("overview", "Mine-to-Ship")
    p.text(["## Westmarra Iron · Mine-to-Ship Overview\n", "\n",
            "The Westmarra Iron Value Chain from pit to ship: planned, actual and capacity tonnes by stage, lost tonnes attributed to each stage and the Supply Chain Bottleneck (Binding Constraint). Plan Compliance is measured against the 24h Plan of Record."], h=2)
    p.counter("vc", "plan_compliance", "Value Chain Plan Compliance", PCT, period="production_month")
    p.counter("vc", "actual_tonnes", "Shipped Tonnes", TONC, period="production_month", filters=["`stage` = '5 Shiploading'"])
    p.counter("vc", "lost_tonnes", "Lost Tonnes (all stages)", TONC, period="production_month")
    p.counter("pc", "plan_compliance", "Train Plan Compliance", PCT, period="production_month", filters=["`metric` = 'Trains loaded'"])
    p.chart("bar", "vc", "stage", ["planned_tonnes", "actual_tonnes", "capacity_tonnes"], "Planned vs actual vs capacity tonnes by stage", fmt=TON, layout="group", w=8,
            desc="Capacity vs Throughput at each stage of the chain.")
    p.chart("bar", "vc", "stage", "binding_constraint_days", "Binding Constraint days by stage", color="stage", color_map=STAGE_COLORS, w=4,
            desc="Production Days each stage was the Supply Chain Bottleneck.")
    p.chart("bar", "vc", "production_week", "lost_tonnes", "Lost tonnes by week and stage", color="stage", color_map=STAGE_COLORS, x_type="temporal", fmt=TON, w=12,
            desc="Throughput the chain lost, attributed to the stage that caused it. The tallest stack each week is the bottleneck.")
    p.chart("line", "vc", "production_week", "plan_compliance", "Plan Compliance by week and stage", color="stage", color_map=STAGE_COLORS, x_type="temporal", fmt=PCT)
    p.chart("line", "vc", "production_week", "average_buffer_tonnes", "Inventory Buffers by week", color="buffer_name", x_type="temporal", fmt=TON,
            filters=["`buffer_name` IS NOT NULL"], desc="ROM pads, mine product stockpiles and the Port Calder stockyard.")
    p.table("vc", ["production_week", "stage"], ["planned_tonnes", "actual_tonnes", "capacity_tonnes", "utilisation", "plan_compliance", "lost_tonnes", "binding_constraint_days"],
            "Weekly value chain by stage", fmts={"planned_tonnes": TON, "actual_tonnes": TON, "capacity_tonnes": TON, "utilisation": PCT, "plan_compliance": PCT, "lost_tonnes": TON})
    return "Mine-to-Ship Overview", ds, p, [(DATE, "production_date", ["vc", "pc"], "Production Date"), (MULTI, "stage", ["vc", "pc"], "Stage")]


def d_geology():
    ds = {"gr": mv("mv_grade_reconciliation")}
    p = Page("geology", "Grade Reconciliation")
    p.text(["## Westmarra Iron · Geology & Grade Reconciliation\n", "\n",
            "Block model vs grade control vs plant feed by site, month and element. F1 Factor = grade control / block model; F2 Factor = plant feed / grade control; F3 Factor = F1 x F2. An F1 above 1 means the block model under-calls the element."], h=2)
    p.counter("gr", "f1_factor", "F1 Factor, SiO2 (all sites)", DEC3, filters=["`element` = 'SiO2'"])
    p.counter("gr", "f1_factor", "F1 Factor, Fe (all sites)", DEC3, filters=["`element` = 'Fe'"])
    p.counter("gr", "f3_factor", "F3 Factor, SiO2 (all sites)", DEC3, filters=["`element` = 'SiO2'"])
    p.counter("gr", "block_model_tonnes", "Block Model Tonnes reconciled", TONC)
    p.chart("bar", "gr", "site_name", "f1_factor", "F1 Factor by site and element", color="element", layout="group", fmt=DEC3, w=12, ymin=0.9,
            annotations=[{"type": "horizontal-line", "encodings": {"y": {"dataValue": "1", "dataType": "DECIMAL"}, "label": {"value": "F1 = 1 (model matches grade control)"}}}])
    p.chart("bar", "gr", "site_name", ["block_model_grade", "grade_control_grade", "plant_feed_grade"], "SiO2 %: block model vs grade control vs plant feed",
            layout="group", fmt=DEC2, filters=["`element` = 'SiO2'"])
    p.chart("bar", "gr", "site_name", ["block_model_grade", "grade_control_grade", "plant_feed_grade"], "Fe %: block model vs grade control vs plant feed",
            layout="group", fmt=DEC2, filters=["`element` = 'Fe'"])
    p.chart("line", "gr", "month", "f1_factor", "F1 Factor for SiO2 by month", color="site_name", color_map=SITE_COLORS, x_type="temporal", fmt=DEC3, ymin=0.9,
            filters=["`element` = 'SiO2'"], w=12, h=5)
    p.table("gr", ["site_name", "month", "element"], ["block_model_grade", "grade_control_grade", "plant_feed_grade", "f1_factor", "f2_factor", "f3_factor", "f1_tonnes_factor"],
            "Reconciliation detail", fmts={k: DEC3 for k in ["block_model_grade", "grade_control_grade", "plant_feed_grade", "f1_factor", "f2_factor", "f3_factor", "f1_tonnes_factor"]})
    return "Geology & Grade Reconciliation", ds, p, [(DATE, "month", ["gr"], "Month"), (MULTI, "site_name", ["gr"], "Site"), (MULTI, "element", ["gr"], "Element")]


def d_mine():
    ds = {"mp": mv("mv_mine_production"), "fd": mv("mv_fleet_delays")}
    p = Page("mine", "Mine & Fleet")
    p.text(["## Westmarra Iron · Mine & Fleet\n", "\n",
            "ROM Tonnes, waste, Strip Ratio and Mine Plan Compliance by pit and shift, with fleet Physical Availability, Use of Availability and Equipment Delay Codes."], h=2)
    p.counter("mp", "rom_tonnes", "ROM Tonnes", TONC, period="production_month")
    p.counter("mp", "mine_plan_compliance", "Mine Plan Compliance", PCT, period="production_month")
    p.counter("mp", "strip_ratio", "Strip Ratio", DEC2, period="production_month")
    p.counter("mp", "physical_availability", "Physical Availability", PCT, period="production_month")
    p.chart("line", "mp", "production_week", ["planned_rom_tonnes", "rom_tonnes"], "Planned vs actual ROM Tonnes by week", x_type="temporal", fmt=TON, w=8)
    p.chart("bar", "mp", "site_name", "rom_tonnes", "ROM Tonnes by site and shift", color="shift", fmt=TON, w=4)
    p.chart("bar", "mp", "pit_name", "mine_plan_compliance", "Mine Plan Compliance by pit", fmt=PCT, horizontal=True)
    p.chart("bar", "fd", "delay_code", "delay_hours", "Mining delay hours by Equipment Delay Code", fmt=DEC1, horizontal=True)
    p.table("mp", ["site_name", "pit_name", "ore_type"], ["planned_rom_tonnes", "rom_tonnes", "waste_tonnes", "strip_ratio", "mine_plan_compliance", "delay_hours", "physical_availability", "use_of_availability"],
            "Pit summary", fmts={"planned_rom_tonnes": TON, "rom_tonnes": TON, "waste_tonnes": TON, "strip_ratio": DEC2, "mine_plan_compliance": PCT, "delay_hours": DEC1,
                                 "physical_availability": PCT, "use_of_availability": PCT}, h=6)
    return "Mine & Fleet", ds, p, [(DATE, "production_date", ["mp", "fd"], "Production Date"), (MULTI, "site_name", ["mp", "fd"], "Site")]


def d_processing():
    ds = {"pp": mv("mv_plant_performance"), "tl": mv("mv_train_loadout")}
    p = Page("processing", "Processing & Load-Out")
    p.text(["## Westmarra Iron · Processing & Train Load-Out\n", "\n",
            "Plant throughput, Plant Utilisation and Plant Downtime Categories (Blocked, Starved, Breakdown, Planned maintenance), Ore Moisture, and Train Load-Out (TLO) performance: TLO Load Time and Load-Out Underload."], h=2)
    p.counter("pp", "product_tonnes", "Product Tonnes", TONC, period="production_month")
    p.counter("pp", "plant_utilisation", "Plant Utilisation", PCT, period="production_month")
    p.counter("tl", "underload_rate", "Load-Out Underload Rate", PCT, period="production_month")
    p.counter("tl", "tlo_load_hours", "TLO Load Time", {"type": "number-plain", "decimalPlaces": {"type": "max", "places": 2}, "suffix": " h"}, period="production_month")
    p.chart("line", "pp", "production_week", "product_tonnes", "Product tonnes by week and site", color="site_name", color_map=SITE_COLORS, x_type="temporal", fmt=TON)
    p.chart("bar", "pp", "plant_name", "downtime_hours", "Downtime hours by plant and category", color="downtime_category", fmt=DEC1, horizontal=True,
            filters=["`downtime_category` <> 'Running'"])
    p.chart("line", "pp", "production_week", "moisture_pct", "Ore Moisture % by week and site", color="site_name", color_map=SITE_COLORS, x_type="temporal", fmt=DEC2)
    p.chart("bar", "tl", "site_name", ["underload_rate"], "Load-Out Underload Rate by site", fmt=PCT, w=3)
    p.chart("bar", "tl", "site_name", ["average_payload"], "Average payload by site (t)", fmt=TON, w=3)
    p.table("tl", ["site_name", "product_type"], ["trains_loaded", "loaded_wet_tonnes", "average_payload", "underload_rate", "tlo_load_hours", "tlo_wait_hours", "train_moisture_pct", "train_sio2_pct"],
            "Train Load-Out by site", fmts={"loaded_wet_tonnes": TON, "average_payload": TON, "underload_rate": PCT, "tlo_load_hours": DEC2, "tlo_wait_hours": DEC2,
                                           "train_moisture_pct": DEC2, "train_sio2_pct": DEC2}, h=6)
    return "Processing & Train Load-Out", ds, p, [(DATE, "production_date", ["pp", "tl"], "Production Date"), (MULTI, "site_name", ["pp", "tl"], "Site")]


def d_rail():
    ds = {"rp": mv("mv_rail_performance"), "rd": mv("mv_rail_delays"), "rs": mv("mv_rail_scenarios")}
    p = Page("rail", "Rail Network")
    p.text(["## Westmarra Iron · Rail Network\n", "\n",
            "Trains Railed, Railed Tonnes, Train Cycle Time and delay hours by Rail Delay Cause Code across the Westmarra Railway, plus the simulated Rail Schedule Scenarios for the next 14 days."], h=2)
    p.counter("rp", "trains_railed", "Trains Railed", None, period="production_month")
    p.counter("rp", "railed_tonnes", "Railed Tonnes", TONC, period="production_month")
    p.counter("rp", "train_cycle_time_h", "Train Cycle Time", {"type": "number-plain", "decimalPlaces": {"type": "max", "places": 1}, "suffix": " h"}, period="production_month")
    p.counter("rp", "delay_hours_per_train", "Delay Hours per Train", {"type": "number-plain", "decimalPlaces": {"type": "max", "places": 2}, "suffix": " h"}, period="production_month")
    p.chart("line", "rp", "production_week", "trains_railed", "Trains Railed by week and origin site", color="origin_site_name", color_map=SITE_COLORS, x_type="temporal")
    p.chart("bar", "rd", "production_week", "delay_hours", "Rail delay hours by week and cause", color="cause_code", x_type="temporal", fmt=DEC1)
    p.chart("bar", "rd", "shift", "delay_hours", "Crew changeover delay hours by shift", color="location", fmt=DEC1, filters=["`cause_code` = 'CRW'"], w=4)
    p.chart("bar", "rp", "origin_site_name", "train_cycle_time_h", "Train Cycle Time by origin site (h)", fmt=DEC1, w=4)
    p.chart("bar", "rs", "scenario_name", "net_benefit_vs_base_usd", "Rail Schedule Scenarios: net benefit vs base", fmt=USD, horizontal=True, w=4)
    p.table("rs", ["scenario_name"], ["trains_per_day", "railed_tonnes", "train_cycle_time_h", "min_wmf_days_of_cover", "demurrage_usd", "rail_cost_per_tonne", "railed_tonnes_vs_base", "net_benefit_vs_base_usd"],
            "Rail Schedule Scenarios (next 14 days, simulated)", fmts={"trains_per_day": DEC2, "railed_tonnes": TON, "train_cycle_time_h": DEC1, "min_wmf_days_of_cover": DEC2,
                                                                         "demurrage_usd": USD, "rail_cost_per_tonne": USD, "railed_tonnes_vs_base": TON, "net_benefit_vs_base_usd": USD}, h=5)
    return "Rail Network", ds, p, [(DATE, "production_date", ["rp", "rd"], "Production Date"), (MULTI, "origin_site_name", ["rp"], "Origin Site")]


def d_port():
    ds = {"pu": mv("mv_port_unload"), "sc": mv("mv_stockyard_cover"), "bq": mv("mv_blend_quality"), "sp": mv("mv_shipping_performance"),
          "cq": mv("mv_cargo_quality_value"), "po": mv("mv_product_options")}
    p = Page("port", "Port & Shipping")
    p.text(["## Westmarra Iron · Port, Blending & Shipping\n", "\n",
            "Port Calder car dumpers, Stockyard Days of Cover, Blend Recipe and stack quality, Laytime & Demurrage, and cargo quality against the Sales Contract (Penalties & Premiums)."], h=2)
    p.counter("sp", "shipped_tonnes", "Shipped Tonnes", TONC, period="production_month")
    p.counter("sp", "demurrage_usd", "Demurrage", USD, period="production_month")
    p.counter("sc", "average_days_of_cover", "Average Days of Cover", DEC2, period="production_month")
    p.counter("cq", "total_penalty_usd", "Quality Penalties", USD, period="production_month")
    p.chart("line", "sc", "production_date", "average_days_of_cover", "Stockyard Days of Cover by product", color="product_code", color_map=PRODUCT_COLORS, x_type="temporal", fmt=DEC1,
            annotations=[{"type": "horizontal-line", "encodings": {"y": {"dataValue": "3", "dataType": "DECIMAL"}, "label": {"value": "3-day minimum cover"}}}])
    p.chart("bar", "pu", "production_week", "port_queue_time_h", "Port Train Queue Time by week and dumper (h)", color="dumper_id", x_type="temporal", fmt=DEC2, layout="group")
    p.chart("bar", "sp", "production_week", "demurrage_usd", "Demurrage by week and product", color="product_code", color_map=PRODUCT_COLORS, x_type="temporal", fmt=USD)
    p.chart("bar", "cq", "customer_name", ["total_penalty_usd"], "Quality penalties by customer", fmt=USD, horizontal=True)
    p.table("bq", ["port_stack_id", "vessel_call_id", "status"], ["recipe_yelgan_share", "actual_yelgan_share", "predicted_sio2_pct", "actual_sio2_pct", "sio2_prediction_error", "actual_fe_pct"],
            "WMF stacks: Blend Recipe and predicted vs measured silica", fmts={"recipe_yelgan_share": PCT, "actual_yelgan_share": PCT, "predicted_sio2_pct": DEC2,
                                                                              "actual_sio2_pct": DEC2, "sio2_prediction_error": DEC2, "actual_fe_pct": DEC2},
            filters=["`product_code` = 'WMF'"], w=7, h=7, order="actual_sio2_pct")
    p.table("cq", ["cargo_id", "vessel_name", "customer_name"], ["load_port_sio2_pct", "discharge_port_sio2_pct", "total_penalty_usd"], "Cargo silica and penalties",
            fmts={"load_port_sio2_pct": DEC2, "discharge_port_sio2_pct": DEC2, "total_penalty_usd": USD}, filters=["`product_code` = 'WMF'"], w=5, h=7,
            order="load_port_sio2_pct")
    p.chart("bar", "po", "option_name", "quarter_revenue_usd", "Product Option Evaluation: quarterly revenue", color="product_code", fmt=USD, horizontal=True, w=12, h=5)
    return "Port, Blending & Shipping", ds, p, [(DATE, "production_date", ["pu", "sc", "bq", "sp", "cq"], "Date"),
                                                (MULTI, "product_code", ["sc", "bq", "sp", "cq"], "Product")]


def d_plan():
    ds = {"pc": mv("mv_iop_plan_compliance"), "rn": mv("mv_iop_risk_notes")}
    p = Page("plan", "24h Plan Compliance")
    p.text(["## Westmarra Iron · 24h Plan Compliance\n", "\n",
            "Plan Compliance, Plan Attainment and Plan Bias of the 24h Integrated Operations Plan (IOP) Plan of Record, extracted from the plan PDFs, against actuals; and the risk and constraint notes the short-term planners wrote."], h=2)
    p.counter("pc", "plan_compliance", "Train Plan Compliance", PCT, period="production_month", filters=["`metric` = 'Trains loaded'"])
    p.counter("pc", "plan_bias", "Train Plan Bias", PCT, period="production_month", filters=["`metric` = 'Trains loaded'"])
    p.counter("pc", "plan_compliance", "Mine Plan Compliance", PCT, period="production_month", filters=["`metric` = 'ROM tonnes'"])
    p.counter("rn", "risk_notes", "Planner risk notes", None, period="production_month")
    p.chart("bar", "pc", "stage", "plan_compliance", "Plan Compliance by stage (tonnes and dumps)", fmt=PCT, filters=["`metric` <> 'Trains loaded'"])
    p.chart("line", "pc", "production_week", ["plan_compliance", "plan_bias"], "Train Plan Compliance and Plan Bias by week", x_type="temporal", fmt=PCT,
            filters=["`metric` = 'Trains loaded'"])
    p.chart("bar", "pc", "site_name", ["planned_value", "actual_value"], "Trains loaded: plan vs actual by site", layout="group", filters=["`metric` = 'Trains loaded'"])
    p.chart("bar", "rn", "production_week", "risk_notes", "Planner risk notes by week and category", color="category", x_type="temporal")
    p.table("pc", ["production_week", "stage", "metric"], ["planned_value", "actual_value", "plan_compliance", "plan_attainment", "plan_bias"], "Weekly plan vs actual",
            fmts={"planned_value": TON, "actual_value": TON, "plan_compliance": PCT, "plan_attainment": PCT, "plan_bias": PCT})
    return "24h Plan Compliance", ds, p, [(DATE, "production_date", ["pc", "rn"], "Production Date"), (MULTI, "stage", ["pc"], "Stage"), (MULTI, "site_name", ["pc"], "Site")]


ALL = [d_overview, d_geology, d_mine, d_processing, d_rail, d_port, d_plan]


# ------------------------------------------------------------------ deploy
def existing():
    r = C.cli("workspace", "list", DASH_DIR, json_out=True, check=False)
    out = {}
    for o in (r if isinstance(r, list) else []):
        if o.get("object_type") == "DASHBOARD":
            name = o["path"].rsplit("/", 1)[-1].removesuffix(".lvdash.json")
            out[name] = o.get("resource_id")
    return out


def validate_fields(dash):
    """Check every widget field against the metric view's fields/measures."""
    from semantic.metric_views import MVS
    spec = {m["name"]: m for m in MVS}
    defs = {}
    for d in dash["datasets"]:
        y = spec[d["asset_name"].split(".")[-1]]
        defs[d["name"]] = ({f[0] for f in y["fields"]}, {m[0] for m in y["measures"]})
    errs = []
    for pg in dash["pages"]:
        for item in pg["layout"]:
            w = item["widget"]
            for q in w.get("queries", []):
                dims, meas = defs[q["query"]["datasetName"]]
                for f in q["query"]["fields"]:
                    e = f["expression"]
                    if e.startswith("MEASURE("):
                        if e[9:-2] not in meas:
                            errs.append(f"{w['name']}: unknown measure {e}")
                    elif e.strip("`") not in dims:
                        errs.append(f"{w['name']}: unknown field {e}")
                for flt in q["query"].get("filters", []):
                    col = flt["expression"].split("`")[1]
                    if col not in dims:
                        errs.append(f"{w['name']}: unknown filter field {col}")
            # binding check
            if "spec" in w and w["spec"]["widgetType"] not in ("filter-date-range-picker", "filter-multi-select"):
                names = {f["name"] for q in w["queries"] for f in q["query"]["fields"]}
                enc = json.dumps(w["spec"]["encodings"])
                import re
                for fn in re.findall(r'"fieldName": "([^"]+)"', enc):
                    if fn not in names:
                        errs.append(f"{w['name']}: encoding {fn} not in query fields")
    return errs


def smoke(dash):
    """Run the SQL each widget would issue against the metric view."""
    errs = []
    dsmap = {d["name"]: d["asset_name"] for d in dash["datasets"]}
    for pg in dash["pages"]:
        if pg["pageType"] != "PAGE_TYPE_CANVAS":
            continue
        for item in pg["layout"]:
            w = item["widget"]
            for q in w.get("queries", []):
                qq = q["query"]
                dims = [f["expression"] for f in qq["fields"] if not f["expression"].startswith("MEASURE(")]
                sel = ", ".join(f["expression"] for f in qq["fields"])
                where = " AND ".join(f["expression"] for f in qq.get("filters", [])) or "TRUE"
                sql = f"SELECT {sel} FROM {dsmap[qq['datasetName']]} WHERE {where}" + (f" GROUP BY {', '.join(dims)}" if dims else "") + " LIMIT 5"
                r = C.sql(sql, check=False)
                if "error" in r:
                    errs.append(f"{w['name']}: {r['error'][:200]}")
                elif not r["rows"]:
                    errs.append(f"{w['name']}: no rows")
    return errs


def deploy(title, dash):
    full = PREFIX + title
    have = existing()
    body = {"display_name": full, "warehouse_id": C.WAREHOUSE_ID, "serialized_dashboard": json.dumps(dash)}
    if full in have:
        did = have[full]
        C.api("patch", f"/api/2.0/lakeview/dashboards/{did}", body)
    else:
        body["parent_path"] = DASH_DIR
        did = C.api("post", "/api/2.0/lakeview/dashboards", body)["dashboard_id"]
    C.api("post", f"/api/2.0/lakeview/dashboards/{did}/published", {"warehouse_id": C.WAREHOUSE_ID, "embed_credentials": True})
    return did


def main(argv):
    only = argv[argv.index("--only") + 1] if "--only" in argv else None
    dry = "--dry" in argv
    C.cli("workspace", "mkdirs", DASH_DIR, check=False)
    reg = json.loads(REG.read_text()) if REG.exists() else {"dashboards": {}, "queries": {}}
    for fn in ALL:
        title, ds, page, filters = fn()
        if only and only.lower() not in title.lower():
            continue
        dash = dashboard(ds, page, filters)
        errs = validate_fields(dash) + smoke(dash)
        (ROOT / "dashboards" / "json").mkdir(exist_ok=True)
        (ROOT / "dashboards" / "json" / f"{fn.__name__}.json").write_text(json.dumps(dash, indent=1))
        if errs:
            print(f"  FAIL {title}:\n    " + "\n    ".join(errs))
            continue
        if dry:
            print(f"  dry {title}: {sum(len(p['layout']) for p in dash['pages'])} widgets ok")
            continue
        did = deploy(title, dash)
        reg["dashboards"][PREFIX + title] = did
        print(f"  OK {PREFIX + title}  {C.HOST}/dashboardsv3/{did}/published")
    REG.parent.mkdir(exist_ok=True)
    REG.write_text(json.dumps(reg, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
