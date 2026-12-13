-- Gold: plan vs actual (Plan of Record) and the end-to-end value chain with the binding constraint.

CREATE OR REFRESH MATERIALIZED VIEW ${catalog}.wmi_planning.gold_plan_vs_actual_daily (
  production_date DATE COMMENT 'Production Day (06:00 to 06:00 AWST).',
  plan_id STRING COMMENT 'Plan of Record (Rev A) the actuals are compared to.',
  stage STRING COMMENT 'Value chain stage: 1 Mining, 2 Processing, 3 Rail, 4 Port unload, 5 Shiploading.',
  stage_order INT COMMENT 'Stage sequence, 1 (mine) to 5 (ship).',
  site_code STRING COMMENT 'Site for site-level metrics (KUR, TAL, BIN, YEL), or NETWORK for network-wide metrics.',
  metric STRING COMMENT 'Planned quantity compared: ROM tonnes, Product tonnes, Trains loaded, Railed tonnes, Train dumps, Shipped tonnes.',
  unit STRING COMMENT 'Unit of planned_value and actual_value (wmt or count).',
  planned_value DOUBLE COMMENT 'Value in the Plan of Record.',
  actual_value DOUBLE COMMENT 'Actual value from the operational systems for the same Production Day.',
  plan_compliance_pct DOUBLE COMMENT 'Plan Compliance = least(actual, planned) / planned, capped at 100% per line (ratio 0-1). Null when nothing was planned.',
  plan_attainment_pct DOUBLE COMMENT 'Plan Attainment = actual / planned, uncapped (ratio). Above 1 means the plan was beaten.'
)
COMMENT 'Daily plan vs actual for every stage of the value chain: the 24h Plan of Record (extracted from the IOP PDFs) against FMS, Plant Historian, Rail Traffic Management System, Port Control System and Marine system actuals. Source of the Plan Compliance and Plan Bias metrics. Synthetic Westmarra Iron demo data.'
TBLPROPERTIES ('quality' = 'gold')
AS
WITH por AS (SELECT * FROM ${catalog}.wmi_planning.plan_iop_header WHERE is_plan_of_record),
hubs AS (SELECT site_code FROM ${catalog}.wmi_ref.dim_site WHERE site_type IN ('hub', 'satellite')),
mine_a AS (SELECT production_date, site_code, SUM(actual_rom_t) AS v FROM ${catalog}.wmi_mining.mo_shift_production GROUP BY ALL),
plant_a AS (SELECT production_date, site_code, SUM(fines_t + lump_t) AS v FROM ${catalog}.wmi_processing.pr_plant_hourly GROUP BY ALL),
tlo_a AS (SELECT production_date, site_code, CAST(COUNT(*) AS DOUBLE) AS n, SUM(loaded_wet_t) AS t FROM ${catalog}.wmi_processing.pr_train_loadout GROUP BY ALL),
dump_a AS (SELECT production_date, CAST(COUNT(*) AS DOUBLE) AS n FROM ${catalog}.wmi_supply_chain.sc_port_unload GROUP BY ALL),
ship_a AS (SELECT production_date, SUM(cargo_t) AS t FROM ${catalog}.wmi_supply_chain.sc_vessel_call WHERE production_date IS NOT NULL GROUP BY ALL),
mine_p AS (SELECT p.production_date, p.plan_id, m.site_code, SUM(m.planned_rom_t) AS v
           FROM por p JOIN ${catalog}.wmi_planning.plan_iop_mine m ON m.plan_id = p.plan_id GROUP BY ALL),
plant_p AS (SELECT p.production_date, p.plan_id, l.site_code, SUM(COALESCE(l.planned_fines_t, 0) + COALESCE(l.planned_lump_t, 0)) AS v
            FROM por p JOIN ${catalog}.wmi_planning.plan_iop_plant l ON l.plan_id = p.plan_id GROUP BY ALL),
rail_p AS (SELECT p.production_date, p.plan_id, h.site_code, CAST(COUNT(r.train_no) AS DOUBLE) AS n, COALESCE(SUM(r.planned_t), 0) AS t
           FROM por p CROSS JOIN hubs h
           LEFT JOIN ${catalog}.wmi_planning.plan_iop_rail_slot r ON r.plan_id = p.plan_id AND r.origin_site_code = h.site_code
           GROUP BY ALL),
