"""Create / update / publish the Westmarra Iron Pages and their asset links (re-runnable).

Pass 1: create missing Pages (by display_name within the domain node), so every Page has an id.
Pass 2: render every body with links to other Pages, Genie Agents and dashboards, PATCH + publish.
Pass 3: asset links (RELATED_ASSETS: metric views, tables, Pages, agents, dashboards; SOURCE: Drive docs).
Links are immutable and there is no list API, so created links are tracked in output/registry_page_links.json.

Usage: python pages/build_pages.py [--links-only] [--delete-all]
"""
from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml
from databricks.sdk import WorkspaceClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402
from pages.catalogue import AGENT, NODES, OWNER, PAGES, D_MEET, D_DRAFT  # noqa: E402
from pages.diagrams import url as diagram_url  # noqa: E402
from semantic.metric_views import MVS  # noqa: E402

OUT = ROOT / "output"
REG = OUT / "registry_pages.json"
LINKREG = OUT / "registry_page_links.json"
w = WorkspaceClient(profile=C.PROFILE)
DOMAIN_IDS = {name: did for name, did in C.SUBDOMAINS.items()}
NODE_LABEL = {"M": "Mining", "G": "Mining › Geology", "MO": "Mining › Mining Operations", "PR": "Mining › Processing", "SC": "Mining › Supply Chain"}
MVIDX = {mv["name"]: mv for mv in MVS}
FUNCS = {"fn_blend_options": "Blend Optimiser: top 10 feasible WMF Blend Recipes for a silica limit, minimum Yelgan share and objective (trusted asset).",
         "fn_rail_capacity_whatif": "Rail Capacity What-If: trains per day and Mtpa from rakes, cycle time, possession hours and night crew (trusted asset)."}
CAT = yaml.safe_load((ROOT / "model" / "catalog.yaml").read_text())
TCOM = {f"{C.CATALOG}.{k}": v.get("comment", "") for k, v in CAT["tables"].items()}
for k, v in (CAT.get("gold_tables") or {}).items():
    TCOM.setdefault(f"{C.CATALOG}.{k}", v.get("comment", ""))


def api(method, path, body=None, query=None):
    return w.api_client.do(method, path, body=body, query=query)


def first_sentence(t: str) -> str:
    t = (t or "").replace("Synthetic data for the Westmarra Iron demo.", "").strip()
    m = re.match(r"(.+?\.)(\s|$)", t)
    t = m.group(1) if m else t
    return t if len(t) <= 240 else t[:240].rsplit(" ", 1)[0] + " ..."


def drive_docs() -> dict:
    p = ROOT / "docs" / "drive_manifest.json"
    if not p.exists():
        return {}
    man = json.loads(p.read_text())
    out = {it["name"]: it["url"] for it in man["items"] if not it["name"].startswith("IOP-")}
    out[D_MEET] = man["root"]["url"]
    draft = next((n for n in out if n.startswith("Draft 24h IOP")), None)
    if draft:
        out[D_DRAFT] = out[draft]
    return out


def registry(name):
    p = OUT / name
    return json.loads(p.read_text()) if p.exists() else {}


def page_url(pid):
    return f"{C.HOST}/discover/pages/{pid}"


def existing_pages() -> dict:
    """(domain_id, display_name) -> page dict, for our 5 domain nodes only."""
    ours = set(DOMAIN_IDS.values())
    found, tok = {}, None
    while True:
        q = {"page_size": 100}
        if tok:
            q["page_token"] = tok
        r = api("GET", "/api/2.0/knowledge/pages", query=q)
        for p in r.get("pages", []):
            did = p["domain"].split("/")[-1]
            if did in ours:
                found[(did, p["display_name"])] = p
        tok = r.get("next_page_token")
        if not tok:
            return found


