"""Publish UC wikis (Beta) for every Westmarra metric view and the key tables (re-runnable).

API (probed 2026-12-03): PATCH /api/2.0/knowledge/tables/{full_name}/page?update_mask=body,description,state
Usage: python pages/build_wikis.py
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml
from databricks.sdk import WorkspaceClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402
from pages.catalogue import PAGES  # noqa: E402
from pages.diagrams import url as diagram_url  # noqa: E402
from semantic.metric_views import MVS  # noqa: E402

w = WorkspaceClient(profile=C.PROFILE)
CAT = yaml.safe_load((ROOT / "model" / "catalog.yaml").read_text())["tables"]
PAGE_IDS = json.loads((ROOT / "output" / "registry_pages.json").read_text())
K = C.CATALOG
TABLES = [f"{K}.wmi_value_chain.gold_value_chain_daily", f"{K}.wmi_planning.gold_plan_vs_actual_daily", f"{K}.wmi_planning.gold_iop_extraction_check",
          f"{K}.wmi_geology.geo_reconciliation_monthly", f"{K}.wmi_supply_chain.sc_train_trip", f"{K}.wmi_supply_chain.sc_rail_delay_event",
          f"{K}.wmi_supply_chain.sc_vessel_call", f"{K}.wmi_supply_chain.sc_cargo_settlement", f"{K}.wmi_supply_chain.sc_port_stack",
          f"{K}.wmi_supply_chain.sc_port_stack_build", f"{K}.wmi_processing.pr_train_loadout", f"{K}.wmi_processing.pr_plant_hourly",
          f"{K}.wmi_mining.mo_shift_production", f"{K}.wmi_planning.plan_iop_header", f"{K}.wmi_planning.plan_iop_risk_note",
          f"{K}.wmi_supply_chain.blend_candidate_grid", f"{K}.wmi_supply_chain.rail_scenario_kpi_daily"]
DIAG = {"wmi_value_chain": "value_chain", "wmi_planning": "planning_cycle", "wmi_geology": "grade_reconciliation", "wmi_mining": "time_usage_model",
        "wmi_processing": "plant_flowsheets", "wmi_supply_chain": "port_layout"}
DIAG_TABLE = {"sc_train_trip": "cycle_time_components", "sc_rail_delay_event": "rail_network", "rail_scenario_kpi_daily": "rail_network",
              "mv_rail_performance": "cycle_time_components", "mv_rail_delays": "rail_network", "mv_rail_scenarios": "rail_network",
              "sc_cargo_settlement": "product_specs", "mv_cargo_quality_value": "product_specs", "mv_product_options": "product_specs", "blend_candidate_grid": "product_specs"}


def comments(fqn):
    cat, sch, tab = fqn.split(".")
    t = C.sql(f"SELECT comment FROM {cat}.information_schema.tables WHERE table_schema = '{sch}' AND table_name = '{tab}'")["rows"]
    cols = C.sql(f"SELECT column_name, data_type, comment FROM {cat}.information_schema.columns WHERE table_schema = '{sch}' AND table_name = '{tab}' ORDER BY ordinal_position")["rows"]
    return (t[0][0] if t else "") or "", cols


def related(name):
    out = []
    for p in PAGES:
        if any(m == name for m, _ in p["mv"]) or any(t.endswith("." + name) for t in p["tables"]):
            out.append(p["title"])
    return out[:10]


def page_links(titles):
    return [f"- [{t}]({C.HOST}/discover/pages/{PAGE_IDS[t]})" for t in titles if t in PAGE_IDS]


def short(t, n=240):
    t = (t or "").replace("Synthetic data for the Westmarra Iron demo.", "").replace("Synthetic Westmarra Iron demo data.", "").strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " ..."


def mv_wiki(mv):
    fqn = f"{K}.{mv['schema']}.{mv['name']}"
    g = next((x[0] for x in mv["fields"] if not x[0].startswith("production_")), mv["fields"][0][0])
    m1, m2 = mv["measures"][0][0], mv["measures"][min(1, len(mv["measures"]) - 1)][0]
    d = DIAG_TABLE.get(mv["name"], DIAG[mv["schema"]])
    body = [f"# {mv['name']}", "", mv["comment"], "", f"![{d}]({diagram_url(d)})", "",
            "## How to query", "", "Metric views are queried with `MEASURE()` and `GROUP BY` the fields:", "",
            f"```sql\nSELECT {g}, MEASURE({m1}) AS {m1}, MEASURE({m2}) AS {m2}\nFROM {fqn}\nGROUP BY {g}\nORDER BY {g}\n```", "",
            "## Fields", "", "| Field | Label | Meaning |", "|---|---|---|"] + [f"| `{x[0]}` | {x[2]} | {x[3]} |" for x in mv["fields"]] + ["",
            "## Measures", "", "| Measure | Label | Meaning |", "|---|---|---|"] + [f"| `{x[0]}` | {x[2]} | {x[3]} |" for x in mv["measures"]] + ["",
            "## Caveats", "", "- Certified metric view; ratios are computed from summed numerators and denominators, so they stay correct at any grain.",
            "- Production dates are Production Days (06:00 to 06:00 AWST).", ""]
    rel = page_links(related(mv["name"]))
    if rel:
        body += ["## Related Pages", ""] + rel + [""]
    body += ["---", "_Westmarra Iron is fictional; data is synthetic._"]
    return fqn, mv["comment"].split(". ")[0][:250], "\n".join(body)


def table_wiki(fqn):
    sch, tab = fqn.split(".")[1:]
    tcom, cols = comments(fqn)
    meta = CAT.get(f"{sch}.{tab}", {})
    d = DIAG_TABLE.get(tab, DIAG[sch])
    body = [f"# {tab}", "", short(tcom, 2000), "", f"![{d}]({diagram_url(d)})", ""]
    if meta:
        body += ["## At a glance", "", "| | |", "|---|---|", f"| Grain | {meta.get('grain', '')} |", f"| Primary key | {', '.join(meta.get('primary_key', []))} |",
                 f"| Source system | {meta.get('source_system', '')} |", f"| Pipeline | westmarra-ops-pipeline (bronze in wmi_raw, silver here) |", ""]
        exps = meta.get("expectations") or []
        if exps:
            body += ["## Data quality rules (pipeline expectations, failing rows dropped)", ""] + [f"- `{e['name']}`: `{e['expr']}`" for e in exps] + [""]
    else:
        body += ["## At a glance", "", "| | |", "|---|---|", f"| Built by | westmarra-planning-pipeline or the optimisation job |", ""]
    body += ["## Columns", "", "| Column | Type | Meaning |", "|---|---|---|"] + [f"| `{c}` | {t} | {short(m or '', 200)} |" for c, t, m in cols[:40]] + [""]
    rel = page_links(related(tab))
    if rel:
        body += ["## Related Pages", ""] + rel + [""]
    body += ["---", "_Westmarra Iron is fictional; data is synthetic._"]
    return fqn, short(tcom.split(". ")[0], 250), "\n".join(body)


def publish(item):
    """Sequential with retries: parallel PATCHes on wikis conflict and fail with empty errors."""
    import time
    fqn, desc, body = item
    err = None
    for attempt in range(4):
        try:
            w.api_client.do("PATCH", f"/api/2.0/knowledge/tables/{fqn}/page", body={"body": body, "description": desc, "state": "PUBLISHED"},
                            query={"update_mask": "body,description,state"})
            return fqn, None
        except Exception as e:  # noqa: BLE001
            err = repr(e)[:200]
            time.sleep(2 * (attempt + 1))
    return fqn, err


def main():
    items = [mv_wiki(mv) for mv in MVS] + [table_wiki(t) for t in TABLES]
    res = [publish(i) for i in items]
    bad = [(f, e) for f, e in res if e]
    print(f"wikis published: {len(res) - len(bad)} of {len(res)}")
    for f, e in bad:
        print("  FAIL", f, e)


if __name__ == "__main__":
    main()
