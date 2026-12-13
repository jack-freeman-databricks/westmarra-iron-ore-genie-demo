-- Gold: grade reconciliation (F1 / F2 / F3) by site, month and element.
-- F1 = grade control / block model (on dig blocks finished in the month)
-- F2 = plant feed (measured) / grade control
-- F3 = F1 x F2 = plant feed / block model

CREATE OR REFRESH MATERIALIZED VIEW ${catalog}.wmi_geology.geo_reconciliation_monthly (
  site_code STRING COMMENT 'Mine site code (KUR Kurra Downs, TAL Mt Tallis, BIN Bindarra, YEL Yelgan Creek).',
  month_start_date DATE COMMENT 'First day of the reconciliation month (dig blocks are assigned to the month they finished mining).',
  element STRING COMMENT 'Assayed element or oxide: Fe, SiO2, Al2O3, P or LOI.',
  model_tonnes DOUBLE COMMENT 'Block model tonnes of the dig blocks finished in the month (wmt).',
  grade_control_tonnes DOUBLE COMMENT 'Grade control (as-mined) tonnes of the same dig blocks (wmt).',
  plant_feed_tonnes DOUBLE COMMENT 'Tonnes fed to the site plant in the month, from the Plant Historian (wmt).',
  model_grade_pct DOUBLE COMMENT 'Tonnage-weighted block model grade of the element (% by mass). This is the planning basis used for blend predictions.',
  grade_control_grade_pct DOUBLE COMMENT 'Tonnage-weighted grade control grade of the element (% by mass), from blast-hole sampling.',
  plant_feed_grade_pct DOUBLE COMMENT 'Tonnage-weighted measured plant feed grade of the element (% by mass), from the plant sampler.',
  f1_factor DOUBLE COMMENT 'F1 Factor = grade control grade / block model grade. Above 1 means the block model under-calls the element.',
  f2_factor DOUBLE COMMENT 'F2 Factor = plant feed grade / grade control grade.',
  f3_factor DOUBLE COMMENT 'F3 Factor = F1 x F2 = plant feed grade / block model grade.',
  f1_tonnes_factor DOUBLE COMMENT 'F1 tonnes factor = grade control tonnes / block model tonnes.'
)
COMMENT 'Monthly grade reconciliation by site and element: block model vs grade control vs plant feed, with F1, F2 and F3 factors. Used by the Geology & Grade Reconciliation agent and the F1/F2/F3 Factor Pages. Synthetic Westmarra Iron demo data.'
TBLPROPERTIES ('quality' = 'gold')
AS
WITH blk AS (
  SELECT g.site_code, CAST(DATE_TRUNC('MONTH', d.mining_end_ts) AS DATE) AS month_start_date,
         g.model_tonnes, g.grade_control_tonnes,
         MAP('Fe', g.model_fe_pct, 'SiO2', g.model_sio2_pct, 'Al2O3', g.model_al2o3_pct, 'P', g.model_p_pct, 'LOI', g.model_loi_pct) AS mg,
         MAP('Fe', g.gc_fe_pct, 'SiO2', g.gc_sio2_pct, 'Al2O3', g.gc_al2o3_pct, 'P', g.gc_p_pct, 'LOI', g.gc_loi_pct) AS gg
  FROM ${catalog}.wmi_geology.geo_dig_block_grade g
  JOIN ${catalog}.wmi_mining.mo_dig_block d ON d.dig_block_id = g.dig_block_id
  WHERE d.mining_end_ts IS NOT NULL
),
blk_e AS (
  SELECT site_code, month_start_date, e.element,
         SUM(model_tonnes) AS model_tonnes, SUM(grade_control_tonnes) AS grade_control_tonnes,
         SUM(mg[e.element] * model_tonnes) / SUM(model_tonnes) AS model_grade_pct,
         SUM(gg[e.element] * grade_control_tonnes) / SUM(grade_control_tonnes) AS grade_control_grade_pct
  FROM blk LATERAL VIEW EXPLODE(ARRAY('Fe', 'SiO2', 'Al2O3', 'P', 'LOI')) e AS element
  GROUP BY site_code, month_start_date, e.element
),
plant AS (
  SELECT site_code, CAST(DATE_TRUNC('MONTH', production_date) AS DATE) AS month_start_date, e.element,
         SUM(feed_t) AS plant_feed_tonnes,
         SUM(MAP('Fe', feed_fe_pct, 'SiO2', feed_sio2_pct, 'Al2O3', feed_al2o3_pct, 'P', feed_p_pct, 'LOI', feed_loi_pct)[e.element] * feed_t)
           / SUM(feed_t) AS plant_feed_grade_pct
  FROM ${catalog}.wmi_processing.pr_plant_hourly
  LATERAL VIEW EXPLODE(ARRAY('Fe', 'SiO2', 'Al2O3', 'P', 'LOI')) e AS element
  WHERE feed_t > 0
  GROUP BY site_code, CAST(DATE_TRUNC('MONTH', production_date) AS DATE), e.element
)
SELECT b.site_code, b.month_start_date, b.element,
       ROUND(b.model_tonnes, 0) AS model_tonnes, ROUND(b.grade_control_tonnes, 0) AS grade_control_tonnes,
       ROUND(p.plant_feed_tonnes, 0) AS plant_feed_tonnes,
       ROUND(b.model_grade_pct, 3) AS model_grade_pct, ROUND(b.grade_control_grade_pct, 3) AS grade_control_grade_pct,
       ROUND(p.plant_feed_grade_pct, 3) AS plant_feed_grade_pct,
       ROUND(b.grade_control_grade_pct / b.model_grade_pct, 3) AS f1_factor,
       ROUND(p.plant_feed_grade_pct / b.grade_control_grade_pct, 3) AS f2_factor,
       ROUND(p.plant_feed_grade_pct / b.model_grade_pct, 3) AS f3_factor,
       ROUND(b.grade_control_tonnes / b.model_tonnes, 3) AS f1_tonnes_factor
FROM blk_e b
LEFT JOIN plant p ON p.site_code = b.site_code AND p.month_start_date = b.month_start_date AND p.element = b.element;
