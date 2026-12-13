"""Generate DEMO_GUIDE.md for this deployment (links + IDs from the registries) and publish it, with
VERIFICATION.md, to the demo-guide volume (outside the Mining domain, so Genie One never uses it as context:
the guide gives away the story).

Usage: python docs/write_demo_guide.py [--no-upload]
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402

OUT = ROOT / "DEMO_GUIDE.md"


def load(p):
    p = ROOT / p
    return json.loads(p.read_text()) if p.exists() else {}


def main(upload=True):
    ag = load("output/registry_agents.json").get("agents", {})
    nodes = load("output/registry_agents.json").get("nodes", {})
    dash = load("output/registry_dashboards.json")
    pages = load("output/registry_pages.json")
    drive = load("docs/drive_manifest.json")
    h, o = C.HOST, C.WORKSPACE_ID
    hubs = [p for p in pages if any(k in p for k in ("Overview", "Value Chain", "Company Profile", "Rail Network Overview", "Port Calder Overview"))]
    natives = [i for i in drive.get("items", []) if not i["name"].startswith("IOP-")]
    L = [
        "# Westmarra Iron: Genie One ontology demo guide", "",
        f"Generated {dt.date.today()} for `{h}` (catalog `{C.CATALOG}`). Synthetic company and data. **Contains the story and the answers: keep out of the Mining domain and out of any Genie Agent.**", "",
        "## What this demo shows", "",
        "Genie One answering business questions across a whole iron ore supply chain (mine, processing, rail, port, shipping) by combining "
        "certified metric views, curated Genie Agents, UC Pages (the business ontology), 24h plan PDFs in a UC volume and live Google Drive documents. "
        "The audience watches Genie One walk the chain: from a customer complaint, through the port stack, the trains and the mine sites, to the block model.", "",
        "## The company", "",
        "Westmarra Iron (fictional): Kurra Downs, Mt Tallis, Bindarra (wet beneficiation, on the Bindarra Spur) and the Yelgan Creek satellite; "
        "the 412 km single-track Westmarra Railway (6 rakes, Wanbirri Junction crew depot at km 205); Port Calder (car dumpers CD1/CD2, stockyard, berths B1/B2). "
        "Products WMF (61% Fe fines), WML (lump), BBF (58% fines); WMG mid-grade proposed. Customers: Huaxin Coastal Steel, Jiangbei Iron & Steel, "
        "Nanhai Metallurgical Group, Setouchi Steel Works, Hanbit Steel.", "",
        "## Planted stories (what the data contains)", "",
        "| Story | What happened | Where it shows |", "|---|---|---|",
        "| Setouchi complaint (lead) | Storm + S9 washout (9 to 11 Nov) cut Kurra Downs and Mt Tallis; port raised Yelgan to 22% and Bindarra to 16% of WMF; plans predicted 4.42% SiO2 on block-model grades; two Setouchi cargoes shipped at 4.63% and 4.74% (CG-0078 Cape Numbat, CG-0084 Coral Galah), USD 197k contract penalty; Setouchi's letter claims USD 769k on discharge-port assays plus consequential loss (excluded by contract) | Drive letter, Shipping, Port stacks, Rail, Planning PDFs (Rev B notes), Geology F1 (Yelgan SiO2 ~1.17) |",
        "| October rail | S6 possession overran 36 to 72 h (12 to 15 Oct) and rake R05 out 8 days: rail is the binding constraint, Bindarra plant blocked | Rail, Processing, value chain |",
        "| CD2 outage | Car dumper CD2 gearbox failure, 82 h (27 to 30 Oct): port unload is the binding constraint | Port, value chain, incident report |",
        "| Plan optimism | 24h plans assume about 6.2 trains/day, rail delivers about 5.2 (Plan Bias ~17%); planners keep citing the Wanbirri night crew shortfall | Planning PDFs + risk notes, crew roster, rail delays |",
        "", "## Demo script (Genie One)", "",
        "1. \"Setouchi Steel Works sent us a quality claim, it's in my Drive. Are they right?\" (needs Drive connected; otherwise: \"Setouchi Steel Works says their last two cargoes from us were high in silica. Are they right, and by how much?\")",
        "2. \"Where did the silica in those two cargoes come from? Trace them back through the port stacks to the mine sites.\"",
        "3. \"Why was so much Yelgan Creek ore going into Westmarra Fines at that time?\"",
        "4. \"Did the short-term planners know they were taking a quality risk with the WMF blend in November? What did the 24h plans say?\"",
        "5. \"Why did the Westmarra Fines blends look fine on paper but ship high in silica?\" then \"Is the block model the problem at Yelgan Creek? Show me the F1 factors for silica by site.\"",
        "6. \"What do we actually owe Setouchi Steel Works under their contract for those two cargoes, and what should we tell them?\"",
        "7. \"Recommend a Westmarra Fines blend for the next fortnight that stays under 4.5% silica but still uses at least 8% Yelgan Creek ore.\" then \"Should we launch a mid-grade product for Yelgan Creek ore?\"",
        "8. Stretch: \"Draft the reply to Setouchi as a Google Doc.\"", "",
        "Second act: \"Across the whole supply chain, where was the bottleneck each week over the last quarter?\" → \"What reasons do our planners give most often for missing the rail plan?\" → \"Is that real? Check the crew roster and the rail delays.\" → \"CD1 has planned maintenance next week. Propose a rail schedule for the next fortnight and compare the options.\"", "",
        "## Before you present", "",
        "1. Genie One home → `+` → Google Drive → sign in with your own account (per-user OAuth). The Drive connector reads native Docs/Sheets only; plan PDFs are reached through the Planning agent's volume.",
        "2. Dry-run questions 1 to 7. Run `python3 verify/genie_one_evals.py` for the automated check.",
        "3. If the demo is weeks away, rebuild with `WMI_AS_OF=<two weeks before the demo> ./build_all.sh` so \"last quarter\" questions land, and keep the `westmarra-snippet-warmup` job running weekly.", "",
        "## Assets in this deployment", "",
        f"- Discover: {h}/search/discover?q=domain%3AMining&o={o}",
        f"- Catalog: `{C.CATALOG}` schemas `wmi_ref`, `wmi_geology`, `wmi_mining`, `wmi_processing`, `wmi_supply_chain`, `wmi_planning`, `wmi_value_chain` (bronze in `wmi_raw`, not in the domain)",
        f"- Plan PDFs volume: `{C.CATALOG}.wmi_planning.iop_documents`", "",
        "Genie Agents:", "", "| Agent | Domain node | Link |", "|---|---|---|"]
    L += [f"| {t} | {nodes.get(t, '')} | {h}/genie/rooms/{sid}?o={o} |" for t, sid in ag.items()]
    L += ["", "Dashboards:", "", "| Dashboard | Link |", "|---|---|"]
    L += [f"| {t} | {h}/dashboardsv3/{i}/published?o={o} |" for t, i in dash.get("dashboards", {}).items()]
    L += ["", f"Pages: {len(pages)} published. Hub Pages:", ""]
    L += [f"- {t}: {h}/discover/pages/{pid}?o={o}" for t, pid in pages.items() if t in hubs]
    if drive:
        L += ["", f"Google Drive folder: {drive['root']['url']}", ""]
        L += [f"- {i['name']}: {i['url']}" for i in natives]
    L += ["", "## Rebuild", "", "`./build_all.sh` (about 40 min) then, only if definitions changed: `python3 pages/build_pages.py`, `python3 dashboards/build_dashboards.py`, `python3 dashboards/build_queries.py`. Details in README.md / RUNBOOK.md.", ""]
    OUT.write_text("\n".join(L))
    print(f"wrote {OUT}")
    if upload:
        vol = f"/Volumes/{C.CATALOG}/{C.ADMIN_SCHEMA}/demo_guide"
        for f in ("DEMO_GUIDE.md", "VERIFICATION.md"):
            if (ROOT / f).exists():
                subprocess.run(["databricks", "fs", "cp", "--overwrite", str(ROOT / f), f"dbfs:{vol}/{f}", "--profile", C.PROFILE], check=True, capture_output=True)
        print(f"published to {vol}")


if __name__ == "__main__":
    main(upload="--no-upload" not in sys.argv)
