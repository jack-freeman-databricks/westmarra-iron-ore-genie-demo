"""Westmarra Iron UC Pages catalogue (about 135 Pages across the Mining domain and its 4 subdomains).

Story-neutral by design: Pages define concepts, entities, metrics, rules and methods. They never describe
the planted operational events or their outcomes; Genie has to find those in the data and documents.

Each Page: title, node, type, description, synonyms, intro, sections, mv (metric view measures / functions),
tables, related (Page titles), sources (Drive doc names), questions, diagram, children (hub map).
"""
from __future__ import annotations

from pathlib import Path

import polars as pl
import yaml

ROOT = Path(__file__).resolve().parent.parent
M = yaml.safe_load((ROOT / "model" / "westmarra.yaml").read_text())
S, R, PT, PR, CU = M["sites"], M["rail"], M["port"], M["products"], M["customers"]
CON = pl.read_parquet(ROOT / "output" / "tables" / "wmi_supply_chain" / "sc_sales_contract.parquet")
import sys as _s, pathlib as _p
_s.path.insert(0, str(_p.Path(__file__).resolve().parent.parent))
import config as _cfg  # noqa: E402
CAT = _cfg.CATALOG

NODES = {"M": "Mining", "G": "Mining/Geology", "MO": "Mining/Mining Operations", "PR": "Mining/Processing", "SC": "Mining/Supply Chain"}
OWNER = {"M": "Integrated Operations (Sarah Okafor)", "G": "Geology & Resource Planning (Anjali Desai)", "MO": "Mining Operations",
         "PR": "Processing", "RAIL": "Train Control (Dale Whitford)", "PORT": "Port Calder (Ben Castellano)", "SHIP": "Marketing & Shipping (Hamish Leckie)"}
AGENT = {"G": "Westmarra · Geology & Grade Reconciliation", "MO": "Westmarra · Mine Operations", "PR": "Westmarra · Processing & Load-Out",
         "RAIL": "Westmarra · Rail Network", "PORT": "Westmarra · Port & Blending", "SHIP": "Westmarra · Shipping & Marketing",
         "M": "Westmarra · Integrated Planning (24h IOP)"}
D_RULES, D_POSS, D_YARD, D_SPEC = ("Westmarra Network Operating Rules", "Q4 2026 Track Possession Plan",
                                   "Port Calder Stockyard & Blending Standard", "Product Specifications & Contract Penalty Schedule")
D_MEET, D_DRAFT = "Coordination Meetings (folder)", "Draft 24h IOP (Drive)"

PAGES: list[dict] = []


def page(title, node, typ, desc, syn, intro, sections=(), mv=(), tables=(), related=(), sources=(), q=(), diagram=None,
         children=None, group=None):
    PAGES.append(dict(title=title, node=node, type=typ, desc=desc, synonyms=list(syn), intro=intro, sections=list(sections),
                      mv=list(mv), tables=list(tables), related=list(related), sources=list(sources), questions=list(q),
                      diagram=diagram, children=children, group=group or node))


def T(header, rows):
    out = "| " + " | ".join(header) + " |\n|" + "|".join("---" for _ in header) + "|\n"
    return out + "\n".join("| " + " | ".join(str(c) for c in r) + " |" for r in rows)


def rule(text):
    return f"> **Rule.** {text}"


def card(formula, unit, grain, target, good):
    return T(["Formula", "Unit", "Grain", "Target / threshold", "Good direction"], [[formula, unit, grain, target, good]])


def tf(schema, table):
    return f"{CAT}.{schema}.{table}"


SITE_ROWS = [[k, v["name"], v["type"], f"{v['rail']['line'].replace('_', ' ')} km {v['rail']['km']}", v.get("rom_mtpa", ""),
              v.get("plant", {}).get("name", "Car dumpers, stockyard, 2 berths"), v.get("moisture_pct", "")] for k, v in S.items()]
SPEC_ROWS = [[k, v["name"], v.get("status", "Active"), v["spec"]["Fe_target"], v["spec"]["Fe_min"], v["spec"]["SiO2_max"], v["spec"]["Al2O3_max"],
              v["spec"]["P_max"], v["spec"]["LOI_typ"], v["spec"]["moisture_typ"], f"{v['premium_usd']:+.2f}"] for k, v in PR.items()]
SPEC_HDR = ["Code", "Product", "Status", "Fe target %", "Fe min %", "SiO2 max %", "Al2O3 max %", "P max %", "LOI typ %", "Moisture typ %", "Premium USD/dmt"]


def recipe(p):
    return " / ".join(f"{h} {s * 100:.0f}%" for h, s in PR[p]["recipe"].items())


def contract(c):
    r = CON.filter(pl.col("customer_code") == c).to_dicts()[0]
    return T(["Term", "Value"], [
        ["Contract", r["contract_id"]], ["Products", r["products"]], ["Annual tonnage", f"{r['annual_tonnes_mt']} Mt"],
        ["Assay basis", r["assay_basis"]], ["SiO2 threshold / penalty / reject", f"{r['sio2_threshold_pct']}% / USD {r['sio2_penalty_usd_per_dmt_per_pct']:.2f} per dmt per 1% / {r['sio2_reject_pct']}%"],
        ["Al2O3 threshold / penalty / reject", f"{r['al2o3_threshold_pct']}% / USD {r['al2o3_penalty_usd_per_dmt_per_pct']:.2f} per dmt per 1% / {r['al2o3_reject_pct']}%"],
        ["P threshold / penalty / reject", f"{r['p_threshold_pct']}% / USD {r['p_penalty_usd_per_dmt_per_001pct']:.2f} per dmt per 0.01% / {r['p_reject_pct']}%"],
        ["Laytime", f"{r['laytime_t_per_day']:,} t per day, NOR turn time {r['nor_turn_time_h']} h"], ["Consequential loss", r["consequential_loss"]]])


# =============================================================================== MINING (parent)
page("Westmarra Iron Value Chain", "M", "Hub", "The end-to-end Westmarra Iron supply chain from pit to ship, and how to trace any problem through it.",
     ["value chain", "mine to ship", "supply chain", "mine to port", "end to end"],
     "Westmarra Iron moves ore from four mine sites through processing plants, a 412 km single-track railway and Port Calder onto ships for five steel mill customers. "
     "Every stage hands ore to the next through an inventory buffer, and every tonne carries lineage keys so a cargo can be traced back to the dig blocks it came from.",
     [("The chain at a glance", T(["Stage", "What happens", "Buffer before it", "Metric view"], [
         ["1 Mining", "Load and haul ore from 6 pits at 4 sites", "None", "`mv_mine_production`"],
         ["2 Processing", "Crush, screen and (Bindarra) beneficiate", "ROM pads", "`mv_plant_performance`"],
         ["3 Rail", "Load trains at the TLOs and rail them to port", "Mine product stockpiles", "`mv_rail_performance`, `mv_train_loadout`"],
         ["4 Port unload", "Dump trains at CD1 and CD2, stack to a Blend Recipe", "Trains in transit", "`mv_port_unload`, `mv_blend_quality`"],
         ["5 Shiploading", "Reclaim stacks and load vessels at B1 and B2", "Port stockyard", "`mv_shipping_performance`, `mv_cargo_quality_value`"]])),
      ("Trace method: from symptom to root cause",
       "1. Start at the symptom (a cargo, a vessel, a customer complaint, a plan miss) and identify it by its key (cargo_id, vessel_call_id, plan_id).\n"
       "2. Walk upstream one stage at a time using the lineage keys: cargo_id, port_stack_id, train_trip_id, tlo_event_id, mine_stockpile_lot_id, dig_block_id.\n"
       "3. At each step compare plan with actual, and look at the buffer in front of the stage. A buffer building upstream while the next one drains is the signature of a bottleneck.\n"
       "4. Read what the planners knew: the 24h plan risk notes and the weekly coordination minutes.\n"
       "5. Quantify with `mv_value_chain_daily` (Lost Tonnes, Binding Constraint Days) and finish at geology if grade is involved (block model vs grade control).\n"
       "6. Propose the fix with the optimisation tools (Rail Schedule Scenarios, Blend Optimiser, Product Option Evaluation)."),
      ("Lineage keys", T(["Key", "Created at", "Links to"], [
          ["dig_block_id", "Mining (dig block)", "Block model and grade control grades"], ["mine_stockpile_lot_id", "Processing (daily product lot)", "dig blocks via pr_lot_dig_block"],
          ["tlo_event_id", "Train Load-Out", "lots via pr_tlo_lot"], ["train_trip_id", "Rail (one rake cycle)", "TLO event, port unload, stack build"],
          ["port_stack_id", "Port (stack built for one vessel)", "trains via sc_port_stack_build"], ["cargo_id", "Shipping (one vessel load)", "assays and settlement"]]))],
     mv=[("mv_value_chain_daily", "lost_tonnes"), ("mv_value_chain_daily", "binding_constraint_days"), ("mv_value_chain_daily", "plan_compliance"), ("mv_iop_plan_compliance", "plan_bias")],
     tables=[tf("wmi_value_chain", "gold_value_chain_daily"), tf("wmi_planning", "gold_plan_vs_actual_daily")],
     related=["Supply Chain Bottleneck (Binding Constraint)", "Inventory Buffer", "Integrated Operations Plan (24h IOP)", "Westmarra Iron Company Profile"],
     sources=[D_RULES, D_YARD], diagram="value_chain",
     q=["Where was the bottleneck in the supply chain each week last month?", "Trace our most recent WMF cargo back to the dig blocks it came from.", "How did each stage perform against the 24h plans last month?"],
     children=["Westmarra Iron Company Profile", "Integrated Operations Plan (24h IOP)", "Supply Chain Bottleneck (Binding Constraint)", "Geology & Resource Overview",
               "Mining Operations Overview", "Processing Overview", "Rail Network Overview", "Port Calder Overview", "Shipping & Marketing Overview", "Rail Schedule Scenarios",
               "Scenario & What-If Analysis", "Acronyms & Abbreviations"])

page("Westmarra Iron Company Profile", "M", "Hub", "Who Westmarra Iron is: sites, railway, port, products and customers.",
     ["company profile", "Westmarra", "WMI", "operations overview"],
     f"{M['company']['name']} is a fictional Pilbara-style iron ore producer with about {M['company']['nameplate_mtpa']} Mtpa nameplate capacity. "
     "It mines four sites, processes ore at four plants, rails it on its own heavy-haul railway and exports through Port Calder.",
     [("Sites", T(["Code", "Site", "Type", "Rail location", "ROM Mtpa", "Plant", "Typical moisture %"], SITE_ROWS)),
      ("Railway and port", f"- {R['name']}: {R['gauge']}, {R['mainline_km']} km mainline plus the {R['spur']['length_km']} km Bindarra Spur, {R['rakes']} rakes of {R['cars_per_rake']} cars.\n"
       f"- Port Calder: car dumpers {', '.join(PT['car_dumpers'])}, stackers {', '.join(PT['stackers'])}, reclaimers {', '.join(PT['reclaimers'])}, berths {', '.join(PT['berths'])}."),
      ("Products and customers", T(["Product", "Standard recipe", "Status"], [[f"{k} {v['name']}", recipe(k), v.get("status", "Active")] for k, v in PR.items()])
       + "\n\nCustomers: " + ", ".join(v["name"] for v in CU.values()) + ".")],
     tables=[tf("wmi_ref", "dim_site"), tf("wmi_ref", "dim_product"), tf("wmi_ref", "dim_customer")],
     related=["Westmarra Iron Value Chain", "Site & Hub Codes", "Product Specification", "Westmarra Railway"], diagram="rail_network",
     q=["What sites does Westmarra Iron operate and how do they connect to the port?", "Which products does Westmarra sell and to whom?"],
     children=["Site & Hub Codes", "Product Specification", "Westmarra Railway", "Port Calder Overview", "Sales Contract"])

ACR = [["AWST", "Australian Western Standard Time (UTC+8)"], ["BBF", "Bindarra Blend Fines"], ["BM", "Block model"], ["CD1, CD2", "Car dumpers 1 and 2"],
       ["CFR", "Cost and freight (price delivered to the buyer's port)"], ["CMMS", "Maintenance Management System"], ["dmt", "Dry metric tonne"],
       ["F1, F2, F3", "Grade reconciliation factors"], ["FMS", "Fleet Management System"], ["GC", "Grade control"], ["HEM, GOE, HSI", "Hematite, goethite-rich and high-silica ore types"],
       ["IOP", "24h Integrated Operations Plan"], ["LOI", "Loss on ignition"], ["NOR", "Notice of Readiness"], ["PA", "Physical Availability"], ["PCS", "Port Control System"],
       ["POS", "Track possession (delay code)"], ["ROM", "Run of mine"], ["RTMS", "Rail Traffic Management System"], ["SHINC", "Sundays and holidays included (laytime terms)"],
       ["SK, RC, SL", "Stacker, reclaimer, shiploader"], ["TLO", "Train load-out"], ["UoA", "Use of Availability"], ["VIU", "Value-in-use"], ["wmt", "Wet metric tonne"],
       ["WMF", "Westmarra Fines"], ["WMG", "Westmarra Mid-Grade Fines (proposed)"], ["WML", "Westmarra Lump"], ["KUR, TAL, BIN, YEL, PCA", "Kurra Downs, Mt Tallis, Bindarra, Yelgan Creek, Port Calder"]]
page("Acronyms & Abbreviations", "M", "Concept", "Acronyms and abbreviations used across Westmarra Iron data, plans and reports.",
     ["acronyms", "abbreviations", "glossary", "codes"], "Use these expansions when reading plans, tables and metric views.",
     [("Acronyms", T(["Acronym", "Meaning"], ACR))], related=["Westmarra Iron Value Chain", "Site & Hub Codes", "Rail Delay Cause Codes"],
     q=["What does TLO stand for?", "What is the difference between wmt and dmt?"])

page("Integrated Operations Plan (24h IOP)", "M", "Process", "The daily 24-hour plan for the whole chain: mine, plants, Train Slots, port and vessels, with risks and constraints.",
     ["IOP", "24h plan", "daily plan", "short-term plan", "operations plan", "integrated plan"],
     "The 24h Integrated Operations Plan (IOP) is issued by the Short-Term Planner at 05:00 for the Production Day that starts at 06:00. "
     "It is built in a planner workbook (Excel), issued as a PDF to the Operations Planning folder in Google Drive and to the iop_documents volume, and extracted into tables with AI Functions.",
     [("What the plan contains", T(["Section", "Contents", "Table after extraction"], [
         ["Summary", "Planned ROM, product, trains, railed, dumps, shipped tonnes; rakes available", "plan_iop_header"],
         ["Risks & Constraints", "Free-text planner notes by category and severity", "plan_iop_risk_note"],
         ["Mine", "Planned ROM and waste by pit and shift", "plan_iop_mine"], ["Plant & TLO", "Run hours, feed rate, product by plant", "plan_iop_plant"],
         ["Rail Schedule", "Train Slots: train number, rake, origin, times, payload", "plan_iop_rail_slot"], ["Rail constraints", "Possessions, rakes out of service", "plan_iop_constraint"],
         ["Port", "Dumper hours and dumps, stockyard by product, stacks with recipe and predicted grade", "plan_iop_dumper, plan_iop_stockyard, plan_iop_stack"],
         ["Vessels", "Vessels at anchor, loading and expected, with customer and laycan", "plan_iop_vessel"]])),
      ("How it is used", "Actuals are compared with the Plan of Record (Rev A) in `gold_plan_vs_actual_daily`. Mid-day revisions (Rev B, C) are execution plans after a disruption. "
       "The risk notes are the planners' own explanation of what could go wrong; read them in the PDFs or in `plan_iop_risk_note`.")],
     mv=[("mv_iop_plan_compliance", "plan_compliance"), ("mv_iop_plan_compliance", "plan_bias"), ("mv_iop_risk_notes", "risk_notes")],
     tables=[tf("wmi_planning", "plan_iop_header"), tf("wmi_planning", "plan_iop_rail_slot"), tf("wmi_planning", "plan_iop_risk_note"), tf("wmi_planning", "plan_iop_document")],
     related=["Plan of Record & Revisions", "Short-Term Planning Cycle", "Plan Compliance", "Train Slot", "Weekly Supply Chain Coordination Meeting"],
     sources=[D_DRAFT, D_MEET], diagram="planning_cycle",
     q=["What did yesterday's 24h plan assume for Bindarra trains, and what actually happened?", "What risks did the planners flag most often last month?", "Show me tomorrow's draft plan."])

