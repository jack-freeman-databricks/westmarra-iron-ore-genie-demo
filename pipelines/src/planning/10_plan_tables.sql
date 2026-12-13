-- Normalise the extracted 24h plan JSON into plan tables (wmi_planning).
-- plan_id comes from the file name (authoritative); every other value comes from the PDF via ai_query.

CREATE OR REFRESH MATERIALIZED VIEW ${catalog}.wmi_raw.iop_json
COMMENT 'Internal: extracted 24h plan JSON as VARIANT, latest extraction per plan. Synthetic Westmarra Iron demo data.'
AS SELECT plan_id, file_path, page_count, text_chars,
          try_parse_json(extraction.result) AS j, extraction.errorMessage AS extraction_error
FROM (
  SELECT *, row_number() OVER (PARTITION BY plan_id ORDER BY file_modified_ts DESC) AS rn
  FROM ${catalog}.wmi_raw.bronze_iop_extracted
) WHERE rn = 1;

CREATE OR REFRESH MATERIALIZED VIEW ${catalog}.wmi_planning.plan_iop_document (
  plan_id STRING COMMENT 'Plan identifier IOP-YYYYMMDD-Rev<letter>, one PDF per plan revision.',
  file_path STRING COMMENT 'Path of the plan PDF in the iop_documents volume. The same PDF is published to the Operations Planning folder in Google Drive.',
  page_count INT COMMENT 'Pages in the PDF as parsed by ai_parse_document.',
  text_chars INT COMMENT 'Characters of text extracted from the PDF.',
  extraction_ok BOOLEAN COMMENT 'True when ai_query returned valid JSON for the plan.',
  extraction_error STRING COMMENT 'ai_query error message when extraction failed, else null.'
)
COMMENT 'One row per 24h Integrated Operations Plan (IOP) PDF with parse and extraction status. Lineage root for every plan table. Synthetic Westmarra Iron demo data.'
AS SELECT plan_id AS plan_id,
  file_path AS file_path,
  CAST(page_count AS INT) AS page_count,
  CAST(text_chars AS INT) AS text_chars,
  j IS NOT NULL AS extraction_ok,
  extraction_error AS extraction_error
FROM ${catalog}.wmi_raw.iop_json;

CREATE OR REFRESH MATERIALIZED VIEW ${catalog}.wmi_planning.plan_iop_header (
  plan_id STRING COMMENT 'Plan identifier IOP-YYYYMMDD-Rev<letter>.',
  production_date DATE COMMENT 'Production Day the plan covers (06:00 to 06:00 AWST, labelled by its start date).',
  revision STRING COMMENT 'Plan revision letter. A is issued at 05:00 before the day starts; B, C are mid-day re-issues after a disruption.',
  issued_ts TIMESTAMP COMMENT 'When the revision was issued (AWST wall-clock).',
  is_plan_of_record BOOLEAN COMMENT 'True for the Plan of Record: the revision issued before the Production Day started (Rev A). Plan Compliance is always measured against the Plan of Record.',
  revision_reason STRING COMMENT 'Why a mid-day revision was issued (blank for Rev A).',
  prepared_by STRING COMMENT 'Short-Term Planner who prepared the plan.',
  reviewed_by STRING COMMENT 'Reviewer (Train Control Superintendent).',
  approved_by STRING COMMENT 'Approver (Integrated Operations Manager).',
  planned_rom_t DOUBLE COMMENT 'Planned ROM Tonnes mined across all pits for the day (wmt).',
  planned_product_t DOUBLE COMMENT 'Planned product tonnes from all plants (wmt).',
  planned_trains INT COMMENT 'Planned trains to load at the TLOs during the day (count of Train Slots).',
  planned_railed_t DOUBLE COMMENT 'Planned Railed Tonnes = planned trains x 28,300 t (wmt).',
  planned_dumps INT COMMENT 'Planned car dumper unloads at Port Calder.',
  planned_shipped_t DOUBLE COMMENT 'Planned tonnes to complete loading onto vessels during the day (wmt).',
  rakes_available INT COMMENT 'Rakes the planner assumed available for the day.',
  risk_count INT COMMENT 'Number of risk and constraint notes in the plan.'
)
COMMENT 'Header and summary KPIs of every 24h Integrated Operations Plan revision, extracted from the plan PDFs with AI Functions. Join plan detail tables on plan_id. Synthetic Westmarra Iron demo data.'
AS SELECT plan_id AS plan_id,
  to_date(substr(plan_id, 5, 8), 'yyyyMMdd') AS production_date,
  regexp_extract(plan_id, 'Rev([A-Z])', 1) AS revision,
  try_to_timestamp(j:issued_ts::string, 'yyyy-MM-dd HH:mm') AS issued_ts,
  regexp_extract(plan_id, 'Rev([A-Z])', 1) = 'A' AS is_plan_of_record,
  nullif(j:revision_reason::string, '') AS revision_reason,
  j:prepared_by::string AS prepared_by,
  j:reviewed_by::string AS reviewed_by,
  j:approved_by::string AS approved_by,
  j:summary.planned_rom_t::double AS planned_rom_t,
  j:summary.planned_product_t::double AS planned_product_t,
  j:summary.planned_trains::int AS planned_trains,
  j:summary.planned_railed_t::double AS planned_railed_t,
  j:summary.planned_dumps::int AS planned_dumps,
  j:summary.planned_shipped_t::double AS planned_shipped_t,
  j:summary.rakes_available::int AS rakes_available,
  CAST(array_size(CAST(j:risks AS ARRAY<VARIANT>)) AS INT) AS risk_count
