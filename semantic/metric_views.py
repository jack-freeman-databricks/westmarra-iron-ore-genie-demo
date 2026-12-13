"""Westmarra Iron metric views (UC metric views, YAML spec 1.1).

Each entry: name, schema (UC schema = domain node), comment, source, joins, fields, measures.
Field/measure tuples: (name, expr, display_name, comment, synonyms, format)
Run: python semantic/build_metric_views.py   (creates/replaces, certifies, tags, smoke-tests)
"""
from __future__ import annotations

import sys as _s, pathlib as _p
_s.path.insert(0, str(_p.Path(__file__).resolve().parent.parent))
import config as _cfg  # noqa: E402
C = _cfg.CATALOG
PCT = {"type": "percentage", "decimal_places": {"type": "max", "places": 1}}
USD = {"type": "currency", "currency_code": "USD", "decimal_places": {"type": "exact", "places": 0}, "abbreviation": "compact"}
USD2 = {"type": "currency", "currency_code": "USD", "decimal_places": {"type": "exact", "places": 2}}
T = {"type": "number", "decimal_places": {"type": "exact", "places": 0}, "abbreviation": "compact"}
N1 = {"type": "number", "decimal_places": {"type": "max", "places": 1}}
N2 = {"type": "number", "decimal_places": {"type": "max", "places": 2}}
N3 = {"type": "number", "decimal_places": {"type": "max", "places": 3}}


def f(name, expr, display, comment, syn=None, fmt=None):
    return (name, expr, display, comment, syn or [], fmt)


def dates(col, label="Production"):
    return [
        f("production_date", col, f"{label} Date", "Production Day (06:00 to 06:00 AWST, labelled by its start date).", ["date", "day"]),
        f("production_week", f"DATE_TRUNC('WEEK', {col})", f"{label} Week", "Week starting Monday that contains the Production Day.", ["week"]),
        f("production_month", f"DATE_TRUNC('MONTH', {col})", f"{label} Month", "Calendar month of the Production Day.", ["month"]),
    ]


SITE_JOIN = {"name": "dsite", "source": f"{C}.wmi_ref.dim_site", "on": "source.site_code = dsite.site_code"}
SITE_FIELDS = [f("site_code", "source.site_code", "Site Code", "Site code: KUR Kurra Downs, TAL Mt Tallis, BIN Bindarra, YEL Yelgan Creek.", ["site", "hub", "mine"]),
               f("site_name", "dsite.site_name", "Site Name", "Site name.", ["mine name", "hub name"])]