def render(p: dict, ids: dict, docs: dict, agents: dict, dashboards: dict) -> str:
    def link(title):
        return f"[{title}]({page_url(ids[title])})" if title in ids else title
    owner = OWNER.get(p["group"], OWNER.get(p["node"], ""))
    out = [f"**{p['type']}** | {NODE_LABEL[p['node']]} | Owner: {owner}", "", p["intro"], ""]
    if p.get("diagram"):
        out += [f"![{p['diagram'].replace('_', ' ')}]({diagram_url(p['diagram'])})", ""]
    if p.get("children"):
        rows = []
        bt = {x["title"]: x for x in PAGES}
        for c in p["children"]:
            ch = bt[c]
            mvs = ", ".join(sorted({f"`{m}`" for m, _ in ch["mv"]})) or ""
            rows.append(f"| {link(c)} | {ch['type']} | {ch['desc']} | {mvs} |")
        out += ["## Map", "", "| Page | Type | What it covers | Metric views |", "|---|---|---|---|", *rows, ""]
    for h, body in p["sections"]:
        out += [f"## {h}", "", body, ""]
    if p["mv"]:
        rows = []
        for mvn, meas in p["mv"]:
            if mvn in FUNCS:
                rows.append(f"| `{C.CATALOG}.wmi_supply_chain.{mvn}` | SQL table function | {FUNCS[mvn]} |")
                continue
            mv = MVIDX[mvn]
            m = next(x for x in mv["measures"] if x[0] == meas)
            rows.append(f"| `{C.CATALOG}.{mv['schema']}.{mvn}` | `{meas}` ({m[2]}) | {m[3]} |")
        out += ["## Measured in", "", "| Metric view | Measure | Meaning |", "|---|---|---|", *rows, ""]
    if p["tables"]:
        out += ["## Data", ""] + [f"- `{t}`: {first_sentence(TCOM.get(t, ''))}".rstrip(": ") for t in p["tables"]] + [""]
    ag = AGENT.get(p["group"]) or AGENT.get(p["node"])
    out += ["## Ask Genie", ""]
    if p["title"] in ("Westmarra Iron Value Chain", "Supply Chain Bottleneck (Binding Constraint)", "Capacity vs Throughput", "Inventory Buffer", "Value Chain Throughput"):
        out += ["Ask Genie One directly: cross-stage questions use the certified `mv_value_chain_daily` metric view. For a stage, use that stage's Genie Agent."]
    else:
        out += [f"Genie Agent: [{ag}]({C.HOST}/genie/rooms/{agents[ag]})" if ag in agents else f"Genie Agent: {ag}"]
    for dname, did in dashboards.items():
        if any(k.lower() in dname.lower() for k in _dash_keys(p)):
            out += [f"Dashboard: [{dname}]({C.HOST}/dashboardsv3/{did}/published)"]
    out += [""]
    if p["related"]:
        out += ["## Related Pages", ""] + [f"- {link(r)}" for r in p["related"]] + [""]
    if p["sources"]:
        out += ["## Sources", ""] + [f"- [{s}]({docs[s]})" if s in docs else f"- {s}" for s in p["sources"]] + [""]
    if p["questions"]:
        out += ["## Example questions for Genie One", ""] + [f"- \"{q}\"" for q in p["questions"]] + [""]
    out += ["---", "_Westmarra Iron is a fictional company. All data in this workspace is synthetic, for demonstration only._"]
    return "\n".join(out)


def _dash_keys(p):
    return {"G": ["Geology"], "MO": ["Mine"], "PR": ["Processing"], "RAIL": ["Rail"], "PORT": ["Port"], "SHIP": ["Port", "Shipping"], "M": ["Mine-to-Ship", "Plan"]}.get(p["group"], [])


def upsert(p, did, cur, body):
    payload = {"display_name": p["title"], "description": p["desc"], "synonyms": p["synonyms"][:50], "body": body, "state": "PUBLISHED"}
    if cur is None:
        r = api("POST", "/api/2.0/knowledge/pages", body={"domain": f"domains/{did}", **payload})
    else:
        r = api("PATCH", f"/api/2.0/knowledge/{cur['name']}", body=payload, query={"update_mask": "display_name,description,synonyms,body,state"})
    return r["name"].split("/")[-1]