FROM ${catalog}.wmi_raw.iop_json WHERE j IS NOT NULL;

CREATE OR REFRESH MATERIALIZED VIEW ${catalog}.wmi_planning.plan_iop_mine (
  plan_id STRING COMMENT 'Plan revision (IOP-YYYYMMDD-Rev<letter>).',
  site_code STRING COMMENT 'Mine site code (KUR, TAL, BIN, YEL).',
  pit_id STRING COMMENT 'Pit identifier, e.g. KUR-N.',
  shift STRING COMMENT 'Day (06:00-18:00) or Night (18:00-06:00).',
  planned_rom_t DOUBLE COMMENT 'Planned ROM Tonnes for the pit and shift (wmt).',
  planned_waste_t DOUBLE COMMENT 'Planned Waste Tonnes for the pit and shift (wmt).'
)
COMMENT 'Mine plan lines from each 24h plan: planned ROM and waste tonnes by pit and shift. Compare with wmi_mining.mo_shift_production. Synthetic Westmarra Iron demo data.'
AS SELECT plan_id AS plan_id,
  e.value:site_code::string AS site_code,
  e.value:pit_id::string AS pit_id,
  e.value:shift::string AS shift,
  e.value:planned_rom_t::double AS planned_rom_t,
  e.value:planned_waste_t::double AS planned_waste_t
FROM ${catalog}.wmi_raw.iop_json, LATERAL variant_explode(j:mine) AS e;

CREATE OR REFRESH MATERIALIZED VIEW ${catalog}.wmi_planning.plan_iop_plant (
  plan_id STRING COMMENT 'Plan revision.',
  site_code STRING COMMENT 'Site code.',
  plant_id STRING COMMENT 'Plant identifier, e.g. KUR-CSP.',
  planned_run_h DOUBLE COMMENT 'Planned plant run hours for the day.',
  planned_feed_tph DOUBLE COMMENT 'Planned feed rate, tonnes per hour.',
  planned_feed_t DOUBLE COMMENT 'Planned plant feed tonnes (wmt).',
  planned_fines_t DOUBLE COMMENT 'Planned fines product tonnes (wmt).',
  planned_lump_t DOUBLE COMMENT 'Planned lump product tonnes (wmt).'
)
COMMENT 'Plant and TLO plan lines from each 24h plan by plant. Compare with wmi_processing.pr_plant_hourly. Synthetic Westmarra Iron demo data.'
AS SELECT plan_id AS plan_id,
  e.value:site_code::string AS site_code,
  e.value:plant_id::string AS plant_id,
  e.value:planned_run_h::double AS planned_run_h,
  e.value:planned_feed_tph::double AS planned_feed_tph,
  e.value:planned_feed_t::double AS planned_feed_t,
  e.value:planned_fines_t::double AS planned_fines_t,
  e.value:planned_lump_t::double AS planned_lump_t
