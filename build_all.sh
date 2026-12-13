#!/usr/bin/env bash
# Westmarra Iron demo: full, re-runnable build into the workspace/catalog in deploy.yaml.
#   ./build_all.sh                        everything (first deployment ~60 min)
#   FROM=7 ./build_all.sh                 resume from a step
#   ONLY_DATA=1 ./build_all.sh            data refresh only (skip Pages, dashboards, queries: their definitions don't depend on the data)
#   WMI_AS_OF=2027-03-31 ./build_all.sh   shift the whole story so it ends on that date
set -euo pipefail
cd "$(dirname "$0")"
P=$(python3 -c "import config; print(config.PROFILE)")
CAT=$(python3 -c "import config; print(config.CATALOG)")
MODEL=$(python3 -c "import config; print(config.EXTRACTION_MODEL)")
DRIVE=$(python3 -c "import config; print('1' if config.GDRIVE.get('enabled') else '0')")
FROM=${FROM:-0}
ONLY_DATA=${ONLY_DATA:-0}
VARS="--var catalog=$CAT --var extraction_model=$MODEL"
echo "profile=$P catalog=$CAT model=$MODEL drive=$DRIVE"

run(){ local n=$1; shift; local title=$1; shift; if (( n >= FROM )); then echo; echo "=== $n $title"; "$@"; fi; }
content(){ local n=$1; shift; if (( ONLY_DATA == 0 )); then run "$n" "$@"; fi; }
pipeline(){ local out; out=$(databricks bundle run "$1" --full-refresh-all --profile $P $VARS 2>&1 || true); echo "$out" | grep -E "COMPLETED|FAILED|Error" | tail -3 || true
            if echo "$out" | grep -qE "is FAILED|update failed"; then echo "pipeline $1 failed"; exit 1; fi; }
drive(){ if [[ "$DRIVE" == "1" ]]; then "$@"; else echo "google_drive.enabled is false: volume only"; fi; }

run 0  "prerequisites, schemas, volumes"    bash -c "python3 setup/check_prereqs.py | tail -3 && python3 setup/create_schemas.py | tail -12"
run 1  "simulate + conformed tables"        bash -c "python3 sim/build_tables.py | tail -3"
run 2  "catalog check"                      bash -c "python3 verify/check_catalog.py | tail -2"
run 3  "landing extracts -> volume"         python3 pipelines/write_landing.py
run 4  "pipeline SQL"                       python3 pipelines/codegen.py
run 5  "deploy bundle"                      bash -c "databricks bundle deploy --profile $P $VARS 2>&1 | tail -1"
run 6  "ops pipeline (full refresh)"        pipeline wmi_ops_pipeline
run 7  "documents (IOP PDFs, Drive docs)"   bash -c "python3 docs/render_iop.py | tail -2 && python3 docs/drive_docs.py | tail -2"
run 8  "publish to volume (+ Google Drive)" bash -c "python3 docs/publish.py volume | tail -2"
run 8  "publish to Google Drive"            drive bash -c "python3 docs/publish.py drive | tail -2"
run 9  "verify documents"                   bash -c "python3 docs/verify_docs.py | tail -4"
run 10 "planning pipeline (full refresh)"   pipeline wmi_planning_pipeline
run 11 "optimisation (scenarios, blends)"   bash -c "python3 sim/optimise.py | tail -3 && python3 sim/optimise.py --load"
run 12 "UC functions"                       python3 semantic/build_functions.py
run 13 "metric views"                       bash -c "python3 semantic/build_metric_views.py | tail -3"
run 14 "domain tags (schemas, tables, volumes)" python3 semantic/assign_domains.py
run 15 "Genie Agents (create / update)"     bash -c "python3 genie/build_agents.py | tail -9"
content 16 "dashboards + saved queries"      bash -c "python3 dashboards/build_dashboards.py | tail -3 && python3 dashboards/build_queries.py | tail -2 && python3 dashboards/tag_dashboards.py | tail -2"
content 17 "diagrams + Pages + domain text"  bash -c "python3 pages/diagrams.py | tail -2 && python3 pages/build_pages.py | tail -4 && python3 pages/domain_polish.py | tail -2"
run 18 "wikis (pipeline refreshes can drop them)" bash -c "python3 pages/build_wikis.py 2>&1 | tail -3"
run 19 "warm-up job config + redeploy"      bash -c "python3 jobs/make_warmup_config.py && databricks bundle deploy --profile $P $VARS 2>&1 | tail -1"
run 20 "demo guide -> wmi_admin.demo_guide" python3 docs/write_demo_guide.py
echo; echo "build complete. UI steps: README.md (certify Pages, connect Google Drive in Genie One)."