MVS = [
    # ------------------------------------------------------------------ Mining (parent): value chain + planning
    dict(name="mv_value_chain_daily", schema="wmi_value_chain", tag="Mining",
         comment="Westmarra Iron Value Chain by Production Day and stage (Mining, Processing, Rail, Port unload, Shiploading): planned, actual and capacity tonnes, utilisation, Plan Compliance, lost throughput attributed to each stage and the Supply Chain Bottleneck (Binding Constraint). Use for any cross-stage question: where is the bottleneck, which stage lost the most tonnes, how did the whole chain perform against plan.",
         source=f"{C}.wmi_value_chain.gold_value_chain_daily",
         fields=dates("production_date") + [
             f("stage", "stage", "Stage", "Value chain stage in order: 1 Mining, 2 Processing, 3 Rail, 4 Port unload, 5 Shiploading.", ["value chain stage", "supply chain stage", "step"]),
             f("stage_order", "stage_order", "Stage Order", "Stage sequence, 1 (mine) to 5 (ship)."),
             f("is_binding_constraint", "is_binding_constraint", "Is Binding Constraint", "True when the stage was the Supply Chain Bottleneck that day (largest lost throughput, at least 5,000 t).", ["bottleneck", "constraint"]),
             f("buffer_name", "buffer_name", "Upstream Buffer", "Inventory Buffer immediately upstream of the stage.", ["stockpile", "inventory"]),
         ],
         measures=[
             f("planned_tonnes", "SUM(planned_t)", "Planned Tonnes", "Tonnes in the 24h Plan of Record for the stage (wmt).", ["plan", "planned throughput"], T),
             f("actual_tonnes", "SUM(actual_t)", "Actual Tonnes", "Actual tonnes through the stage (wmt).", ["actual throughput", "tonnes"], T),
             f("capacity_tonnes", "SUM(capacity_t)", "Capacity Tonnes", "Stage capacity given equipment availability (wmt). See Capacity vs Throughput.", ["capacity"], T),
             f("utilisation", "SUM(actual_t) / NULLIF(SUM(capacity_t), 0)", "Utilisation", "Actual tonnes / capacity tonnes.", ["capacity utilisation"], PCT),
             f("plan_compliance", "SUM(LEAST(actual_t, planned_t)) / NULLIF(SUM(planned_t), 0)", "Plan Compliance", "Plan Compliance = sum of least(actual, planned) / sum of planned, capped at 100% per day and stage.", ["compliance to plan", "plan adherence"], PCT),
             f("lost_tonnes", "SUM(lost_t)", "Lost Tonnes", "Throughput the whole chain lost because of the stage (wmt). The stage with the most lost tonnes is the Binding Constraint.", ["lost throughput", "constraint losses", "bottleneck losses"], T),
             f("binding_constraint_days", "COUNT(1) FILTER (WHERE is_binding_constraint)", "Binding Constraint Days", "Number of Production Days the stage was the Supply Chain Bottleneck.", ["bottleneck days", "days as bottleneck"], N1),
             f("buffer_change_tonnes", "SUM(buffer_change_t)", "Buffer Change Tonnes", "Net build (+) or draw (-) of the upstream Inventory Buffer (wmt).", ["stockpile build", "stockpile draw"], T),
             f("average_buffer_tonnes", "AVG(buffer_closing_t)", "Average Buffer Tonnes", "Average closing tonnes in the upstream Inventory Buffer (wmt).", [], T),
         ]),
    dict(name="mv_iop_plan_compliance", schema="wmi_planning", tag="Mining",
         comment="24h Integrated Operations Plan (IOP) Plan Compliance: Plan of Record (extracted from the plan PDFs) vs actuals by Production Day, stage, site and metric. ALWAYS filter or group by Metric (ROM tonnes, Product tonnes, Trains loaded, Railed tonnes, Train dumps, Shipped tonnes) because units differ. Plan Bias shows systematic optimism.",
         source=f"{C}.wmi_planning.gold_plan_vs_actual_daily",
         joins=[{"name": "dsite", "source": f"{C}.wmi_ref.dim_site", "on": "source.site_code = dsite.site_code"}],
         fields=dates("production_date") + [
             f("plan_id", "plan_id", "Plan ID", "Plan of Record identifier, IOP-YYYYMMDD-RevA.", ["IOP", "24h plan", "plan of record"]),
             f("stage", "stage", "Stage", "Value chain stage.", ["supply chain stage"]),
             f("site_code", "source.site_code", "Site Code", "Site (KUR, TAL, BIN, YEL) or NETWORK.", ["site", "hub"]),
             f("site_name", "COALESCE(dsite.site_name, 'Network')", "Site Name", "Site name, or Network for network-wide metrics."),
             f("metric", "metric", "Metric", "Planned quantity: ROM tonnes, Product tonnes, Trains loaded, Railed tonnes, Train dumps, Shipped tonnes.", ["plan metric", "kpi"]),
             f("unit", "unit", "Unit", "wmt or count."),
         ],
         measures=[
             f("planned_value", "SUM(planned_value)", "Planned", "Planned value in the Plan of Record (filter by Metric).", ["plan", "target"], N1),
             f("actual_value", "SUM(actual_value)", "Actual", "Actual value (filter by Metric).", ["actual", "achieved"], N1),
             f("plan_compliance", "SUM(LEAST(actual_value, planned_value)) / NULLIF(SUM(planned_value), 0)", "Plan Compliance", "Plan Compliance: least(actual, planned) / planned, capped at 100% per plan line.", ["compliance", "plan adherence", "schedule compliance"], PCT),
             f("plan_attainment", "SUM(actual_value) / NULLIF(SUM(planned_value), 0)", "Plan Attainment", "Actual / planned, uncapped.", ["attainment", "percent of plan"], PCT),
             f("plan_bias", "(SUM(planned_value) - SUM(actual_value)) / NULLIF(SUM(planned_value), 0)", "Plan Bias", "Plan Bias (Plan Optimism) = (planned - actual) / planned. Positive means the plan over-promised.", ["plan optimism", "over-planning"], PCT),
             f("plan_lines", "COUNT(1)", "Plan Lines", "Number of plan lines compared.", [], N1),
         ]),
    dict(name="mv_iop_risk_notes", schema="wmi_planning", tag="Mining",
         comment="Risk and constraint notes written by the short-term planners in the 24h plans, by category and severity. Counts here; read the note text in plan_iop_risk_note or the plan PDFs (Integrated Planning agent).",
         source=f"{C}.wmi_planning.plan_iop_risk_note",
         fields=dates("production_date") + [
             f("plan_id", "plan_id", "Plan ID", "Plan revision.", ["IOP"]),
             f("revision", "regexp_extract(plan_id, 'Rev([A-Z])', 1)", "Revision", "Plan revision letter (A = Plan of Record, B/C = mid-day re-issue)."),
             f("category", "category", "Risk Category", "Crew, Track, Equipment, Port, Stockpile, Shipping, Weather, Quality or Revision.", ["risk type", "reason"]),
             f("severity", "severity", "Severity", "High or Medium."),
         ],
         measures=[
             f("risk_notes", "COUNT(1)", "Risk Notes", "Number of risk and constraint notes.", ["notes", "risks"], N1),
             f("plans_with_note", "COUNT(DISTINCT plan_id)", "Plans With Note", "Number of plans containing at least one note in the slice.", [], N1),
             f("days_with_note", "COUNT(DISTINCT production_date)", "Days With Note", "Production Days with at least one note in the slice.", [], N1),
         ]),
    # ------------------------------------------------------------------ Geology
    dict(name="mv_grade_reconciliation", schema="wmi_geology", tag="Mining/Geology",
         comment="Grade Reconciliation by site, month and element: block model vs grade control vs plant feed, with F1, F2 and F3 factors. F1 above 1 means the block model under-calls the element. Filter by Element.",
         source=f"{C}.wmi_geology.geo_reconciliation_monthly", joins=[SITE_JOIN],
         fields=SITE_FIELDS + [
             f("month", "month_start_date", "Month", "Reconciliation month.", ["period"]),
             f("element", "element", "Element", "Fe, SiO2, Al2O3, P or LOI.", ["analyte", "oxide", "deleterious element"]),
         ],
         measures=[
             f("block_model_tonnes", "SUM(model_tonnes) FILTER (WHERE element = 'Fe')", "Block Model Tonnes", "Block model tonnes of dig blocks finished in the period (wmt).", ["model tonnes"], T),
             f("grade_control_tonnes", "SUM(grade_control_tonnes) FILTER (WHERE element = 'Fe')", "Grade Control Tonnes", "Grade control tonnes of the same dig blocks (wmt).", [], T),
             f("block_model_grade", "SUM(model_grade_pct * model_tonnes) / NULLIF(SUM(model_tonnes), 0)", "Block Model Grade %", "Tonnage-weighted block model grade (% by mass) of the element. The planning basis for blends.", ["model grade", "planned grade"], N3),
             f("grade_control_grade", "SUM(grade_control_grade_pct * grade_control_tonnes) / NULLIF(SUM(grade_control_tonnes), 0)", "Grade Control Grade %", "Tonnage-weighted grade control grade (% by mass).", ["GC grade", "as-mined grade"], N3),
             f("plant_feed_grade", "SUM(plant_feed_grade_pct * plant_feed_tonnes) / NULLIF(SUM(plant_feed_tonnes), 0)", "Plant Feed Grade %", "Tonnage-weighted measured plant feed grade (% by mass).", ["mill grade", "feed grade"], N3),
             f("f1_factor", "MEASURE(grade_control_grade) / NULLIF(MEASURE(block_model_grade), 0)", "F1 Factor", "F1 Factor = grade control / block model.", ["F1", "model reconciliation"], N3),
             f("f2_factor", "MEASURE(plant_feed_grade) / NULLIF(MEASURE(grade_control_grade), 0)", "F2 Factor", "F2 Factor = plant feed / grade control.", ["F2", "mine to mill reconciliation"], N3),
             f("f3_factor", "MEASURE(plant_feed_grade) / NULLIF(MEASURE(block_model_grade), 0)", "F3 Factor", "F3 Factor = F1 x F2 = plant feed / block model.", ["F3"], N3),
             f("f1_tonnes_factor", "MEASURE(grade_control_tonnes) / NULLIF(MEASURE(block_model_tonnes), 0)", "F1 Tonnes Factor", "Grade control tonnes / block model tonnes.", [], N3),
         ]),
    # ------------------------------------------------------------------ Mining Operations
    dict(name="mv_mine_production", schema="wmi_mining", tag="Mining/Mining Operations",
         comment="Mine production by shift, pit and site: planned vs actual ROM Tonnes, waste, Strip Ratio, Mine Plan Compliance, delays and fleet availability.",
         source=f"{C}.wmi_mining.mo_shift_production",
         joins=[SITE_JOIN, {"name": "dpit", "source": f"{C}.wmi_mining.mo_pit", "on": "source.pit_id = dpit.pit_id"}],
         fields=dates("production_date") + SITE_FIELDS + [
             f("shift", "shift", "Shift", "Day (06:00-18:00) or Night (18:00-06:00).", ["shift"]),
             f("pit_id", "source.pit_id", "Pit", "Pit identifier.", ["pit"]),
             f("pit_name", "dpit.pit_name", "Pit Name", "Pit name."),
             f("ore_type", "dpit.ore_type_code", "Ore Type", "Dominant ore type of the pit (HEM, GOE, HSI).", ["ore type"]),
         ],
         measures=[
             f("planned_rom_tonnes", "SUM(planned_rom_t)", "Planned ROM Tonnes", "Planned ROM Tonnes from the shift plan (wmt).", ["mine plan", "planned ore"], T),
             f("rom_tonnes", "SUM(actual_rom_t)", "ROM Tonnes", "Actual run-of-mine ore tonnes mined (wmt).", ["ore mined", "ROM", "production"], T),
             f("waste_tonnes", "SUM(waste_t)", "Waste Tonnes", "Waste tonnes moved (wmt).", ["overburden"], T),
             f("total_material_moved", "SUM(actual_rom_t + waste_t)", "Total Material Moved", "ROM plus waste tonnes (wmt).", ["TMM", "material movement"], T),
             f("strip_ratio", "SUM(waste_t) / NULLIF(SUM(actual_rom_t), 0)", "Strip Ratio", "Waste tonnes / ROM tonnes.", ["waste to ore ratio"], N2),
             f("mine_plan_compliance", "SUM(LEAST(actual_rom_t, planned_rom_t)) / NULLIF(SUM(planned_rom_t), 0)", "Mine Plan Compliance", "Plan Compliance for ROM tonnes, capped at 100% per pit and shift.", ["mining compliance"], PCT),
             f("mine_plan_attainment", "SUM(actual_rom_t) / NULLIF(SUM(planned_rom_t), 0)", "Mine Plan Attainment", "Actual / planned ROM tonnes, uncapped.", [], PCT),
             f("delay_hours", "SUM(delay_hours)", "Mine Delay Hours", "Hours with a reduced dig rate from equipment delays.", ["mining delays"], N1),
             f("physical_availability", "AVG(fleet_availability_pct) / 100", "Physical Availability", "Average fleet Physical Availability.", ["PA", "availability"], PCT),
             f("use_of_availability", "AVG(use_of_availability_pct) / 100", "Use of Availability", "Average fleet Use of Availability.", ["UoA", "utilisation of availability"], PCT),
         ]),
    dict(name="mv_fleet_delays", schema="wmi_mining", tag="Mining/Mining Operations",
         comment="Mining equipment delay events by pit, site and Equipment Delay Code.",
         source=f"{C}.wmi_mining.mo_equipment_delay", joins=[SITE_JOIN],
         fields=dates("production_date") + SITE_FIELDS + [
             f("pit_id", "pit_id", "Pit", "Pit identifier.", ["pit"]),
             f("delay_code", "delay_code", "Delay Code", "Equipment Delay Code (cause).", ["delay reason", "delay cause"]),
         ],
         measures=[
             f("delay_events", "COUNT(1)", "Delay Events", "Number of mining delay events.", [], N1),
             f("delay_hours", "SUM(duration_h)", "Delay Hours", "Total delay hours.", [], N1),
             f("average_delay_hours", "AVG(duration_h)", "Average Delay Hours", "Average delay duration (hours).", [], N2),
         ]),
    # ------------------------------------------------------------------ Processing
    dict(name="mv_plant_performance", schema="wmi_processing", tag="Mining/Processing",
         comment="Processing plant performance by hour, plant and site: feed and product tonnes, Lump/Fines Split, Crusher Throughput, Plant Utilisation, downtime by Plant Downtime Category (Planned maintenance, Breakdown, Blocked, Starved), Ore Moisture and feed grade.",
         source=f"{C}.wmi_processing.pr_plant_hourly",
         joins=[SITE_JOIN, {"name": "dplant", "source": f"{C}.wmi_processing.pr_plant", "on": "source.plant_id = dplant.plant_id"}],
         fields=dates("production_date") + SITE_FIELDS + [
             f("plant_id", "source.plant_id", "Plant", "Plant identifier.", ["plant", "crusher"]),
             f("plant_name", "dplant.plant_name", "Plant Name", "Plant name."),
             f("hour", "hour_ts", "Hour", "Hour (AWST wall-clock).", ["hour"]),
             f("downtime_category", "COALESCE(downtime_category, 'Running')", "Downtime Category", "Main Plant Downtime Category in the hour, or Running.", ["downtime type", "stoppage reason"]),
         ],
         measures=[
             f("feed_tonnes", "SUM(feed_t)", "Feed Tonnes", "Plant feed tonnes (wmt).", ["crushed tonnes", "throughput tonnes"], T),
             f("product_tonnes", "SUM(fines_t + lump_t)", "Product Tonnes", "Lump plus fines product tonnes (wmt).", ["production", "product"], T),
             f("fines_tonnes", "SUM(fines_t)", "Fines Tonnes", "Fines product tonnes (wmt).", [], T),
             f("lump_tonnes", "SUM(lump_t)", "Lump Tonnes", "Lump product tonnes (wmt).", [], T),
             f("lump_fraction", "SUM(lump_t) / NULLIF(SUM(fines_t + lump_t), 0)", "Lump Fraction", "Lump/Fines Split: lump share of product.", ["lump yield", "lump split"], PCT),
             f("beneficiation_yield", "SUM(fines_t + lump_t) / NULLIF(SUM(feed_t), 0)", "Plant Yield", "Product tonnes / feed tonnes (Beneficiation Yield at Bindarra; 100% at dry plants).", ["beneficiation yield", "mass yield"], PCT),
             f("run_hours", "SUM(run_hours)", "Run Hours", "Equivalent full-rate run hours.", ["operating hours"], N1),
             f("plant_utilisation", "SUM(run_hours) / NULLIF(COUNT(1), 0)", "Plant Utilisation", "Run hours / calendar hours.", ["utilisation"], PCT),
             f("crusher_throughput_tph", "SUM(feed_t) / NULLIF(SUM(run_hours), 0)", "Crusher Throughput (tph)", "Feed tonnes per run hour.", ["throughput rate", "tph"], N1),
             f("downtime_hours", "SUM(downtime_hours)", "Downtime Hours", "Total downtime hours (all categories).", [], N1),
             f("blocked_hours", "SUM(downtime_hours) FILTER (WHERE downtime_category = 'Blocked')", "Blocked Hours", "Hours the plant stopped because the Mine Product Stockpile was full (rail not lifting product).", ["blocked", "stockpile full"], N1),
             f("starved_hours", "SUM(downtime_hours) FILTER (WHERE downtime_category = 'Starved')", "Starved Hours", "Hours the plant had no ROM feed.", ["starved"], N1),
             f("breakdown_hours", "SUM(downtime_hours) FILTER (WHERE downtime_category = 'Breakdown')", "Breakdown Hours", "Unplanned breakdown hours.", ["breakdowns"], N1),
             f("planned_maintenance_hours", "SUM(downtime_hours) FILTER (WHERE downtime_category = 'Planned maintenance')", "Planned Maintenance Hours", "Planned maintenance hours.", ["shutdowns"], N1),
             f("moisture_pct", "SUM(moisture_pct * feed_t) / NULLIF(SUM(feed_t), 0)", "Ore Moisture %", "Feed-weighted ore moisture (%). High moisture means sticky ore.", ["moisture", "wet ore"], N2),
             f("feed_sio2_pct", "SUM(feed_sio2_pct * feed_t) / NULLIF(SUM(feed_t), 0)", "Feed SiO2 %", "Feed-weighted silica grade of plant feed (%).", ["silica"], N2),
             f("feed_fe_pct", "SUM(feed_fe_pct * feed_t) / NULLIF(SUM(feed_t), 0)", "Feed Fe %", "Feed-weighted iron grade of plant feed (%).", ["iron grade"], N2),
         ]),
    dict(name="mv_train_loadout", schema="wmi_processing", tag="Mining/Processing",
         comment="Train Load-Out (TLO) performance by site: trains loaded, wet and dry tonnes, TLO Load Time, TLO wait, Load-Out Underload and train assay.",
         source=f"{C}.wmi_processing.pr_train_loadout", joins=[SITE_JOIN],
         fields=dates("production_date") + SITE_FIELDS + [
             f("tlo_id", "tlo_id", "TLO", "Train load-out identifier.", ["load-out", "loadout"]),
             f("product_type", "product_type", "Product Type", "fines or lump."),
             f("rake_id", "rake_id", "Rake", "Rake (consist) loaded.", ["consist", "train set"]),
             f("is_underload", "is_underload", "Is Underload", "True when loaded below 97% of the 28,300 t target.", ["underloaded"]),
         ],
         measures=[
             f("trains_loaded", "COUNT(1)", "Trains Loaded", "Trains loaded at the TLO.", ["trains", "loads"], N1),
             f("loaded_wet_tonnes", "SUM(loaded_wet_t)", "Loaded Wet Tonnes", "Tonnes loaded onto trains (wmt).", ["railed tonnes", "loaded tonnes"], T),
             f("loaded_dry_tonnes", "SUM(loaded_dry_t)", "Loaded Dry Tonnes", "Tonnes loaded, dry basis (dmt).", ["dmt"], T),
             f("average_payload", "AVG(loaded_wet_t)", "Average Payload", "Average wet tonnes per train (target 28,300 t).", ["payload", "tonnes per train"], T),
             f("underload_rate", "COUNT(1) FILTER (WHERE is_underload) / NULLIF(COUNT(1), 0)", "Load-Out Underload Rate", "Share of trains loaded below 97% of target.", ["underload rate"], PCT),
             f("average_underload_pct", "AVG(underload_pct) / 100", "Average Underload", "Average shortfall against the 28,300 t target.", [], PCT),
             f("tlo_load_hours", "AVG(load_hours)", "TLO Load Time (h)", "Average loading time per train (hours).", ["load time", "loading time"], N2),
             f("tlo_wait_hours", "AVG(tlo_wait_hours)", "TLO Wait (h)", "Average hours a train waited at the TLO before loading.", ["TLO queue"], N2),
             f("train_moisture_pct", "SUM(moisture_pct * loaded_wet_t) / NULLIF(SUM(loaded_wet_t), 0)", "Train Moisture %", "Tonnage-weighted moisture of loaded trains (%).", ["moisture"], N2),
             f("train_sio2_pct", "SUM(sio2_pct * loaded_wet_t) / NULLIF(SUM(loaded_wet_t), 0)", "Train SiO2 %", "Tonnage-weighted silica of loaded trains (%).", ["silica"], N2),
             f("train_fe_pct", "SUM(fe_pct * loaded_wet_t) / NULLIF(SUM(loaded_wet_t), 0)", "Train Fe %", "Tonnage-weighted Fe of loaded trains (%).", ["iron grade"], N2),
         ]),
    # ------------------------------------------------------------------ Supply Chain: rail
    dict(name="mv_rail_performance", schema="wmi_supply_chain", tag="Mining/Supply Chain",
         comment="Rail performance by train trip: Trains Railed, Railed Tonnes, Train Cycle Time and delay hours by Rail Delay Cause Code (crew, crossing, possession, signal, locomotive, TLO queue, port queue, spur, weather). For plan vs actual trains use mv_iop_plan_compliance (Metric = Trains loaded).",
         source=f"{C}.wmi_supply_chain.sc_train_trip",
         joins=[{"name": "dsite", "source": f"{C}.wmi_ref.dim_site", "on": "source.origin_site_code = dsite.site_code"}],
         fields=dates("production_date") + [
             f("origin_site_code", "origin_site_code", "Origin Site", "Site where the train loaded (KUR, TAL, BIN, YEL).", ["origin", "hub", "mine"]),
             f("origin_site_name", "dsite.site_name", "Origin Site Name", "Origin site name."),
             f("product_type", "product_type", "Product Type", "fines or lump."),
             f("rake_id", "rake_id", "Rake", "Rake (consist).", ["consist", "train set"]),
             f("dumper_id", "dumper_id", "Car Dumper", "Car dumper at Port Calder (CD1, CD2).", ["dumper"]),
             f("train_no", "train_no", "Train No", "Train number: a planned Train Slot (e.g. K101403) or an unplanned train (X...)."),
             f("is_planned", "is_planned", "Is Planned Slot", "True when the trip filled a planned Train Slot from the 24h plan."),
         ],
         measures=[
             f("trains_railed", "COUNT(1)", "Trains Railed", "Train trips loaded at a TLO (includes trains still in transit at the end of the last day).", ["trains", "train count"], N1),
             f("railed_tonnes", "SUM(loaded_wet_t)", "Railed Tonnes", "Wet tonnes railed (wmt).", ["rail tonnes", "tonnes railed"], T),
             f("train_cycle_time_h", "AVG(cycle_hours)", "Train Cycle Time (h)", "Average hours from port dispatch to dump complete.", ["cycle time", "turnaround"], N1),
             f("total_delay_hours", "SUM(total_delay_h)", "Total Delay Hours", "Delay hours across all causes.", ["rail delays"], N1),
             f("delay_hours_per_train", "AVG(total_delay_h)", "Delay Hours per Train", "Average delay hours per trip.", [], N2),
             f("crew_delay_hours", "SUM(delay_crw_h)", "Crew Delay Hours", "Delay from crew changeover or crew shortage (CRW).", ["crew delays", "driver shortage"], N1),
             f("crossing_delay_hours", "SUM(delay_crx_h)", "Crossing Delay Hours", "Delay waiting at crossing loops (CRX).", ["meet delays"], N1),
             f("possession_delay_hours", "SUM(delay_pos_h)", "Possession Delay Hours", "Delay from Track Possessions (POS).", ["track closure delays"], N1),
             f("signal_delay_hours", "SUM(delay_sig_h)", "Signal Delay Hours", "Delay from signal or communications faults (SIG).", [], N1),
             f("loco_delay_hours", "SUM(delay_loc_h)", "Locomotive Delay Hours", "Delay from locomotive or wagon faults (LOC).", [], N1),
             f("tlo_queue_hours", "SUM(delay_tlo_h)", "TLO Queue Hours", "Delay waiting at train load-outs (TLO).", [], N1),
             f("port_queue_hours", "SUM(delay_prt_h)", "Port Queue Hours", "Delay waiting for a car dumper at Port Calder (PRT).", ["dumper queue"], N1),
             f("spur_delay_hours", "SUM(delay_spr_h)", "Spur Delay Hours", "Delay waiting for the single-train Bindarra Spur (SPR).", [], N1),
             f("weather_delay_hours", "SUM(delay_wx_h)", "Weather Delay Hours", "Delay from heat speed restrictions or rain (WX).", [], N1),
         ]),
    dict(name="mv_rail_delays", schema="wmi_supply_chain", tag="Mining/Supply Chain",
         comment="Rail delay events by Rail Delay Cause Code, section and location (e.g. crew changeover at Wanbirri Junction, possessions, port queue).",
         source=f"{C}.wmi_supply_chain.sc_rail_delay_event",
         joins=[{"name": "dcause", "source": f"{C}.wmi_supply_chain.sc_delay_cause", "on": "source.cause_code = dcause.cause_code"}],
         fields=dates("production_date") + [
             f("cause_code", "source.cause_code", "Cause Code", "Rail Delay Cause Code (CRW, CRX, POS, SIG, LOC, TLO, PRT, SPR, WX).", ["delay cause", "delay code"]),
             f("cause_name", "dcause.cause_name", "Cause", "Delay cause description.", ["reason"]),
             f("section_id", "section_id", "Section", "Rail section (S1-S13, SP1, SP2).", ["track section"]),
             f("location", "location", "Location", "Where the delay happened, e.g. Wanbirri Junction, Port Calder, a TLO.", ["place"]),
             f("rake_id", "rake_id", "Rake", "Rake delayed.", ["consist"]),
             f("delay_hour_of_day", "HOUR(start_ts)", "Hour of Day", "Clock hour the delay started (AWST); 18-05 is night shift.", ["time of day"]),
             f("shift", "CASE WHEN HOUR(start_ts) >= 18 OR HOUR(start_ts) < 6 THEN 'Night' ELSE 'Day' END", "Shift", "Day or Night shift when the delay started."),
         ],
         measures=[
             f("delay_events", "COUNT(1)", "Delay Events", "Number of delay events.", [], N1),
             f("delay_hours", "SUM(duration_h)", "Delay Hours", "Total delay hours.", [], N1),
             f("average_delay_hours", "AVG(duration_h)", "Average Delay Hours", "Average hours per delay event.", [], N2),
         ]),
    # ------------------------------------------------------------------ Supply Chain: port
    dict(name="mv_port_unload", schema="wmi_supply_chain", tag="Mining/Supply Chain",
         comment="Port Calder car dumper performance: trains unloaded, tonnes, Port Train Queue Time and Port Unload Rate by dumper (CD1, CD2).",
         source=f"{C}.wmi_supply_chain.sc_port_unload",
         fields=dates("production_date") + [
             f("dumper_id", "dumper_id", "Car Dumper", "CD1 or CD2.", ["dumper", "unloader"]),
             f("origin_site_code", "origin_site_code", "Origin Site", "Site the train came from.", ["origin"]),
             f("product_type", "product_type", "Product Type", "fines or lump."),
         ],
         measures=[
             f("trains_unloaded", "COUNT(1)", "Trains Unloaded", "Trains dumped at Port Calder.", ["dumps", "train dumps"], N1),
             f("unloaded_tonnes", "SUM(unloaded_wet_t)", "Unloaded Tonnes", "Tonnes unloaded (wmt).", ["dumped tonnes"], T),
             f("port_queue_time_h", "AVG(queue_hours)", "Port Train Queue Time (h)", "Average hours a train waited for a dumper.", ["port queue", "dumper queue"], N2),
             f("total_queue_hours", "SUM(queue_hours)", "Total Queue Hours", "Train hours spent queuing at port.", [], N1),
             f("dump_time_h", "AVG(dump_hours)", "Dump Time (h)", "Average hours to dump a train.", [], N2),
             f("port_unload_rate_tph", "SUM(unloaded_wet_t) / NULLIF(SUM(dump_hours), 0)", "Port Unload Rate (tph)", "Tonnes per dumping hour.", ["unload rate"], N1),
         ]),
    dict(name="mv_stockyard_cover", schema="wmi_supply_chain", tag="Mining/Supply Chain",
         comment="Port Calder stockyard by product and day: tonnes on hand, Stockyard Days of Cover against the 14-day vessel stem, and days below the 3-day minimum cover rule.",
         source=f"{C}.wmi_supply_chain.sc_port_stockpile_daily",
         joins=[{"name": "dprod", "source": f"{C}.wmi_ref.dim_product", "on": "source.product_code = dprod.product_code"}],
         fields=dates("production_date") + [
             f("product_code", "source.product_code", "Product", "WMF, WML or BBF.", ["product"]),
             f("product_name", "dprod.product_name", "Product Name", "Product name."),
         ],
         measures=[
             f("average_stock_tonnes", "AVG(closing_t)", "Average Stockyard Tonnes", "Average closing stockyard tonnes (wmt).", ["port stock"], T),
             f("average_days_of_cover", "AVG(days_of_cover)", "Average Days of Cover", "Average Stockyard Days of Cover.", ["days of cover", "cover"], N2),
             f("minimum_days_of_cover", "MIN(days_of_cover)", "Minimum Days of Cover", "Lowest Stockyard Days of Cover in the period.", [], N2),
             f("days_below_minimum_cover", "COUNT(1) FILTER (WHERE days_of_cover < 3)", "Days Below Minimum Cover", "Days below the 3-day minimum cover rule.", ["stock-out risk days"], N1),
             f("average_yard_fill", "AVG(fill_pct) / 100", "Average Yard Fill", "Average stockyard fill against capacity.", [], PCT),
         ]),
    dict(name="mv_blend_quality", schema="wmi_supply_chain", tag="Mining/Supply Chain",
         comment="Port stack Blend Recipe and quality: planned vs actual source-hub shares and predicted (block-model basis) vs measured grade for each stack built for a vessel. Shows when blends looked on-spec on paper but shipped off-spec.",
         source=f"{C}.wmi_supply_chain.sc_port_stack",
         joins=[{"name": "dprod", "source": f"{C}.wmi_ref.dim_product", "on": "source.product_code = dprod.product_code"}],
         fields=dates("CAST(complete_ts AS DATE)", "Stack Completion") + [
             f("product_code", "source.product_code", "Product", "WMF, WML or BBF.", ["product"]),
             f("port_stack_id", "port_stack_id", "Port Stack", "Stack identifier, e.g. WMF-ST043.", ["stack", "stockpile"]),
             f("vessel_call_id", "vessel_call_id", "Vessel Call", "Vessel the stack was built for.", ["vessel"]),
             f("status", "status", "Stack Status", "Building, Complete or Shipped."),
         ],
         measures=[
             f("stacks", "COUNT(1)", "Stacks", "Number of stacks.", [], N1),
             f("stacked_tonnes", "SUM(built_t)", "Stacked Tonnes", "Tonnes on the stacks (wmt).", [], T),
             f("recipe_yelgan_share", "SUM(recipe_yel_pct * built_t) / NULLIF(SUM(built_t), 0) / 100", "Recipe Yelgan Share", "Planned Yelgan Creek share in the Blend Recipe.", ["planned Yelgan share"], PCT),
             f("actual_yelgan_share", "SUM(actual_yel_pct * built_t) / NULLIF(SUM(built_t), 0) / 100", "Actual Yelgan Share", "Actual Yelgan Creek share of tonnes stacked.", ["Yelgan proportion"], PCT),
             f("actual_kurra_share", "SUM(actual_kur_pct * built_t) / NULLIF(SUM(built_t), 0) / 100", "Actual Kurra Downs Share", "Actual Kurra Downs share of tonnes stacked.", [], PCT),
             f("actual_tallis_share", "SUM(actual_tal_pct * built_t) / NULLIF(SUM(built_t), 0) / 100", "Actual Mt Tallis Share", "Actual Mt Tallis share of tonnes stacked.", [], PCT),
             f("actual_bindarra_share", "SUM(actual_bin_pct * built_t) / NULLIF(SUM(built_t), 0) / 100", "Actual Bindarra Share", "Actual Bindarra share of tonnes stacked.", [], PCT),
             f("predicted_sio2_pct", "SUM(predicted_sio2_pct * built_t) / NULLIF(SUM(built_t), 0)", "Predicted SiO2 % (Block Model)", "Stack silica predicted from block-model grades (the planning basis).", ["predicted silica"], N2),
             f("actual_sio2_pct", "SUM(actual_sio2_pct * built_t) / NULLIF(SUM(built_t), 0)", "Actual SiO2 %", "Measured stack silica.", ["measured silica"], N2),
             f("sio2_prediction_error", "MEASURE(actual_sio2_pct) - MEASURE(predicted_sio2_pct)", "SiO2 Prediction Error (pct pts)", "Actual minus predicted silica, percentage points.", ["silica surprise"], N2),
             f("predicted_fe_pct", "SUM(predicted_fe_pct * built_t) / NULLIF(SUM(built_t), 0)", "Predicted Fe % (Block Model)", "Stack Fe predicted from block-model grades.", [], N2),
             f("actual_fe_pct", "SUM(actual_fe_pct * built_t) / NULLIF(SUM(built_t), 0)", "Actual Fe %", "Measured stack Fe.", [], N2),
             f("stacks_over_sio2_spec", "COUNT(1) FILTER (WHERE actual_sio2_pct > dprod.sio2_max_pct)", "Stacks Over SiO2 Spec", "Stacks whose measured silica exceeded the product specification.", ["off-spec stacks"], N1),
         ]),
    # ------------------------------------------------------------------ Supply Chain: shipping + commercial
    dict(name="mv_shipping_performance", schema="wmi_supply_chain", tag="Mining/Supply Chain",
         comment="Shipping performance by vessel call: shipped tonnes, Laytime & Demurrage, despatch, vessel waiting and laycan deferrals, by product, customer and vessel class.",
         source=f"{C}.wmi_supply_chain.sc_vessel_call",
         joins=[{"name": "dcust", "source": f"{C}.wmi_ref.dim_customer", "on": "source.customer_code = dcust.customer_code"}],
         fields=dates("production_date", "Load Completion") + [
             f("product_code", "product_code", "Product", "WMF, WML or BBF.", ["product"]),
             f("customer_code", "source.customer_code", "Customer Code", "HCS, JIS, NMG, SSW or HBS.", ["customer", "buyer"]),
             f("customer_name", "dcust.customer_name", "Customer Name", "Customer (steel mill) name.", ["mill", "buyer name"]),
             f("vessel_name", "vessel_name", "Vessel Name", "Vessel name.", ["ship"]),
             f("vessel_class", "vessel_class", "Vessel Class", "Capesize or Newcastlemax.", ["ship size"]),
             f("vessel_call_id", "vessel_call_id", "Vessel Call", "Vessel call identifier.", []),
             f("cargo_id", "cargo_id", "Cargo ID", "Cargo identifier (links to assays and settlement).", ["cargo"]),
             f("berth_id", "berth_id", "Berth", "B1 or B2.", []),
             f("status", "status", "Vessel Status", "Departed, Loaded, Loading or At anchor."),
         ],
         measures=[
             f("vessels", "COUNT(1)", "Vessels", "Vessel calls.", ["ships", "vessel count"], N1),
             f("shipped_tonnes", "SUM(cargo_t) FILTER (WHERE status IN ('Departed', 'Loaded'))", "Shipped Tonnes", "Tonnes loaded onto vessels (wmt).", ["exports", "shipments"], T),
             f("demurrage_usd", "SUM(demurrage_usd)", "Demurrage (USD)", "Demurrage payable to ship owners (laytime exceeded).", ["demurrage cost"], USD),
             f("despatch_usd", "SUM(despatch_usd)", "Despatch (USD)", "Despatch earned for loading inside laytime.", [], USD),
             f("net_demurrage_usd", "SUM(demurrage_usd) - SUM(despatch_usd)", "Net Demurrage (USD)", "Demurrage minus despatch.", [], USD),
             f("vessels_on_demurrage", "COUNT(1) FILTER (WHERE demurrage_usd > 0)", "Vessels on Demurrage", "Vessels that incurred demurrage.", [], N1),
             f("average_waiting_days", "AVG(waiting_days)", "Average Waiting Days", "Average days from NOR to berthing (Vessel Queue).", ["vessel queue", "waiting time"], N2),
             f("average_laytime_used_h", "AVG(laytime_used_h)", "Average Laytime Used (h)", "Average laytime used from NOR + 6 h to completion of loading.", ["laytime"], N1),
             f("laycan_deferral_days", "SUM(laycan_deferral_days)", "Laycan Deferral Days", "Vessel-days of laycan deferral negotiated with charterers.", ["laycan changes"], N1),
         ]),
    dict(name="mv_cargo_quality_value", schema="wmi_supply_chain", tag="Mining/Supply Chain",
         comment="Cargo quality and value by cargo: load-port (final) and discharge-port assays, penalties under the Sales Contract (Penalties & Premiums), revenue and Realised Price. Load-port assay at Port Calder is final for pricing and penalties.",
         source=f"""SELECT s.*, v.vessel_name, v.port_stack_id, v.vessel_class,
  lp.fe_pct AS lp_fe_pct, lp.sio2_pct AS lp_sio2_pct, lp.al2o3_pct AS lp_al2o3_pct, lp.p_pct AS lp_p_pct, lp.moisture_pct AS lp_moisture_pct,
  dp.fe_pct AS dp_fe_pct, dp.sio2_pct AS dp_sio2_pct, dp.al2o3_pct AS dp_al2o3_pct
FROM {C}.wmi_supply_chain.sc_cargo_settlement s
JOIN {C}.wmi_supply_chain.sc_vessel_call v ON v.cargo_id = s.cargo_id
JOIN {C}.wmi_supply_chain.sc_cargo_assay lp ON lp.cargo_id = s.cargo_id AND lp.assay_type LIKE 'Load port%'
LEFT JOIN {C}.wmi_supply_chain.sc_cargo_assay dp ON dp.cargo_id = s.cargo_id AND dp.assay_type LIKE 'Discharge port%'""",
         joins=[{"name": "dcust", "source": f"{C}.wmi_ref.dim_customer", "on": "source.customer_code = dcust.customer_code"}],
         fields=dates("settlement_date", "Settlement") + [
             f("customer_code", "source.customer_code", "Customer Code", "HCS, JIS, NMG, SSW or HBS.", ["customer", "buyer"]),
             f("customer_name", "dcust.customer_name", "Customer Name", "Customer (steel mill).", ["mill"]),
             f("product_code", "product_code", "Product", "WMF, WML or BBF.", ["product"]),
             f("cargo_id", "cargo_id", "Cargo ID", "Cargo identifier.", ["cargo", "shipment"]),
             f("vessel_name", "vessel_name", "Vessel Name", "Vessel name.", ["ship"]),
             f("port_stack_id", "port_stack_id", "Port Stack", "Stack the cargo was reclaimed from.", ["stack"]),
             f("is_penalised", "is_penalised", "Is Penalised", "True when the cargo attracted a quality penalty.", ["off-spec cargo"]),
         ],
         measures=[
             f("cargoes", "COUNT(1)", "Cargoes", "Cargoes settled.", ["shipments"], N1),
             f("shipped_dry_tonnes", "SUM(dry_t)", "Shipped Dry Tonnes", "Dry metric tonnes invoiced (dmt).", ["dmt"], T),
             f("penalised_cargoes", "COUNT(1) FILTER (WHERE is_penalised)", "Penalised Cargoes", "Cargoes with any quality penalty.", ["off-spec cargoes"], N1),
             f("total_penalty_usd", "SUM(total_penalty_usd)", "Total Penalty (USD)", "All quality penalties.", ["penalties", "quality deductions"], USD),
             f("sio2_penalty_usd", "SUM(penalty_sio2_usd)", "Silica Penalty (USD)", "Penalty for SiO2 above the contract threshold.", ["silica penalty"], USD),
             f("al2o3_penalty_usd", "SUM(penalty_al2o3_usd)", "Alumina Penalty (USD)", "Penalty for Al2O3 above threshold.", [], USD),
             f("p_penalty_usd", "SUM(penalty_p_usd)", "Phosphorus Penalty (USD)", "Penalty for P above threshold.", [], USD),
             f("gross_revenue_usd", "SUM(gross_revenue_usd)", "Gross Revenue (USD)", "Revenue before penalties (CFR).", ["revenue"], USD),
             f("net_revenue_usd", "SUM(net_revenue_usd)", "Net Revenue (USD)", "Revenue after penalties (CFR).", [], USD),
             f("realised_price_usd_per_dmt", "SUM(net_revenue_usd) / NULLIF(SUM(dry_t), 0)", "Realised Price (USD/dmt)", "Net revenue per dry tonne.", ["realised price", "price"], USD2),
             f("index_price_usd_per_dmt", "AVG(index_usd_per_dmt)", "Index Price (USD/dmt)", "Average CFR 62% Fe reference index on settlement dates.", ["benchmark", "62% index"], USD2),
             f("load_port_sio2_pct", "SUM(lp_sio2_pct * dry_t) / NULLIF(SUM(dry_t), 0)", "Load-Port SiO2 %", "Dry-tonne-weighted load-port (final) silica.", ["silica", "shipped silica"], N2),
             f("discharge_port_sio2_pct", "SUM(dp_sio2_pct * dry_t) / NULLIF(SUM(dry_t), 0)", "Discharge-Port SiO2 %", "Buyer discharge-port silica (information only).", ["customer silica"], N2),
             f("load_port_fe_pct", "SUM(lp_fe_pct * dry_t) / NULLIF(SUM(dry_t), 0)", "Load-Port Fe %", "Dry-tonne-weighted load-port Fe.", ["shipped Fe"], N2),
             f("discharge_port_fe_pct", "SUM(dp_fe_pct * dry_t) / NULLIF(SUM(dry_t), 0)", "Discharge-Port Fe %", "Buyer discharge-port Fe.", [], N2),
             f("sio2_excess_pct_pts", "SUM(GREATEST(lp_sio2_pct - sio2_threshold_pct, 0) * dry_t) / NULLIF(SUM(dry_t), 0)", "SiO2 Above Threshold (pct pts)", "Average silica above the contract threshold.", [], N3),
         ]),
]

