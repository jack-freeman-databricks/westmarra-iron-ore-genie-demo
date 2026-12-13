-- 24h Integrated Operations Plan (IOP) PDFs -> parsed text -> structured JSON (AI Functions).
-- Streaming tables, so each PDF is parsed and extracted once (incremental on new files).

CREATE OR REFRESH STREAMING TABLE ${catalog}.wmi_raw.bronze_iop_parsed
COMMENT 'Bronze: 24h Integrated Operations Plan PDFs from the iop_documents volume, parsed with ai_parse_document (one row per PDF). Synthetic Westmarra Iron demo data.'
TBLPROPERTIES ('quality' = 'bronze')
AS SELECT
  path AS file_path,
  regexp_extract(path, '(IOP-[0-9]{8}-Rev[A-Z])', 1) AS plan_id,
  modificationTime AS file_modified_ts,
  length AS file_bytes,
  ai_parse_document(content) AS parsed
FROM STREAM read_files('/Volumes/${catalog}/wmi_planning/iop_documents/iop/', format => 'binaryFile',
                       recursiveFileLookup => true, pathGlobFilter => '*.pdf');

CREATE OR REFRESH STREAMING TABLE ${catalog}.wmi_raw.bronze_iop_extracted
COMMENT 'Bronze: structured extraction of each parsed 24h plan with ai_query (json_schema response format). One row per PDF; the JSON is normalised into the wmi_planning plan tables. Synthetic Westmarra Iron demo data.'
TBLPROPERTIES ('quality' = 'bronze')
AS
WITH t AS (
  SELECT file_path, plan_id, file_modified_ts,
         array_join(transform(CAST(parsed:document:elements AS ARRAY<VARIANT>), e -> CAST(e:content AS STRING)), '\n') AS doc_text,
         size(CAST(parsed:document:pages AS ARRAY<VARIANT>)) AS page_count
  FROM STREAM(${catalog}.wmi_raw.bronze_iop_parsed)
)
SELECT file_path, plan_id, file_modified_ts, page_count, length(doc_text) AS text_chars,
  ai_query(
    '${extraction_model}',
    concat(
      'You extract data from a Westmarra Iron 24h Integrated Operations Plan (IOP). Return JSON that follows the schema exactly. ',
      'Copy identifiers exactly as printed (plan_id like IOP-20261014-RevA, train numbers, rake ids R01-R07, site codes KUR/TAL/BIN/YEL, ',
      'section ids, port stack ids, vessel call ids like VC0074). Numbers are plain numbers without thousands separators or units. ',
      'Timestamps as YYYY-MM-DD HH:MM. Copy every risk/constraint note verbatim. Use null when a value is not printed.\n\n',
      doc_text),
    responseFormat => '{"type":"json_schema","json_schema":{"name":"iop","strict":true,"schema":{"type":"object","additionalProperties":false,
      "required":["plan_id","production_date","revision","issued_ts","prepared_by","reviewed_by","approved_by","revision_reason","summary","mine","plant","rail_slots","constraints","dumpers","stockyard","stacks","vessels","risks"],
      "properties":{
        "plan_id":{"type":"string"},"production_date":{"type":"string"},"revision":{"type":"string"},"issued_ts":{"type":["string","null"]},
        "prepared_by":{"type":["string","null"]},"reviewed_by":{"type":["string","null"]},"approved_by":{"type":["string","null"]},"revision_reason":{"type":["string","null"]},
        "summary":{"type":"object","additionalProperties":false,"required":["planned_rom_t","planned_product_t","planned_trains","planned_railed_t","planned_dumps","planned_shipped_t","rakes_available"],
          "properties":{"planned_rom_t":{"type":["number","null"]},"planned_product_t":{"type":["number","null"]},"planned_trains":{"type":["number","null"]},"planned_railed_t":{"type":["number","null"]},"planned_dumps":{"type":["number","null"]},"planned_shipped_t":{"type":["number","null"]},"rakes_available":{"type":["number","null"]}}},
        "mine":{"type":"array","items":{"type":"object","additionalProperties":false,"required":["site_code","pit_id","shift","planned_rom_t","planned_waste_t"],
          "properties":{"site_code":{"type":["string","null"]},"pit_id":{"type":["string","null"]},"shift":{"type":["string","null"]},"planned_rom_t":{"type":["number","null"]},"planned_waste_t":{"type":["number","null"]}}}},
        "plant":{"type":"array","items":{"type":"object","additionalProperties":false,"required":["site_code","plant_id","planned_run_h","planned_feed_tph","planned_feed_t","planned_fines_t","planned_lump_t"],
          "properties":{"site_code":{"type":["string","null"]},"plant_id":{"type":["string","null"]},"planned_run_h":{"type":["number","null"]},"planned_feed_tph":{"type":["number","null"]},"planned_feed_t":{"type":["number","null"]},"planned_fines_t":{"type":["number","null"]},"planned_lump_t":{"type":["number","null"]}}}},
        "rail_slots":{"type":"array","items":{"type":"object","additionalProperties":false,"required":["train_no","rake_id","origin_site_code","product_type","planned_depart_port","planned_load_start","planned_load_end","planned_port_arrive","planned_t"],
          "properties":{"train_no":{"type":["string","null"]},"rake_id":{"type":["string","null"]},"origin_site_code":{"type":["string","null"]},"product_type":{"type":["string","null"]},"planned_depart_port":{"type":["string","null"]},"planned_load_start":{"type":["string","null"]},"planned_load_end":{"type":["string","null"]},"planned_port_arrive":{"type":["string","null"]},"planned_t":{"type":["number","null"]}}}},
        "constraints":{"type":"array","items":{"type":"object","additionalProperties":false,"required":["section_id","constraint_type","start","end","hours"],
          "properties":{"section_id":{"type":["string","null"]},"constraint_type":{"type":["string","null"]},"start":{"type":["string","null"]},"end":{"type":["string","null"]},"hours":{"type":["number","null"]}}}},
        "dumpers":{"type":"array","items":{"type":"object","additionalProperties":false,"required":["dumper","planned_hours_available","planned_dumps"],
          "properties":{"dumper":{"type":["string","null"]},"planned_hours_available":{"type":["number","null"]},"planned_dumps":{"type":["number","null"]}}}},
        "stockyard":{"type":"array","items":{"type":"object","additionalProperties":false,"required":["product_code","opening_t","planned_in_t","planned_out_t","planned_closing_t","days_of_cover"],
          "properties":{"product_code":{"type":["string","null"]},"opening_t":{"type":["number","null"]},"planned_in_t":{"type":["number","null"]},"planned_out_t":{"type":["number","null"]},"planned_closing_t":{"type":["number","null"]},"days_of_cover":{"type":["number","null"]}}}},
        "stacks":{"type":"array","items":{"type":"object","additionalProperties":false,"required":["port_stack_id","product_code","vessel_call_id","target_t","current_t","status","recipe","predicted_fe","predicted_sio2","predicted_al2o3","predicted_p"],
          "properties":{"port_stack_id":{"type":["string","null"]},"product_code":{"type":["string","null"]},"vessel_call_id":{"type":["string","null"]},"target_t":{"type":["number","null"]},"current_t":{"type":["number","null"]},"status":{"type":["string","null"]},"recipe":{"type":["string","null"]},"predicted_fe":{"type":["number","null"]},"predicted_sio2":{"type":["number","null"]},"predicted_al2o3":{"type":["number","null"]},"predicted_p":{"type":["number","null"]}}}},
        "vessels":{"type":"array","items":{"type":"object","additionalProperties":false,"required":["vessel_call_id","vessel_name","vessel_class","product_code","customer_code","cargo_t","status","laycan","port_stack_id","planned_load_complete","days_waiting"],
          "properties":{"vessel_call_id":{"type":["string","null"]},"vessel_name":{"type":["string","null"]},"vessel_class":{"type":["string","null"]},"product_code":{"type":["string","null"]},"customer_code":{"type":["string","null"]},"cargo_t":{"type":["number","null"]},"status":{"type":["string","null"]},"laycan":{"type":["string","null"]},"port_stack_id":{"type":["string","null"]},"planned_load_complete":{"type":["string","null"]},"days_waiting":{"type":["number","null"]}}}},
        "risks":{"type":"array","items":{"type":"object","additionalProperties":false,"required":["category","severity","note"],
          "properties":{"category":{"type":["string","null"]},"severity":{"type":["string","null"]},"note":{"type":["string","null"]}}}}
      }}}}',
    modelParameters => named_struct('max_tokens', 12000, 'temperature', 0.0),
    failOnError => false
  ) AS extraction
FROM t;