lines AS (
  SELECT m.production_date, m.plan_id, '1 Mining' AS stage, m.site_code, 'ROM tonnes' AS metric, 'wmt' AS unit, m.v AS planned_value, a.v AS actual_value
  FROM mine_p m LEFT JOIN mine_a a ON a.production_date = m.production_date AND a.site_code = m.site_code
  UNION ALL
  SELECT m.production_date, m.plan_id, '2 Processing', m.site_code, 'Product tonnes', 'wmt', m.v, a.v
  FROM plant_p m LEFT JOIN plant_a a ON a.production_date = m.production_date AND a.site_code = m.site_code
  UNION ALL
  SELECT r.production_date, r.plan_id, '3 Rail', r.site_code, 'Trains loaded', 'count', r.n, a.n
  FROM rail_p r LEFT JOIN tlo_a a ON a.production_date = r.production_date AND a.site_code = r.site_code
  UNION ALL
  SELECT r.production_date, r.plan_id, '3 Rail', r.site_code, 'Railed tonnes', 'wmt', r.t, a.t
  FROM rail_p r LEFT JOIN tlo_a a ON a.production_date = r.production_date AND a.site_code = r.site_code
  UNION ALL
  SELECT p.production_date, p.plan_id, '4 Port unload', 'NETWORK', 'Train dumps', 'count', CAST(p.planned_dumps AS DOUBLE), a.n
  FROM por p LEFT JOIN dump_a a ON a.production_date = p.production_date
  UNION ALL
  SELECT p.production_date, p.plan_id, '5 Shiploading', 'NETWORK', 'Shipped tonnes', 'wmt', p.planned_shipped_t, a.t
  FROM por p LEFT JOIN ship_a a ON a.production_date = p.production_date
)
SELECT production_date, plan_id, stage, CAST(substr(stage, 1, 1) AS INT) AS stage_order, site_code, metric, unit,
       planned_value, COALESCE(actual_value, 0) AS actual_value,
       CASE WHEN planned_value > 0 THEN LEAST(COALESCE(actual_value, 0), planned_value) / planned_value END AS plan_compliance_pct,
       CASE WHEN planned_value > 0 THEN COALESCE(actual_value, 0) / planned_value END AS plan_attainment_pct
FROM lines;

CREATE OR REFRESH MATERIALIZED VIEW ${catalog}.wmi_value_chain.gold_value_chain_daily (
  production_date DATE COMMENT 'Production Day (06:00 to 06:00 AWST).',
  stage STRING COMMENT 'Value chain stage: 1 Mining, 2 Processing, 3 Rail, 4 Port unload, 5 Shiploading.',
  stage_order INT COMMENT 'Stage sequence, 1 (mine) to 5 (ship).',
  planned_t DOUBLE COMMENT 'Tonnes in the Plan of Record for the stage (wmt).',
  actual_t DOUBLE COMMENT 'Actual tonnes through the stage (wmt): ROM mined, product made, tonnes loaded onto trains, tonnes dumped at port, tonnes loaded onto ships.',
  capacity_t DOUBLE COMMENT 'Stage capacity for the day given equipment availability (wmt), from vc_stage_capacity_daily (Capacity vs Throughput).',
  utilisation_pct DOUBLE COMMENT 'actual_t / capacity_t (ratio).',
  plan_compliance_pct DOUBLE COMMENT 'least(actual, planned) / planned (ratio).',
  lost_t DOUBLE COMMENT 'Throughput the whole chain lost because of this stage (wmt): Mining = plant hours starved of ROM feed; Processing = plant breakdown and weather rate losses; Rail and Port unload share the plant hours blocked on full product stockpiles in proportion to where train delay hours occurred that day (railway vs car dumper queue), and Port unload also carries train hours queued at the dumpers; Shiploading = 0 (berths not limiting).',
  buffer_name STRING COMMENT 'Inventory Buffer immediately upstream of the stage: ROM pads (Processing), mine product stockpiles (Rail), port stockyard (Shiploading).',
  buffer_closing_t DOUBLE COMMENT 'Closing tonnes in the upstream Inventory Buffer at the end of the day (wmt).',
  buffer_change_t DOUBLE COMMENT 'Day-on-day change in the upstream buffer (wmt). Building upstream of a stage and draining downstream is the signature of a bottleneck.',
  is_binding_constraint BOOLEAN COMMENT 'True for the Supply Chain Bottleneck (Binding Constraint) of the day: the stage with the largest lost_t, when at least 5,000 t was lost. Days with no stage losing 5,000 t are Balanced.'
)
COMMENT 'End-to-end Westmarra Iron Value Chain by Production Day and stage: planned, actual and capacity tonnes, utilisation, lost throughput attributed to each stage, upstream inventory buffers and the daily binding constraint (Supply Chain Bottleneck). One table so cross-stage questions do not need joins across agents. Synthetic Westmarra Iron demo data.'
TBLPROPERTIES ('quality' = 'gold')
AS
WITH d AS (SELECT production_date FROM ${catalog}.wmi_ref.dim_calendar WHERE is_history),
pva AS (
  SELECT production_date, stage, SUM(planned_value) AS planned_t, SUM(actual_value) AS actual_t
  FROM ${catalog}.wmi_planning.gold_plan_vs_actual_daily WHERE unit = 'wmt'
  GROUP BY production_date, stage
),
cap AS (SELECT production_date, stage, SUM(capacity_t) AS capacity_t FROM ${catalog}.wmi_value_chain.vc_stage_capacity_daily GROUP BY ALL),
rate AS (SELECT site_code, nameplate_tph * 0.93 AS feed_tph, nameplate_tph * 0.93 * plant_yield AS product_tph, plant_yield
         FROM ${catalog}.wmi_processing.pr_plant),
