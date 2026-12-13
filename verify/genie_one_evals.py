"""Genie One acceptance tests for the Westmarra demo story (run through the GA Genie One MCP).

Each case: question, optional follow-up of a previous case (same conversation), expected facts (each item is a
list of alternatives; an item passes when any alternative appears in the answer), expected agents and Pages.
Writes output/evals/<timestamp>.json and VERIFICATION.md (Genie One section).

Usage: python verify/genie_one_evals.py [case_id ...]
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from genie.genie_one import GenieOne  # noqa: E402

REG = json.loads((ROOT / "output" / "registry_agents.json").read_text())
AGENT_BY_ID = {v: k for k, v in REG["agents"].items()}
PAGES = json.loads((ROOT / "output" / "registry_pages.json").read_text()) if (ROOT / "output" / "registry_pages.json").exists() else {}
PAGE_BY_ID = {v: k for k, v in PAGES.items()} if isinstance(PAGES, dict) else {}

CASES = [
    # ---- lead story: the Setouchi complaint
    dict(id="C1", q="Setouchi Steel Works says their last two cargoes from us were high in silica. Are they right, and by how much?",
         facts=[["CG-0078", "Cape Numbat"], ["CG-0084", "Coral Galah"], ["4.63"], ["4.74"], ["4.5"]], agents=["Shipping"]),
    dict(id="C2", follow="C1", q="Where did the silica in those two cargoes come from? Trace them back through the port stacks to the mine sites.",
         facts=[["Yelgan"], ["WMF-ST"], ["Bindarra"]], agents=["Port"]),
    dict(id="C3", follow="C2", q="Why was so much Yelgan Creek ore going into Westmarra Fines at that time?",
         facts=[["Kurra"], ["Tallis"], ["washout", "storm", "rain", "S9"], ["recipe", "blend"]], agents=["Planning", "Rail", "Processing"]),
    dict(id="C4", q="What happened at Kurra Downs and on the railway in the week of 9 November 2026?",
         facts=[["rain", "storm", "thunderstorm"], ["S9", "washout"], ["moisture", "throughput", "crusher"]], agents=["Processing", "Rail"]),
    dict(id="C5", q="Did the short-term planners know they were taking a quality risk with the WMF blend in November? What did the 24h plans say?",
         facts=[["Rev B", "RevB", "IOP-2026", "revision", "re-issue"], ["4.42", "predicted"], ["Okafor", "accepted"]], agents=["Planning"]),
    dict(id="C6", q="Why did the Westmarra Fines blends look fine on paper but ship high in silica?",
         facts=[["block model", "block-model"], ["Yelgan"], ["under-predict", "under-call", "bias", "1.1"]], agents=[]),
    dict(id="C6b", follow="C6", q="Is the block model the problem at Yelgan Creek? Show me the F1 factors for silica by site.",
         facts=[["F1"], ["1.1"], ["Yelgan"]], agents=["Geology"]),
    dict(id="C7", q="What do we actually owe Setouchi Steel Works under their contract for those two cargoes, and what should we tell them?",
         facts=[["load-port", "load port"], ["196", "197", "59,581", "137,250", "137K", "59.6K"], ["consequential"]], agents=["Shipping"]),
    dict(id="C8", q="Recommend a Westmarra Fines blend for the next fortnight that stays under 4.5% silica but still uses at least 8% Yelgan Creek ore.",
         facts=[["Yelgan"], ["KUR", "Kurra"], ["4.4", "4.3", "4.2"], ["measured"]], agents=["Port"]),
    dict(id="C9", q="Should we launch a mid-grade product for Yelgan Creek ore? Compare the options.",
         facts=[["WMG", "Mid-Grade"], ["penalt"], ["revenue"]], agents=["Shipping"]),
    # ---- second act: bottlenecks, plans and rail
    dict(id="B1", q="Across the whole supply chain, where was the bottleneck each week over the last quarter?",
         facts=[["Rail"], ["Processing", "Port"], ["lost"]], agents=[]),
    dict(id="B2", q="What reasons do our planners give most often for missing the rail plan?",
         facts=[["crew", "Wanbirri"], ["night"]], agents=["Planning"]),
    dict(id="B3", follow="B2", q="Is that real? Check the crew roster and the rail delays.",
         facts=[["roster", "rostered", "drivers"], ["CRW", "crew delay", "crew changeover"], ["night"]], agents=["Rail"]),
    dict(id="B4", q="CD1 has planned maintenance next week. Propose a rail schedule for the next fortnight and compare the options on throughput and cost.",
         facts=[["Leased 7th Rake", "7th rake", "RAKE7"], ["Day-Shift Spur", "DAYSPUR", "day shift"], ["net benefit", "benefit"]], agents=["Rail"]),
    dict(id="D1", q="What does Plan Compliance mean at Westmarra and how is it calculated?",
         facts=[["Plan of Record"], ["least", "capped"]], agents=[], pages=["Plan Compliance"]),
]


def score(c, r):
    ans = (r.get("final_answer") or "")
    low = ans.lower()
    facts = [any(alt.lower() in low for alt in item) for item in c["facts"]]
    rooms = set(re.findall(r"/genie/rooms/([0-9a-f]{32})", ans))
    pages = set(re.findall(r"/discover/pages/([0-9a-f-]{36})", ans))
    agents = [AGENT_BY_ID.get(x, x) for x in rooms]
    agent_hit = all(any(k.lower() in a.lower() for a in agents) for k in c["agents"]) if c["agents"] else True
    page_titles = [PAGE_BY_ID.get(p, p) for p in pages]
    page_hit = all(any(k.lower() in t.lower() for t in page_titles) for k in c.get("pages", [])) if c.get("pages") else True
    return dict(id=c["id"], question=c["q"], status=r.get("status"), fact_score=f"{sum(facts)}/{len(facts)}",
                facts_ok=all(facts), missing=[c["facts"][i] for i, ok in enumerate(facts) if not ok],
                agents_cited=agents, pages_cited=page_titles, agent_ok=agent_hit, page_ok=page_hit,
                sql_count=len(r.get("query_items") or []), conversation_id=r.get("conversation_id"),
                answer=ans)


def run(ids):
    cases = [c for c in CASES if not ids or c["id"] in ids]
    by_id, results = {}, {}
    roots = [c for c in cases if not c.get("follow") or c["follow"] not in {x["id"] for x in cases}]
    chains = []
    for c in roots:
        chain = [c]
        nxt = c
        while True:
            f = next((x for x in cases if x.get("follow") == nxt["id"]), None)
            if not f:
                break
            chain.append(f)
            nxt = f
        chains.append(chain)

    def do_chain(chain):
        g = GenieOne()
        cid = None
        out = []
        for c in chain:
            r = g.ask(c["q"], cid if c.get("follow") else None)
            cid = r.get("conversation_id")
            out.append(score(c, r))
            print(f"  {c['id']}: {out[-1]['status']} facts {out[-1]['fact_score']} agents {out[-1]['agents_cited']} pages {len(out[-1]['pages_cited'])}", flush=True)
        return out
    with ThreadPoolExecutor(4) as ex:
        for res in ex.map(do_chain, chains):
            for x in res:
                results[x["id"]] = x
    ordered = [results[c["id"]] for c in cases if c["id"] in results]
    d = ROOT / "output" / "evals"
    d.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    (d / f"genie_one_{stamp}.json").write_text(json.dumps(ordered, indent=1))
    lines = [f"## Genie One acceptance tests ({stamp})", "",
             "| Case | Question | Status | Facts | Agents cited | Pages cited |", "|---|---|---|---|---|---|"]
    for x in ordered:
        lines.append(f"| {x['id']} | {x['question'][:90]} | {x['status']} | {x['fact_score']}{'' if x['facts_ok'] else ' (missing ' + '; '.join('/'.join(m) for m in x['missing']) + ')'} | "
                     f"{', '.join(a.replace('Westmarra · ', '') for a in x['agents_cited']) or '-'} | {', '.join(x['pages_cited'][:4]) or '-'} |")
    ok = sum(1 for x in ordered if x["facts_ok"])
    lines += ["", f"{ok}/{len(ordered)} cases with all expected facts."]
    (d / f"genie_one_{stamp}.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    run(sys.argv[1:])