page("Plan of Record & Revisions", "M", "Business rule", "Which plan revision actuals are measured against, and what Rev B and Rev C mean.",
     ["plan of record", "baseline plan", "Rev A", "Rev B", "plan revision", "re-issue"],
     "Each Production Day can have several plan revisions. Only one is the Plan of Record.",
     [("Rule", rule("The Plan of Record is the revision issued before the Production Day starts (Rev A, issued 05:00). Plan Compliance, Plan Attainment and Plan Bias are always measured against it.")),
      ("Revisions", "A revision (Rev B, then Rev C) is re-issued during the day when a disruption changes what can be achieved. Revisions guide execution for the rest of the day; they do not reset the baseline. "
       "The reason is written as the first risk note of the revision."),
      ("Rationale", "Measuring against the morning plan keeps compliance honest: re-planning after a disruption would otherwise hide the loss."),
      ("Where enforced", "`plan_iop_header.is_plan_of_record`; `gold_plan_vs_actual_daily` only joins Rev A.")],
     mv=[("mv_iop_plan_compliance", "plan_compliance")], tables=[tf("wmi_planning", "plan_iop_header")],
     related=["Integrated Operations Plan (24h IOP)", "Plan Compliance", "Short-Term Planning Cycle"], sources=[D_DRAFT],
     q=["How many plan revisions were issued last month and why?", "Which plan is used to measure compliance?"])

page("Short-Term Planning Cycle", "M", "Process", "How the daily plan is built, issued, revised and reviewed.",
     ["planning cycle", "short-term planning", "daily planning process", "planning process"],
     "Short-term planning turns stockpiles, equipment availability, possessions, the vessel stem and forecasts into one integrated 24-hour plan.",
     [("Steps", T(["Step", "Owner role", "Timing", "Output"], [
         ["Data cut-off: stockpiles, rakes, port stock, vessels", "Short-Term Planner", "04:00", "Planning inputs"],
         ["Build the plan in the planner workbook", "Short-Term Planner", "04:00 to 05:00", "Draft IOP"],
         ["Review rail schedule and crew", "Train Control Superintendent", "04:45", "Reviewed rail plan"],
         ["Approve and issue Rev A", "Integrated Operations Manager", "05:00", "Plan of Record (PDF to Drive)"],
         ["Re-issue after a disruption", "Short-Term Planner", "As needed", "Rev B, Rev C"],
         ["Weekly review of misses and actions", "All functions", "Weekly", "Coordination minutes"]])),
      ("Planning assumptions", "Rail plans assume nominal cycle times for the available rakes. Delays that planners do not plan for (crew changeover waits, crossings, queues) show up as Plan Bias.")],
     mv=[("mv_iop_plan_compliance", "plan_bias")], related=["Integrated Operations Plan (24h IOP)", "Plan of Record & Revisions", "Weekly Supply Chain Coordination Meeting", "Plan Bias (Plan Optimism)"],
     sources=[D_DRAFT, D_MEET], diagram="planning_cycle", q=["Who approves the 24h plan?", "When is the Plan of Record issued?"])

page("Weekly Supply Chain Coordination Meeting", "M", "Process", "The weekly cross-functional review of performance against plan, decisions and actions.",
     ["coordination meeting", "weekly meeting", "S&OP", "supply chain meeting", "minutes"],
     "Mining, processing, rail, port and marketing meet weekly to review the week against the Plans of Record, agree decisions and assign actions. Minutes are kept in Google Drive.",
     [("Agenda", "1. Safety and people\n2. Railed tonnes and trains versus plan, delays by cause\n3. Port: dumper performance, stockyard cover, vessels and demurrage\n4. Quality: cargo assays and penalties\n5. Possessions and maintenance coming up\n6. Open actions"),
      ("Outputs", "Decisions and actions with owners and due dates. Open actions roll over until closed, so the minutes show which problems persist.")],
     related=["Short-Term Planning Cycle", "Integrated Operations Plan (24h IOP)", "Plan Compliance"], sources=[D_MEET],
     q=["What actions are still open from the weekly coordination meetings?", "What did last week's coordination meeting decide?"])

page("Plan Compliance", "M", "Metric", "How closely actual performance met the Plan of Record, capped at 100% per plan line.",
     ["plan compliance", "compliance to plan", "plan adherence", "schedule compliance"],
     "Plan Compliance measures whether the plan was delivered as issued. Over-delivery on one line cannot offset a miss on another.",
     [("Formula", card("sum(least(actual, planned)) / sum(planned), per plan line", "%", "Production Day x stage x site x metric", "95% or better", "Higher")),
      ("Rules and caveats", "- Always compare with the Plan of Record (Rev A).\n- Filter by Metric in `mv_iop_plan_compliance`: tonnes and counts cannot be added.\n- Plan Attainment (actual / planned, uncapped) is reported alongside."),
      ("Common mistakes", "Averaging daily percentages instead of summing actuals and plans; comparing against a mid-day revision.")],
     mv=[("mv_iop_plan_compliance", "plan_compliance"), ("mv_iop_plan_compliance", "plan_attainment"), ("mv_value_chain_daily", "plan_compliance"), ("mv_mine_production", "mine_plan_compliance")],
     tables=[tf("wmi_planning", "gold_plan_vs_actual_daily")], related=["Plan of Record & Revisions", "Plan Bias (Plan Optimism)", "Train Plan Compliance", "Mine Plan Adherence"],
     sources=[D_DRAFT], q=["What does Plan Compliance mean here and how is it calculated?", "What was rail Plan Compliance by site last month?"])

page("Plan Bias (Plan Optimism)", "M", "Metric", "Systematic over- or under-planning: how far plans sit above what is achieved.",
     ["plan bias", "plan optimism", "over-planning", "planning bias"],
     "Plan Bias shows whether plans are consistently too optimistic. A persistent positive bias means planning assumptions need recalibrating, not that the operation failed.",
     [("Formula", card("(sum(planned) - sum(actual)) / sum(planned)", "%", "Production Day x stage x site x metric", "within +/- 5%", "Closer to zero")),
      ("How to use it", "Break bias down by stage and site, then look for the assumption behind it (cycle time, crew availability, plant rate). The planners' risk notes often name the cause.")],
     mv=[("mv_iop_plan_compliance", "plan_bias")], related=["Plan Compliance", "Short-Term Planning Cycle", "Train Crew Changeover"],
     q=["Are our 24h rail plans systematically optimistic?", "Which stage has the largest Plan Bias?"])

page("Production Day", "M", "Business rule", "The operating day: 06:00 to 06:00 AWST, labelled with the date it starts.",
     ["production day", "operating day", "plant day", "day definition"],
     "All daily figures, plans and reports use the Production Day.",
     [("Rule", rule(f"A Production Day runs {M['company']['production_day']}. Day shift is {M['company']['shifts']['day']}, night shift is {M['company']['shifts']['night']} AWST.")),
      ("Why it matters", "Events after midnight belong to the previous Production Day. Timestamps in the data are AWST wall-clock times."),
      ("Where enforced", "Every `production_date` column; `dim_calendar` maps Production Days to weeks, months and financial year (July to June).")],
     tables=[tf("wmi_ref", "dim_calendar")], related=["Shift Roster (Day/Night)", "Integrated Operations Plan (24h IOP)"], q=["What hours does a production day cover?"])

page("Shift Roster (Day/Night)", "M", "Concept", "Twelve-hour day and night shifts, and the crew roster that staffs them.",
     ["shift", "roster", "day shift", "night shift", "crew roster"],
     f"Operations run two 12-hour shifts. Train drivers change over at {R['wanbirri']['name']}, which needs {R['wanbirri']['crew_required_per_shift']} drivers rostered per shift.",
     [("Shifts", T(["Shift", "Hours (AWST)"], [["Day", M["company"]["shifts"]["day"]], ["Night", M["company"]["shifts"]["night"]]])),
      ("Crew roster", "`ref_crew_roster` holds drivers required and rostered per shift at Wanbirri. Coverage below 100% means some trains wait for a crew at changeover.")],
     tables=[tf("wmi_ref", "ref_crew_roster")], related=["Train Crew Changeover", "Wanbirri Junction & Crew Depot", "Crew Rostering System"],
     q=["How well covered is the Wanbirri night roster?", "How many drivers are needed per shift at Wanbirri?"])

page("Supply Chain Bottleneck (Binding Constraint)", "M", "Business rule", "The stage that limits the whole chain on a given day, identified by the throughput it cost.",
     ["bottleneck", "binding constraint", "constraint", "theory of constraints", "limiting stage"],
     "The binding constraint is the stage that lost the chain the most tonnes. Improving any other stage does not raise throughput until the constraint moves.",
     [("Rule", rule("Each day, lost throughput is attributed to the stage that caused it. The stage with the largest Lost Tonnes, if at least 5,000 t, is the binding constraint; otherwise the chain was Balanced.")),
      ("How lost tonnes are attributed", T(["Stage", "Lost tonnes come from"], [
          ["1 Mining", "Plant hours starved of ROM feed"], ["2 Processing", "Plant breakdown hours and reduced plant rates"],
          ["3 Rail", "Plant hours blocked because product stockpiles were full (rail not lifting product)"], ["4 Port unload", "Train hours queued at the car dumpers"],
          ["5 Shiploading", "Not limiting at current rates"]])),
      ("Method", "Find the constraint with `mv_value_chain_daily` (Lost Tonnes and Binding Constraint Days by week and stage). Confirm it with the buffers: inventory builds upstream of a constraint and drains downstream. "
       "Then walk upstream with the trace method on the Value Chain Page.")],
     mv=[("mv_value_chain_daily", "lost_tonnes"), ("mv_value_chain_daily", "binding_constraint_days"), ("mv_value_chain_daily", "buffer_change_tonnes")],
     tables=[tf("wmi_value_chain", "gold_value_chain_daily")], related=["Westmarra Iron Value Chain", "Inventory Buffer", "Capacity vs Throughput", "Plant Downtime Categories"],
     diagram="value_chain", q=["Where was the bottleneck each week this quarter?", "How many tonnes did rail cost us last month?"])

page("Capacity vs Throughput", "M", "Concept", "Stage capacity given equipment availability, compared with the tonnes actually moved.",
     ["capacity", "throughput", "utilisation", "headroom"],
     "Capacity is what a stage could move on the day given its available equipment; throughput is what it did move. The gap is headroom.",
     [("Capacity basis by stage", T(["Stage", "Capacity basis"], [["1 Mining", "Pit dig capacity at planned fleet availability"], ["2 Processing", "Plant available hours x effective rate (product t)"],
                                                                 ["3 Rail", "Available rakes x hours open / standard 25 h cycle x payload"], ["4 Port unload", "Car dumper available hours / dump time x payload"],
                                                                 ["5 Shiploading", "2 berths x 22 h x effective shiploader rate"]])),
      ("Caveat", "High utilisation alone does not make a stage the constraint. Use Lost Tonnes and the buffers (see Supply Chain Bottleneck).")],
     mv=[("mv_value_chain_daily", "capacity_tonnes"), ("mv_value_chain_daily", "utilisation")], tables=[tf("wmi_value_chain", "vc_stage_capacity_daily")],
     related=["Supply Chain Bottleneck (Binding Constraint)", "Value Chain Throughput"], q=["How much headroom does each stage have?"])

page("Inventory Buffer", "M", "Concept", "The stockpiles between stages that decouple them, and what their movement tells you.",
     ["buffer", "stockpile", "inventory", "decoupling stock"],
     "Buffers let each stage keep running when its neighbour stops. Their size sets how long a disruption can be absorbed.",
     [("Buffers and capacities", T(["Buffer", "Between", "Capacity"], [
         ["ROM pads", "Mining and Processing", ", ".join(f"{k} {v['rom_pad_kt']} kt" for k, v in S.items() if "rom_pad_kt" in v)],
         ["Mine product stockpiles", "Processing and Rail", ", ".join(f"{k} {sum(v['product_stockpile_kt'].values())} kt" for k, v in S.items() if "product_stockpile_kt" in v)],
         ["Port stockyard", "Port unload and Shiploading", ", ".join(f"{k} {v} kt" for k, v in PT["stockyard_kt"].items())]])),
      ("Reading buffers", "Upstream of a constraint, buffers fill and plants eventually block. Downstream they drain and stages starve. At the port, low stock shows up as low Stockyard Days of Cover and vessels waiting.")],
     mv=[("mv_value_chain_daily", "buffer_change_tonnes"), ("mv_value_chain_daily", "average_buffer_tonnes"), ("mv_stockyard_cover", "average_days_of_cover")],
     related=["Supply Chain Bottleneck (Binding Constraint)", "ROM Pad", "Mine Product Stockpile", "Stockyard Days of Cover"], diagram="value_chain",
     q=["Which stockpiles were building and which were draining last week?"])

page("Value Chain Throughput", "M", "Metric", "Tonnes through each stage of the chain per day.", ["throughput", "tonnes moved", "volume"],
     "Throughput is measured at every stage in wet metric tonnes: ROM mined, product made, tonnes loaded onto trains, tonnes dumped at port and tonnes loaded onto ships.",
     [("Formula", card("sum(actual tonnes) by stage", "wmt", "Production Day x stage", "Plan of Record", "Higher"))],
     mv=[("mv_value_chain_daily", "actual_tonnes"), ("mv_value_chain_daily", "planned_tonnes")], related=["Capacity vs Throughput", "Railed Tonnes", "ROM Tonnes"],
     q=["How many tonnes did we rail and ship last month compared with plan?"])

COST = M["costs"]
page("Cost to Port (Unit Cost per Tonne)", "M", "Metric", "The variable cost of getting a tonne from the pit onto a ship, by source site.",
     ["unit cost", "cost per tonne", "C1 cost", "cost to port", "FOB cost"],
     "Cost to Port adds mining, processing, rail (per tonne-km) and port handling costs. It drives blend margins and the value of extra rail capacity.",
     [("Cost rates", T(["Site", "Mining USD/t", "Processing USD/t", "Rail km", "Rail USD/t", "Port USD/t"],
                       [[h, COST["mining_usd_per_t"][h], COST["processing_usd_per_t"][h], S[h]["rail"]["km"] + (205 if S[h]["rail"]["line"] != "mainline" else 0),
                         round(COST["rail_usd_per_tkm"] * (S[h]["rail"]["km"] + (205 if S[h]["rail"]["line"] != "mainline" else 0)), 2), COST["port_usd_per_t"]] for h in ["KUR", "TAL", "BIN", "YEL"]])),
      ("Scenario costs", f"Rake lease USD {COST['rake_lease_usd_per_day']:,} per day; crew backfill USD {COST['crew_backfill_usd_per_shift']:,} per driver shift.")],
     mv=[("mv_rail_scenarios", "rail_cost_per_tonne")], tables=[tf("wmi_ref", "ref_cost_rate"), tf("wmi_supply_chain", "blend_candidate_grid")],
     related=["Optimisation Objective (Throughput vs Cost)", "Blend Optimiser", "Value-in-Use"], q=["What does it cost to get a tonne of Yelgan Creek ore to port?"])