plant_loss AS (
  SELECT h.production_date,
    SUM(CASE WHEN h.downtime_category = 'Starved' THEN h.downtime_hours * r.product_tph ELSE 0 END) AS starved_t,
    SUM(CASE WHEN h.downtime_category = 'Breakdown' THEN h.downtime_hours * r.product_tph ELSE 0 END)
      + SUM(CASE WHEN h.available_capacity_t > 0 THEN GREATEST(0, r.feed_tph - h.available_capacity_t) * r.plant_yield ELSE 0 END) AS processing_t,
    SUM(CASE WHEN h.downtime_category = 'Blocked' THEN h.downtime_hours * r.product_tph ELSE 0 END) AS blocked_t
  FROM ${catalog}.wmi_processing.pr_plant_hourly h JOIN rate r ON r.site_code = h.site_code
  GROUP BY h.production_date
),
unload AS (SELECT production_date, SUM(unloaded_wet_t) AS t FROM ${catalog}.wmi_supply_chain.sc_port_unload GROUP BY production_date),
port_loss AS (
  SELECT production_date, SUM(queue_hours) / 25.0 * 28300 AS port_t
  FROM ${catalog}.wmi_supply_chain.sc_port_unload GROUP BY production_date
),
-- share of train delay hours caused at the port (dumper queue) vs on the railway, by day:
-- plant blocking is split between Rail and Port unload in this proportion
delay_share AS (
  SELECT production_date,
         SUM(delay_prt_h) / NULLIF(SUM(delay_prt_h + delay_crw_h + delay_crx_h + delay_pos_h + delay_sig_h + delay_loc_h + delay_spr_h + delay_wx_h), 0) AS port_share
  FROM ${catalog}.wmi_supply_chain.sc_train_trip GROUP BY production_date
),
buf AS (
  SELECT production_date, '2 Processing' AS stage, 'ROM pads' AS buffer_name, SUM(closing_t) AS closing_t FROM ${catalog}.wmi_mining.mo_rom_pad_daily GROUP BY production_date
  UNION ALL
  SELECT production_date, '3 Rail', 'Mine product stockpiles', SUM(closing_t) FROM ${catalog}.wmi_processing.pr_mine_stockpile_daily GROUP BY production_date
  UNION ALL
  SELECT production_date, '5 Shiploading', 'Port stockyard', SUM(closing_t) FROM ${catalog}.wmi_supply_chain.sc_port_stockpile_daily GROUP BY production_date
),
stages AS (
  SELECT d.production_date, s.stage
  FROM d CROSS JOIN (SELECT explode(array('1 Mining', '2 Processing', '3 Rail', '4 Port unload', '5 Shiploading')) AS stage) s
),
base AS (
  SELECT st.production_date, st.stage, CAST(substr(st.stage, 1, 1) AS INT) AS stage_order,
    CASE WHEN st.stage = '4 Port unload' THEN pr.planned_t ELSE p.planned_t END AS planned_t,
    CASE WHEN st.stage = '4 Port unload' THEN COALESCE(ul.t, 0) ELSE p.actual_t END AS actual_t,
    c.capacity_t,
    CASE st.stage WHEN '1 Mining' THEN pl.starved_t WHEN '2 Processing' THEN pl.processing_t
                  WHEN '3 Rail' THEN pl.blocked_t * (1 - COALESCE(ds.port_share, 0))
                  WHEN '4 Port unload' THEN COALESCE(po.port_t, 0) + pl.blocked_t * COALESCE(ds.port_share, 0) ELSE 0 END AS lost_t,
    b.buffer_name, b.closing_t AS buffer_closing_t,
    b.closing_t - LAG(b.closing_t) OVER (PARTITION BY st.stage ORDER BY st.production_date) AS buffer_change_t
  FROM stages st
  LEFT JOIN pva p ON p.production_date = st.production_date AND p.stage = st.stage
  LEFT JOIN pva pr ON pr.production_date = st.production_date AND pr.stage = '3 Rail'
  LEFT JOIN unload ul ON ul.production_date = st.production_date
  LEFT JOIN cap c ON c.production_date = st.production_date AND c.stage = st.stage
  LEFT JOIN plant_loss pl ON pl.production_date = st.production_date
  LEFT JOIN port_loss po ON po.production_date = st.production_date
  LEFT JOIN delay_share ds ON ds.production_date = st.production_date
  LEFT JOIN buf b ON b.production_date = st.production_date AND b.stage = st.stage
)
SELECT production_date, stage, stage_order, ROUND(planned_t, 0) AS planned_t, ROUND(actual_t, 0) AS actual_t, ROUND(capacity_t, 0) AS capacity_t,
       ROUND(actual_t / NULLIF(capacity_t, 0), 4) AS utilisation_pct,
       ROUND(LEAST(actual_t, planned_t) / NULLIF(planned_t, 0), 4) AS plan_compliance_pct,
       ROUND(lost_t, 0) AS lost_t, buffer_name, ROUND(buffer_closing_t, 0) AS buffer_closing_t, ROUND(buffer_change_t, 0) AS buffer_change_t,
       lost_t >= 5000 AND lost_t = MAX(lost_t) OVER (PARTITION BY production_date) AS is_binding_constraint
