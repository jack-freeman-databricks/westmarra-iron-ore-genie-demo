# Westmarra Iron: an AI-ready iron ore supply chain on Databricks

**Ask one question about a customer complaint and watch Genie One walk the whole supply chain, from a cargo back to the block model, using governed data, business definitions and documents.**

![Westmarra Iron value chain](docs/img/value_chain.png)

## The problem: a supply chain nobody can see end to end

An iron ore business is one long chain: pits, crushing and screening plants, train load-outs, hundreds of kilometres of single-track railway, port car dumpers, stockyards, blending, and ships to steel mills on the other side of the world. Each link is run by a different team, from a different system, against a different plan.

That is where value leaks:

- **Problems travel, but data doesn't.** A track possession overruns, so trains stop. Mine stockpiles fill and plants are blocked. Port stocks drain, vessels wait at anchor and demurrage starts. Each team sees only its own symptom, in its own system.
- **The plan lives in documents.** Short-term plans, shift handovers, meeting minutes and customer correspondence sit in PDFs, spreadsheets and email. The reasons behind a decision ("we accepted the quality risk to make the laycan") are rarely in any database.
- **Quality surprises arrive late.** Blends are designed on block-model grades. If the model under-calls a contaminant, the blend looks fine on paper and ships off-spec, and the first anyone hears of it is a claim from the customer weeks later.
- **Everyone means something slightly different.** Is plan compliance capped or uncapped? Wet or dry tonnes? Which assay is final? When definitions differ, cross-functional answers take days of reconciling spreadsheets.

The questions that matter most ("Why did we miss plan? Where is the bottleneck? Why is this customer unhappy? What should we do next week?") cross every boundary in the business, and they are the hardest to answer.

## Why it's worth solving

In a rail-constrained chain, small gains compound across every downstream stage:

