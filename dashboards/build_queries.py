"""Saved DBSQL queries for the Westmarra Iron demo (Queries API), each executed once to verify.

Idempotent by display name inside Q_DIR. Updates output/registry_dashboards.json (queries part).
Usage: python dashboards/build_queries.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402

Q_DIR = f"{C.USER_DIR}/queries"
REG = ROOT / "output" / "registry_dashboards.json"
c = C.CATALOG
VC, PC, RN = f"{c}.wmi_value_chain.mv_value_chain_daily", f"{c}.wmi_planning.mv_iop_plan_compliance", f"{c}.wmi_planning.mv_iop_risk_notes"
GR, MP, FD = f"{c}.wmi_geology.mv_grade_reconciliation", f"{c}.wmi_mining.mv_mine_production", f"{c}.wmi_mining.mv_fleet_delays"
PP, TL = f"{c}.wmi_processing.mv_plant_performance", f"{c}.wmi_processing.mv_train_loadout"
SC_ = f"{c}.wmi_supply_chain"
RP, RD, RS = f"{SC_}.mv_rail_performance", f"{SC_}.mv_rail_delays", f"{SC_}.mv_rail_scenarios"
PU, SY, BQ, SP, CQ, PO = (f"{SC_}.mv_port_unload", f"{SC_}.mv_stockyard_cover", f"{SC_}.mv_blend_quality", f"{SC_}.mv_shipping_performance",
                          f"{SC_}.mv_cargo_quality_value", f"{SC_}.mv_product_options")

QUERIES = [
    # (title, description, sql)
    ("Plan Compliance by stage and week", "Value chain Plan Compliance against the 24h Plan of Record, by stage and week.",
     f"SELECT production_week, stage, MEASURE(planned_tonnes) AS planned_t, MEASURE(actual_tonnes) AS actual_t, MEASURE(plan_compliance) AS plan_compliance\nFROM {VC}\nGROUP BY production_week, stage\nORDER BY production_week, stage"),
    ("Supply Chain Bottleneck days by stage and week", "Production Days each stage was the Binding Constraint, and the tonnes it cost.",
     f"SELECT production_week, stage, MEASURE(binding_constraint_days) AS bottleneck_days, MEASURE(lost_tonnes) AS lost_t\nFROM {VC}\nGROUP BY production_week, stage\nORDER BY production_week, lost_t DESC"),
    ("Lost tonnes by stage and month", "Throughput lost attributed to each value chain stage.",
     f"SELECT production_month, stage, MEASURE(lost_tonnes) AS lost_t\nFROM {VC}\nGROUP BY ALL\nORDER BY production_month, lost_t DESC"),
    ("Capacity vs Throughput by stage", "Planned, actual and capacity tonnes and utilisation by value chain stage.",
     f"SELECT stage, MEASURE(planned_tonnes) AS planned_t, MEASURE(actual_tonnes) AS actual_t, MEASURE(capacity_tonnes) AS capacity_t, MEASURE(utilisation) AS utilisation\nFROM {VC}\nGROUP BY stage ORDER BY stage"),
    ("Inventory Buffer build and draw by week", "Net change in ROM pads, mine product stockpiles and port stockyard by week.",
     f"SELECT production_week, buffer_name, MEASURE(buffer_change_tonnes) AS change_t, MEASURE(average_buffer_tonnes) AS avg_t\nFROM {VC}\nWHERE buffer_name IS NOT NULL\nGROUP BY ALL ORDER BY production_week, buffer_name"),
    ("Train Plan Compliance and Plan Bias by site and week", "Trains loaded against the 24h Plan of Record by site.",
     f"SELECT production_week, site_name, MEASURE(planned_value) AS planned_trains, MEASURE(actual_value) AS actual_trains,\n       MEASURE(plan_compliance) AS plan_compliance, MEASURE(plan_bias) AS plan_bias\nFROM {PC}\nWHERE metric = 'Trains loaded'\nGROUP BY ALL ORDER BY production_week, site_name"),
    ("Plan Attainment by stage and metric", "Plan Compliance, Plan Attainment and Plan Bias by stage and planned metric.",
     f"SELECT stage, metric, MEASURE(plan_compliance) AS plan_compliance, MEASURE(plan_attainment) AS plan_attainment, MEASURE(plan_bias) AS plan_bias\nFROM {PC}\nGROUP BY ALL ORDER BY stage, metric"),
    ("Planner risk notes by category and month", "Risk and constraint notes written in the 24h plans.",
     f"SELECT production_month, category, severity, MEASURE(risk_notes) AS notes, MEASURE(days_with_note) AS days\nFROM {RN}\nGROUP BY ALL ORDER BY production_month, notes DESC"),
    ("24h plan crew risk notes", "Planner notes about crew rostering at Wanbirri Junction (text from the plan PDFs).",
     f"SELECT production_date, plan_id, severity, note\nFROM {c}.wmi_planning.plan_iop_risk_note\nWHERE category = 'Crew'\nORDER BY production_date DESC LIMIT 200"),
    ("F1 Factor by site and element", "Grade Reconciliation: grade control vs block model by site and element.",
     f"SELECT site_name, element, MEASURE(block_model_grade) AS model_grade, MEASURE(grade_control_grade) AS gc_grade, MEASURE(f1_factor) AS f1\nFROM {GR}\nGROUP BY ALL ORDER BY site_name, element"),
    ("Block model vs grade control silica by site and month", "SiO2 % on block model and grade control basis.",
     f"SELECT month, site_name, MEASURE(block_model_grade) AS model_sio2, MEASURE(grade_control_grade) AS gc_sio2, MEASURE(f1_factor) AS f1\nFROM {GR}\nWHERE element = 'SiO2'\nGROUP BY ALL ORDER BY month, site_name"),
    ("F3 Factor for silica by site", "F1, F2 and F3 Factors for SiO2 by site.",
     f"SELECT site_name, MEASURE(f1_factor) AS f1, MEASURE(f2_factor) AS f2, MEASURE(f3_factor) AS f3\nFROM {GR}\nWHERE element = 'SiO2'\nGROUP BY site_name ORDER BY f3 DESC"),
    ("Mine Plan Compliance by pit and week", "ROM Tonnes planned vs actual by pit.",
     f"SELECT production_week, pit_name, MEASURE(planned_rom_tonnes) AS planned_t, MEASURE(rom_tonnes) AS actual_t, MEASURE(mine_plan_compliance) AS compliance\nFROM {MP}\nGROUP BY ALL ORDER BY production_week, pit_name"),
    ("Strip Ratio and Total Material Moved by site", "Waste to ore ratio and material movement.",
     f"SELECT site_name, MEASURE(rom_tonnes) AS rom_t, MEASURE(waste_tonnes) AS waste_t, MEASURE(total_material_moved) AS tmm, MEASURE(strip_ratio) AS strip_ratio\nFROM {MP}\nGROUP BY site_name ORDER BY tmm DESC"),
    ("Physical Availability and Use of Availability by site", "Mining fleet availability metrics.",
     f"SELECT site_name, shift, MEASURE(physical_availability) AS pa, MEASURE(use_of_availability) AS uoa, MEASURE(delay_hours) AS delay_h\nFROM {MP}\nGROUP BY ALL ORDER BY site_name, shift"),
    ("Mining delay hours by Equipment Delay Code", "Equipment delay events and hours by code and site.",
     f"SELECT site_name, delay_code, MEASURE(delay_events) AS events, MEASURE(delay_hours) AS hours\nFROM {FD}\nGROUP BY ALL ORDER BY hours DESC"),
    ("Plant Downtime Categories by plant", "Blocked, Starved, Breakdown and Planned maintenance hours by plant.",
     f"SELECT plant_name, MEASURE(blocked_hours) AS blocked_h, MEASURE(starved_hours) AS starved_h, MEASURE(breakdown_hours) AS breakdown_h, MEASURE(planned_maintenance_hours) AS pm_h\nFROM {PP}\nGROUP BY plant_name ORDER BY blocked_h DESC"),
    ("Crusher Throughput and Plant Utilisation by plant and week", "Feed rate per run hour and utilisation.",
     f"SELECT production_week, plant_name, MEASURE(crusher_throughput_tph) AS tph, MEASURE(plant_utilisation) AS utilisation, MEASURE(product_tonnes) AS product_t\nFROM {PP}\nGROUP BY ALL ORDER BY production_week, plant_name"),
    ("Ore Moisture by site and week", "Feed-weighted ore moisture (sticky ore indicator).",
     f"SELECT production_week, site_name, MEASURE(moisture_pct) AS moisture_pct\nFROM {PP}\nGROUP BY ALL ORDER BY production_week, site_name"),
    ("Lump and Fines Split and Plant Yield by plant", "Lump share of product and mass yield (Beneficiation Yield at Bindarra).",
     f"SELECT plant_name, MEASURE(lump_fraction) AS lump_fraction, MEASURE(beneficiation_yield) AS plant_yield, MEASURE(feed_tonnes) AS feed_t\nFROM {PP}\nGROUP BY plant_name"),
    ("Load-Out Underload and TLO Load Time by site", "Train Load-Out performance by site.",
     f"SELECT site_name, MEASURE(trains_loaded) AS trains, MEASURE(average_payload) AS avg_payload_t, MEASURE(underload_rate) AS underload_rate,\n       MEASURE(tlo_load_hours) AS load_h, MEASURE(tlo_wait_hours) AS wait_h\nFROM {TL}\nGROUP BY site_name ORDER BY site_name"),
    ("Train silica at load-out by site and week", "Tonnage-weighted SiO2 of trains loaded at each TLO.",
     f"SELECT production_week, site_name, MEASURE(train_sio2_pct) AS sio2_pct, MEASURE(loaded_wet_tonnes) AS tonnes\nFROM {TL}\nGROUP BY ALL ORDER BY production_week, site_name"),
    ("Train Cycle Time by origin site", "Average cycle hours from port dispatch to dump complete.",
     f"SELECT origin_site_name, MEASURE(trains_railed) AS trains, MEASURE(train_cycle_time_h) AS cycle_h, MEASURE(delay_hours_per_train) AS delay_h_per_train\nFROM {RP}\nGROUP BY origin_site_name ORDER BY cycle_h DESC"),
    ("Trains Railed and Railed Tonnes by week", "Weekly rail throughput.",
     f"SELECT production_week, MEASURE(trains_railed) AS trains, MEASURE(railed_tonnes) AS railed_t, MEASURE(train_cycle_time_h) AS cycle_h\nFROM {RP}\nGROUP BY production_week ORDER BY production_week"),
    ("Rail delay hours by cause and month", "Delay hours by Rail Delay Cause Code.",
     f"SELECT production_month, MEASURE(crew_delay_hours) AS crew_h, MEASURE(crossing_delay_hours) AS crossing_h, MEASURE(possession_delay_hours) AS possession_h,\n       MEASURE(port_queue_hours) AS port_queue_h, MEASURE(tlo_queue_hours) AS tlo_queue_h, MEASURE(signal_delay_hours) AS signal_h\nFROM {RP}\nGROUP BY production_month ORDER BY production_month"),
    ("Crew delay hours at Wanbirri by shift", "Crew changeover delays at Wanbirri Junction, day vs night shift.",
     f"SELECT production_week, shift, MEASURE(delay_events) AS events, MEASURE(delay_hours) AS hours\nFROM {RD}\nWHERE cause_code = 'CRW' AND location = 'Wanbirri Junction'\nGROUP BY ALL ORDER BY production_week, shift"),
    ("Possession delay hours by section", "Train hours held by Track Possessions, by section.",
     f"SELECT section_id, MEASURE(delay_events) AS events, MEASURE(delay_hours) AS hours\nFROM {RD}\nWHERE cause_code = 'POS'\nGROUP BY section_id ORDER BY hours DESC"),
    ("Rail schedule scenarios net benefit vs base", "Simulated Rail Schedule Scenarios for the next 14 days compared with the Base Schedule.",
     f"SELECT scenario_name, MEASURE(trains_per_day) AS trains_per_day, MEASURE(railed_tonnes) AS railed_t, MEASURE(railed_tonnes_vs_base) AS extra_t,\n       MEASURE(demurrage_vs_base_usd) AS demurrage_delta_usd, MEASURE(scenario_fixed_cost_usd) AS fixed_cost_usd, MEASURE(net_benefit_vs_base_usd) AS net_benefit_usd\nFROM {RS}\nGROUP BY scenario_name ORDER BY net_benefit_usd DESC"),
    ("Rail Capacity What-If: leased rake and full night crew (fn_rail_capacity_whatif)", "Capacity arithmetic with 7 rakes and 7 night drivers vs today.",
     f"SELECT 'Today (6 rakes, 5 night drivers)' AS case_name, * FROM {SC_}.fn_rail_capacity_whatif(6, 24.5, 0.5, 5)\nUNION ALL\nSELECT 'Full night crew (6 rakes, 7 drivers)', * FROM {SC_}.fn_rail_capacity_whatif(6, 24.5, 0.5, 7)\nUNION ALL\nSELECT 'Leased rake + full crew (7 rakes)', * FROM {SC_}.fn_rail_capacity_whatif(7, 24.5, 0.5, 7)"),
    ("Port Train Queue Time by dumper and week", "Car dumper queue and unload rate.",
     f"SELECT production_week, dumper_id, MEASURE(trains_unloaded) AS trains, MEASURE(port_queue_time_h) AS queue_h, MEASURE(port_unload_rate_tph) AS unload_tph\nFROM {PU}\nGROUP BY ALL ORDER BY production_week, dumper_id"),
    ("Stockyard Days of Cover by product and week", "Average and minimum cover, and days below the 3-day minimum.",
     f"SELECT production_week, product_code, MEASURE(average_days_of_cover) AS avg_cover, MEASURE(minimum_days_of_cover) AS min_cover, MEASURE(days_below_minimum_cover) AS days_below_min\nFROM {SY}\nGROUP BY ALL ORDER BY production_week, product_code"),
    ("WMF stacks: predicted vs measured silica", "Blend Recipe stacks with block-model predicted and measured SiO2.",
     f"SELECT port_stack_id, vessel_call_id, MEASURE(recipe_yelgan_share) AS recipe_yel, MEASURE(actual_yelgan_share) AS actual_yel,\n       MEASURE(predicted_sio2_pct) AS predicted_sio2, MEASURE(actual_sio2_pct) AS actual_sio2, MEASURE(sio2_prediction_error) AS error_pct_pts\nFROM {BQ}\nWHERE product_code = 'WMF'\nGROUP BY ALL ORDER BY actual_sio2 DESC LIMIT 25"),
    ("Yelgan share of WMF stacks by completion week", "Planned and actual Yelgan Creek share of WMF stacks.",
     f"SELECT production_week, MEASURE(recipe_yelgan_share) AS recipe_yel, MEASURE(actual_yelgan_share) AS actual_yel, MEASURE(actual_sio2_pct) AS sio2\nFROM {BQ}\nWHERE product_code = 'WMF'\nGROUP BY production_week ORDER BY production_week"),
    ("Laytime and Demurrage by customer and month", "Demurrage, despatch and vessel waiting by customer.",
     f"SELECT production_month, customer_name, MEASURE(vessels) AS vessels, MEASURE(demurrage_usd) AS demurrage_usd, MEASURE(despatch_usd) AS despatch_usd, MEASURE(average_waiting_days) AS wait_days\nFROM {SP}\nGROUP BY ALL ORDER BY production_month, demurrage_usd DESC"),
    ("Vessel Queue and laycan deferrals by product", "Waiting days and laycan deferrals by product and vessel class.",
     f"SELECT product_code, vessel_class, MEASURE(vessels) AS vessels, MEASURE(average_waiting_days) AS wait_days, MEASURE(laycan_deferral_days) AS deferral_days, MEASURE(vessels_on_demurrage) AS on_demurrage\nFROM {SP}\nGROUP BY ALL ORDER BY product_code"),
    ("Cargo silica vs contract threshold by customer", "Load-port and discharge-port silica and penalties by customer and cargo.",
     f"SELECT customer_name, cargo_id, vessel_name, MEASURE(load_port_sio2_pct) AS load_port_sio2, MEASURE(discharge_port_sio2_pct) AS discharge_port_sio2,\n       MEASURE(sio2_excess_pct_pts) AS above_threshold, MEASURE(total_penalty_usd) AS penalty_usd\nFROM {CQ}\nWHERE product_code = 'WMF'\nGROUP BY ALL ORDER BY load_port_sio2 DESC LIMIT 25"),
    ("Realised Price and penalties by product", "Revenue, penalties and Realised Price by product.",
     f"SELECT product_code, MEASURE(cargoes) AS cargoes, MEASURE(shipped_dry_tonnes) AS dmt, MEASURE(realised_price_usd_per_dmt) AS realised_price,\n       MEASURE(index_price_usd_per_dmt) AS index_price, MEASURE(total_penalty_usd) AS penalties_usd\nFROM {CQ}\nGROUP BY product_code"),
    ("WMF blend options under 4.5% silica (fn_blend_options)", "Blend Optimiser: top WMF recipes keeping at least 8% Yelgan, on measured grades.",
     f"SELECT * FROM {SC_}.fn_blend_options(4.5, 8, 'tonnes', 'measured')"),
    ("Product Option Evaluation for Yelgan Creek ore", "Quarterly comparison of options for Yelgan Creek ore.",
     f"SELECT option_name, product_code, MEASURE(quarter_wet_tonnes) AS tonnes, MEASURE(sio2_pct) AS sio2, MEASURE(expected_penalty_usd) AS penalty_usd, MEASURE(quarter_revenue_usd) AS revenue_usd\nFROM {PO}\nGROUP BY ALL ORDER BY option_name, product_code"),
]


def existing():
    """Saved queries already in Q_DIR, by display name (workspace list does not return query objects)."""
    out, tok = {}, None
    while True:
        r = C.api("get", "/api/2.0/sql/queries?page_size=100" + (f"&page_token={tok}" if tok else ""))
        for q in r.get("results", []):
            if (q.get("parent_path") or "").endswith(Q_DIR) or q.get("parent_path") is None and q.get("owner_user_name") == C.USER:
                out.setdefault(q["display_name"], q["id"])
        tok = r.get("next_page_token")
        if not tok:
            return out


def main():
    C.cli("workspace", "mkdirs", Q_DIR, check=False)
    have = existing()
    reg = json.loads(REG.read_text()) if REG.exists() else {"dashboards": {}, "queries": {}}
    ok = 0
    for title, desc, sql in QUERIES:
        r = C.sql(sql, check=False)
        if "error" in r or not r["rows"]:
            print(f"  FAIL {title}: {r.get('error', 'no rows')[:200]}")
            continue
        body = {"display_name": title, "description": desc, "warehouse_id": C.WAREHOUSE_ID, "query_text": sql}
        if title in have and have[title]:
            qid = have[title]
            C.api("patch", f"/api/2.0/sql/queries/{qid}", {"query": body, "update_mask": "display_name,description,warehouse_id,query_text"})
        else:
            qid = C.api("post", "/api/2.0/sql/queries", {"query": {**body, "parent_path": Q_DIR}})["id"]
        reg["queries"][title] = qid
        ok += 1
        print(f"  OK {title}  ({len(r['rows'])} rows)")
    REG.write_text(json.dumps(reg, indent=1))
    print(f"{ok}/{len(QUERIES)} queries saved")


if __name__ == "__main__":
    main()