FROM base;

CREATE OR REFRESH MATERIALIZED VIEW ${catalog}.wmi_planning.gold_iop_extraction_check (
  plan_id STRING COMMENT 'Plan revision.',
  field STRING COMMENT 'Header field checked.',
  extracted_value DOUBLE COMMENT 'Value extracted from the PDF by ai_query.',
  true_value DOUBLE COMMENT 'Value in the planning system ground truth (plan_iop_ground_truth).',
  is_match BOOLEAN COMMENT 'True when the extracted value equals the ground truth (within 0.5%).'
)
COMMENT 'Extraction accuracy of the 24h plan PDFs: header KPIs extracted by AI Functions vs the planning system ground truth. Synthetic Westmarra Iron demo data.'
TBLPROPERTIES ('quality' = 'gold')
AS
WITH x AS (
  SELECT h.plan_id,
    map('planned_rom_t', h.planned_rom_t, 'planned_trains', CAST(h.planned_trains AS DOUBLE), 'planned_railed_t', h.planned_railed_t,
        'planned_dumps', CAST(h.planned_dumps AS DOUBLE), 'planned_shipped_t', h.planned_shipped_t, 'rakes_available', CAST(h.rakes_available AS DOUBLE)) AS e,
    map('planned_rom_t', g.planned_rom_t, 'planned_trains', CAST(g.planned_trains AS DOUBLE), 'planned_railed_t', CAST(g.planned_railed_t AS DOUBLE),
        'planned_dumps', CAST(g.planned_dumps AS DOUBLE), 'planned_shipped_t', g.planned_shipped_t, 'rakes_available', CAST(g.rakes_available AS DOUBLE)) AS t
  FROM ${catalog}.wmi_planning.plan_iop_header h
  JOIN ${catalog}.wmi_planning.plan_iop_ground_truth g ON g.plan_id = h.plan_id
)
SELECT plan_id, k AS field, e[k] AS extracted_value, t[k] AS true_value,
       abs(COALESCE(e[k], -1) - t[k]) <= 0.005 * GREATEST(abs(t[k]), 1) AS is_match
FROM x LATERAL VIEW explode(map_keys(t)) m AS k;