- **Throughput.** One extra 28,300 t train a week is about 1.5 Mt a year, roughly US$135M of revenue at the demo's reference price. Knowing which stage is actually the binding constraint, week by week, is where that starts.
- **Demurrage.** Every vessel waiting for cargo costs tens of thousands of dollars a day. Seeing the stockyard run down before the ships arrive turns demurrage from a month-end surprise into a planning decision.
- **Quality penalties and claims.** In the demo, two off-spec cargoes cost about US$197k in contract penalties, and the customer claims more than three times that. Tracing the cause in minutes, and knowing what the contract actually says, changes that conversation.
- **Plan credibility.** When plans consistently over-promise (in the demo, rail plans run about 17% ahead of what's delivered), every downstream commitment inherits the error. Seeing plan bias by stage, and the reasons planners give for it, fixes the plan rather than the symptom.
- **Speed.** Answers that used to take a week of cross-team analysis come back in one conversation, with the evidence attached.

These figures come from the synthetic Westmarra Iron data and its assumptions. They're illustrative, but the mechanics are the same in any real operation.

## How an ontology helps

An AI assistant is only as good as its understanding of the business. Pointing a language model at hundreds of tables produces confident answers to the wrong question. The **Genie Ontology** gives Genie One a governed, business-aware map of the organisation:

| Ontology layer | What it gives Genie One | In this demo |
|---|---|---|
| **Domains and subdomains** | Where things live and who owns them | A `Mining` domain with Geology, Mining Operations, Processing and Supply Chain subdomains, with every asset tagged to its node |
| **Pages** (governed business definitions) | What terms mean, how they're calculated, which rules apply | 135 Pages, such as Plan Compliance, Train Cycle Time, Stockyard Days of Cover, Laytime & Demurrage, F1 Factor and Blend Recipe, each linked to the metric that measures it |
| **Certified metric views** | One trusted calculation for every KPI | 17 metric views, from mine production to cargo value |
| **Curated Genie Agents** | Domain experts Genie One can hand questions to | 7 agents, one per function, including a planning agent that reads the 24h plan PDFs |
| **Lineage keys and documents** | The ability to follow a problem upstream and read the context behind it | Cargo → port stack → train → load-out → stockpile lot → dig block, plus plans, minutes and customer letters |
| **Learned knowledge** | Patterns Genie picks up from how people actually use the data | Mined from the agents, dashboards and saved queries over time |

Because it's built on Unity Catalog, the same permissions, lineage and certification that govern the data also govern what Genie One can see and say. Answers cite the Pages, agents and queries they used, so people can check the working.

## The demo

### Westmarra Iron

A fictional Pilbara-style iron ore producer, about 62 Mtpa:

- **Mines:** Kurra Downs, Mt Tallis, Bindarra (wet beneficiation, on a single-train spur) and the Yelgan Creek satellite pit, which is still ramping up
- **Rail:** the 412 km single-track Westmarra Railway, with 6 rakes, crossing loops and a crew changeover depot at Wanbirri Junction
- **Port:** Port Calder, with two car dumpers, stockyard blending and two berths
- **Products and customers:** three products shipped to five steel mills under contracts with quality penalties

A deterministic simulator generates 91 days of operations with real knock-on effects between stages, plus 100 daily 24h operations plans (as PDFs and Excel workbooks), weekly meeting minutes, an incident report and a customer claim letter.

### The story

**The lead story: a customer complaint.** Setouchi Steel Works writes in to say their last two cargoes were high in silica. In one conversation, Genie One:

1. reads the claim letter in Google Drive and checks it against the cargo assays and the contract;
2. traces the silica back through the port stacks and the trains to the mine sites;
3. finds why the blend changed: a storm and a rail washout cut the two big mines, so the port leant on high-silica Yelgan Creek ore to make the laycans;
4. reads the 24h plans and finds the planners knew: the blend was predicted on spec using block-model grades, and the risk was accepted to avoid demurrage;
5. shows why it looked fine on paper: the block model under-calls silica at Yelgan Creek (F1 factor about 1.17);
6. works out what's actually owed under the contract and what to tell the customer;
7. recommends a blend for the next fortnight that stays on spec, and whether a new mid-grade product would be worth more.

**The second act: bottlenecks and plans.** Where was the binding constraint each week? Why do the rail plans keep over-promising? (The planners keep citing a night-shift crew shortfall, and the crew roster confirms it.) And what rail schedule should run around next week's planned maintenance, with six simulated options compared on throughput and cost?

### Questions to try

1. "Setouchi Steel Works has sent us a quality claim, it's in Google Drive. Find it and tell me whether they're right."
2. "Where did the silica in those two cargoes come from? Trace them back through the port stacks to the mine sites."
3. "Why was so much Yelgan Creek ore going into Westmarra Fines at that time?"
4. "Did the short-term planners know they were taking a quality risk with the WMF blend in November? What did the 24h plans say?"
5. "Is the block model the problem at Yelgan Creek? Show me the F1 factors for silica by site."
6. "What do we actually owe Setouchi Steel Works under their contract for those two cargoes, and what should we tell them?"
7. "Recommend a Westmarra Fines blend for the next fortnight that stays under 4.5% silica but still uses at least 8% Yelgan Creek ore."
8. "Across the whole supply chain, where was the bottleneck each week over the last quarter?"
9. "CD1 has planned maintenance next week. Propose a rail schedule for the next fortnight and compare the options on throughput and cost."
10. "What does Plan Compliance mean at Westmarra and how is it calculated?"

![Discover: the Mining domain](docs/img/discover_mining_domain.png)

### What's under the hood

| Layer | What gets deployed |
|---|---|
| **Data** | 49 tables across mining, processing, rail, port, shipping, planning and reference data, with every table and column documented |
| **Pipelines** | Two Lakeflow pipelines in a Declarative Automation Bundle: source-system extracts through bronze, silver (with data quality expectations) and gold; and 24h plan PDFs turned into structured plan tables with `ai_parse_document` and `ai_query` |
| **Semantic layer** | 17 certified metric views, plus two SQL functions used as trusted assets: a blend optimiser and a rail capacity what-if |
| **Optimisation** | Six simulated rail schedules for the next fortnight, a 1,771-recipe blend grid on both block-model and measured grades (220 recipes pass on paper but fail on measured grades), and a product option evaluation |
| **Genie** | 7 Genie Agents, one per function, each tagged to its subdomain; the planning agent searches the plan PDFs |
| **Ontology** | The Mining domain and subdomains, 135 Pages with diagrams and links to their metrics, agents and source documents, and 34 table wikis |
| **BI** | 7 AI/BI dashboards on the metric views and 39 saved queries |
| **Documents** | Plan PDFs in a Unity Catalog volume; operating rules, the contract schedule, meeting minutes and the claim letter as Google Docs and Sheets that Genie One reads live |

![A Page: the value chain hub](docs/img/page_value_chain_hub.png)

![Mine-to-Ship dashboard](docs/img/dashboard_overview.png)

![Westmarra Railway](docs/img/rail_network.png)

## Install it in your workspace

### Prerequisites

- A Databricks workspace with Unity Catalog, serverless SQL and serverless Lakeflow pipelines (built and tested on AWS).
- A catalog you can create schemas in.
- Foundation Model APIs with a model that supports batch `ai_query` (default `databricks-claude-sonnet-4-5`), and `ai_parse_document`.
- Genie One and the Genie Ontology enabled. Turn on these workspace previews: **Genie One**, **Genie Ontology**, **Analyze Files in Volumes with Genie Agents** and **Agent mode**. The Pages REST API needs to be enabled for the account.
- A Discover domain named `Mining` with the subdomains `Geology`, `Mining Operations`, `Processing` and `Supply Chain`, or permission to create them. Domains and Pages are account-wide, so an account holds one copy of the demo.
- The Databricks CLI (v0.270 or later), authenticated with `databricks auth login --profile <name>`, and Python 3.11+.
- Optional: `gcloud auth application-default login` with Drive scope, to publish the Google Drive documents.

### Deploy

```bash
git clone https://github.com/jack-freeman-databricks/westmarra-iron-ore-genie-demo.git
cd westmarra-iron-ore-genie-demo
pip install -r requirements.txt
cp deploy.example.yaml deploy.yaml        # set profile, catalog, warehouse_id, account_id, google_drive
python3 setup/check_prereqs.py            # read-only checks
python3 setup/create_domains.py           # only if the Mining domain and subdomains don't exist yet
./build_all.sh                            # first deployment takes about an hour
python3 setup/grant_access.py             # optional: share the demo (view/run) with everyone in the workspace
```

`build_all.sh` runs: prerequisites and schemas, simulation, landing extracts, pipeline SQL, bundle deploy, ops pipeline, documents, publishing to the volume and Drive, document checks, planning pipeline, optimisation, SQL functions, metric views, domain tags, Genie Agents, dashboards and queries, diagrams and Pages, wikis, the warm-up job, and a presenter guide.

- Resume from a step with `FROM=<step> ./build_all.sh`.
- Refresh only the data with `ONLY_DATA=1 ./build_all.sh`.
- Move the whole story so it ends near your demo date with `WMI_AS_OF=YYYY-MM-DD ./build_all.sh`. Dates, documents, plans and Pages all move together.

### After the build

1. **Certify the Pages** (there's no API for this yet): run `python3 pages/prepare_certify.py`, open any Page, paste `output/certify_pages.js` into the browser console, then run `await __wmiRun(0, 45)`, `(45, 90)` and `(90, 135)`.
2. **Connect Google Drive in Genie One** as the presenter: the `+` at the bottom left of the prompt box, then Google Drive. Each user connects their own account. The Drive connector reads Google Docs and Sheets; the plan PDFs are reached through the planning agent's volume.
3. **Read `DEMO_GUIDE.md`**, which the build generates. A copy also goes to the `wmi_admin.demo_guide` volume, deliberately outside the domain because it gives away the story.
4. **Check Genie One end to end** with `python3 verify/genie_one_evals.py`.
5. In the weeks before a demo, you can unpause the `westmarra-snippet-warmup` job so the ontology learns from real usage.

### Make it your own

- Change sites, capacities, products, specifications, customers or contract terms in `model/westmarra.yaml`, then rebuild.
- Change or add events (outages, weather, possessions) in the `events` section. The plans, documents and data all follow.
- Table and column documentation lives in `model/catalog.yaml`; `verify/check_catalog.py` fails if anything is undocumented.

### Repository layout

| Path | Purpose |
|---|---|
| `model/` | The company (`westmarra.yaml`) and the data catalog (`catalog.yaml`) |
| `sim/` | Supply chain simulator, 24h planner, table builder, optimisation |
| `pipelines/` | Landing writer, pipeline SQL generator, gold and planning SQL |
| `semantic/` | Metric views, SQL functions, domain tagging |
| `genie/` | Genie Agent definitions and builder, Genie Agents API and Genie One MCP clients |
| `docs/` | Plan PDF and Excel renderer, Google Drive documents, publishing, verification, presenter guide |
| `pages/` | Page catalogue and builder, diagrams, wikis, domain descriptions, certification helper |
| `dashboards/` | Dashboards and saved queries |
| `jobs/` | Snippet warm-up job |
| `setup/` | Prerequisite check, schemas, domains, access grants, teardown |
| `verify/` | Catalog checks and Genie One acceptance tests |

### Remove it

```bash
python3 setup/teardown.py --yes [--drive] [--keep-pages]
```

This removes the agents, dashboards, queries, Pages, pipelines, job and schemas (and the Drive folder with `--drive`). It never deletes the Discover domain.

## Notes

- Genie One often answers straight from the certified metric views without handing off to a Genie Agent. That's expected; the Page citations show what it relied on.
- Learned ontology knowledge builds up over roughly weekly cycles. The modeled layer (Pages, certified metric views, curated agents) carries the demo without it.
- Some of the features used here (Genie Ontology, content search over volumes, the Pages and wikis APIs) are in preview and may change.
- Everything is synthetic. Westmarra Iron, its sites, people, customers and vessels are fictional.

## Data collection

To improve users' experience and this asset's quality, the AI/BI dashboards capture views (an invisible image at the bottom of their first page). This information is captured for product improvement only, not for marketing purposes, and doesn't contain PII: the email of Databricks users is hashed, and nobody else's is sent. By using this asset, you consent to this data collection. If you wish to disable it, delete the tracking image widget from the dashboard, or remove the tracking widget (`TRACKING_PIXEL`) from `dashboards/build_dashboards.py` before you build.

This is a personal demo project. It is not an official Databricks product and is not supported by Databricks.