FROM ${catalog}.wmi_raw.iop_json, LATERAL variant_explode(j:plant) AS e;

CREATE OR REFRESH MATERIALIZED VIEW ${catalog}.wmi_planning.plan_iop_rail_slot (
  plan_id STRING COMMENT 'Plan revision.',
  train_no STRING COMMENT 'Planned train number (Train Slot), e.g. K101403 = Kurra Downs, 14 Oct, 3rd train. Actual trips carry the same train_no in wmi_supply_chain.sc_train_trip when they filled the slot.',
  rake_id STRING COMMENT 'Rake (consist) the planner assigned, R01 to R07.',
  origin_site_code STRING COMMENT 'Train load-out site (KUR, TAL, BIN, YEL).',
  product_type STRING COMMENT 'fines or lump.',
  planned_depart_port_ts TIMESTAMP COMMENT 'Planned empty departure from Port Calder (AWST).',
  planned_load_start_ts TIMESTAMP COMMENT 'Planned start of loading at the TLO (AWST).',
  planned_load_end_ts TIMESTAMP COMMENT 'Planned end of loading at the TLO (AWST).',
  planned_port_arrive_ts TIMESTAMP COMMENT 'Planned loaded arrival at Port Calder (AWST).',
  planned_t DOUBLE COMMENT 'Planned train payload (wmt), normally 28,300 t.'
)
COMMENT 'Train Slots from each 24h plan: the rail schedule the planners issued. Compare with actual trips in wmi_supply_chain.sc_train_trip (Train Plan Compliance). Synthetic Westmarra Iron demo data.'
AS SELECT plan_id AS plan_id,
  e.value:train_no::string AS train_no,
  e.value:rake_id::string AS rake_id,
  e.value:origin_site_code::string AS origin_site_code,
  e.value:product_type::string AS product_type,
  try_to_timestamp(e.value:planned_depart_port::string, 'yyyy-MM-dd HH:mm') AS planned_depart_port_ts,
  try_to_timestamp(e.value:planned_load_start::string, 'yyyy-MM-dd HH:mm') AS planned_load_start_ts,
  try_to_timestamp(e.value:planned_load_end::string, 'yyyy-MM-dd HH:mm') AS planned_load_end_ts,
  try_to_timestamp(e.value:planned_port_arrive::string, 'yyyy-MM-dd HH:mm') AS planned_port_arrive_ts,
  e.value:planned_t::double AS planned_t
FROM ${catalog}.wmi_raw.iop_json, LATERAL variant_explode(j:rail_slots) AS e;

CREATE OR REFRESH MATERIALIZED VIEW ${catalog}.wmi_planning.plan_iop_constraint (
  plan_id STRING COMMENT 'Plan revision.',
  section_id STRING COMMENT 'Rail section affected (S1-S13, SP1, SP2), blank for non-track constraints.',
  constraint_type STRING COMMENT 'Track possession, rake out of service, etc.',
  start_ts TIMESTAMP COMMENT 'Constraint start as known to the planner (AWST).',
  end_ts TIMESTAMP COMMENT 'Constraint end as known to the planner (AWST).',
  hours DOUBLE COMMENT 'Constraint duration in hours.'
)
COMMENT 'Rail constraints listed in each 24h plan (possessions, rakes out of service) as the planners knew them at issue time. Compare with actual wmi_supply_chain.sc_track_possession. Synthetic Westmarra Iron demo data.'
AS SELECT plan_id AS plan_id,
  nullif(e.value:section_id::string, '') AS section_id,
  e.value:constraint_type::string AS constraint_type,
  try_to_timestamp(e.value:start::string, 'yyyy-MM-dd HH:mm') AS start_ts,
  try_to_timestamp(e.value:end::string, 'yyyy-MM-dd HH:mm') AS end_ts,
  e.value:hours::double AS hours