page("Wet vs Dry Tonnes", "M", "Business rule", "When to use wet metric tonnes and when to use dry metric tonnes.",
     ["wmt", "dmt", "wet tonnes", "dry tonnes", "moisture basis"],
     "Ore is moved and weighed wet, but sold dry.",
     [("Rule", rule("Logistics quantities (mined, railed, dumped, shipped) are wet metric tonnes (wmt). Prices, revenue and penalties are per dry metric tonne (dmt). dmt = wmt x (1 - moisture %).")),
      ("Example (illustrative)", "A 28,300 wmt train at 7.5% moisture carries 26,178 dmt."),
      ("Where it matters", "Underloads and wet ore reduce dry tonnes twice: fewer wet tonnes and more water in them.")],
     tables=[tf("wmi_processing", "pr_train_loadout"), tf("wmi_supply_chain", "sc_cargo_settlement")], related=["Ore Moisture & Sticky Ore", "Realised Price", "Load-Out Underload"],
     q=["How many dry tonnes did we invoice last month?"])

page("Tonnage-Weighted Grade", "M", "Business rule", "Grades are always averaged by tonnes, never as simple averages of percentages.",
     ["weighted average grade", "tonnage weighting", "grade averaging"],
     "A grade is a ratio. Averaging ratios without weights gives the wrong answer whenever the tonnages differ.",
     [("Rule", rule("Average grade = sum(grade x tonnes) / sum(tonnes), using the tonnes on the same basis as the grade (dry for assays, wet when only wet tonnes exist).")),
      ("Example (illustrative)", "A 180 kt stack at 4.0% SiO2 plus a 20 kt top-up at 7.0% is 4.3% SiO2, not 5.5%."),
      ("Where enforced", "Every grade measure in the metric views is tonnage-weighted.")],
     mv=[("mv_blend_quality", "actual_sio2_pct"), ("mv_cargo_quality_value", "load_port_sio2_pct")], related=["Blend Recipe", "Silica (SiO2)", "Product Specification"],
     q=["What was the average silica of WMF shipped last month?"])

page("Product Specification", "M", "Concept", "The grade specifications Westmarra products are made and sold to.",
     ["product specification", "spec", "product spec", "typical analysis"],
     "Each product has a target Fe grade and maximum limits for the deleterious elements. Sales Contracts set penalty thresholds, usually at or near these limits.",
     [("Specifications", T(SPEC_HDR, SPEC_ROWS)), ("Standard recipes", T(["Product", "Recipe (share of tonnes by source site)"], [[k, recipe(k)] for k in PR]))],
     mv=[("mv_blend_quality", "stacks_over_sio2_spec"), ("mv_cargo_quality_value", "load_port_fe_pct")], tables=[tf("wmi_ref", "dim_product")],
     related=["Westmarra Fines (WMF)", "Westmarra Lump (WML)", "Bindarra Blend Fines (BBF)", "Westmarra Mid-Grade Fines (WMG, proposed)", "Penalties & Premiums"],
     sources=[D_SPEC], diagram="product_specs", q=["What is the silica limit for Westmarra Fines?", "Compare the specifications of all our products."])

for code, title, syn, extra in [
        ("WMF", "Westmarra Fines (WMF)", ["WMF", "Westmarra Fines", "flagship fines", "main fines product"], "The flagship fines blend and most of the tonnes shipped. Built mainly from Kurra Downs and Mt Tallis fines, with smaller Bindarra and Yelgan Creek shares."),
        ("WML", "Westmarra Lump (WML)", ["WML", "lump", "Westmarra Lump"], "Premium lump product screened at Mt Tallis and Kurra Downs, charged directly to blast furnaces."),
        ("BBF", "Bindarra Blend Fines (BBF)", ["BBF", "Bindarra fines", "lower grade fines"], "Lower-grade fines from the Bindarra wet beneficiation plant, with some Yelgan Creek ore, sold to sinter-heavy mills."),
        ("WMG", "Westmarra Mid-Grade Fines (WMG, proposed)", ["WMG", "mid-grade fines", "new product"], "A proposed mid-grade fines product designed to carry Yelgan Creek ore without diluting WMF. Not yet sold.")]:
    v = PR[code]
    buyers = [c["name"] for c in CU.values() if code in c["products"]]
    page(title, "M", "Entity", f"{v['name']}: specification, standard recipe and buyers.", syn, extra,
         [("Profile", T(["Attribute", "Value"], [["Code", code], ["Type", v["type"]], ["Status", v.get("status", "Active")], ["Fe target / min", f"{v['spec']['Fe_target']}% / {v['spec']['Fe_min']}%"],
                                                ["SiO2 / Al2O3 / P max", f"{v['spec']['SiO2_max']}% / {v['spec']['Al2O3_max']}% / {v['spec']['P_max']}%"], ["Typical LOI / moisture", f"{v['spec']['LOI_typ']}% / {v['spec']['moisture_typ']}%"],
                                                ["Standard recipe", recipe(code)], ["Premium / discount", f"USD {v['premium_usd']:+.2f} per dmt"], ["Buyers", ", ".join(buyers) or "To be marketed"]]))],
         mv=[("mv_blend_quality", "actual_sio2_pct"), ("mv_cargo_quality_value", "realised_price_usd_per_dmt")] if code != "WMG" else [("mv_product_options", "quarter_revenue_usd")],
         tables=[tf("wmi_ref", "dim_product")], related=["Product Specification", "Blend Recipe", "Penalties & Premiums"], sources=[D_SPEC],
         q=[f"How much {code} did we ship last month and at what silica?", f"Who buys {code}?"] if code != "WMG" else ["Should we create a mid-grade product for Yelgan Creek ore?"])

page("Pilbara Wet Season & Weather Impacts", "M", "Concept", "How Pilbara weather affects mining, processing, rail and port.",
     ["weather", "wet season", "cyclone season", "rain", "heat", "thunderstorm"],
     "The Pilbara wet season (roughly December to March) brings thunderstorms, tropical lows and cyclones. Severe storms can occur in the build-up months too. Summer heat routinely exceeds 40 C.",
     [("Typical impacts", T(["Weather", "Impact"], [["Heavy rain", "Wet, sticky ore: chute blockages, lower crusher rates, slower TLO loading, underloads, longer dumping"],
                                                     ["Flooding", "Track washouts and emergency possessions; haul road closures"], ["Heat above 43 C", "Rail heat speed restrictions"],
                                                     ["Cyclone", "Port closure and vessels sent to sea"]])),
      ("Data", "`ref_weather_daily` has rainfall, maximum temperature and severe weather warnings by site and day.")],
     tables=[tf("wmi_ref", "ref_weather_daily")], related=["Ore Moisture & Sticky Ore", "Track Possession", "Rail Delay Cause Codes"],
     q=["How much rain fell at each site last month?", "Were there severe weather warnings last month?"])

page("Maintenance Work Order", "M", "Concept", "A unit of maintenance work on a plant, dumper or rake, planned or breakdown.",
     ["work order", "WO", "maintenance", "breakdown", "shutdown"],
     "Work orders record planned maintenance and breakdowns across processing plants, car dumpers and rakes.",
     [("Types", T(["Type", "Meaning"], [["Planned", "Scheduled work, for example weekly plant maintenance or dumper liner changes"], ["Breakdown", "Unplanned failure and repair"]]))],
     tables=[tf("wmi_ref", "ref_maintenance_work_order"), tf("wmi_supply_chain", "sc_maintenance_plan_forward")],
     related=["Maintenance Management System (CMMS)", "Plant Downtime Categories", "Car Dumpers (CD1/CD2)"], q=["What breakdowns did we have on the car dumpers?", "What maintenance is planned for the next fortnight?"])

page("Maintenance Management System (CMMS)", "M", "Source system", "The system of record for maintenance work orders.",
     ["CMMS", "maintenance system", "work order system"],
     "The CMMS records planned and breakdown work orders for plants, car dumpers and rakes.",
     [("Profile", T(["Attribute", "Value"], [["Records", "Work orders: asset, type, description, start, end, duration, status"], ["Grain", "One row per work order"],
                                             ["Landing", "CSV extract into the landing volume, ingested by the westmarra-ops-pipeline"], ["Silver table", "wmi_ref.ref_maintenance_work_order"]]))],
     tables=[tf("wmi_ref", "ref_maintenance_work_order")], related=["Maintenance Work Order"], q=["Which assets had the most breakdown hours?"])

page("Scenario & What-If Analysis", "M", "Concept", "How Westmarra evaluates new rail schedules, blends and products before committing to them.",
     ["scenario", "what-if", "simulation", "optimisation", "options analysis"],
     "Scenarios are evaluated with the Westmarra supply chain simulator and optimisation tables, not guessed. Each option is compared with the Base Schedule on the same starting state.",
     [("Tools", T(["Question", "Tool"], [["Which rail schedule for the next fortnight?", "`mv_rail_scenarios` (simulated, 3 replications each)"],
                                          ["Quick rail capacity arithmetic", "`fn_rail_capacity_whatif`"], ["Which WMF blend recipe?", "`fn_blend_options` over `blend_candidate_grid`"],
                                          ["What to do with Yelgan Creek ore?", "`mv_product_options`"]])),
      ("How rail scenarios are built", "The simulator replays the same history, then continues 14 forward days under each scenario's dispatch policy, with the known vessel stem, maintenance and possessions.")],
     mv=[("mv_rail_scenarios", "net_benefit_vs_base_usd"), ("mv_product_options", "quarter_revenue_usd"), ("fn_blend_options", None), ("fn_rail_capacity_whatif", None)],
     related=["Rail Schedule Scenarios", "Blend Optimiser", "Product Option Evaluation", "Optimisation Objective (Throughput vs Cost)"],
     q=["Propose a rail schedule for the next fortnight and compare the options.", "Which blend keeps WMF under 4.5% silica?"])

page("Optimisation Objective (Throughput vs Cost)", "M", "Business rule", "How Westmarra ranks options: tonnes, cost, demurrage and quality.",
     ["objective", "optimisation objective", "trade-off", "decision criteria"],
     "Westmarra is rail-constrained, so extra railed tonnes are usually worth more than small cost savings, but never at the expense of contract quality.",
     [("Rule", rule("Rank options by net benefit versus the Base Schedule: extra tonnes x USD 55 per tonne margin, minus the option's fixed cost (lease, crew backfill), minus any extra demurrage. Reject options that put cargoes off specification on measured grades.")),
      ("Tie-breaks", "Prefer lower cost per tonne, then higher minimum Stockyard Days of Cover.")],
     mv=[("mv_rail_scenarios", "net_benefit_vs_base_usd"), ("mv_rail_scenarios", "rail_cost_per_tonne")], related=["Scenario & What-If Analysis", "Cost to Port (Unit Cost per Tonne)", "Penalties & Premiums"],
     q=["Which rail scenario gives the best net benefit?"])

page("Site & Hub Codes", "M", "Entity", "The codes used for sites, hubs and the port in every table.", ["site codes", "hub codes", "site_code", "location codes"],
     "Every table uses the same site codes.", [("Codes", T(["Code", "Site", "Type", "Rail location", "ROM Mtpa", "Plant", "Moisture %"], SITE_ROWS))],
     tables=[tf("wmi_ref", "dim_site")], related=["Westmarra Iron Company Profile", "Westmarra Railway"], q=["What is site code YEL?"])

# =============================================================================== GEOLOGY
OT = M["ore_types"]
page("Geology & Resource Overview", "G", "Hub", "Orebodies, ore types, block model, grade control and reconciliation at Westmarra Iron.",
     ["geology", "resource", "orebody", "geology overview"],
     "Geology sets the planned grade of every tonne. The block model is the planning basis; grade control measures what is actually mined; reconciliation compares the two with the plant.",
     [("Ore types by site", T(["Site", "Pits", "Dominant ore type"], [[S[h]["name"], ", ".join(S[h]["pits"]), ", ".join(sorted({p["ore_type"] for p in S[h]["pits"].values()}))] for h in ["KUR", "TAL", "BIN", "YEL"]]))],
     mv=[("mv_grade_reconciliation", "f1_factor"), ("mv_grade_reconciliation", "block_model_grade"), ("mv_grade_reconciliation", "grade_control_grade")],
     tables=[tf("wmi_geology", "geo_orebody"), tf("wmi_geology", "geo_block_model_bench"), tf("wmi_geology", "geo_dig_block_grade"), tf("wmi_geology", "geo_reconciliation_monthly")],
     related=["Westmarra Iron Value Chain", "Block Model", "Grade Reconciliation"], diagram="grade_reconciliation",
     q=["How well does the block model predict silica at each site?", "Show F1, F2 and F3 by site for last month."],
     children=["Ore Type", "Hematite Ore", "Goethite-Rich Ore", "High-Silica Ore", "Iron Grade (Fe)", "Silica (SiO2)", "Alumina (Al2O3)", "Phosphorus (P)", "Loss on Ignition (LOI)",
               "Block Model", "Grade Control", "Grade Reconciliation", "F1 Factor", "F2 Factor", "F3 Factor", "Mineral Resource vs Ore Reserve"])

page("Ore Type", "G", "Concept", "The geological classes of ore Westmarra mines and how they behave.", ["ore type", "ore class", "geometallurgical domain", "lithology"],
     "Ore type drives grade, lump yield, moisture and processing response.",
     [("Ore types", T(["Code", "Name", "Description"], [[k, v["name"], v["description"]] for k, v in OT.items()]))],
     tables=[tf("wmi_geology", "geo_ore_type"), tf("wmi_mining", "mo_dig_block")], related=["Hematite Ore", "Goethite-Rich Ore", "High-Silica Ore"], q=["Which pits mine goethite-rich ore?"])
for code, title, syn, extra in [("HEM", "Hematite Ore", ["hematite", "martite-hematite", "HEM", "high-grade ore"], "Kurra North and the Mt Tallis pits are mainly hematite. Hematite gives the best lump yield and low LOI."),
                                ("GOE", "Goethite-Rich Ore", ["goethite", "goethitic ore", "GOE", "hydrated ore"], "Kurra South and Bindarra are goethite-rich. Higher LOI and phosphorus, more clay and moisture; Bindarra's wet plant upgrades it."),
                                ("HSI", "High-Silica Ore", ["high silica ore", "siliceous ore", "HSI", "shale-contaminated ore"], "Yelgan Creek ore is in this class. It needs careful blending to keep products inside silica and alumina limits.")]:
    page(title, "G", "Concept", f"{OT[code]['name']}: character, where it is mined and how it affects products.", syn, OT[code]["description"],
         [("At Westmarra", extra)], tables=[tf("wmi_geology", "geo_ore_type"), tf("wmi_mining", "mo_pit")], related=["Ore Type", "Silica (SiO2)", "Blend Recipe"],
         q=[f"Where do we mine {OT[code]['name'].lower()}?"])

ELEM = {"Fe": ("Iron Grade (Fe)", ["Fe", "iron grade", "head grade", "iron content"], "The iron content of ore, % by mass (dry). The primary value driver: higher Fe means less slag and coke per tonne of hot metal.",
               f"Price is adjusted by USD {M['market']['fe_unit_adjust_usd_per_pct']:.2f} per dmt for each 1% Fe above or below the 62% reference index.", "Higher"),
        "SiO2": ("Silica (SiO2)", ["silica", "SiO2", "quartz", "chert"], "Silica is the main gangue mineral in Pilbara ore (quartz, chert, shale). It raises slag volume and fuel rate in the blast furnace and reduces sinter productivity.",
                 "Most Sales Contracts penalise SiO2 above 4.5% for fines, per dmt per 1% above the threshold, with a reject limit.", "Lower"),
        "Al2O3": ("Alumina (Al2O3)", ["alumina", "Al2O3", "aluminium oxide", "clay"], "Alumina comes from clays and shales. It increases slag viscosity and hurts sinter strength; mills limit it tightly.",
                  "Penalised above about 2.4% to 2.5% depending on the contract.", "Lower"),
        "P": ("Phosphorus (P)", ["phosphorus", "P", "phos"], "Phosphorus reports to the hot metal and has to be removed in steelmaking. Goethite-rich ores carry more.",
              "Penalised above 0.085% to 0.09% per 0.01%.", "Lower"),
        "LOI": ("Loss on Ignition (LOI)", ["LOI", "loss on ignition", "combined water"], "LOI is the mass lost when ore is heated (mostly combined water in goethite). High LOI dilutes Fe once the ore is fired.",
                "Not penalised directly, but lowers calcined Fe and value-in-use.", "Lower")}
