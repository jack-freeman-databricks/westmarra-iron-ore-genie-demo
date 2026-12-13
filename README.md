# Westmarra Iron: a Genie One ontology demo for an iron ore supply chain

A complete, scripted Databricks demo of **Genie One** answering business questions across a whole mine-to-ship iron ore supply chain. It mixes structured data (certified metric views, curated Genie Agents), the **Genie Ontology** modeled layer (Discover domain, subdomains, 135 UC Pages, certification) and unstructured content (100 daily plan PDFs in a UC volume, Google Drive documents).

Everything is synthetic. Westmarra Iron, its sites, people, customers and vessels are fictional.

This is a personal demo project. It is not an official Databricks product and is not supported by Databricks.

![Discover: the Mining domain](docs/img/discover_mining_domain.png)

## The story

Westmarra Iron mines at four sites (Kurra Downs, Mt Tallis, Bindarra, Yelgan Creek), processes ore in four plants, rails it 412 km on a single-track railway with six rakes, and ships three products from Port Calder to five steel mills. A deterministic simulator produces 91 days of operations with planted events:

- **The lead story, a customer complaint.** A storm and a track washout cut Kurra Downs and Mt Tallis. The port raised high-silica Yelgan Creek ore in the Westmarra Fines blend to make laycans. The 24h plans predicted the blend was on spec using block-model grades, but the block model under-calls Yelgan silica. Two Setouchi Steel Works cargoes shipped over the silica limit and the customer sent a claim.
- **Rail and port bottlenecks.** A possession overrun with a rake out of service (rail is the binding constraint), and a car dumper failure (port unload is the binding constraint).
- **Optimistic plans.** The 24h plans assume more trains than rail delivers. The planners' notes keep citing a night-shift crew shortfall at the Wanbirri depot.

Asked about the complaint, Genie One walks the chain in one conversation: cargo, port stack, trains, mine sites, grade reconciliation, contract terms, and then a recommended blend from the blend optimiser.

![Value chain](docs/img/value_chain.png)

## What gets deployed

| Layer | What |
|---|---|
| Data | 49 conformed tables in 7 schemas (`wmi_ref`, `wmi_geology`, `wmi_mining`, `wmi_processing`, `wmi_supply_chain`, `wmi_planning`, `wmi_value_chain`) plus bronze in `wmi_raw`; every table and column commented; lineage keys `cargo_id <- port_stack_id <- train_trip_id <- tlo_event_id <- mine_stockpile_lot_id <- dig_block_id` |
| Pipelines | Declarative Automation Bundle with two Lakeflow pipelines: `westmarra-ops-pipeline` (Auto Loader landing -> bronze -> silver with expectations -> gold) and `westmarra-planning-pipeline` (plan PDFs -> `ai_parse_document` -> `ai_query` structured extraction -> plan tables -> plan vs actual and the value chain with its binding constraint) |
| Semantics | 17 certified metric views (YAML 1.1 with display names, synonyms, formats); 2 UC SQL functions (`fn_blend_options`, `fn_rail_capacity_whatif`) used as Genie trusted assets |
| Optimisation | 6 simulated rail schedule scenarios for the next fortnight, a 1,771-recipe blend grid (block-model vs measured grade basis), product option evaluation |
| Genie | 7 Genie Agents, one per value-chain function, tagged to subdomains; the planning agent has the plan PDF volume attached (content search, Agent mode) |
| Ontology | Discover domain `Mining` with subdomains Geology, Mining Operations, Processing, Supply Chain; 135 published Pages with diagrams, metric view mappings and asset links; 34 table wikis; domain descriptions; 161 domain-tagged assets |
| BI | 7 AI/BI dashboards on native metric-view datasets, 39 saved queries |
| Documents | 100 daily 24h plan PDFs + Excel workbooks, 13 weekly meeting minutes, an incident report, operating rules, contract schedule and the customer claim letter, in a UC volume and (optionally) Google Drive as native Docs/Sheets |
| Ops | Weekly snippet warm-up job (paused) that exercises the agents and saved queries so the Genie Ontology learns from real usage |

## Prerequisites

- A Databricks workspace (AWS tested) with Unity Catalog, serverless SQL and serverless Lakeflow pipelines, and the Databricks CLI (v0.270+) authenticated: `databricks auth login --profile <name>`.
- A catalog you can create schemas in.
- Foundation Model APIs with a model that supports batch `ai_query` (default `databricks-claude-sonnet-4-5`) and `ai_parse_document`.
- Genie One and the Genie Ontology enabled. Workspace previews: **Genie One**, **Genie Ontology**, **Analyze Files in Volumes with Genie Agents**, **Agent mode**. The Pages REST API enabled for the account.
- A Discover domain named `Mining` with subdomains `Geology`, `Mining Operations`, `Processing`, `Supply Chain`, or permission to create them (`setup/create_domains.py`). Domains and Pages are account-scoped, so one account holds one copy of this demo.
- Python 3.11+ locally: `pip install -r requirements.txt`.
- Optional, for Google Drive publishing: `gcloud auth application-default login` with Drive scope.

## Deploy

