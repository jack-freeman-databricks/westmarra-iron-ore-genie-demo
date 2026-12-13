CREATE OR REPLACE FUNCTION {catalog}.wmi_supply_chain.fn_blend_options(
  max_sio2_pct DOUBLE COMMENT 'Maximum silica allowed in the WMF blend, % (Sales Contract threshold is 4.5).',
  min_yelgan_pct DOUBLE COMMENT 'Minimum Yelgan Creek share to keep in the blend, % (0 to 30).',
  objective STRING COMMENT 'margin (highest margin per wmt) or tonnes (most WMF tonnes from the next 14 days of supply).',
  grade_basis STRING COMMENT 'measured (last 30 days of train assays, recommended) or model (block-model grades, the old planning basis).'
)
RETURNS TABLE (rank INT, recipe_id STRING, kur_pct INT, tal_pct INT, bin_pct INT, yel_pct INT,
               fe_pct DOUBLE, sio2_pct DOUBLE, al2o3_pct DOUBLE, p_pct DOUBLE,
               model_sio2_pct DOUBLE, measured_sio2_pct DOUBLE, expected_penalty_usd_per_dmt DOUBLE,
               margin_usd_per_wmt DOUBLE, max_wmf_tonnes_14d DOUBLE)
COMMENT 'Blend Optimiser for Westmarra Fines (WMF). Returns the top 10 Blend Recipes (Kurra Downs / Mt Tallis / Bindarra / Yelgan Creek shares in 5% steps) that meet the WMF specification and the given silica limit on the chosen grade basis, ranked by margin or by tonnes. Use grade_basis = measured: block-model grades under-call Yelgan silica (F1 about 1.18).'
RETURN
  SELECT CAST(row_number() OVER (ORDER BY CASE WHEN lower(objective) = 'tonnes' THEN max_wmf_tonnes_14d ELSE margin_usd_per_wmt END DESC, measured_sio2_pct) AS INT) AS rank,
         recipe_id, kur_pct, tal_pct, bin_pct, yel_pct,
         CASE WHEN lower(grade_basis) = 'model' THEN model_fe_pct ELSE measured_fe_pct END,
         CASE WHEN lower(grade_basis) = 'model' THEN model_sio2_pct ELSE measured_sio2_pct END,
         CASE WHEN lower(grade_basis) = 'model' THEN model_al2o3_pct ELSE measured_al2o3_pct END,
         CASE WHEN lower(grade_basis) = 'model' THEN model_p_pct ELSE measured_p_pct END,
         model_sio2_pct, measured_sio2_pct, expected_penalty_usd_per_dmt, margin_usd_per_wmt, max_wmf_tonnes_14d
  FROM {catalog}.wmi_supply_chain.blend_candidate_grid
  WHERE yel_pct >= min_yelgan_pct
    AND (CASE WHEN lower(grade_basis) = 'model' THEN model_sio2_pct ELSE measured_sio2_pct END) <= max_sio2_pct
    AND (CASE WHEN lower(grade_basis) = 'model' THEN meets_spec_on_model ELSE meets_spec_on_measured END)
  ORDER BY rank
  LIMIT 10;

CREATE OR REPLACE FUNCTION {catalog}.wmi_supply_chain.fn_rail_capacity_whatif(
  rakes INT COMMENT 'Rakes (consists) in service, normally 6 (7 with a leased rake).',
  standard_cycle_hours DOUBLE COMMENT 'Train Cycle Time before crew delays, hours (typical 23 to 25).',
  possession_hours_per_day DOUBLE COMMENT 'Average hours per day the mainline is closed by Track Possessions.',
  night_drivers_rostered INT COMMENT 'Drivers rostered on the Wanbirri night shift (7 required).'
)
RETURNS TABLE (trains_per_day DOUBLE, railed_t_per_day DOUBLE, railed_mtpa DOUBLE, crew_delay_h_per_train DOUBLE, effective_cycle_hours DOUBLE, note STRING)
COMMENT 'Rail Capacity What-If: quick arithmetic for Westmarra Railway capacity from rakes, cycle time, possession hours and the Wanbirri night crew roster. Each train passes Wanbirri twice; about half of passes are at night; each missing night driver adds roughly 16% chance of a 1.5 to 4 h crew changeover delay. For full schedules use the simulated Rail Schedule Scenarios (mv_rail_scenarios).'
RETURN
  WITH c AS (
    SELECT 2 * 0.5 * LEAST(0.9, GREATEST(0, 7 - night_drivers_rostered) * 0.16) * 2.75 AS crew_h
  )
  SELECT ROUND(rakes * (24 - possession_hours_per_day) / (standard_cycle_hours + crew_h), 2),
         ROUND(rakes * (24 - possession_hours_per_day) / (standard_cycle_hours + crew_h) * 28300, 0),
         ROUND(rakes * (24 - possession_hours_per_day) / (standard_cycle_hours + crew_h) * 28300 * 365 / 1e6, 1),
         ROUND(crew_h, 2), ROUND(standard_cycle_hours + crew_h, 2),
         'Arithmetic estimate; ignores crossing-loop interactions, TLO and port queues. Compare with mv_rail_scenarios for simulated results.'
  FROM c;
