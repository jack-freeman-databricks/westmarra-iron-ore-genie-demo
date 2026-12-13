"""Westmarra Iron Genie Agents: one per value-chain function. Genie One routes across them.

Each agent: title, description, tables (incl. the bridge table to its upstream neighbour, so IDs returned by
one agent are queryable in the next), sql_functions (trusted assets), instructions (Page vocabulary +
hand-offs), example SQL (verified by build_agents.py) and sample questions.
"""
import sys as _s, pathlib as _p
_s.path.insert(0, str(_p.Path(__file__).resolve().parent.parent))
import config as _cfg  # noqa: E402
C = _cfg.CATALOG


def t(*names):
    return [f"{C}.{n}" for n in names]


COMMON = (
    "Westmarra Iron is an iron ore producer (synthetic demo company): four mine sites (Kurra Downs KUR, Mt Tallis TAL, "
    "Bindarra BIN, Yelgan Creek YEL), the 412 km single-track Westmarra Railway with Wanbirri Junction (crew changeover depot, "
    "km 205) and the Bindarra Spur, and Port Calder (car dumpers CD1/CD2, stockyard, berths B1/B2). Products: Westmarra Fines (WMF), "
    "Westmarra Lump (WML), Bindarra Blend Fines (BBF); Westmarra Mid-Grade Fines (WMG) is proposed. "
    "Rules: a Production Day runs 06:00 to 06:00 AWST and is labelled with its start date; shifts are Day 06:00-18:00 and Night 18:00-06:00. "
    "Tonnes are wet metric tonnes (wmt) unless a column says dry (dmt). Grades must be tonnage-weighted, never simple averages. "
    "Plan Compliance is measured against the Plan of Record (Rev A of the 24h Integrated Operations Plan): least(actual, planned) / planned. "
    "Prefer the certified metric views (query with MEASURE() and GROUP BY the fields) over raw tables for KPIs. "
    "Lineage keys run cargo_id <- port_stack_id <- train_trip_id <- tlo_event_id <- mine_stockpile_lot_id <- dig_block_id; when an answer "
    "needs another stage, return the IDs so the next agent can continue the trace. "
)