MVS += [
    dict(name="mv_rail_scenarios", schema="wmi_supply_chain", tag="Mining/Supply Chain",
         comment="Rail Schedule Scenarios for the 14 days after the last actual day (simulated, mean of replications): trains, railed tonnes, Train Cycle Time, crew and port delays, WMF Stockyard Days of Cover, demurrage, cost and net benefit versus the Base Schedule. Use to propose and compare new rail schedules.",
         source=f"{C}.wmi_supply_chain.rail_scenario_kpi_daily",
         joins=[{"name": "dscn", "source": f"{C}.wmi_supply_chain.rail_schedule_scenario", "on": "source.scenario_code = dscn.scenario_code"}],
         fields=[
             f("scenario_code", "source.scenario_code", "Scenario Code", "BASE, RAKE7, DAYSPUR, SYNC, PULSE or COVER.", ["scenario", "option"]),
             f("scenario_name", "dscn.scenario_name", "Scenario", "Scenario name, e.g. Day-Shift Spur Running.", ["rail schedule option", "what-if"]),
             f("forecast_date", "forecast_date", "Forecast Date", "Forward Production Day.", ["date"]),
             f("forward_day", "forward_day", "Forward Day", "Day number in the forward horizon (1 to 14)."),
             f("is_base", "dscn.is_base", "Is Base", "True for the Base Schedule."),
         ],
         measures=[
             f("trains_railed", "SUM(trains_railed)", "Trains Railed", "Simulated trains railed.", ["trains"], N1),
             f("trains_per_day", "AVG(trains_railed)", "Trains per Day", "Average simulated trains per day.", [], N2),
             f("railed_tonnes", "SUM(railed_t)", "Railed Tonnes", "Simulated railed tonnes (wmt).", ["throughput"], T),
             f("train_cycle_time_h", "AVG(avg_cycle_h)", "Train Cycle Time (h)", "Average simulated cycle time.", ["cycle time"], N1),
             f("crew_delay_hours", "SUM(crew_delay_h)", "Crew Delay Hours", "Simulated crew changeover delay hours.", [], N1),
             f("port_queue_hours", "SUM(port_queue_h)", "Port Queue Hours", "Simulated train hours queued at port.", [], N1),
             f("min_wmf_days_of_cover", "MIN(wmf_days_of_cover)", "Minimum WMF Days of Cover", "Lowest WMF Stockyard Days of Cover over the horizon.", [], N2),
             f("demurrage_usd", "SUM(demurrage_usd)", "Demurrage (USD)", "Simulated demurrage.", [], USD),
             f("rail_cost_per_tonne", "(SUM(rail_variable_cost_usd) + SUM(scenario_fixed_cost_usd)) / NULLIF(SUM(railed_t), 0)", "Rail Cost per Tonne (USD)", "Variable rail cost plus scenario fixed cost (lease, crew backfill) per railed tonne.", ["cost per tonne"], USD2),
             f("scenario_fixed_cost_usd", "SUM(scenario_fixed_cost_usd)", "Scenario Fixed Cost (USD)", "Rake lease or crew backfill cost of the scenario.", [], USD),
             f("railed_tonnes_vs_base", "SUM(railed_t_vs_base)", "Railed Tonnes vs Base", "Extra (or fewer) railed tonnes than the Base Schedule.", ["incremental tonnes"], T),
             f("demurrage_vs_base_usd", "SUM(demurrage_vs_base_usd)", "Demurrage vs Base (USD)", "Demurrage change versus the Base Schedule (negative is better).", [], USD),
             f("net_benefit_vs_base_usd", "SUM(net_benefit_vs_base_usd)", "Net Benefit vs Base (USD)", "Extra tonnes x USD 55/t margin, minus scenario fixed cost, minus extra demurrage.", ["value", "benefit"], USD),
         ]),
    dict(name="mv_product_options", schema="wmi_supply_chain", tag="Mining/Supply Chain",
         comment="Product Option Evaluation for Yelgan Creek ore over a quarter (measured grades): status quo, repeat the storm-period recipe, cap Yelgan in WMF and launch Westmarra Mid-Grade Fines (WMG), or more Mt Tallis sweetener. Compare tonnes, silica, expected penalties and revenue.",
         source=f"{C}.wmi_supply_chain.product_option_evaluation",
         fields=[
             f("option_code", "option_code", "Option Code", "STATUS_QUO, STORM_RECIPE, CAP_YEL_WMG or TALLIS_SWEETENER.", ["option"]),
             f("option_name", "option_name", "Option", "Option name.", ["product option", "scenario"]),
             f("product_code", "product_code", "Product", "WMF or WMG.", ["product"]),
             f("recipe", "recipe", "Recipe", "Blend Recipe of the option."),
             f("meets_spec", "meets_spec", "Meets Spec", "True when the measured blend meets the product specification."),
             f("is_recommended", "is_recommended", "Is Recommended", "True for the option recommended by the evaluation."),
         ],
         measures=[
             f("quarter_wet_tonnes", "SUM(quarter_wet_t)", "Quarter Tonnes (wmt)", "Tonnes producible per quarter.", ["volume"], T),
             f("quarter_dry_tonnes", "SUM(quarter_dry_t)", "Quarter Tonnes (dmt)", "Dry tonnes per quarter.", [], T),
             f("expected_penalty_usd", "SUM(expected_penalty_usd)", "Expected Penalty (USD)", "Expected quality penalties per quarter.", ["penalties"], USD),
             f("quarter_revenue_usd", "SUM(quarter_revenue_usd)", "Quarter Revenue (USD)", "Revenue per quarter after penalties.", ["revenue"], USD),
             f("value_usd_per_dmt", "SUM(value_usd_per_dmt * quarter_dry_t) / NULLIF(SUM(quarter_dry_t), 0)", "Value (USD/dmt)", "Tonnage-weighted value per dry tonne.", ["price"], USD2),
             f("sio2_pct", "SUM(sio2_pct * quarter_dry_t) / NULLIF(SUM(quarter_dry_t), 0)", "SiO2 %", "Tonnage-weighted silica.", ["silica"], N2),
             f("fe_pct", "SUM(fe_pct * quarter_dry_t) / NULLIF(SUM(quarter_dry_t), 0)", "Fe %", "Tonnage-weighted Fe.", [], N2),
         ]),
]