def build(links_only=False):
    docs, agents, dashboards = drive_docs(), registry("registry_agents.json").get("agents", {}), registry("registry_dashboards.json").get("dashboards", {})
    ids = {}
    if not links_only:
        ex = existing_pages()
        print(f"existing Pages in the Mining domain nodes: {len(ex)}")

        def one(p, body_ids):
            did = DOMAIN_IDS[NODES[p["node"]]]
            cur = ex.get((did, p["title"]))
            return p["title"], upsert(p, did, cur, render(p, body_ids, docs, agents, dashboards))
        with ThreadPoolExecutor(6) as tp:                                     # pass 1: ids
            for t, pid in tp.map(lambda p: one(p, {}), PAGES):
                ids[t] = pid
        ex = existing_pages()
        with ThreadPoolExecutor(6) as tp:                                     # pass 2: bodies with links
            list(tp.map(lambda p: one(p, ids), PAGES))
        REG.write_text(json.dumps(ids, indent=1, sort_keys=True))
        print(f"pages upserted + published: {len(ids)} -> {REG}")
    else:
        ids = json.loads(REG.read_text())
    # pass 3: asset links
    done = set(json.loads(LINKREG.read_text())) if LINKREG.exists() else set()
    todo = []
    for p in PAGES:
        pid = ids[p["title"]]
        want = []
        # Observed 2026-12-03: the Page UI shows API category SOURCE under "Related Assets" and RELATED_ASSETS
        # under "Sources". Categories are sent swapped so the UI headings read correctly (metric views, tables, agents and
        # dashboards under Related Assets; Drive documents under Sources). Page-to-Page asset links are not created: they
        # render as "Inaccessible" in large shared accounts (UI bug); Pages link to each other in the body instead.
        REL, SRC = "SOURCE", "RELATED_ASSETS"
        for mvn, _ in p["mv"]:
            if mvn in MVIDX:
                want.append((REL, "ASSET_TYPE_UC_TABLE", C.METASTORE_ID, f"{C.CATALOG}.{MVIDX[mvn]['schema']}.{mvn}"))
        for t in p["tables"]:
            want.append((REL, "ASSET_TYPE_UC_TABLE", C.METASTORE_ID, t))
        ag = AGENT.get(p["group"]) or AGENT.get(p["node"])
        if ag in agents:
            want.append((REL, "ASSET_TYPE_WORKSPACE_GENIE_AGENT", C.WORKSPACE_ID, agents[ag]))
        for dname, did in dashboards.items():
            if any(k.lower() in dname.lower() for k in _dash_keys(p)):
                want.append((REL, "ASSET_TYPE_WORKSPACE_DASHBOARD", C.WORKSPACE_ID, did))
        for s in p["sources"]:
            if s in docs:
                want.append((SRC, "ASSET_TYPE_EXTERNAL_URL", C.ACCOUNT_ID, docs[s]))
        seen = set()
        for cat, typ, scope, aid in want:
            key = f"{pid}|{cat}|{typ}|{aid}"
            if key in done or key in seen:
                continue
            seen.add(key)
            todo.append((key, pid, cat, typ, scope, aid))
    errs = []
    names = json.loads((OUT / "registry_page_link_names.json").read_text()) if (OUT / "registry_page_link_names.json").exists() else {}

    def link(t):
        key, pid, cat, typ, scope, aid = t
        try:
            r = api("POST", f"/api/2.0/knowledge/pages/{pid}/asset-link-categories/{cat}/asset-links",
                    body={"asset_type": typ, "asset_scope_id": scope, "asset_id": aid})
            names[key] = r.get("name")
            return key, None
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            if "already" in msg.lower() or "exist" in msg.lower():
                return key, None
            return key, msg[:200]
    with ThreadPoolExecutor(8) as tp:
        for key, err in tp.map(link, todo):
            if err:
                errs.append((key, err))
            else:
                done.add(key)
    LINKREG.write_text(json.dumps(sorted(done)))
    (OUT / "registry_page_link_names.json").write_text(json.dumps(names, indent=0))
    print(f"asset links created: {len(todo) - len(errs)} new, {len(errs)} failed, {len(done)} tracked")
    for k, e in errs[:8]:
        print("  link error", k.split("|")[2:], e)
    return ids


def delete_all():
    ex = existing_pages()
    for (_, title), p in ex.items():
        api("DELETE", f"/api/2.0/knowledge/{p['name']}")
    for f in (LINKREG, OUT / "registry_page_link_names.json", REG):
        if f.exists():
            f.unlink()
    print(f"deleted {len(ex)} Pages")


if __name__ == "__main__":
    if "--delete-all" in sys.argv:
        delete_all()
    else:
        build(links_only="--links-only" in sys.argv)