AGENTS = [
    dict(key="shipping", title="Westmarra · Shipping & Marketing", node="Mining/Supply Chain",
         description="Vessels, cargoes, customers and contracts at Port Calder: shipped tonnes, Laytime & Demurrage, cargo assays (load port vs discharge port), quality penalties under each Sales Contract, realised price and product options. For why stock was not at port, continue with Westmarra · Port & Blending.",
         tables=t("wmi_supply_chain.mv_shipping_performance", "wmi_supply_chain.mv_cargo_quality_value", "wmi_supply_chain.mv_product_options",
                  "wmi_supply_chain.sc_vessel_call", "wmi_supply_chain.sc_cargo_assay", "wmi_supply_chain.sc_cargo_settlement",
                  "wmi_supply_chain.sc_sales_contract", "wmi_supply_chain.sc_market_price_daily", "wmi_supply_chain.sc_vessel_stem_forward",
                  "wmi_supply_chain.product_option_evaluation", "wmi_supply_chain.sc_port_stack", "wmi_ref.dim_customer", "wmi_ref.dim_product"),
         functions=[],
         instructions=COMMON + (
             "This agent covers shipping and marketing. The load-port assay at Port Calder is final for pricing and penalties; the buyer's "
             "discharge-port assay is for information only. Penalties follow the customer's Sales Contract (threshold, USD per dmt per 1% above, "
             "reject limit); consequential losses are excluded by contract. Demurrage accrues when laytime used (from NOR + 6 h to completion of "
             "loading) exceeds laytime allowed (cargo / 100,000 t per day). A cargo's port_stack_id tells you which port stack it was reclaimed from: "
             "for the stack's Blend Recipe and source hubs use Westmarra · Port & Blending. For product strategy (for example a mid-grade product) "
             "use mv_product_options."),
         examples=[
             ("Which cargoes attracted quality penalties, and what were their load-port and discharge-port silica?",
              f"SELECT cargo_id, vessel_name, customer_name, product_code, port_stack_id, MEASURE(load_port_sio2_pct) AS load_port_sio2, MEASURE(discharge_port_sio2_pct) AS discharge_port_sio2, MEASURE(total_penalty_usd) AS penalty_usd FROM {C}.wmi_supply_chain.mv_cargo_quality_value WHERE is_penalised GROUP BY ALL ORDER BY penalty_usd DESC"),
             ("Demurrage by month and product",
              f"SELECT production_month, product_code, MEASURE(vessels) AS vessels, MEASURE(demurrage_usd) AS demurrage_usd, MEASURE(average_waiting_days) AS avg_waiting_days FROM {C}.wmi_supply_chain.mv_shipping_performance GROUP BY ALL ORDER BY production_month, product_code"),
             ("Shipped tonnes, penalties and realised price by customer",
              f"SELECT customer_name, MEASURE(shipped_dry_tonnes) AS dmt, MEASURE(total_penalty_usd) AS penalties, MEASURE(realised_price_usd_per_dmt) AS realised_price FROM {C}.wmi_supply_chain.mv_cargo_quality_value GROUP BY ALL ORDER BY dmt DESC"),
             ("What are the silica penalty terms in each customer's contract?",
              f"SELECT c.customer_code, d.customer_name, c.sio2_threshold_pct, c.sio2_penalty_usd_per_dmt_per_pct, c.sio2_reject_pct, c.assay_basis, c.consequential_loss FROM {C}.wmi_supply_chain.sc_sales_contract c JOIN {C}.wmi_ref.dim_customer d USING (customer_code) ORDER BY c.sio2_penalty_usd_per_dmt_per_pct DESC"),
             ("Vessels that waited longest at anchor",
              f"SELECT vessel_name, vessel_class, product_code, customer_code, nor_ts, berth_ts, waiting_days, demurrage_usd FROM {C}.wmi_supply_chain.sc_vessel_call WHERE waiting_days IS NOT NULL ORDER BY waiting_days DESC LIMIT 10"),
             ("Compare the product options for Yelgan Creek ore",
              f"SELECT option_name, product_code, MEASURE(quarter_wet_tonnes) AS tonnes, MEASURE(sio2_pct) AS sio2, MEASURE(expected_penalty_usd) AS penalty, MEASURE(quarter_revenue_usd) AS revenue FROM {C}.wmi_supply_chain.mv_product_options GROUP BY ALL ORDER BY option_name, product_code"),
             ("Upcoming vessels on the shipping stem",
              f"SELECT vessel_name, vessel_class, product_code, customer_code, cargo_t, eta_ts, laycan_start_date, laycan_end_date FROM {C}.wmi_supply_chain.sc_vessel_stem_forward ORDER BY eta_ts"),
         ],
         samples=["Which cargoes were penalised last month and why?", "How much demurrage did we pay by month?",
                  "What does each customer's contract say about silica?", "Should we launch a mid-grade product for Yelgan ore?",
                  "Which vessels are due in the next fortnight?"]),
    dict(key="port", title="Westmarra · Port & Blending", node="Mining/Supply Chain",
         description="Port Calder car dumpers, stockyard and blending: trains unloaded, Port Train Queue Time, Stockyard Days of Cover, port stacks and their Blend Recipes (planned vs actual source-hub shares, predicted vs measured grade) and the Blend Optimiser. For why trains did not arrive, continue with Westmarra · Rail Network.",
         tables=t("wmi_supply_chain.mv_port_unload", "wmi_supply_chain.mv_stockyard_cover", "wmi_supply_chain.mv_blend_quality",
                  "wmi_supply_chain.sc_port_unload", "wmi_supply_chain.sc_port_stockpile_daily", "wmi_supply_chain.sc_port_stack",
                  "wmi_supply_chain.sc_port_stack_build", "wmi_supply_chain.sc_port_blend_recipe", "wmi_supply_chain.sc_port_equipment_outage",
                  "wmi_supply_chain.blend_candidate_grid", "wmi_supply_chain.sc_vessel_call", "wmi_ref.dim_product"),
         functions=[f"{C}.wmi_supply_chain.fn_blend_options"],
         instructions=COMMON + (
             "This agent covers Port Calder. Each port stack is built for one vessel cargo to a Blend Recipe of source hubs; sc_port_stack_build "
             "lists every train (train_trip_id) and tonnes stacked onto each stack, so use it to see which trains and sites built a cargo, then "
             "hand train_trip_ids to Westmarra · Rail Network. predicted_* grades on sc_port_stack are block-model-basis predictions (the planning "
             "basis); actual_* are measured. Stockyard Days of Cover = stock on hand / average daily demand of the next 14 days of vessels; the "
             "minimum cover rule is 3 days. To propose a WMF blend, call fn_blend_options(max_sio2_pct, min_yelgan_pct, objective, grade_basis) with "
             "grade_basis = 'measured' unless the user asks for block-model basis. "
             "To explain a stack's or cargo's grade, compare its actual source-hub shares with the STANDARD recipe in dim_product.standard_recipe "
             "and with the approved recipe period in sc_port_blend_recipe, and attribute each element by contribution = share x measured grade of the "
             "trains from that source (use the example query for silica contribution); Yelgan Creek and Bindarra fines are the high-silica sources and "
             "Mt Tallis fines the low-silica sweetener."),
         examples=[
             ("Which trains and sites built port stack WMF-ST050?",
              f"SELECT b.port_stack_id, b.source_site_code, COUNT(DISTINCT b.train_trip_id) AS trains, ROUND(SUM(b.tonnes_wet)) AS tonnes FROM {C}.wmi_supply_chain.sc_port_stack_build b WHERE b.port_stack_id = 'WMF-ST050' GROUP BY ALL ORDER BY tonnes DESC"),
             ("Which sources contributed the silica in the stack for cargo CG-0084?",
              f"WITH st AS (SELECT port_stack_id FROM {C}.wmi_supply_chain.sc_vessel_call WHERE cargo_id = 'CG-0084'), b AS (SELECT b.source_site_code, b.tonnes_wet, t.sio2_pct FROM {C}.wmi_supply_chain.sc_port_stack_build b JOIN st USING (port_stack_id) JOIN {C}.wmi_processing.pr_train_loadout t USING (train_trip_id)) SELECT source_site_code, ROUND(SUM(tonnes_wet)) AS tonnes, ROUND(SUM(tonnes_wet) / SUM(SUM(tonnes_wet)) OVER () * 100, 1) AS share_pct, ROUND(SUM(sio2_pct * tonnes_wet) / SUM(tonnes_wet), 2) AS measured_sio2_pct, ROUND(SUM(sio2_pct * tonnes_wet) / SUM(SUM(tonnes_wet)) OVER (), 3) AS sio2_contribution_pct_pts FROM b GROUP BY source_site_code ORDER BY sio2_contribution_pct_pts DESC"),
             ("Planned vs actual Yelgan share and predicted vs actual silica for WMF stacks by week",
              f"SELECT production_week, MEASURE(stacks) AS stacks, MEASURE(recipe_yelgan_share) AS recipe_yel, MEASURE(actual_yelgan_share) AS actual_yel, MEASURE(predicted_sio2_pct) AS predicted_sio2, MEASURE(actual_sio2_pct) AS actual_sio2 FROM {C}.wmi_supply_chain.mv_blend_quality WHERE product_code = 'WMF' GROUP BY ALL ORDER BY production_week"),
             ("Stockyard days of cover by product and week",
              f"SELECT production_week, product_code, MEASURE(average_days_of_cover) AS avg_cover, MEASURE(minimum_days_of_cover) AS min_cover, MEASURE(days_below_minimum_cover) AS days_below_min FROM {C}.wmi_supply_chain.mv_stockyard_cover GROUP BY ALL ORDER BY production_week, product_code"),
             ("Port train queue time by dumper and week",
              f"SELECT production_week, dumper_id, MEASURE(trains_unloaded) AS trains, MEASURE(port_queue_time_h) AS avg_queue_h, MEASURE(port_unload_rate_tph) AS unload_tph FROM {C}.wmi_supply_chain.mv_port_unload GROUP BY ALL ORDER BY production_week, dumper_id"),
             ("Car dumper outages",
              f"SELECT asset_id, outage_type, start_ts, end_ts, duration_h, description FROM {C}.wmi_supply_chain.sc_port_equipment_outage ORDER BY start_ts"),
             ("Blend recipe history for WMF",
              f"SELECT recipe_id, effective_from, effective_to, kur_pct, tal_pct, bin_pct, yel_pct, reason, approved_by, grade_basis FROM {C}.wmi_supply_chain.sc_port_blend_recipe WHERE product_code = 'WMF' ORDER BY effective_from"),
             ("Give me the best WMF blends under 4.5% silica that keep at least 8% Yelgan, maximising tonnes",
              f"SELECT * FROM {C}.wmi_supply_chain.fn_blend_options(4.5, 8, 'tonnes', 'measured')"),
             ("How many WMF recipes pass spec on block-model grades but fail on measured grades?",
              f"SELECT COUNT(*) FILTER (WHERE meets_spec_on_model AND NOT meets_spec_on_measured) AS pass_on_paper_only, COUNT(*) FILTER (WHERE meets_spec_on_measured) AS pass_measured, COUNT(*) AS recipes FROM {C}.wmi_supply_chain.blend_candidate_grid"),
         ],
         samples=["Where did the silica in a cargo come from?", "What was the Yelgan share in WMF stacks by week?",
                  "Recommend a WMF blend under 4.5% silica that still uses Yelgan ore", "How long did trains queue at the car dumpers?",
                  "Which products were below 3 days of cover?"]),
    dict(key="rail", title="Westmarra · Rail Network", node="Mining/Supply Chain",
         description="The Westmarra Railway: Trains Railed, Railed Tonnes, Train Cycle Time, delays by Rail Delay Cause Code and location (including crew changeover at Wanbirri Junction), Track Possessions, rake availability, the Wanbirri crew roster and simulated Rail Schedule Scenarios for the next fortnight. For what happened at the mines, continue with Westmarra · Processing & Load-Out.",
         tables=t("wmi_supply_chain.mv_rail_performance", "wmi_supply_chain.mv_rail_delays", "wmi_supply_chain.mv_rail_scenarios",
                  "wmi_supply_chain.sc_train_trip", "wmi_supply_chain.sc_rail_delay_event", "wmi_supply_chain.sc_track_possession",
                  "wmi_supply_chain.sc_rail_section", "wmi_supply_chain.sc_rake", "wmi_supply_chain.sc_rake_availability_daily",
                  "wmi_supply_chain.sc_delay_cause", "wmi_ref.ref_crew_roster", "wmi_supply_chain.rail_schedule_scenario",
                  "wmi_supply_chain.rail_scenario_kpi_daily", "wmi_supply_chain.rail_schedule_scenario_slot",
                  "wmi_supply_chain.sc_maintenance_plan_forward", "wmi_processing.pr_train_loadout", "wmi_ref.ref_maintenance_work_order"),
         functions=[f"{C}.wmi_supply_chain.fn_rail_capacity_whatif"],
         instructions=COMMON + (
             "This agent covers rail. A train trip is one rake cycle: empty from Port Calder, load at a TLO, loaded back, dump at a car dumper. "
             "Sections S1 to S6 carry every train, so a possession there closes the whole railway; SP1/SP2 is the single-train Bindarra Spur. "
             "Every train changes crew at Wanbirri Junction in both directions; ref_crew_roster shows drivers rostered against 7 required per shift. "
             "Delay cause codes: CRW crew, CRX crossing, POS possession, SIG signal, LOC locomotive, TLO waiting at load-out, PRT waiting at port, "
             "SPR spur occupied, WX weather. sc_track_possession compares planned and actual possession hours. For trains vs plan, the Plan of Record "
             "train slots are in the Integrated Planning agent (mv_iop_plan_compliance). Rail Schedule Scenarios (mv_rail_scenarios) are simulated for "
             "the 14 days after the last actual day; compare on net benefit vs base, railed tonnes and demurrage. Use fn_rail_capacity_whatif for quick "
             "arithmetic. pr_train_loadout links train_trip_id to tlo_event_id for the hand-off to Processing."),
         examples=[
             ("Trains railed, railed tonnes and cycle time by week",
              f"SELECT production_week, MEASURE(trains_railed) AS trains, MEASURE(railed_tonnes) AS tonnes, MEASURE(train_cycle_time_h) AS cycle_h FROM {C}.wmi_supply_chain.mv_rail_performance GROUP BY ALL ORDER BY production_week"),
             ("Delay hours by cause and week",
              f"SELECT production_week, cause_name, MEASURE(delay_hours) AS hours FROM {C}.wmi_supply_chain.mv_rail_delays GROUP BY ALL ORDER BY production_week, hours DESC"),
             ("Crew delays at Wanbirri Junction by shift",
              f"SELECT shift, MEASURE(delay_events) AS events, MEASURE(delay_hours) AS hours FROM {C}.wmi_supply_chain.mv_rail_delays WHERE cause_code = 'CRW' GROUP BY ALL"),
             ("Wanbirri crew roster coverage by shift",
              f"SELECT shift, ROUND(AVG(drivers_rostered), 2) AS avg_drivers, ROUND(AVG(coverage_pct), 1) AS avg_coverage_pct, COUNT_IF(drivers_rostered < drivers_required) AS short_shifts FROM {C}.wmi_ref.ref_crew_roster WHERE roster_date <= (SELECT MAX(production_date) FROM {C}.wmi_supply_chain.sc_train_trip) GROUP BY shift"),
             ("Track possessions: planned vs actual hours",
              f"SELECT possession_id, section_id, possession_type, planned_start_ts, planned_hours, actual_hours, overrun_hours, reason FROM {C}.wmi_supply_chain.sc_track_possession ORDER BY actual_start_ts"),
             ("Rakes available by day",
              f"SELECT production_date, rakes_available, rakes_total FROM {C}.wmi_supply_chain.sc_rake_availability_daily ORDER BY production_date"),
             ("Compare the rail schedule scenarios for the next fortnight",
              f"SELECT scenario_name, MEASURE(trains_per_day) AS trains_per_day, MEASURE(railed_tonnes) AS railed_t, MEASURE(railed_tonnes_vs_base) AS vs_base_t, MEASURE(demurrage_usd) AS demurrage, MEASURE(net_benefit_vs_base_usd) AS net_benefit FROM {C}.wmi_supply_chain.mv_rail_scenarios GROUP BY ALL ORDER BY net_benefit DESC"),
             ("What rail capacity do we get with 6 rakes, a 24.5 h cycle and 7 night drivers?",
              f"SELECT * FROM {C}.wmi_supply_chain.fn_rail_capacity_whatif(6, 24.5, 0.5, 7)"),
             ("Train cycle time and delay per train by origin site",
              f"SELECT origin_site_name, MEASURE(trains_railed) AS trains, MEASURE(train_cycle_time_h) AS cycle_h, MEASURE(delay_hours_per_train) AS delay_per_train FROM {C}.wmi_supply_chain.mv_rail_performance GROUP BY ALL ORDER BY cycle_h DESC"),
         ],
         samples=["Why did rail miss plan last week?", "Where do crew delays happen and on which shift?",
                  "Which possessions overran?", "Propose a rail schedule for the next fortnight and compare options",
                  "What is our rail capacity with a leased 7th rake?"]),
    dict(key="processing", title="Westmarra · Processing & Load-Out", node="Mining/Processing",
         description="Crushing, screening and beneficiation plants and train load-outs: feed and product tonnes, Crusher Throughput, Plant Utilisation, downtime by Plant Downtime Category (Blocked, Starved, Breakdown, Planned maintenance), Ore Moisture, Mine Product Stockpiles, TLO Load Time and Load-Out Underload. For where the ore came from, continue with Westmarra · Mine Operations.",
         tables=t("wmi_processing.mv_plant_performance", "wmi_processing.mv_train_loadout", "wmi_processing.pr_plant", "wmi_processing.pr_plant_hourly",
                  "wmi_processing.pr_plant_downtime", "wmi_processing.pr_mine_stockpile_daily", "wmi_processing.pr_mine_stockpile_lot",
                  "wmi_processing.pr_lot_dig_block", "wmi_processing.pr_train_loadout", "wmi_processing.pr_tlo_lot", "wmi_ref.ref_weather_daily",
                  "wmi_ref.dim_site"),
         functions=[],
         instructions=COMMON + (
             "This agent covers processing and train load-out. Plant Downtime Categories: Blocked means the Mine Product Stockpile was full because rail "
             "was not lifting product (a rail constraint showing up at the plant); Starved means no ROM feed (a mining constraint); Breakdown and Planned "
             "maintenance are plant causes. Bindarra is a wet beneficiation plant (yield below 100%); the others are dry crush and screen. Load-Out "
             "Underload is a train loaded below 97% of the 28,300 t target; wet, sticky ore lengthens TLO Load Time. pr_tlo_lot links each tlo_event_id "
             "to the mine stockpile lots it drew from, and pr_lot_dig_block links lots to dig blocks for the hand-off to Mine Operations and Geology. "
             "Weather is in ref_weather_daily."),
         examples=[
             ("Product tonnes, throughput and utilisation by plant and week",
              f"SELECT production_week, plant_name, MEASURE(product_tonnes) AS product_t, MEASURE(crusher_throughput_tph) AS tph, MEASURE(plant_utilisation) AS utilisation FROM {C}.wmi_processing.mv_plant_performance GROUP BY ALL ORDER BY production_week, plant_name"),
             ("Blocked, starved and breakdown hours by site and week",
              f"SELECT production_week, site_name, MEASURE(blocked_hours) AS blocked_h, MEASURE(starved_hours) AS starved_h, MEASURE(breakdown_hours) AS breakdown_h FROM {C}.wmi_processing.mv_plant_performance GROUP BY ALL ORDER BY production_week, site_name"),
             ("Ore moisture and crusher throughput by day at Kurra Downs",
              f"SELECT production_date, MEASURE(moisture_pct) AS moisture, MEASURE(crusher_throughput_tph) AS tph, MEASURE(product_tonnes) AS product_t FROM {C}.wmi_processing.mv_plant_performance WHERE site_code = 'KUR' GROUP BY ALL ORDER BY production_date"),
             ("Load-out underload rate and load time by site and week",
              f"SELECT production_week, site_name, MEASURE(trains_loaded) AS trains, MEASURE(underload_rate) AS underload_rate, MEASURE(tlo_load_hours) AS load_h FROM {C}.wmi_processing.mv_train_loadout GROUP BY ALL ORDER BY production_week, site_name"),
             ("Mine product stockpile fill by site and day",
              f"SELECT production_date, site_code, product_type, closing_t, capacity_t, fill_pct FROM {C}.wmi_processing.pr_mine_stockpile_daily ORDER BY production_date, site_code, product_type"),
             ("Which mine stockpile lots and dig blocks fed train load-out events from Yelgan Creek last month?",
              f"SELECT tl.tlo_event_id, tl.mine_stockpile_lot_id, ld.dig_block_id, ROUND(SUM(ld.tonnes)) AS lot_tonnes_from_block FROM {C}.wmi_processing.pr_tlo_lot tl JOIN {C}.wmi_processing.pr_train_loadout t USING (tlo_event_id) JOIN {C}.wmi_processing.pr_lot_dig_block ld USING (mine_stockpile_lot_id) WHERE t.site_code = 'YEL' AND t.production_date >= add_months((SELECT MAX(production_date) FROM {C}.wmi_processing.pr_train_loadout), -1) GROUP BY ALL ORDER BY tl.tlo_event_id LIMIT 50"),
             ("Rainfall by site and day",
              f"SELECT weather_date, site_code, rainfall_mm, max_temp_c, severe_weather_warning FROM {C}.wmi_ref.ref_weather_daily WHERE rainfall_mm > 0 AND NOT is_forecast ORDER BY weather_date, site_code"),
         ],
         samples=["Which plants were blocked or starved, and when?", "How did ore moisture affect crusher throughput?",
                  "What was the load-out underload rate by site?", "Which dig blocks fed the Yelgan Creek trains?",
                  "How full were the mine product stockpiles?"]),
    dict(key="mine", title="Westmarra · Mine Operations", node="Mining/Mining Operations",
         description="Pits, dig blocks and the mining fleet: planned vs actual ROM Tonnes, Waste Tonnes, Strip Ratio, Mine Plan Compliance, equipment delays, Physical Availability and Use of Availability, ROM pads. For grade and block-model questions, continue with Westmarra · Geology & Grade Reconciliation.",
         tables=t("wmi_mining.mv_mine_production", "wmi_mining.mv_fleet_delays", "wmi_mining.mo_pit", "wmi_mining.mo_dig_block",
                  "wmi_mining.mo_fleet_equipment", "wmi_mining.mo_shift_production", "wmi_mining.mo_equipment_delay", "wmi_mining.mo_rom_pad_daily",
                  "wmi_geology.geo_dig_block_grade", "wmi_ref.ref_weather_daily", "wmi_ref.dim_site"),
         functions=[],
         instructions=COMMON + (
             "This agent covers mining operations. Shift plans come from the Fleet Management System and match the mine section of the 24h plan. "
             "ROM Tonnes are run-of-mine ore; Strip Ratio = waste / ROM. Dig blocks (dig_block_id) are the mining units; geo_dig_block_grade gives their "
             "block-model and grade-control grades for the hand-off to Geology. Physical Availability and Use of Availability come from the fleet."),
         examples=[
             ("ROM tonnes vs plan and mine plan compliance by site and week",
              f"SELECT production_week, site_name, MEASURE(planned_rom_tonnes) AS planned, MEASURE(rom_tonnes) AS actual, MEASURE(mine_plan_compliance) AS compliance FROM {C}.wmi_mining.mv_mine_production GROUP BY ALL ORDER BY production_week, site_name"),
             ("Strip ratio and total material moved by pit",
              f"SELECT pit_name, MEASURE(rom_tonnes) AS rom_t, MEASURE(waste_tonnes) AS waste_t, MEASURE(strip_ratio) AS strip_ratio FROM {C}.wmi_mining.mv_mine_production GROUP BY ALL ORDER BY strip_ratio DESC"),
             ("Mining delay hours by delay code",
              f"SELECT delay_code, MEASURE(delay_events) AS events, MEASURE(delay_hours) AS hours FROM {C}.wmi_mining.mv_fleet_delays GROUP BY ALL ORDER BY hours DESC"),
             ("Day vs night shift production by site",
              f"SELECT site_name, shift, MEASURE(rom_tonnes) AS rom_t, MEASURE(mine_plan_compliance) AS compliance FROM {C}.wmi_mining.mv_mine_production GROUP BY ALL ORDER BY site_name, shift"),
             ("Dig blocks mined at Yelgan Creek with block-model vs grade-control silica",
              f"SELECT d.dig_block_id, d.bench_rl, d.mining_start_ts, d.mining_end_ts, g.model_sio2_pct, g.gc_sio2_pct FROM {C}.wmi_mining.mo_dig_block d JOIN {C}.wmi_geology.geo_dig_block_grade g USING (dig_block_id) WHERE d.site_code = 'YEL' ORDER BY d.mining_start_ts"),
             ("ROM pad stock by site and day",
              f"SELECT production_date, site_code, closing_t, capacity_t FROM {C}.wmi_mining.mo_rom_pad_daily ORDER BY production_date, site_code"),
         ],
         samples=["How did mining go against plan by site?", "What is the strip ratio by pit?",
                  "Which equipment delays cost the most hours?", "Which dig blocks are being mined at Yelgan Creek?",
                  "How full are the ROM pads?"]),
    dict(key="geology", title="Westmarra · Geology & Grade Reconciliation", node="Mining/Geology",
         description="Orebodies, ore types, the block model, grade control and Grade Reconciliation: block-model vs grade-control vs plant-feed grades with F1, F2 and F3 factors by site, month and element (Fe, SiO2, Al2O3, P, LOI).",
         tables=t("wmi_geology.mv_grade_reconciliation", "wmi_geology.geo_orebody", "wmi_geology.geo_ore_type", "wmi_geology.geo_block_model_bench",
                  "wmi_geology.geo_dig_block_grade", "wmi_geology.geo_grade_control_sample", "wmi_geology.geo_reconciliation_monthly",
                  "wmi_mining.mo_dig_block", "wmi_ref.dim_site"),
         functions=[],
         instructions=COMMON + (
             "This agent covers geology. F1 Factor = grade control / block model; F2 = plant feed / grade control; F3 = F1 x F2 = plant feed / block model. "
             "An F1 above 1 for a deleterious element (SiO2, Al2O3, P) means the block model under-calls it, so anything planned on block-model grades "
             "(mine plans, blend predictions at the port) will be optimistic for that element. Always filter or group mv_grade_reconciliation by element. "
             "Grades are tonnage-weighted. Block model grades are the planning basis; grade control comes from blast-hole sampling."),
         examples=[
             ("F1, F2 and F3 for silica by site",
              f"SELECT site_name, MEASURE(block_model_grade) AS model_sio2, MEASURE(grade_control_grade) AS gc_sio2, MEASURE(f1_factor) AS f1, MEASURE(f2_factor) AS f2, MEASURE(f3_factor) AS f3 FROM {C}.wmi_geology.mv_grade_reconciliation WHERE element = 'SiO2' GROUP BY ALL ORDER BY f1 DESC"),
             ("F1 factor by site and element",
              f"SELECT site_name, element, MEASURE(f1_factor) AS f1 FROM {C}.wmi_geology.mv_grade_reconciliation GROUP BY ALL ORDER BY site_name, element"),
             ("Monthly silica reconciliation at Yelgan Creek",
              f"SELECT month, MEASURE(block_model_grade) AS model, MEASURE(grade_control_grade) AS gc, MEASURE(plant_feed_grade) AS plant, MEASURE(f1_factor) AS f1 FROM {C}.wmi_geology.mv_grade_reconciliation WHERE element = 'SiO2' AND site_code = 'YEL' GROUP BY ALL ORDER BY month"),
             ("Orebodies with resource, reserve and block-model grades",
              f"SELECT orebody_name, site_code, ore_type_code, mineral_resource_mt, ore_reserve_mt, model_fe_pct, model_sio2_pct, model_al2o3_pct, model_p_pct FROM {C}.wmi_geology.geo_orebody ORDER BY site_code"),
             ("Dig blocks with the biggest silica difference between grade control and block model",
              f"SELECT dig_block_id, site_code, ore_type_code, model_sio2_pct, gc_sio2_pct, ROUND(gc_sio2_pct - model_sio2_pct, 2) AS diff FROM {C}.wmi_geology.geo_dig_block_grade ORDER BY diff DESC LIMIT 15"),
         ],
         samples=["Is the block model under-calling silica anywhere?", "What are the F1, F2 and F3 factors by site?",
                  "How does Yelgan Creek reconcile month by month?", "Which dig blocks were most different from the block model?",
                  "What are our ore types?"]),
    dict(key="planning", title="Westmarra · Integrated Planning (24h IOP)", node="Mining",
         description="The 24h Integrated Operations Plans (IOP): every plan PDF (Rev A Plan of Record and mid-day Rev B/C re-issues) with the planners' risk and constraint notes, plus weekly Supply Chain Coordination minutes and incident reports; extracted plan tables and Plan Compliance / Plan Bias against actuals for every stage. Use Agent mode to search the plan documents.",
         tables=t("wmi_planning.mv_iop_plan_compliance", "wmi_planning.mv_iop_risk_notes", "wmi_planning.gold_plan_vs_actual_daily",
                  "wmi_planning.plan_iop_header", "wmi_planning.plan_iop_mine", "wmi_planning.plan_iop_plant", "wmi_planning.plan_iop_rail_slot",
                  "wmi_planning.plan_iop_constraint", "wmi_planning.plan_iop_dumper", "wmi_planning.plan_iop_stockyard", "wmi_planning.plan_iop_stack",
                  "wmi_planning.plan_iop_vessel", "wmi_planning.plan_iop_risk_note", "wmi_planning.plan_iop_document", "wmi_ref.dim_calendar"),
         functions=[],
         volumes=[f"{C}.wmi_planning.iop_documents"],
         instructions=COMMON + (
             "This agent covers short-term planning. Each Production Day has a 24h Integrated Operations Plan issued at 05:00 (Rev A, the Plan of Record); "
             "mid-day re-issues (Rev B, Rev C) follow disruptions and record why. The plan PDFs are in the iop_documents volume (iop/YYYY-MM/IOP-YYYYMMDD-RevX.pdf) "
             "with weekly coordination minutes and incident reports under meetings/. When asked what a plan said, assumed or warned about, read the PDF and "
             "cite it; for counts and trends use the extracted tables. plan_iop_risk_note holds every risk note verbatim with a category (Crew, Track, "
             "Equipment, Port, Stockpile, Shipping, Weather, Quality, Revision). Plan Compliance = least(actual, planned) / planned per plan line; Plan Bias "
             "(Plan Optimism) = (planned - actual) / planned, positive when the plan over-promised. Always filter mv_iop_plan_compliance by metric because "
             "units differ. For detail on a stage, hand off to that stage's agent."),
         examples=[
             ("Plan compliance and plan bias by stage and metric",
              f"SELECT stage, metric, MEASURE(planned_value) AS planned, MEASURE(actual_value) AS actual, MEASURE(plan_compliance) AS compliance, MEASURE(plan_bias) AS bias FROM {C}.wmi_planning.mv_iop_plan_compliance GROUP BY ALL ORDER BY stage, metric"),
             ("Trains planned vs loaded by week",
              f"SELECT production_week, MEASURE(planned_value) AS planned_trains, MEASURE(actual_value) AS actual_trains, MEASURE(plan_compliance) AS compliance FROM {C}.wmi_planning.mv_iop_plan_compliance WHERE metric = 'Trains loaded' GROUP BY ALL ORDER BY production_week"),
             ("Which risk categories do planners raise most often?",
              f"SELECT category, MEASURE(risk_notes) AS notes, MEASURE(days_with_note) AS days FROM {C}.wmi_planning.mv_iop_risk_notes GROUP BY ALL ORDER BY notes DESC"),
             ("Risk notes in the plan for a given day",
              f"SELECT plan_id, note_seq, category, severity, note FROM {C}.wmi_planning.plan_iop_risk_note WHERE production_date = (SELECT MAX(production_date) FROM {C}.wmi_planning.plan_iop_header) ORDER BY plan_id, note_seq"),
             ("Mid-day plan revisions and why they were issued",
              f"SELECT plan_id, production_date, revision, issued_ts, revision_reason FROM {C}.wmi_planning.plan_iop_header WHERE revision <> 'A' ORDER BY issued_ts"),
             ("Train slots in the plan of record for a day",
              f"SELECT r.train_no, r.rake_id, r.origin_site_code, r.product_type, r.planned_load_start_ts, r.planned_port_arrive_ts FROM {C}.wmi_planning.plan_iop_rail_slot r JOIN {C}.wmi_planning.plan_iop_header h USING (plan_id) WHERE h.is_plan_of_record AND h.production_date = (SELECT MAX(production_date) FROM {C}.wmi_planning.plan_iop_header) ORDER BY r.planned_load_start_ts"),
             ("Quality risk notes with blend recipes and predicted silica",
              f"SELECT n.plan_id, n.note FROM {C}.wmi_planning.plan_iop_risk_note n WHERE n.category = 'Quality' ORDER BY n.plan_id"),
             ("Crew notes by week",
              f"SELECT production_week, MEASURE(risk_notes) AS crew_notes FROM {C}.wmi_planning.mv_iop_risk_notes WHERE category = 'Crew' GROUP BY ALL ORDER BY production_week"),
         ],
         samples=["What did the plans say about quality risk in the blend?", "How often do our plans over-promise rail?",
                  "What reasons do planners give most often for missing the rail plan?", "Why was a mid-day plan revision issued?",
                  "Summarise what the weekly coordination meetings decided"]),
]