for e, (title, syn, intro, contract_note, good) in ELEM.items():
    page(title, "G", "Concept", f"{title}: what it is, why it matters and how it is measured and paid for.", syn, intro,
         [("Specification limits by product", T(["Product", "Limit"], [[k, f"{'target' if e == 'Fe' else 'max'} {v['spec'][e + ('_target' if e == 'Fe' else '_max')] if e != 'LOI' else v['spec']['LOI_typ']}%{' typical' if e == 'LOI' else ''}"] for k, v in PR.items()])),
          ("Commercial", contract_note), ("Good direction", good)],
         mv=[("mv_grade_reconciliation", "block_model_grade"), ("mv_grade_reconciliation", "grade_control_grade")] + ([("mv_cargo_quality_value", "load_port_sio2_pct")] if e == "SiO2" else []),
         related=["Product Specification", "Tonnage-Weighted Grade", "Penalties & Premiums", "Grade Reconciliation"], sources=[D_SPEC],
         q=[f"What is the average {e} of each site's ore?", f"How does block-model {e} compare with grade control?"])

page("Block Model", "G", "Concept", "The 3D estimate of tonnes and grade used to plan mining and predict blends.",
     ["block model", "resource model", "geological model", "BM"],
     "The block model estimates tonnes and grade for each mining block from exploration drilling. It is the planning basis for mine plans and for the predicted grade of port blends.",
     [("At Westmarra", "Version BM2026.2. `geo_block_model_bench` summarises model tonnes and grades by pit and bench; `geo_dig_block_grade` holds model grades for each dig block mined."),
      ("Caveat", "A model is an estimate. How well it predicts what is mined is measured by the F1 Factor; check it before trusting model-based predictions.")],
     mv=[("mv_grade_reconciliation", "block_model_grade"), ("mv_grade_reconciliation", "f1_factor")], tables=[tf("wmi_geology", "geo_block_model_bench"), tf("wmi_geology", "geo_dig_block_grade")],
     related=["Grade Control", "F1 Factor", "Blend Recipe", "Dig Block"], diagram="grade_reconciliation", q=["What does the block model say about silica at each site?"])
page("Grade Control", "G", "Process", "Sampling of blast holes to measure the grade of each dig block before it is mined.",
     ["grade control", "GC", "blast hole sampling", "RC grade control"],
     "Grade control samples the blast holes of each dig block (eight samples per block here) to define ore boundaries and grade just before mining. It is the best estimate of what is actually dug.",
     [("Data", "`geo_grade_control_sample` holds the samples; `geo_dig_block_grade` holds the tonnage-weighted grade control grade per dig block alongside the model grade.")],
     mv=[("mv_grade_reconciliation", "grade_control_grade")], tables=[tf("wmi_geology", "geo_grade_control_sample"), tf("wmi_geology", "geo_dig_block_grade")],
     related=["Block Model", "F1 Factor", "Dig Block"], q=["What did grade control measure for the dig blocks at Yelgan Creek?"])
page("Grade Reconciliation", "G", "Process", "Monthly comparison of block model, grade control and plant grades with F1, F2 and F3.",
     ["reconciliation", "grade reconciliation", "mine reconciliation", "F factors"],
     "Reconciliation compares tonnes and grade at successive points in the chain to measure how well each estimate predicts the next.",
     [("Factors", T(["Factor", "Formula", "Question it answers"], [["F1", "grade control / block model", "Does the model predict what we mine?"], ["F2", "plant feed / grade control", "Does what we mine reach the plant as measured?"],
                                                                   ["F3", "F1 x F2 = plant feed / block model", "Does the model predict what the plant receives?"]])),
      ("Grain", "Site x month x element, tonnage-weighted. Dig blocks belong to the month they finished mining.")],
     mv=[("mv_grade_reconciliation", "f1_factor"), ("mv_grade_reconciliation", "f2_factor"), ("mv_grade_reconciliation", "f3_factor")], tables=[tf("wmi_geology", "geo_reconciliation_monthly")],
     related=["F1 Factor", "F2 Factor", "F3 Factor", "Block Model", "Grade Control"], diagram="grade_reconciliation", q=["Show the grade reconciliation for silica by site."])
for fac, form, meaning in [("F1", "grade control grade / block model grade", "how well the block model predicts what is mined"), ("F2", "plant feed grade / grade control grade", "how well what is mined matches what the plant receives"),
                           ("F3", "F1 x F2 = plant feed grade / block model grade", "end-to-end model performance")]:
    page(f"{fac} Factor", "G", "Metric", f"{fac} Factor: {meaning}.", [fac, f"{fac} factor", f"{fac.lower()} reconciliation"],
         f"{fac} Factor = {form}. It shows {meaning}.",
         [("Formula", card(form, "ratio", "site x month x element", "0.95 to 1.05", "Closer to 1")),
          ("Interpretation", "Above 1: the later measurement is higher than the earlier one. For a deleterious element such as SiO2 that means the model under-calls it, so blends predicted from the model will ship higher than predicted. Below 1: the reverse."),
          ("Common mistakes", "Reading F factors without the element filter; comparing months with very few dig blocks.")],
         mv=[("mv_grade_reconciliation", f"{fac.lower()}_factor")], tables=[tf("wmi_geology", "geo_reconciliation_monthly")],
         related=["Grade Reconciliation", "Block Model", "Grade Control"], diagram="grade_reconciliation", q=[f"What is the {fac} factor for silica at each site?", f"Which site has the worst {fac} for silica?"])
page("Mineral Resource vs Ore Reserve", "G", "Concept", "The difference between a Mineral Resource and an Ore Reserve (JORC-style reporting).",
     ["mineral resource", "ore reserve", "JORC", "resources and reserves"],
     "A Mineral Resource is a concentration of mineralisation with reasonable prospects for eventual economic extraction, classified Measured, Indicated or Inferred by confidence. "
     "An Ore Reserve is the economically mineable part of Measured and Indicated Resources after applying mining, processing, economic and other modifying factors, classified Proved or Probable.",
     [("At Westmarra", "`geo_orebody` lists Mineral Resource and Ore Reserve tonnes for each deposit (synthetic).")],
     tables=[tf("wmi_geology", "geo_orebody")], related=["Block Model", "Ore Type"], q=["How big are the ore reserves at each deposit?"])

# =============================================================================== MINING OPERATIONS
FL = M["fleet"]
page("Mining Operations Overview", "MO", "Hub", "Pits, fleet, production and delays at Westmarra's four mine sites.", ["mining operations", "mine operations", "load and haul", "pits"],
     "Mining loads and hauls ore and waste from six pits with hydraulic excavators and 220 t haul trucks, feeding ROM pads at each plant.",
     [("Pits", T(["Pit", "Name", "Site", "Ore type", "Share of site"], [[pid, p["name"], h, p["ore_type"], f"{p['share'] * 100:.0f}%"] for h in ["KUR", "TAL", "BIN", "YEL"] for pid, p in S[h]["pits"].items()]))],
     mv=[("mv_mine_production", "rom_tonnes"), ("mv_mine_production", "mine_plan_compliance"), ("mv_fleet_delays", "delay_hours")],
     tables=[tf("wmi_mining", "mo_shift_production"), tf("wmi_mining", "mo_pit"), tf("wmi_mining", "mo_dig_block")],
     related=["Westmarra Iron Value Chain", "ROM Tonnes", "Mining Fleet"], diagram="time_usage_model",
     q=["How did each pit go against the mine plan last month?", "What were the biggest mining delays?"],
     children=["Pit & Bench", "Dig Block", "ROM Tonnes", "Waste Tonnes", "Strip Ratio", "ROM Pad", "Mine Plan Adherence", "Mining Fleet", "Haul Cycle", "Truck Productivity",
               "Physical Availability", "Use of Availability", "Equipment Time Usage Model", "Equipment Delay Codes", "Fleet Management System"])
page("Pit & Bench", "MO", "Concept", "How Westmarra pits are organised into benches by reduced level.", ["pit", "bench", "RL", "reduced level"],
     "Open pits are mined in horizontal benches, typically 10 m high, identified by their reduced level (RL). Dig blocks are laid out on benches.",
     [("Pits", T(["Pit", "Site", "Ore type"], [[pid, h, p["ore_type"]] for h in ["KUR", "TAL", "BIN", "YEL"] for pid, p in S[h]["pits"].items()]))],
     tables=[tf("wmi_mining", "mo_pit"), tf("wmi_geology", "geo_block_model_bench")], related=["Dig Block", "Block Model"], q=["Which benches are being mined at Kurra North?"])
page("Dig Block", "MO", "Entity", "The unit of ore that is blasted, sampled and dug, and the first lineage key.", ["dig block", "mining block", "dig_block_id", "polygon"],
     "A dig block is a polygon of blasted ore on a bench, typically 100 to 250 kt, with a block-model grade and a grade-control grade. It is the first link in the lineage chain.",
     [("Identifier", "`dig_block_id` = pit, bench RL and sequence, for example KUR-N-540-012."), ("Lineage", "dig_block_id is carried to product lots (`pr_lot_dig_block`), trains, stacks and cargoes.")],
     tables=[tf("wmi_mining", "mo_dig_block"), tf("wmi_geology", "geo_dig_block_grade"), tf("wmi_processing", "pr_lot_dig_block")], related=["Grade Control", "Block Model", "Mine Product Stockpile"],
     q=["Which dig blocks fed the trains for a given cargo?"])
page("ROM Tonnes", "MO", "Metric", "Run-of-mine ore tonnes mined and delivered to the ROM pad.", ["ROM", "ROM tonnes", "ore mined", "run of mine"],
     "ROM tonnes are ore tonnes dug from the pit and delivered to the ROM pad, before any processing.",
     [("Formula", card("sum(actual_rom_t)", "wmt", "pit x shift", "Shift plan", "Higher"))],
     mv=[("mv_mine_production", "rom_tonnes"), ("mv_mine_production", "planned_rom_tonnes")], tables=[tf("wmi_mining", "mo_shift_production")],
     related=["Waste Tonnes", "Mine Plan Adherence", "ROM Pad"], q=["How many ROM tonnes did we mine last week by site?"])
page("Waste Tonnes", "MO", "Metric", "Waste rock moved to access ore.", ["waste", "overburden", "waste tonnes"], "Waste is rock below cut-off grade moved to waste dumps to expose ore.",
     [("Formula", card("sum(waste_t)", "wmt", "pit x shift", "Mine plan", "As planned"))], mv=[("mv_mine_production", "waste_tonnes"), ("mv_mine_production", "total_material_moved")],
     related=["Strip Ratio", "ROM Tonnes"], q=["How much waste did we move last month?"])
page("Strip Ratio", "MO", "Metric", "Waste tonnes moved per tonne of ore.", ["strip ratio", "waste to ore ratio", "SR"],
     "Strip ratio is waste tonnes divided by ore tonnes. It drives mining cost per tonne of ore.",
     [("Formula", card("sum(waste_t) / sum(actual_rom_t)", "ratio", "pit x period", ", ".join(f"{k} {v}" for k, v in FL["strip_ratio"].items()), "Lower (for cost)"))],
     mv=[("mv_mine_production", "strip_ratio")], related=["Waste Tonnes", "ROM Tonnes", "Cost to Port (Unit Cost per Tonne)"], q=["What is the strip ratio at each site?"])
page("ROM Pad", "MO", "Entity", "The run-of-mine stockpile pad in front of each plant.", ["ROM pad", "ROM stockpile", "crusher pad"],
     "Trucks tip ore onto the ROM pad; the plant reclaims from it. It buffers mining from processing.",
     [("Capacities", T(["Site", "ROM pad capacity"], [[k, f"{v['rom_pad_kt']} kt"] for k, v in S.items() if "rom_pad_kt" in v])),
      ("Behaviour", "When the pad is full, mining slows; when it is empty, the plant starves.")],
     tables=[tf("wmi_mining", "mo_rom_pad_daily")], related=["Inventory Buffer", "Plant Downtime Categories"], q=["How full were the ROM pads last week?"])
page("Mine Plan Adherence", "MO", "Metric", "Whether mining delivered the planned tonnes from the planned dig blocks.", ["mine plan adherence", "spatial compliance", "mine plan compliance"],
     "Volume compliance asks whether the planned tonnes were mined; spatial adherence asks whether they came from the planned dig blocks. Both matter: right tonnes from the wrong blocks change the grade.",
     [("Formula", card("Mine Plan Compliance = sum(least(actual, planned)) / sum(planned) per pit and shift", "%", "pit x shift", "95% or better", "Higher")),
      ("Spatial check", "Compare `dig_blocks_worked` in `mo_shift_production` with the dig blocks listed in the 24h plan mine section.")],
     mv=[("mv_mine_production", "mine_plan_compliance"), ("mv_mine_production", "mine_plan_attainment")], tables=[tf("wmi_mining", "mo_shift_production"), tf("wmi_planning", "plan_iop_mine")],
     related=["Plan Compliance", "ROM Tonnes", "Dig Block"], q=["What was mine plan compliance by pit last month?"])
page("Mining Fleet", "MO", "Entity", "Excavators and haul trucks by site.", ["fleet", "mining fleet", "excavators", "haul trucks"],
     f"Westmarra runs {FL['excavator']['class']}s and {FL['truck']['class']}s.",
     [("Fleet by site", T(["Site", "Excavators", "Haul trucks"], [[k, v["excavator"], v["truck"]] for k, v in FL["per_site"].items()])),
      ("Planning assumptions", f"Physical Availability {FL['physical_availability'] * 100:.0f}%, Use of Availability {FL['use_of_availability'] * 100:.0f}%.")],
     tables=[tf("wmi_mining", "mo_fleet_equipment")], related=["Physical Availability", "Use of Availability", "Haul Cycle", "Truck Productivity"], q=["How many haul trucks are at Kurra Downs?"])
page("Haul Cycle", "MO", "Concept", "The truck cycle from loading to dumping and back.", ["haul cycle", "truck cycle", "load haul dump"],
     "A haul cycle is queue at the excavator, load, haul loaded, queue and dump at the ROM pad or waste dump, and return empty. Cycle time and payload set truck productivity.",
     [("Components", T(["Component", "Driver"], [["Queue and spot", "Truck and excavator match"], ["Load", "Dig rate and payload"], ["Haul loaded", "Distance, grade, road condition"], ["Dump", "Pad and dump congestion"], ["Return", "Distance, speed limits"]]))],
     related=["Truck Productivity", "Mining Fleet"], q=["What limits truck productivity?"])
page("Truck Productivity", "MO", "Metric", "Tonnes moved per haul truck operating hour.", ["truck productivity", "tonnes per hour", "haulage productivity"],
     "Truck productivity is total material moved divided by truck operating hours. Here it is estimated from shift totals and fleet assumptions.",
     [("Formula", card("total material moved / (trucks x 12 h x PA x UoA)", "t per operating hour", "site x shift", "Mine plan", "Higher"))],
     mv=[("mv_mine_production", "total_material_moved"), ("mv_mine_production", "physical_availability")], related=["Haul Cycle", "Mining Fleet", "Use of Availability"],
     q=["Estimate truck productivity at each site last month."])
page("Physical Availability", "MO", "Metric", "Share of calendar time equipment is mechanically available.", ["physical availability", "PA", "availability", "mechanical availability"],
     "Physical Availability is available time divided by calendar time. It falls with planned maintenance and breakdowns.",
     [("Formula", card("available time / calendar time", "%", "fleet x shift", f"{FL['physical_availability'] * 100:.0f}%", "Higher"))],
     mv=[("mv_mine_production", "physical_availability")], related=["Use of Availability", "Equipment Time Usage Model"], diagram="time_usage_model", q=["What was fleet physical availability by site?"])