FROM ${catalog}.wmi_raw.iop_json, LATERAL variant_explode(j:constraints) AS e;

CREATE OR REFRESH MATERIALIZED VIEW ${catalog}.wmi_planning.plan_iop_dumper (
  plan_id STRING COMMENT 'Plan revision.',
  dumper_id STRING COMMENT 'Car dumper, CD1 or CD2.',
  planned_hours_available DOUBLE COMMENT 'Hours the dumper is planned to be available.',
  planned_dumps INT COMMENT 'Planned train unloads on the dumper.'
)
COMMENT 'Car dumper plan lines from each 24h plan. Synthetic Westmarra Iron demo data.'
AS SELECT plan_id AS plan_id,
  e.value:dumper::string AS dumper_id,
  e.value:planned_hours_available::double AS planned_hours_available,
  e.value:planned_dumps::int AS planned_dumps
FROM ${catalog}.wmi_raw.iop_json, LATERAL variant_explode(j:dumpers) AS e;

CREATE OR REFRESH MATERIALIZED VIEW ${catalog}.wmi_planning.plan_iop_stockyard (
  plan_id STRING COMMENT 'Plan revision.',
  product_code STRING COMMENT 'Product: WMF, WML or BBF.',
  opening_t DOUBLE COMMENT 'Port stockyard opening tonnes for the product (wmt).',
  planned_in_t DOUBLE COMMENT 'Planned tonnes stacked from trains (wmt).',
  planned_out_t DOUBLE COMMENT 'Planned tonnes reclaimed to vessels (wmt).',
  planned_closing_t DOUBLE COMMENT 'Planned closing tonnes (wmt).',
  days_of_cover DOUBLE COMMENT 'Planned Stockyard Days of Cover at close.'
)
COMMENT 'Port Calder stockyard plan by product from each 24h plan. Synthetic Westmarra Iron demo data.'
AS SELECT plan_id AS plan_id,
  e.value:product_code::string AS product_code,
  e.value:opening_t::double AS opening_t,
  e.value:planned_in_t::double AS planned_in_t,
  e.value:planned_out_t::double AS planned_out_t,
  e.value:planned_closing_t::double AS planned_closing_t,
  e.value:days_of_cover::double AS days_of_cover
FROM ${catalog}.wmi_raw.iop_json, LATERAL variant_explode(j:stockyard) AS e;

CREATE OR REFRESH MATERIALIZED VIEW ${catalog}.wmi_planning.plan_iop_stack (
  plan_id STRING COMMENT 'Plan revision.',
  port_stack_id STRING COMMENT 'Port stack being built or ready, e.g. WMF-ST043.',
  product_code STRING COMMENT 'Product.',
  vessel_call_id STRING COMMENT 'Vessel call the stack is built for.',
  target_t DOUBLE COMMENT 'Stack target tonnes = the vessel cargo (wmt).',
  current_t DOUBLE COMMENT 'Tonnes on the stack at plan issue (wmt).',
  status STRING COMMENT 'Building or Complete.',
  recipe STRING COMMENT 'Blend Recipe shares by source hub as printed, e.g. KUR 64% / TAL 24% / YEL 6% / BIN 6%.',
  predicted_fe_pct DOUBLE COMMENT 'Predicted Fe % of the stack on block-model grades.',
  predicted_sio2_pct DOUBLE COMMENT 'Predicted SiO2 % of the stack on block-model grades (the planning basis, not measured).',
  predicted_al2o3_pct DOUBLE COMMENT 'Predicted Al2O3 % on block-model grades.',
  predicted_p_pct DOUBLE COMMENT 'Predicted P % on block-model grades.'
)
COMMENT 'Port stack and Blend Recipe lines from each 24h plan with predicted grades on block-model basis. Compare with measured grades in wmi_supply_chain.sc_port_stack. Synthetic Westmarra Iron demo data.'
AS SELECT plan_id AS plan_id,
  e.value:port_stack_id::string AS port_stack_id,
  e.value:product_code::string AS product_code,
  nullif(e.value:vessel_call_id::string, '') AS vessel_call_id,
  e.value:target_t::double AS target_t,
  e.value:current_t::double AS current_t,
  e.value:status::string AS status,
  e.value:recipe::string AS recipe,
  e.value:predicted_fe::double AS predicted_fe_pct,
  e.value:predicted_sio2::double AS predicted_sio2_pct,
  e.value:predicted_al2o3::double AS predicted_al2o3_pct,
  e.value:predicted_p::double AS predicted_p_pct