```bash
git clone <this repo> && cd westmarra-iron-ore
pip install -r requirements.txt
cp deploy.example.yaml deploy.yaml        # set profile, catalog, warehouse_id, account_id, google_drive
python3 setup/check_prereqs.py            # read-only checks
python3 setup/create_domains.py           # only if the Mining domain and subdomains don't exist yet
./build_all.sh                            # first deployment, about 60 minutes
```

`build_all.sh` steps: 0 prerequisites, schemas, volumes · 1 simulate · 2 catalog check · 3 landing extracts · 4 pipeline SQL · 5 deploy bundle · 6 ops pipeline · 7 documents · 8 publish to volume and Drive · 9 verify documents · 10 planning pipeline · 11 optimisation · 12 UC functions · 13 metric views · 14 domain tags · 15 Genie Agents · 16 dashboards and queries · 17 diagrams, Pages, domain text · 18 wikis · 19 warm-up job · 20 demo guide.

Resume with `FROM=<step> ./build_all.sh`. Refresh data only with `ONLY_DATA=1 ./build_all.sh`. Shift the story so it ends near your demo date with `WMI_AS_OF=YYYY-MM-DD ./build_all.sh`: all dates, documents, plans and Pages move together.

### After the build (UI)

1. **Certify the Pages**: there is no API for Page certification. Run `python3 pages/prepare_certify.py`, open any Page, paste `output/certify_pages.js` into the browser DevTools console, then run `await __wmiRun(0, 45)`, `(45, 90)`, `(90, 135)`.
2. **Connect Google Drive in Genie One** as the presenter (Genie One home, `+`, Google Drive). This is per-user OAuth. The Drive connector reads native Docs/Sheets only; the plan PDFs are reached through the planning agent's volume.
3. Optionally unpause the `westmarra-snippet-warmup` job in the weeks before the demo.
4. Read the generated `DEMO_GUIDE.md` (also copied to the `wmi_admin.demo_guide` volume, which is deliberately outside the domain because it gives away the story) and run `python3 verify/genie_one_evals.py` to check Genie One end to end.

## Demo script

1. "Setouchi Steel Works sent us a quality claim, it's in my Drive. Are they right?"
2. "Where did the silica in those two cargoes come from? Trace them back through the port stacks to the mine sites."
3. "Why was so much Yelgan Creek ore going into Westmarra Fines at that time?"
4. "Did the short-term planners know they were taking a quality risk? What did the 24h plans say?"
5. "Why did the blends look fine on paper but ship high in silica?" then "Is the block model the problem at Yelgan Creek? Show me the F1 factors for silica by site."
6. "What do we actually owe Setouchi under their contract, and what should we tell them?"
7. "Recommend a Westmarra Fines blend under 4.5% silica that still uses at least 8% Yelgan Creek ore." then "Should we launch a mid-grade product for Yelgan Creek ore?"

Second act: weekly bottlenecks across the chain, the planners' reasons for missing the rail plan, checking them against the crew roster, and proposing a rail schedule around planned maintenance.

## Repository layout

| Path | Purpose |
|---|---|
| `model/westmarra.yaml` | Single source of truth: sites, assets, products, specs, customers, contracts, planted events, scenarios |
| `model/catalog.yaml` | Table and column comments, synonyms, grain, keys, source systems, expectations |
| `sim/` | Simulator (`engine.py`), 24h planner (`planner.py`), table builder, optimisation (scenarios, blend grid, product options) |
| `pipelines/` | Landing writer, pipeline SQL generator, hand-written gold and planning SQL (`${catalog}` substituted by the bundle) |
| `semantic/` | Metric view definitions and builder, SQL functions, domain tagging |
| `genie/` | Genie Agent definitions and builder, Genie Agents API and Genie One MCP clients |
| `docs/` | Plan PDF/xlsx renderer, Drive document generator, publisher, verification, demo guide generator |
| `pages/` | Page catalogue and builder, diagrams, wikis, domain text, certification helper |
| `dashboards/` | Dashboard and saved query builders, dashboard tagging |
| `jobs/` | Snippet warm-up notebook |
| `setup/` | Prerequisite check, schema and domain creation, teardown |
| `verify/` | Catalog checks and Genie One acceptance tests |

## Customising

- Change sites, capacities, products, specs, customers or contract terms in `model/westmarra.yaml`; rebuild.
- Change or add planted events in the `events` section (day index from the window start). The planner, documents and data all follow.
- The tables and comments follow `model/catalog.yaml`; `verify/check_catalog.py` fails if a column has no comment.

## Notes and known limitations

- Genie One often answers straight from the certified metric views without routing to a Genie Agent; that's expected.
- Genie Ontology learned snippets are mined roughly weekly; the modeled layer (Pages, certified metric views, curated agents) carries the demo without them.
- The Page UI shows the API asset-link category `SOURCE` under "Related Assets" (and vice versa); `pages/build_pages.py` accounts for it. Page-to-Page links are in the Page bodies because Page-type asset links can render "Inaccessible" in large accounts.
- Wikis on pipeline-managed tables can be dropped by a full pipeline refresh; step 18 re-applies them.
- Pipeline-internal `__materialization_*` tables are never domain-tagged.

## Teardown

```bash
python3 setup/teardown.py --yes [--drive] [--keep-pages]
```

Removes agents, dashboards, queries, Pages, bundle resources and the `wmi_*` schemas (and the Drive folder with `--drive`). It never deletes the Discover domain.