page("Use of Availability", "MO", "Metric", "Share of available time equipment actually operates.", ["use of availability", "UoA", "utilisation of availability"],
     "Use of Availability is operating time divided by available time. It falls with standby: no operator, waiting on feed, or blocked.",
     [("Formula", card("operating time / available time", "%", "fleet x shift", f"{FL['use_of_availability'] * 100:.0f}%", "Higher"))],
     mv=[("mv_mine_production", "use_of_availability")], related=["Physical Availability", "Equipment Time Usage Model"], diagram="time_usage_model", q=["What was use of availability last month?"])
page("Equipment Time Usage Model", "MO", "Concept", "How calendar time breaks down into available, operating and productive time.", ["time usage model", "time model", "time categories"],
     "The time usage model is the shared language for availability and utilisation across mining fleet and plants.",
     [("KPIs", T(["KPI", "Formula"], [["Physical Availability", "available / calendar"], ["Use of Availability", "operating / available"], ["Utilisation", "operating / calendar"]]))],
     related=["Physical Availability", "Use of Availability", "Plant Run Hours & Utilisation"], diagram="time_usage_model", q=["Explain the difference between availability and utilisation."])
page("Equipment Delay Codes", "MO", "Concept", "The codes used to classify mining equipment delays.", ["delay codes", "mining delays", "delay reasons"],
     "Every mining delay is coded so losses can be summed by cause.",
     [("Codes", T(["Delay code", "Typical cause"], [["Excavator breakdown", "Unplanned excavator failure"], ["Truck shortage", "Not enough trucks for the excavator"], ["Blast clearance", "Equipment cleared for blasting"],
                                                    ["Haul road maintenance", "Roads closed for grading or watering"], ["Shift change extended", "Late start after changeover"], ["Dewatering pump fault", "Pit floor flooding"]]))],
     mv=[("mv_fleet_delays", "delay_hours"), ("mv_fleet_delays", "delay_events")], tables=[tf("wmi_mining", "mo_equipment_delay")], related=["Mining Fleet", "Physical Availability"],
     q=["What were the top mining delay causes last month?"])
page("Fleet Management System", "MO", "Source system", "The system of record for mining shift production and equipment delays.", ["FMS", "fleet management system", "dispatch system"],
     "The FMS records truck loads, shift production against plan and equipment delays.",
     [("Profile", T(["Attribute", "Value"], [["Records", "Shift production by pit, dig blocks worked, delays, fleet availability"], ["Grain", "Pit x shift; one row per delay"],
                                             ["Landing", "CSV extract, ingested by the westmarra-ops-pipeline"], ["Silver tables", "mo_shift_production, mo_equipment_delay, mo_dig_block, mo_rom_pad_daily"]]))],
     tables=[tf("wmi_mining", "mo_shift_production"), tf("wmi_mining", "mo_equipment_delay")], related=["ROM Tonnes", "Equipment Delay Codes"], q=["Where does mine production data come from?"])

# =============================================================================== PROCESSING
page("Processing Overview", "PR", "Hub", "Plants, product stockpiles and train load-outs at Westmarra's four sites.", ["processing", "plants", "crushing", "beneficiation"],
     "Each site has a plant that turns ROM ore into lump and fines product, stockpiles it and loads it onto trains.",
     [("Plants", T(["Plant", "Site", "Type", "Nameplate tph", "Lump fraction", "Yield"], [[S[h]["plant"]["name"], h, S[h]["plant"]["type"], S[h]["plant"]["nameplate_tph"],
                                                                                         f"{S[h]['plant']['lump_fraction'] * 100:.0f}%", f"{S[h]['plant']['yield'] * 100:.0f}%"] for h in ["KUR", "TAL", "BIN", "YEL"]]))],
     mv=[("mv_plant_performance", "product_tonnes"), ("mv_plant_performance", "blocked_hours"), ("mv_train_loadout", "trains_loaded")],
     tables=[tf("wmi_processing", "pr_plant_hourly"), tf("wmi_processing", "pr_train_loadout")], related=["Westmarra Iron Value Chain", "Train Load-Out (TLO)"], diagram="plant_flowsheets",
     q=["How did each plant perform last week?", "Why was a plant blocked?"],
     children=["Kurra Downs Crushing & Screening Plant", "Mt Tallis Processing Plant", "Bindarra Wet Beneficiation Plant", "Yelgan Creek Mobile Crushing Plant", "Crusher Throughput",
               "Plant Run Hours & Utilisation", "Plant Downtime Categories", "Lump/Fines Split", "Beneficiation Yield", "Ore Moisture & Sticky Ore", "Mine Product Stockpile",
               "Train Load-Out (TLO)", "TLO Load Time", "Load-Out Underload", "Plant Historian"])
for h in ["KUR", "TAL", "BIN", "YEL"]:
    pl_ = S[h]["plant"]
    page(pl_["name"], "PR", "Entity", f"The {S[h]['name']} plant: type, capacity, products and stockpiles.", [pl_["id"], f"{S[h]['name']} plant", pl_["name"].split(" ")[-1].lower()],
         f"{pl_['name']} ({pl_['id']}) is a {pl_['type']} plant at {S[h]['name']}.",
         [("Profile", T(["Attribute", "Value"], [["Plant id", pl_["id"]], ["Site", f"{S[h]['name']} ({h})"], ["Type", pl_["type"]], ["Nameplate", f"{pl_['nameplate_tph']:,} tph"],
                                                ["Lump fraction", f"{pl_['lump_fraction'] * 100:.0f}%"], ["Mass yield", f"{pl_['yield'] * 100:.0f}%"],
                                                ["Product stockpiles", ", ".join(f"{k} {v} kt" for k, v in S[h]["product_stockpile_kt"].items())], ["ROM pad", f"{S[h]['rom_pad_kt']} kt"],
                                                ["Typical moisture", f"{S[h]['moisture_pct']}%"], ["Rail", f"{S[h]['rail']['line'].replace('_', ' ')} km {S[h]['rail']['km']}"]])),
          ("Upstream and downstream", f"Fed from the {', '.join(S[h]['pits'])} pit(s) via the ROM pad; product goes to the mine product stockpiles and the {S[h]['name']} TLO.")],
         mv=[("mv_plant_performance", "crusher_throughput_tph"), ("mv_plant_performance", "plant_utilisation"), ("mv_plant_performance", "blocked_hours")],
         tables=[tf("wmi_processing", "pr_plant"), tf("wmi_processing", "pr_plant_hourly")], related=["Processing Overview", "Plant Downtime Categories", "Train Load-Out (TLO)"], diagram="plant_flowsheets",
         q=[f"How did the {S[h]['name']} plant perform last month?", f"Why was the {S[h]['name']} plant down?"])
page("Crusher Throughput", "PR", "Metric", "Feed tonnes processed per run hour.", ["throughput", "tph", "crusher rate", "feed rate"],
     "Crusher throughput is the rate the plant processes feed while running. Wet, sticky ore and blockages reduce it.",
     [("Formula", card("sum(feed_t) / sum(run_hours)", "tph", "plant x hour", "93% of nameplate", "Higher"))], mv=[("mv_plant_performance", "crusher_throughput_tph"), ("mv_plant_performance", "feed_tonnes")],
     related=["Plant Run Hours & Utilisation", "Ore Moisture & Sticky Ore"], q=["What was crusher throughput at Kurra Downs by week?"])
page("Plant Run Hours & Utilisation", "PR", "Metric", "How many hours the plant ran at full rate, and as a share of calendar time.", ["run hours", "plant utilisation", "operating hours"],
     "Run hours are equivalent full-rate hours (feed divided by effective rate). Utilisation is run hours divided by calendar hours.",
     [("Formula", card("sum(run_hours) / calendar hours", "%", "plant x period", "about 85%", "Higher"))], mv=[("mv_plant_performance", "run_hours"), ("mv_plant_performance", "plant_utilisation")],
     related=["Plant Downtime Categories", "Equipment Time Usage Model"], q=["What was plant utilisation by site last month?"])
page("Plant Downtime Categories", "PR", "Concept", "Why a plant was not running: planned maintenance, breakdown, blocked or starved.", ["downtime", "downtime categories", "blocked", "starved", "stoppages"],
     "Each lost plant hour is put in one category. The category says where the problem is in the chain.",
     [("Categories", T(["Category", "Meaning", "Where the cause is"], [["Planned maintenance", "Weekly scheduled shutdown", "Plant (planned)"], ["Breakdown", "Unplanned failure", "Plant"],
                                                                       ["Blocked", "Product stockpile full, nowhere to put product", "Downstream: rail not lifting product"], ["Starved", "No ROM feed", "Upstream: mining"]])),
      ("Use", "Blocked hours are the main symptom of a rail constraint; starved hours point to mining. Both feed the lost-tonnes attribution in the value chain.")],
     mv=[("mv_plant_performance", "blocked_hours"), ("mv_plant_performance", "starved_hours"), ("mv_plant_performance", "breakdown_hours"), ("mv_plant_performance", "planned_maintenance_hours")],
     tables=[tf("wmi_processing", "pr_plant_downtime")], related=["Supply Chain Bottleneck (Binding Constraint)", "Mine Product Stockpile", "ROM Pad"], q=["Which plants were blocked last month and for how long?"])
page("Lump/Fines Split", "PR", "Metric", "The share of product that is lump.", ["lump fraction", "lump yield", "lump/fines ratio"],
     "Screening splits crushed ore into lump (about 6 to 31.5 mm) and fines (below about 6 mm). Lump sells at a premium.",
     [("Formula", card("sum(lump_t) / sum(lump_t + fines_t)", "%", "plant x period", f"KUR {S['KUR']['plant']['lump_fraction'] * 100:.0f}%, TAL {S['TAL']['plant']['lump_fraction'] * 100:.0f}%", "Higher (value)")),
      ("Rule", "When the lump pad is full, lump is crushed to fines, so the split drops.")], mv=[("mv_plant_performance", "lump_fraction")], related=["Westmarra Lump (WML)", "Mine Product Stockpile"],
     q=["What was the lump split at Mt Tallis?"])
page("Beneficiation Yield", "PR", "Metric", "Product tonnes per tonne of feed at the Bindarra wet plant.", ["yield", "mass yield", "beneficiation yield", "recovery"],
     "Beneficiation removes clay and silica to upgrade goethitic ore, at the cost of mass lost to tailings.",
     [("Formula", card("sum(product_t) / sum(feed_t)", "%", "plant x period", f"{S['BIN']['plant']['yield'] * 100:.0f}%", "Higher (at grade)")),
      ("Typical upgrade", ", ".join(f"{k} {v:+}" for k, v in M["beneficiation_upgrade"].items()) + " percentage points.")],
     mv=[("mv_plant_performance", "beneficiation_yield")], related=["Bindarra Wet Beneficiation Plant", "Goethite-Rich Ore"], diagram="plant_flowsheets", q=["What is the Bindarra plant yield?"])
page("Ore Moisture & Sticky Ore", "PR", "Concept", "Moisture in ore and the handling problems wet, sticky ore causes.", ["moisture", "sticky ore", "wet ore", "TML"],
     "Moisture is water in the ore, % by mass. Clay-rich ore becomes sticky when wet and hangs up in chutes and bins.",
     [("Typical moisture", T(["Site", "Typical %"], [[k, v["moisture_pct"]] for k, v in S.items() if "moisture_pct" in v])),
      ("Effects", "Lower crusher rates, chute blockages, slower TLO loading, train underloads, longer car dumper cycles, fewer dry tonnes per wet tonne.")],
     mv=[("mv_plant_performance", "moisture_pct"), ("mv_train_loadout", "train_moisture_pct")], related=["Wet vs Dry Tonnes", "Load-Out Underload", "Pilbara Wet Season & Weather Impacts"],
     q=["How wet was the ore at Kurra Downs last month?"])
page("Mine Product Stockpile", "PR", "Entity", "The lump and fines stockpiles at each site, built in daily lots.", ["product stockpile", "mine stockpile", "lot", "mine_stockpile_lot_id"],
     "Plant product is stacked in daily lots (`mine_stockpile_lot_id` = site, product type, date) that trains reclaim first in, first out.",
     [("Capacities", T(["Site", "Stockpiles"], [[k, ", ".join(f"{p} {kt} kt" for p, kt in v["product_stockpile_kt"].items())] for k, v in S.items() if "product_stockpile_kt" in v])),
      ("Behaviour", "When a stockpile is full the plant blocks. Fill above 85% is flagged in the 24h plan.")],
     tables=[tf("wmi_processing", "pr_mine_stockpile_daily"), tf("wmi_processing", "pr_mine_stockpile_lot"), tf("wmi_processing", "pr_tlo_lot")],
     related=["Inventory Buffer", "Train Load-Out (TLO)", "Plant Downtime Categories"], q=["How full were the mine product stockpiles last week?"])
page("Train Load-Out (TLO)", "PR", "Entity", "The facility that loads product from the stockpile onto trains at each site.", ["TLO", "train load-out", "loadout", "load out"],
     f"Each site has one TLO. A rake is loaded in about {R['tlo_load_hours']} hours to a target of {R['tlo_target_t']:,} wmt.",
     [("TLOs", T(["TLO", "Site", "Rail location"], [[f"TLO-{h}", S[h]["name"], f"{S[h]['rail']['line'].replace('_', ' ')} km {S[h]['rail']['km']}"] for h in ["KUR", "TAL", "BIN", "YEL"]])),
      ("Lineage", "Each loading is a `tlo_event_id` linked to the trip (`train_trip_id`) and the lots it drew from (`pr_tlo_lot`).")],
     mv=[("mv_train_loadout", "trains_loaded"), ("mv_train_loadout", "tlo_load_hours"), ("mv_train_loadout", "underload_rate")], tables=[tf("wmi_processing", "pr_train_loadout")],
     related=["TLO Load Time", "Load-Out Underload", "Rake (Consist)"], q=["How many trains did each TLO load last week?"])
page("TLO Load Time", "PR", "Metric", "Hours to load a train at the TLO.", ["load time", "loading time", "TLO time"], "TLO load time is from start to end of loading.",
     [("Formula", card("avg(load_end - load_start)", "hours", "train", f"{R['tlo_load_hours']} h", "Lower"))], mv=[("mv_train_loadout", "tlo_load_hours"), ("mv_train_loadout", "tlo_wait_hours")],
     related=["Train Load-Out (TLO)", "Ore Moisture & Sticky Ore", "Cycle Time Components"], q=["What was the average TLO load time by site?"])
page("Load-Out Underload", "PR", "Metric", "Trains loaded below target payload.", ["underload", "underloaded train", "payload shortfall"],
     "An underload is a train loaded below 97% of the 28,300 t target. Underloads waste rail capacity.",
     [("Formula", card("trains with loaded_wet_t < 97% x 28,300 / trains loaded", "%", "train", "below 5%", "Lower"))], mv=[("mv_train_loadout", "underload_rate"), ("mv_train_loadout", "average_payload")],
     related=["Train Load-Out (TLO)", "Ore Moisture & Sticky Ore", "Railed Tonnes"], q=["What share of trains were underloaded last month?"])
page("Plant Historian", "PR", "Source system", "The time-series system of record for plant performance and stockpiles.", ["historian", "plant historian", "PI"],
     "The Plant Historian records plant feed, product, run time, downtime, moisture and feed grade every hour, plus stockpile levels and lots.",
     [("Profile", T(["Attribute", "Value"], [["Grain", "Plant x hour"], ["Landing", "Parquet extract, ingested by the westmarra-ops-pipeline"],
                                             ["Silver tables", "pr_plant_hourly, pr_plant_downtime, pr_mine_stockpile_daily, pr_mine_stockpile_lot, pr_lot_dig_block"]]))],
     tables=[tf("wmi_processing", "pr_plant_hourly")], related=["Crusher Throughput", "Plant Downtime Categories"], q=["Where does plant performance data come from?"])