FROM ${catalog}.wmi_raw.iop_json, LATERAL variant_explode(j:stacks) AS e;

CREATE OR REFRESH MATERIALIZED VIEW ${catalog}.wmi_planning.plan_iop_vessel (
  plan_id STRING COMMENT 'Plan revision.',
  vessel_call_id STRING COMMENT 'Vessel call, e.g. VC0074.',
  vessel_name STRING COMMENT 'Vessel name.',
  vessel_class STRING COMMENT 'Capesize or Newcastlemax.',
  product_code STRING COMMENT 'Product nominated.',
  customer_code STRING COMMENT 'Customer code.',
  cargo_t DOUBLE COMMENT 'Nominated cargo (wmt).',
  status STRING COMMENT 'Vessel status at plan issue: Expected, At anchor, Loading, Loaded.',
  laycan STRING COMMENT 'Laycan window as printed.',
  port_stack_id STRING COMMENT 'Stack the cargo will be reclaimed from.',
  planned_load_complete_ts TIMESTAMP COMMENT 'Planned completion of loading (AWST).',
  days_waiting DOUBLE COMMENT 'Days the vessel had been waiting since NOR at plan issue.'
)
COMMENT 'Vessel and Shipping Stem lines from each 24h plan. Synthetic Westmarra Iron demo data.'
AS SELECT plan_id AS plan_id,
  e.value:vessel_call_id::string AS vessel_call_id,
  e.value:vessel_name::string AS vessel_name,
  e.value:vessel_class::string AS vessel_class,
  e.value:product_code::string AS product_code,
  e.value:customer_code::string AS customer_code,
  e.value:cargo_t::double AS cargo_t,
  e.value:status::string AS status,
  e.value:laycan::string AS laycan,
  nullif(e.value:port_stack_id::string, '') AS port_stack_id,
  try_to_timestamp(e.value:planned_load_complete::string, 'yyyy-MM-dd HH:mm') AS planned_load_complete_ts,
  e.value:days_waiting::double AS days_waiting
FROM ${catalog}.wmi_raw.iop_json, LATERAL variant_explode(j:vessels) AS e;

CREATE OR REFRESH MATERIALIZED VIEW ${catalog}.wmi_planning.plan_iop_risk_note (
  plan_id STRING COMMENT 'Plan revision.',
  production_date DATE COMMENT 'Production Day of the plan.',
  note_seq INT COMMENT 'Order of the note in the plan.',
  category STRING COMMENT 'Risk category: Crew, Track, Equipment, Port, Stockpile, Shipping, Weather, Quality, Revision.',
  severity STRING COMMENT 'High or Medium.',
  note STRING COMMENT 'Free-text risk and constraint note written by the planner, verbatim from the PDF.'
)
COMMENT 'Free-text risks and constraints written by the planners in each 24h plan, verbatim from the PDFs. The unstructured context behind plan misses (crew, track, port, weather and quality risks). Synthetic Westmarra Iron demo data.'
AS SELECT plan_id AS plan_id,
  to_date(substr(plan_id, 5, 8), 'yyyyMMdd') AS production_date,
  CAST(e.pos + 1 AS INT) AS note_seq,
  e.value:category::string AS category,
  e.value:severity::string AS severity,
  e.value:note::string AS note
FROM ${catalog}.wmi_raw.iop_json, LATERAL variant_explode(j:risks) AS e;