# =============================================================================== SUPPLY CHAIN: RAIL
SEC = R["sections"]
page("Rail Network Overview", "SC", "Hub", "The Westmarra Railway: track, rakes, cycles, delays, possessions and crews.", ["rail", "railway", "rail network", "rail operations"],
     f"Six rakes cycle between Port Calder and four train load-outs on a {R['mainline_km']} km single-track line. Rail is usually the tightest stage of the chain.",
     [("Key facts", f"- {R['rakes']} rakes x {R['cars_per_rake']} cars x {R['car_payload_t']} t, {R['locos_per_rake']} locomotives each\n- Speeds {R['speed_kmh']['loaded']} km/h loaded, {R['speed_kmh']['empty']} km/h empty\n"
       f"- Crew changeover at {R['wanbirri']['name']} (km {R['wanbirri']['km']}) on every trip\n- Bindarra Spur: one train at a time")],
     mv=[("mv_rail_performance", "trains_railed"), ("mv_rail_performance", "train_cycle_time_h"), ("mv_rail_delays", "delay_hours"), ("mv_iop_plan_compliance", "plan_compliance")],
     tables=[tf("wmi_supply_chain", "sc_train_trip"), tf("wmi_supply_chain", "sc_rail_delay_event"), tf("wmi_supply_chain", "sc_track_possession")],
     related=["Westmarra Iron Value Chain", "Port Calder Overview", "Rail Schedule Scenarios"], sources=[D_RULES, D_POSS], diagram="rail_network", group="RAIL",
     q=["Why didn't rail deliver the plan last week?", "What are the biggest causes of rail delay?"],
     children=["Westmarra Railway", "Bindarra Spur", "Wanbirri Junction & Crew Depot", "Rake (Consist)", "Train Cycle Time", "Cycle Time Components", "Railed Tonnes",
               "Train Plan Compliance", "Train Slot", "Track Possession", "Section Capacity & Crossing Loops", "Rail Delay Cause Codes", "Train Crew Changeover",
               "Rail Traffic Management System", "Crew Rostering System", "Rail Schedule Scenarios"])
page("Westmarra Railway", "SC", "Entity", "The heavy-haul railway from Port Calder to Kurra Downs, section by section.", ["Westmarra Railway", "mainline", "rail line", "sections"],
     f"{R['gauge'].capitalize()}, {R['mainline_km']} km mainline with crossing loops at section boundaries, plus the Bindarra Spur.",
     [("Sections", T(["Section", "From", "To", "km", "Line"], [[s["id"], s["from"], s["to"], f"{s['km'][0]} to {s['km'][1]}", s.get("line", "mainline").replace("_", " ")] for s in SEC])),
      ("Note", "S1 to S6 carry every train, so a closure there stops the whole railway.")],
     tables=[tf("wmi_supply_chain", "sc_rail_section")], related=["Section Capacity & Crossing Loops", "Bindarra Spur", "Track Possession"], sources=[D_RULES], diagram="rail_network", group="RAIL",
     q=["Which sections does a Kurra Downs train run over?"])
page("Bindarra Spur", "SC", "Entity", "The single-track branch from Wanbirri Junction to Bindarra and Yelgan Creek.", ["Bindarra Spur", "spur", "SP1", "SP2", "branch line"],
     f"The {R['spur']['length_km']} km spur leaves the mainline at {R['wanbirri']['name']}: SP1 to Bindarra (km 58) and SP2 to Yelgan Creek (km 74).",
     [("Rule", rule("Only one train may occupy each spur section at a time. Trains wait at Wanbirri for the spur to clear (delay code SPR).")),
      ("Why it matters", "Every Bindarra and Yelgan Creek train uses the spur, so spur occupancy limits how many trains those two sites can get.")],
     mv=[("mv_rail_performance", "spur_delay_hours")], related=["Westmarra Railway", "Wanbirri Junction & Crew Depot", "Section Capacity & Crossing Loops"], sources=[D_RULES], diagram="rail_network", group="RAIL",
     q=["How much time do trains lose waiting for the Bindarra Spur?"])
page("Wanbirri Junction & Crew Depot", "SC", "Entity", "The junction for the Bindarra Spur and the mid-line crew changeover depot.", ["Wanbirri", "Wanbirri Junction", "crew depot", "crew change"],
     f"{R['wanbirri']['name']} (km {R['wanbirri']['km']}) is a crossing loop, the junction for the Bindarra Spur and the crew changeover depot. Every train changes crew here in both directions.",
     [("Crew requirement", f"{R['wanbirri']['crew_required_per_shift']} drivers rostered per shift. Missing drivers mean trains wait for a crew (delay code CRW)."),
      ("Data", "Crew roster in `ref_crew_roster`; crew delays by location and shift in `mv_rail_delays`.")],
     mv=[("mv_rail_performance", "crew_delay_hours"), ("mv_rail_delays", "delay_hours")], tables=[tf("wmi_ref", "ref_crew_roster")], related=["Train Crew Changeover", "Shift Roster (Day/Night)", "Bindarra Spur"],
     diagram="rail_network", group="RAIL", q=["How many crew delays happen at Wanbirri on night shift?"])
page("Rake (Consist)", "SC", "Entity", "A train set: locomotives and ore cars that cycle between port and the TLOs.", ["rake", "consist", "train set", "rolling stock"],
     f"Westmarra runs {R['rakes']} rakes (R01 to R0{R['rakes']}), each {R['locos_per_rake']} locomotives and {R['cars_per_rake']} cars carrying {R['car_payload_t']} t each.",
     [("Profile", T(["Attribute", "Value"], [["Rakes", R["rakes"]], ["Cars per rake", R["cars_per_rake"]], ["Car payload", f"{R['car_payload_t']} t"], ["Target payload", f"{R['tlo_target_t']:,} t"], ["Locomotives", R["locos_per_rake"]]])),
      ("Availability", "Rakes out of service (workshop) reduce rail capacity directly; see `sc_rake_availability_daily` and the rail constraints in each 24h plan.")],
     tables=[tf("wmi_supply_chain", "sc_rake"), tf("wmi_supply_chain", "sc_rake_availability_daily")], related=["Train Cycle Time", "Scenario: Leased 7th Rake", "Railed Tonnes"], group="RAIL",
     q=["How many rakes were available each day last month?"])
page("Train Cycle Time", "SC", "Metric", "Hours for a rake to complete one cycle from port dispatch to dump complete.", ["cycle time", "train cycle", "turnaround", "rake cycle"],
     "Cycle time is the main lever on rail capacity: trains per day = rakes x 24 / cycle time.",
     [("Formula", card("avg(dump_end - dispatch)", "hours", "train trip", "about 23 to 25 h", "Lower"))], mv=[("mv_rail_performance", "train_cycle_time_h"), ("mv_rail_scenarios", "train_cycle_time_h")],
     tables=[tf("wmi_supply_chain", "sc_train_trip")], related=["Cycle Time Components", "Rail Capacity What-If", "Rail Delay Cause Codes"], diagram="cycle_time_components", group="RAIL",
     q=["What is the average train cycle time by origin?"])
page("Cycle Time Components", "SC", "Concept", "The pieces of a train cycle and the delay columns that measure them.", ["cycle components", "cycle breakdown", "delay breakdown"],
     "A cycle is running time plus fixed activities plus waiting. Waiting is where cycles are won or lost.",
     [("Components", T(["Component", "Measured by"], [["Empty and loaded running", "distance / speed"], ["Loading and dumping", "load_end - load_start, dump_end - dump_start"],
                                                     ["Crew changeover waits", "delay_crw_h"], ["Crossing waits", "delay_crx_h"], ["Possession waits", "delay_pos_h"], ["TLO queue", "delay_tlo_h"],
                                                     ["Port queue", "delay_prt_h"], ["Spur waits", "delay_spr_h"], ["Signal, loco, weather", "delay_sig_h, delay_loc_h, delay_wx_h"]]))],
     mv=[("mv_rail_performance", "delay_hours_per_train")], related=["Train Cycle Time", "Rail Delay Cause Codes"], diagram="cycle_time_components", group="RAIL", q=["Break down train cycle time by component."])
page("Railed Tonnes", "SC", "Metric", "Wet tonnes loaded onto trains and railed to port.", ["railed tonnes", "rail tonnes", "tonnes railed"],
     "Railed tonnes are the wet tonnes on completed train trips.", [("Formula", card("sum(loaded_wet_t)", "wmt", "train trip", "Plan of Record", "Higher"))],
     mv=[("mv_rail_performance", "railed_tonnes"), ("mv_iop_plan_compliance", "plan_compliance")], related=["Train Plan Compliance", "Load-Out Underload", "Value Chain Throughput"], group="RAIL",
     q=["How many tonnes did we rail from each site last week?"])
page("Train Plan Compliance", "SC", "Metric", "Trains loaded against the Train Slots in the Plan of Record.", ["train plan compliance", "rail compliance", "trains vs plan"],
     "Train Plan Compliance compares trains loaded at each TLO with the Train Slots planned for that site in the Plan of Record.",
     [("Formula", card("least(trains loaded, planned slots) / planned slots, per site and day", "%", "site x Production Day", "95% or better", "Higher")),
      ("How to query", "`mv_iop_plan_compliance` with Metric = Trains loaded (or Railed tonnes).")],
     mv=[("mv_iop_plan_compliance", "plan_compliance"), ("mv_iop_plan_compliance", "plan_bias")], tables=[tf("wmi_planning", "plan_iop_rail_slot"), tf("wmi_supply_chain", "sc_train_trip")],
     related=["Train Slot", "Plan Compliance", "Plan Bias (Plan Optimism)"], group="RAIL", q=["What was train plan compliance by site last month?"])
page("Train Slot", "SC", "Concept", "A planned train in the 24h plan: number, rake, origin and times.", ["train slot", "train path", "train number", "slot"],
     "A Train Slot is one planned train: train number (for example K101403 = Kurra Downs, 14 Oct, third train), rake, origin TLO, product and planned times.",
     [("Matching", "Actual trips that fill a slot carry its train number in `sc_train_trip.train_no`; trips outside the plan are numbered X....")],
     tables=[tf("wmi_planning", "plan_iop_rail_slot"), tf("wmi_supply_chain", "rail_schedule_scenario_slot")], related=["Train Plan Compliance", "Integrated Operations Plan (24h IOP)"], group="RAIL",
     q=["Which planned train slots were not run yesterday?"])
page("Track Possession", "SC", "Concept", "A planned or emergency closure of a rail section for maintenance or repair.", ["possession", "track possession", "track closure", "shutdown"],
     "A possession hands a section to maintenance crews. No trains can enter it until it is handed back.",
     [("Types", T(["Type", "Meaning"], [["Planned", "Booked in the possession plan (rail grinding, resleepering, signalling)"], ["Emergency", "Unplanned closure, for example after a washout or derailment"]])),
      ("Rules", "Possessions are booked in the quarterly possession plan and the 24h plan. Overruns are measured as actual minus planned hours."),
      ("Data", "`sc_track_possession` (planned vs actual hours, overrun); delays caused in `delay_pos_h`.")],
     mv=[("mv_rail_performance", "possession_delay_hours")], tables=[tf("wmi_supply_chain", "sc_track_possession")], related=["Westmarra Railway", "Scenario: Synchronised Shutdown", "Rail Delay Cause Codes"],
     sources=[D_POSS, D_RULES], group="RAIL", q=["Which possessions ran over their planned hours?", "What possessions are planned for the next fortnight?"])
page("Section Capacity & Crossing Loops", "SC", "Concept", "How crossing loops let trains pass on single track, and what limits section capacity.", ["crossing loop", "passing loop", "section capacity", "meets"],
     "On single track, opposing trains can only pass at crossing loops. A train waits at a loop for the opposing train (delay code CRX). Section length and loop spacing set line capacity.",
     [("Loops", ", ".join(sorted({s['to'] for s in SEC if 'Loop' in s['to']})) + ".")],
     mv=[("mv_rail_performance", "crossing_delay_hours")], related=["Westmarra Railway", "Bindarra Spur"], sources=[D_RULES], diagram="rail_network", group="RAIL", q=["How much delay comes from crossings?"])
page("Rail Delay Cause Codes", "SC", "Concept", "The codes used to classify train delays.", ["delay codes", "rail delay codes", "delay causes"],
     "Every rail delay is coded so delays can be summed by cause, location and shift.",
     [("Codes", T(["Code", "Cause"], [[k, v] for k, v in R["delay_causes"].items()]))],
     mv=[("mv_rail_delays", "delay_hours"), ("mv_rail_delays", "delay_events")], tables=[tf("wmi_supply_chain", "sc_delay_cause"), tf("wmi_supply_chain", "sc_rail_delay_event")],
     related=["Cycle Time Components", "Train Crew Changeover", "Track Possession"], sources=[D_RULES], group="RAIL", q=["What were the top delay causes by hours last month?"])
page("Train Crew Changeover", "SC", "Business rule", "Every train changes crew at Wanbirri; short rosters cause waits.", ["crew changeover", "crew change", "driver shortage", "crew delay"],
     "Drivers change at Wanbirri Junction so shifts stay within hours limits.",
     [("Rule", rule(f"Every train changes crew at Wanbirri in both directions. The depot needs {R['wanbirri']['crew_required_per_shift']} drivers per shift; a train with no fresh crew waits (delay code CRW).")),
      ("Where to look", "Crew delays by shift and location in `mv_rail_delays`; roster coverage in `ref_crew_roster`; planners note crew risks in the 24h plans.")],
     mv=[("mv_rail_performance", "crew_delay_hours"), ("mv_rail_delays", "delay_hours")], tables=[tf("wmi_ref", "ref_crew_roster")],
     related=["Wanbirri Junction & Crew Depot", "Shift Roster (Day/Night)", "Scenario: Day-Shift Spur Running"], group="RAIL", q=["How do crew delays compare between day and night shift?"])
page("Rail Traffic Management System", "SC", "Source system", "The system of record for train movements and delays.", ["RTMS", "train control system", "rail traffic system"],
     "The RTMS records every train movement, TLO loading, delay and possession.",
     [("Profile", T(["Attribute", "Value"], [["Grain", "Train trip; delay event; possession"], ["Landing", "JSON extract, ingested by the westmarra-ops-pipeline"],
                                             ["Silver tables", "sc_train_trip, sc_rail_delay_event, sc_track_possession, pr_train_loadout, pr_tlo_lot"]]))],
     tables=[tf("wmi_supply_chain", "sc_train_trip")], related=["Train Cycle Time", "Rail Delay Cause Codes"], group="RAIL", q=["Where does rail data come from?"])
page("Crew Rostering System", "SC", "Source system", "The system of record for driver rosters.", ["crew rostering", "roster system"],
     "The rostering system holds drivers required and rostered by depot and shift.",
     [("Profile", T(["Attribute", "Value"], [["Grain", "Depot x date x shift"], ["Landing", "CSV extract"], ["Silver table", "wmi_ref.ref_crew_roster"]]))],
     tables=[tf("wmi_ref", "ref_crew_roster")], related=["Train Crew Changeover", "Shift Roster (Day/Night)"], group="RAIL", q=["Show the Wanbirri roster coverage by shift."])

# rail scenarios
SC_ = M["rail_scenarios"]
page("Rail Schedule Scenarios", "SC", "Hub", "Simulated options for the next fortnight's rail schedule and how to compare them.", ["rail scenarios", "rail schedule options", "what-if rail"],
     "Each scenario is simulated from the same starting state for the 14 days after the last actual day, three replications each, with the known vessel stem, maintenance and possessions.",
     [("Scenarios", T(["Code", "Scenario", "What changes"], [[k, v["name"], v["description"]] for k, v in SC_.items()])),
      ("How to compare", "Use `mv_rail_scenarios`: railed tonnes, trains per day, cycle time, minimum WMF days of cover, demurrage and Net Benefit vs Base. Rank with the Optimisation Objective.")],
     mv=[("mv_rail_scenarios", "railed_tonnes_vs_base"), ("mv_rail_scenarios", "net_benefit_vs_base_usd"), ("mv_rail_scenarios", "min_wmf_days_of_cover")],
     tables=[tf("wmi_supply_chain", "rail_schedule_scenario"), tf("wmi_supply_chain", "rail_scenario_kpi_daily"), tf("wmi_supply_chain", "rail_schedule_scenario_slot")],
     related=["Scenario & What-If Analysis", "Optimisation Objective (Throughput vs Cost)", "Rail Capacity What-If"], group="RAIL",
     q=["Propose a rail schedule for the next fortnight and compare options on throughput and cost.", "Which scenario protects WMF cover best?"],
     children=[f"Scenario: {v['name']}" for v in SC_.values()] + ["Rail Capacity What-If"])
for k, v in SC_.items():
    assump = [["Rakes", v.get("rakes", R["rakes"])], ["Horizon", f"{M['time']['forward_days']} days after the last actual day"]]
    if v.get("lease"):
        assump.append(["Lease cost", f"USD {COST['rake_lease_usd_per_day']:,} per day"])
    if v.get("crew_backfill_drivers"):
        assump.append(["Night crew backfill", f"+{v['crew_backfill_drivers']} drivers at USD {COST['crew_backfill_usd_per_shift']:,} per shift"])
    if v.get("spur_day_only"):
        assump.append(["Spur dispatch", "Bindarra and Yelgan Creek trains dispatched 03:00 to 11:00 so they pass Wanbirri in day shift"])
    if v.get("move_possession_to_cd1"):
        assump.append(["Possession timing", "S5 possession moved to coincide with CD1 maintenance"])
    if v.get("headway_h"):
        assump.append(["Dispatch", f"Fixed headway every {v['headway_h']} h"])
    if v.get("cover_priority"):
        assump.append(["Dispatch", "Ready rakes go to the hub supplying the product with the lowest Stockyard Days of Cover"])
    page(f"Scenario: {v['name']}", "SC", "Scenario", v["description"], [k, v["name"].lower(), "rail scenario"], v["description"],
         [("Assumptions", T(["Assumption", "Value"], assump)), ("Results", f"Results are in `mv_rail_scenarios` with Scenario Code = {k}. Compare with BASE.")],
         mv=[("mv_rail_scenarios", "railed_tonnes"), ("mv_rail_scenarios", "net_benefit_vs_base_usd")], related=["Rail Schedule Scenarios", "Optimisation Objective (Throughput vs Cost)"], group="RAIL",
         q=[f"How does the {v['name']} scenario compare with the base schedule?"])
page("Rail Capacity What-If", "SC", "Concept", "Quick rail capacity arithmetic from rakes, cycle time, possessions and crew.", ["rail capacity", "capacity what-if", "trains per day calculator"],
     "`fn_rail_capacity_whatif(rakes, standard_cycle_hours, possession_hours_per_day, night_drivers_rostered)` returns trains per day, railed tonnes per day and Mtpa.",
     [("Example call", f"`SELECT * FROM {CAT}.wmi_supply_chain.fn_rail_capacity_whatif(6, 24.5, 0.5, 5)`"), ("Caveat", "Arithmetic only; use the simulated scenarios for decisions.")],
     mv=[("fn_rail_capacity_whatif", None)], related=["Rail Schedule Scenarios", "Train Cycle Time", "Train Crew Changeover"], group="RAIL", q=["What would 7 rakes and a full night roster give us in trains per day?"])

# =============================================================================== SUPPLY CHAIN: PORT
page("Port Calder Overview", "SC", "Hub", "Car dumpers, stockyard, blending, reclaimers, berths and shiploaders at Port Calder.", ["Port Calder", "port", "port operations"],
     "Port Calder dumps trains, builds product stacks to a Blend Recipe for each vessel, and loads ships at two berths.",
     [("Key facts", f"- Car dumpers: {', '.join(PT['car_dumpers'])} ({R['port_dump_hours']} h per train including positioning)\n- Stockyard: " + ", ".join(f"{k} {v} kt" for k, v in PT["stockyard_kt"].items())
       + f"\n- Shiploaders {PT['shiploader_tph']:,} t/h; berths {', '.join(PT['berths'])}\n- Minimum Stockyard Days of Cover: {PT['min_days_of_cover']:.0f} days")],
     mv=[("mv_port_unload", "port_queue_time_h"), ("mv_stockyard_cover", "average_days_of_cover"), ("mv_blend_quality", "actual_sio2_pct")],
     tables=[tf("wmi_supply_chain", "sc_port_unload"), tf("wmi_supply_chain", "sc_port_stack"), tf("wmi_supply_chain", "sc_port_stockpile_daily")],
     related=["Westmarra Iron Value Chain", "Rail Network Overview", "Shipping & Marketing Overview"], sources=[D_YARD], diagram="port_layout", group="PORT",
     q=["Why were ships waiting at Port Calder?", "Where did the silica in our cargoes come from?"],
     children=["Car Dumpers (CD1/CD2)", "Port Unload Rate", "Port Train Queue Time", "Stackers & Reclaimers", "Stockyard & Product Stockpiles", "Stockyard Days of Cover",
               "Blend Recipe", "Blending Rules", "Blend Optimiser", "Berths & Shiploaders", "Port Control System"])
page("Car Dumpers (CD1/CD2)", "SC", "Entity", "The two rotary car dumpers that unload trains at Port Calder.", ["car dumper", "CD1", "CD2", "train unloader", "tippler"],
     "A rotary car dumper rolls each car to tip its ore onto conveyors without uncoupling the train.",
     [("Profile", T(["Dumper", "Nominal rate", "Time per train"], [[d, f"{v['rate_tph']:,} t/h", f"{R['port_dump_hours']} h incl. positioning"] for d, v in PT["car_dumpers"].items()])),
      ("Capacity", "Two dumpers can unload about 9 to 10 trains a day; with one dumper out, port unload capacity halves."), ("Outages", "`sc_port_equipment_outage` (planned and unplanned).")],
     mv=[("mv_port_unload", "trains_unloaded"), ("mv_port_unload", "port_unload_rate_tph")], tables=[tf("wmi_supply_chain", "sc_port_equipment_outage")], related=["Port Unload Rate", "Port Train Queue Time"],
     diagram="port_layout", group="PORT", q=["How did each car dumper perform last month?", "When is the next dumper maintenance?"])
page("Port Unload Rate", "SC", "Metric", "Tonnes unloaded per dumping hour.", ["unload rate", "dump rate", "dumper rate"], "Port unload rate is unloaded tonnes divided by dumping hours.",
     [("Formula", card("sum(unloaded_wet_t) / sum(dump_hours)", "t/h", "dumper x period", "about 5,800 t/h effective", "Higher"))], mv=[("mv_port_unload", "port_unload_rate_tph"), ("mv_port_unload", "dump_time_h")],
     related=["Car Dumpers (CD1/CD2)", "Ore Moisture & Sticky Ore"], group="PORT", q=["What was the unload rate by dumper?"])
page("Port Train Queue Time", "SC", "Metric", "Hours a loaded train waits at port before a dumper is free.", ["port queue", "dumper queue", "queue time"],
     "Queue time is from arrival at Port Calder to the start of dumping. Rising queues mean the port is limiting the chain.",
     [("Formula", card("avg(dump_start - port_arrive)", "hours", "train", "under 1 h", "Lower"))], mv=[("mv_port_unload", "port_queue_time_h"), ("mv_rail_performance", "port_queue_hours")],
     related=["Car Dumpers (CD1/CD2)", "Supply Chain Bottleneck (Binding Constraint)"], group="PORT", q=["How long were trains queuing at port by week?"])
page("Stackers & Reclaimers", "SC", "Entity", "The machines that build product stacks and reclaim them to the shiploaders.", ["stacker", "reclaimer", "SK", "RC", "stacker reclaimer"],
     f"Stackers {', '.join(PT['stackers'])} build stacks from the dumper conveyors; reclaimers {', '.join(PT['reclaimers'])} recover them to the shiploaders.",
     [("Role", "Stacking in layers across the pile (chevron) averages train-to-train grade variation within a stack.")], related=["Stockyard & Product Stockpiles", "Blend Recipe"], diagram="port_layout", group="PORT",
     q=["How many stacks were built last month?"])
page("Stockyard & Product Stockpiles", "SC", "Entity", "The port stockyard where each product is stacked for its vessels.", ["stockyard", "port stockpile", "stacks", "port_stack_id"],
     "Each stack is built for one vessel cargo to a Blend Recipe and reclaimed when that vessel berths.",
     [("Capacity", T(["Product", "Stockyard capacity"], [[k, f"{v:,} kt"] for k, v in PT["stockyard_kt"].items()])), ("Lineage", "`port_stack_id` links trains (`sc_port_stack_build`) to the vessel (`sc_vessel_call`).")],
     mv=[("mv_stockyard_cover", "average_stock_tonnes"), ("mv_blend_quality", "stacks")], tables=[tf("wmi_supply_chain", "sc_port_stack"), tf("wmi_supply_chain", "sc_port_stack_build")],
     related=["Stockyard Days of Cover", "Blend Recipe"], sources=[D_YARD], diagram="port_layout", group="PORT", q=["Which trains and sites built the stack for our last WMF cargo?"])
page("Stockyard Days of Cover", "SC", "Metric", "How many days of vessel demand the port stockyard holds.", ["days of cover", "cover", "stock cover"],
     "Days of cover = product tonnes on the stockyard / average daily tonnes of vessels due in the next 14 days.",
     [("Formula", card("stock tonnes / (next-14-day stem tonnes / 14)", "days", "product x day", f"{PT['min_days_of_cover']:.0f} days minimum", "Higher (within yard capacity)")),
      ("Rule", rule(f"Keep at least {PT['min_days_of_cover']:.0f} days of cover per product. Below that, nominated vessels risk waiting for cargo."))],
     mv=[("mv_stockyard_cover", "average_days_of_cover"), ("mv_stockyard_cover", "days_below_minimum_cover"), ("mv_rail_scenarios", "min_wmf_days_of_cover")],
     tables=[tf("wmi_supply_chain", "sc_port_stockpile_daily")], related=["Inventory Buffer", "Vessel Queue", "Shipping Stem"], sources=[D_YARD], group="PORT", q=["How many days was WMF cover below the minimum?"])
page("Blend Recipe", "SC", "Concept", "The planned share of each source site in a product stack, and its predicted grade.", ["blend recipe", "recipe", "blend", "blending"],
     "A Blend Recipe sets the share of tonnes from each site's fines (or lump) in a product stack. The planned grade of the stack is predicted from block-model grades.",
     [("Standard recipes", T(["Product", "Recipe"], [[k, recipe(k)] for k in PR])),
      ("Planned vs actual", "`sc_port_stack` holds planned recipe shares and actual shares stacked, with predicted (block-model basis) and actual (measured) grades. `mv_blend_quality` compares them.")],
     mv=[("mv_blend_quality", "predicted_sio2_pct"), ("mv_blend_quality", "actual_sio2_pct"), ("mv_blend_quality", "sio2_prediction_error"), ("mv_blend_quality", "actual_yelgan_share")],
     tables=[tf("wmi_supply_chain", "sc_port_blend_recipe"), tf("wmi_supply_chain", "sc_port_stack")], related=["Blending Rules", "Blend Optimiser", "Tonnage-Weighted Grade", "Block Model"],
     sources=[D_YARD], group="PORT", q=["What recipe were the WMF stacks built to last month?", "How did predicted silica compare with actual for each stack?"])
page("Blending Rules", "SC", "Business rule", "The rules for designing, approving and changing Blend Recipes.", ["blending rules", "blend standard", "recipe approval"],
     "Blending rules come from the Port Calder Stockyard & Blending Standard.",
     [("Rules", "1. Each stack is built for one nominated vessel and its cargo size.\n2. Standard recipes are approved by the Port Superintendent.\n3. A recipe change that raises a lower-grade source share needs Integrated Operations Manager approval and a predicted grade inside the product specification.\n"
       "4. Predicted grades are calculated from block-model grades of the source ore.\n5. Keep at least 3 days of cover per product."),
      ("Caveat", "Block-model grades are estimates; check the F1 Factor of each source before relying on a prediction close to a limit.")],
     tables=[tf("wmi_supply_chain", "sc_port_blend_recipe")], related=["Blend Recipe", "F1 Factor", "Product Specification", "Penalties & Premiums"], sources=[D_YARD], group="PORT",
     q=["Who approves a change to the WMF blend recipe?", "Which recipe changes were approved last quarter?"])
page("Blend Optimiser", "SC", "Concept", "Finds the best feasible WMF Blend Recipe for a silica limit and objective.", ["blend optimiser", "blend optimizer", "blend options", "fn_blend_options"],
     "`fn_blend_options(max_sio2_pct, min_yelgan_pct, objective, grade_basis)` returns the top 10 WMF recipes (5% steps across the four sites) that meet the specification, ranked by margin or tonnes.",
     [("Example call", f"`SELECT * FROM {CAT}.wmi_supply_chain.fn_blend_options(4.5, 5, 'tonnes', 'measured')`"),
      ("Grade basis", "Use measured (last 30 days of train assays). The model basis reproduces the old planning method; recipes that pass on model grades but fail on measured grades are flagged in `blend_candidate_grid`.")],
     mv=[("fn_blend_options", None)], tables=[tf("wmi_supply_chain", "blend_candidate_grid")], related=["Blend Recipe", "Blending Rules", "Product Option Evaluation"], group="PORT",
     q=["Give me a WMF blend under 4.5% silica that still uses Yelgan ore.", "Which recipes look fine on block-model grades but fail on measured grades?"])
page("Berths & Shiploaders", "SC", "Entity", "The two berths and shiploaders that load vessels.", ["berth", "shiploader", "B1", "B2", "SL1", "SL2"],
     f"Two berths ({', '.join(PT['berths'])}) each with a shiploader rated {PT['shiploader_tph']:,} t/h nominal. A Capesize loads in about a day.",
     [("Constraints", f"Newcastlemax departures need high water (within +/- {PT['tide']['window_h']:.0f} h); a vessel berths only when its stack is complete.")],
     mv=[("mv_shipping_performance", "vessels"), ("mv_shipping_performance", "average_laytime_used_h")], tables=[tf("wmi_supply_chain", "sc_vessel_call")], related=["Tide Window & Draft", "Laytime", "Berth Utilisation"],
     diagram="port_layout", group="PORT", q=["How many vessels did each berth load last month?"])
page("Port Control System", "SC", "Source system", "The system of record for port unloading, stacking, stockyard and stacks.", ["PCS", "port control system", "port system"],
     "The Port Control System records dumper events, stack builds, stockyard balances, blend recipes and equipment outages.",
     [("Profile", T(["Attribute", "Value"], [["Grain", "Unload event; stack build; product x day"], ["Landing", "JSON extract"],
                                             ["Silver tables", "sc_port_unload, sc_port_stack, sc_port_stack_build, sc_port_stockpile_daily, sc_port_blend_recipe, sc_port_equipment_outage"]]))],
     tables=[tf("wmi_supply_chain", "sc_port_unload")], related=["Car Dumpers (CD1/CD2)", "Blend Recipe"], group="PORT", q=["Where does port data come from?"])

# =============================================================================== SUPPLY CHAIN: SHIPPING & MARKETING
VC = M["shipping"]["vessel_classes"]
page("Shipping & Marketing Overview", "SC", "Hub", "Vessels, laytime and demurrage, cargo quality, contracts, prices and customers.", ["shipping", "marketing", "sales", "commercial"],
     "Marketing sells products to five steel mills under Sales Contracts. Shipping loads Capesize and Newcastlemax vessels against laycans; cargo quality is settled on the load-port assay.",
     [("Customers", T(["Customer", "Country", "Products"], [[v["name"], v["country"], ", ".join(v["products"])] for v in CU.values()]))],
     mv=[("mv_shipping_performance", "demurrage_usd"), ("mv_cargo_quality_value", "total_penalty_usd"), ("mv_cargo_quality_value", "realised_price_usd_per_dmt")],
     tables=[tf("wmi_supply_chain", "sc_vessel_call"), tf("wmi_supply_chain", "sc_cargo_assay"), tf("wmi_supply_chain", "sc_cargo_settlement")],
     related=["Westmarra Iron Value Chain", "Port Calder Overview", "Penalties & Premiums"], sources=[D_SPEC], group="SHIP",
     q=["Were any cargoes penalised this quarter?", "How much demurrage did we pay last month and why?"],
     children=["Sales Contract"] + [v["name"] for v in CU.values()] + ["Value-in-Use", "Penalties & Premiums", "Iron Ore Price Index (CFR 62% Fe)", "Realised Price", "Shipping Stem",
                                                                      "Vessel Classes (Capesize & Newcastlemax)", "Laytime", "Demurrage & Despatch", "Notice of Readiness", "Tide Window & Draft",
                                                                      "Berth Utilisation", "Vessel Queue", "Marine & Commercial System", "Product Option Evaluation"])
page("Sales Contract", "SC", "Concept", "The terms Westmarra sells under: tonnage, assay basis, penalties, laytime.", ["sales contract", "offtake agreement", "contract terms"],
     "Each customer has a term Sales Contract that sets annual tonnage, products, how quality is measured and paid for, and laytime terms.",
     [("Common terms", f"- {M['contracts']['default']['basis']}\n- Laytime {M['contracts']['default']['laytime_rate_t_per_day']:,} t per day, NOR turn time {M['contracts']['default']['nor_turn_time_h']} h\n- Consequential loss excluded; liability for quality is limited to the penalty schedule"),
      ("By customer", T(["Customer", "Annual Mt", "SiO2 threshold", "SiO2 penalty USD/dmt per 1%"], [[r["customer_code"], r["annual_tonnes_mt"], r["sio2_threshold_pct"], r["sio2_penalty_usd_per_dmt_per_pct"]] for r in CON.to_dicts()]))],
     tables=[tf("wmi_supply_chain", "sc_sales_contract")], related=["Penalties & Premiums", "Laytime"] + [v["name"] for v in CU.values()], sources=[D_SPEC], group="SHIP",
     q=["What are the silica terms in each contract?", "Is the load-port or discharge-port assay final?"])
for c, v in CU.items():
    page(v["name"], "SC", "Customer", f"{v['name']} ({v['country']}): profile and contract terms.", [c, v["name"].split(" ")[0], v["name"].lower()],
         f"{v['name']} is a {v['mill']} steel mill in {v['country']} buying {', '.join(v['products'])}." + (" Its contract has the tightest silica terms in the book." if c == "SSW" else ""),
         [("Contract", contract(c))], mv=[("mv_cargo_quality_value", "cargoes"), ("mv_cargo_quality_value", "total_penalty_usd"), ("mv_shipping_performance", "shipped_tonnes")],
         tables=[tf("wmi_ref", "dim_customer"), tf("wmi_supply_chain", "sc_sales_contract")], related=["Sales Contract", "Penalties & Premiums"], sources=[D_SPEC], group="SHIP",
         q=[f"What did we ship to {v['name']} last quarter and at what quality?", f"What do we owe {v['name']} under the contract for off-spec cargoes?"])
page("Value-in-Use", "SC", "Concept", "How a steel mill values ore beyond its iron grade.", ["value-in-use", "VIU", "value in use"],
     "Value-in-use (VIU) is the value of an ore to a specific mill after accounting for its effect on furnace productivity, fuel rate, slag volume and steel quality. Higher Fe and lower SiO2, Al2O3 and P raise VIU.",
     [("At Westmarra", "Pricing reflects VIU through the Fe unit adjustment, the product premium or discount, and penalties for deleterious elements.")],
     mv=[("mv_cargo_quality_value", "realised_price_usd_per_dmt"), ("mv_product_options", "value_usd_per_dmt")], related=["Penalties & Premiums", "Realised Price", "Iron Grade (Fe)"], group="SHIP",
     q=["Which product earns the most per dry tonne?"])
page("Penalties & Premiums", "SC", "Business rule", "How cargo quality turns into penalties, premiums and rejection limits.", ["penalties", "premiums", "penalty schedule", "quality deductions"],
     "Penalties are charged per dry tonne for each element above the contract threshold, pro rata. Above the reject limit the buyer may refuse the cargo.",
     [("Rule", rule("Penalties are calculated on the load-port assay at Port Calder, which is final. Discharge-port results are for information only; the buyer may request an umpire assay within 30 days. Consequential loss is excluded.")),
      ("Default schedule", T(["Element", "Threshold", "Rate", "Reject"], [[e, f"{t['threshold']}%", f"USD {t.get('usd_per_dmt_per_pct', t.get('usd_per_dmt_per_0_01')):.2f} per dmt per {'1%' if 'usd_per_dmt_per_pct' in t else '0.01%'}", f"{t['reject']}%"]
                                                                       for e, t in M["contracts"]["default"]["penalties"].items()])),
      ("Product-specific thresholds", T(["Product", "SiO2", "Al2O3", "P"], [[k, v["SiO2"], v["Al2O3"], v["P"]] for k, v in M["contracts"]["product_specific_thresholds"].items()])),
      ("Example (illustrative)", "A 165,000 dmt cargo at 4.60% SiO2 under a USD 3.00 per 1% term above 4.5% pays 0.10 x 3.00 x 165,000 = USD 49,500.")],
     mv=[("mv_cargo_quality_value", "total_penalty_usd"), ("mv_cargo_quality_value", "sio2_penalty_usd"), ("mv_cargo_quality_value", "penalised_cargoes")],
     tables=[tf("wmi_supply_chain", "sc_cargo_settlement"), tf("wmi_supply_chain", "sc_sales_contract")], related=["Sales Contract", "Silica (SiO2)", "Product Specification"], sources=[D_SPEC], group="SHIP",
     q=["What penalties did we pay last quarter and why?", "What would a cargo at 4.8% silica cost us under each contract?"])
page("Iron Ore Price Index (CFR 62% Fe)", "SC", "Concept", "The reference price Westmarra's contracts are linked to.", ["index", "62% index", "benchmark price", "CFR price"],
     f"Contracts reference the {M['market']['index_name']}, a daily CFR price for 62% Fe fines delivered to North Asia. Price = index + Fe adjustment + product premium, less penalties.",
     [("Freight", T(["Destination", "Typical freight USD/wmt"], [[k, v] for k, v in M["market"]["freight_usd_per_wmt"].items()]))],
     mv=[("mv_cargo_quality_value", "index_price_usd_per_dmt")], tables=[tf("wmi_supply_chain", "sc_market_price_daily")], related=["Realised Price", "Value-in-Use"], group="SHIP",
     q=["What did the index average last month?"])
page("Realised Price", "SC", "Metric", "Net revenue per dry tonne actually received.", ["realised price", "realized price", "net price"],
     "Realised price is net revenue (after penalties) divided by dry tonnes invoiced, CFR basis.",
     [("Formula", card("sum(net_revenue_usd) / sum(dry_t)", "USD/dmt", "cargo", "index-linked", "Higher"))], mv=[("mv_cargo_quality_value", "realised_price_usd_per_dmt"), ("mv_cargo_quality_value", "net_revenue_usd")],
     related=["Iron Ore Price Index (CFR 62% Fe)", "Penalties & Premiums", "Wet vs Dry Tonnes"], group="SHIP", q=["What was our realised price by product last month?"])
page("Shipping Stem", "SC", "Concept", "The schedule of nominated vessels, products, customers and laycans.", ["stem", "shipping stem", "vessel schedule", "line-up"],
     "The stem lists vessels nominated to load, with product, cargo size, customer, ETA and laycan. It drives stack building and Stockyard Days of Cover.",
     [("Data", "Historical calls in `sc_vessel_call`; the forward stem in `sc_vessel_stem_forward`. Laycan deferrals negotiated with charterers are in `laycan_deferral_days`.")],
     mv=[("mv_shipping_performance", "vessels"), ("mv_shipping_performance", "laycan_deferral_days")], tables=[tf("wmi_supply_chain", "sc_vessel_stem_forward"), tf("wmi_supply_chain", "sc_vessel_call")],
     related=["Stockyard Days of Cover", "Notice of Readiness", "Vessel Queue"], group="SHIP", q=["Which vessels are due in the next fortnight?"])
page("Vessel Classes (Capesize & Newcastlemax)", "SC", "Entity", "The two bulk carrier classes Westmarra loads.", ["Capesize", "Newcastlemax", "vessel class", "bulk carrier"],
     "Westmarra loads Capesize and Newcastlemax bulk carriers.",
     [("Classes", T(["Class", "DWT", "Typical cargo", "Demurrage rate"], [[k, f"{v['dwt'][0]:,} to {v['dwt'][1]:,}", f"{v['cargo_t'][0]:,} to {v['cargo_t'][1]:,} t", f"USD {v['demurrage_usd_per_day']:,} per day"] for k, v in VC.items()])),
      ("Note", "Newcastlemax departures are draft-limited to high-water windows.")],
     tables=[tf("wmi_supply_chain", "sc_vessel_call")], related=["Tide Window & Draft", "Demurrage & Despatch"], group="SHIP", q=["How many Newcastlemax vessels did we load last month?"])
page("Laytime", "SC", "Business rule", "The time allowed to load a vessel before demurrage starts.", ["laytime", "allowed time", "laydays"],
     "Laytime is the time the charter allows for loading without extra payment.",
     [("Rule", rule(f"Laytime allowed = cargo tonnes / {M['contracts']['default']['laytime_rate_t_per_day']:,} t per day (SHINC). It starts {M['contracts']['default']['nor_turn_time_h']} h after a valid Notice of Readiness and ends when loading completes.")),
      ("Example (illustrative)", "A 175,000 t cargo has 1.75 days (42 h) of laytime.")],
     mv=[("mv_shipping_performance", "average_laytime_used_h")], tables=[tf("wmi_supply_chain", "sc_vessel_call")], related=["Notice of Readiness", "Demurrage & Despatch"], group="SHIP",
     q=["How much laytime did vessels use on average?"])
page("Demurrage & Despatch", "SC", "Metric", "What Westmarra pays when loading exceeds laytime, and earns when it is faster.", ["demurrage", "despatch", "dispatch", "ship waiting cost"],
     "Demurrage is paid to the ship owner for each day loading exceeds laytime; despatch is earned for laytime saved.",
     [("Formula", card("max(0, laytime used - allowed) x daily rate", "USD", "vessel call", "zero", "Lower")),
      ("Rates", T(["Class", "Demurrage per day", "Despatch"], [[k, f"USD {v['demurrage_usd_per_day']:,}", f"{M['shipping']['despatch_ratio'] * 100:.0f}% of demurrage rate"] for k, v in VC.items()])),
      ("Typical causes", "Cargo not ready (low Stockyard Days of Cover), berth occupied, slow loading.")],
     mv=[("mv_shipping_performance", "demurrage_usd"), ("mv_shipping_performance", "despatch_usd"), ("mv_shipping_performance", "vessels_on_demurrage")],
     tables=[tf("wmi_supply_chain", "sc_vessel_call")], related=["Laytime", "Vessel Queue", "Stockyard Days of Cover"], group="SHIP",
     q=["How much demurrage did we pay last month and why?", "Which vessels incurred demurrage?"])
page("Notice of Readiness", "SC", "Concept", "The master's notice that the vessel has arrived and is ready to load.", ["NOR", "notice of readiness", "tendered NOR"],
     "The NOR is tendered when the vessel arrives at the port anchorage ready to load. If tendered before the laycan opens, it takes effect when the laycan opens.",
     [("Use", "Laytime starts at NOR plus the turn time. Waiting days are measured from NOR to berthing.")], tables=[tf("wmi_supply_chain", "sc_vessel_call")], related=["Laytime", "Vessel Queue"],
     group="SHIP", q=["When did each vessel tender NOR last week?"])
page("Tide Window & Draft", "SC", "Business rule", "Deep-draft vessels can only sail around high water.", ["tide window", "draft", "under keel clearance", "high water"],
     "Port Calder's channel limits fully laden deep-draft vessels.",
     [("Rule", rule(f"Laden {', '.join(PT['tide']['draft_limited_classes'])} vessels sail only within +/- {PT['tide']['window_h']:.0f} h of high water (tide period about {PT['tide']['period_h']} h).")),
      ("Effect", "A vessel that finishes loading outside the window waits at berth, holding the berth.")],
     related=["Vessel Classes (Capesize & Newcastlemax)", "Berths & Shiploaders", "Berth Utilisation"], group="SHIP", q=["How long do Newcastlemaxes wait for the tide?"])
page("Berth Utilisation", "SC", "Metric", "Share of time each berth is occupied by a vessel.", ["berth utilisation", "berth occupancy"],
     "Berth utilisation is berth-occupied hours divided by calendar hours, from berthing to departure in `sc_vessel_call`.",
     [("Formula", card("sum(depart_ts - berth_ts) / calendar hours", "%", "berth x period", "below 75% for queue-free shipping", "Context dependent"))],
     tables=[tf("wmi_supply_chain", "sc_vessel_call")], related=["Berths & Shiploaders", "Tide Window & Draft", "Vessel Queue"], group="SHIP", q=["What was berth utilisation by berth last month?"])
page("Vessel Queue", "SC", "Metric", "Vessels waiting at anchor and how long they wait.", ["vessel queue", "ships at anchor", "waiting days", "queue at anchor"],
     "Waiting days are measured from NOR to berthing. Long queues mean cargo is not ready or berths are busy, and they drive demurrage.",
     [("Formula", card("avg(berth_ts - nor_ts)", "days", "vessel call", "under 1 day", "Lower"))], mv=[("mv_shipping_performance", "average_waiting_days"), ("mv_shipping_performance", "vessels_on_demurrage")],
     related=["Demurrage & Despatch", "Stockyard Days of Cover"], group="SHIP", q=["Why were ships waiting at Port Calder?"])
page("Marine & Commercial System", "SC", "Source system", "The system of record for vessels, cargo assays, settlement, contracts and prices.", ["marine system", "commercial system", "shipping system"],
     "The marine and commercial system records vessel calls, laytime, assays, settlements, contracts and the price index.",
     [("Profile", T(["Attribute", "Value"], [["Grain", "Vessel call; cargo assay; settlement; contract; price day"], ["Landing", "CSV extract"],
                                             ["Silver tables", "sc_vessel_call, sc_cargo_assay, sc_cargo_settlement, sc_sales_contract, sc_market_price_daily, sc_vessel_stem_forward"]]))],
     tables=[tf("wmi_supply_chain", "sc_vessel_call")], related=["Demurrage & Despatch", "Penalties & Premiums"], group="SHIP", q=["Where does shipping and settlement data come from?"])
page("Product Option Evaluation", "SC", "Scenario", "Comparison of what to do with Yelgan Creek ore over a quarter.", ["product options", "product option evaluation", "Yelgan options", "new product"],
     "Options are compared on measured grades for a quarter: keep the current WMF recipe, run a high-Yelgan WMF recipe, cap Yelgan in WMF and launch Westmarra Mid-Grade Fines (WMG), or add more Mt Tallis sweetener.",
     [("Measures", "Tonnes, silica, expected penalties, value per dmt and revenue by option and product in `mv_product_options`."),
      ("Caveat", "Volumes are indicative run-rates; WMG tonnes partly come from ore that would otherwise go to BBF.")],
     mv=[("mv_product_options", "quarter_revenue_usd"), ("mv_product_options", "expected_penalty_usd"), ("mv_product_options", "sio2_pct")],
     tables=[tf("wmi_supply_chain", "product_option_evaluation")], related=["Westmarra Mid-Grade Fines (WMG, proposed)", "Blend Optimiser", "Scenario & What-If Analysis"], group="SHIP",
     q=["Should we create a mid-grade product for Yelgan ore? Compare the value.", "Which option avoids silica penalties?"])


def by_title():
    return {p["title"]: p for p in PAGES}


if __name__ == "__main__":
    from collections import Counter
    print(len(PAGES), Counter(p["node"] for p in PAGES))
    titles = by_title()
    missing = {r for p in PAGES for r in p["related"] + (p["children"] or []) if r not in titles}
    print("unresolved refs:", missing)
    dup = [t for t, n in Counter(p["title"] for p in PAGES).items() if n > 1]
    print("duplicates:", dup)
