"""Ask a Westmarra Genie Agent a question via the Genie Agents (conversation) API and print SQL + result.
Usage: python genie/ask.py <agent_key> "question"
"""
from __future__ import annotations
import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402

REG = json.loads((ROOT / "output" / "registry_agents.json").read_text())["agents_by_key"]


def ask(key: str, question: str, timeout: int = 240) -> dict:
    sid = REG[key]
    r = C.api("post", f"/api/2.0/genie/spaces/{sid}/start-conversation", {"content": question})
    cid, mid = r["conversation_id"], r["message_id"]
    t0 = time.time()
    while True:
        m = C.api("get", f"/api/2.0/genie/spaces/{sid}/conversations/{cid}/messages/{mid}")
        if m.get("status") in ("COMPLETED", "FAILED", "CANCELLED") or time.time() - t0 > timeout:
            break
        time.sleep(3)
    out = {"status": m.get("status"), "text": [], "sql": [], "rows": None}
    for a in m.get("attachments", []) or []:
        if a.get("text"):
            out["text"].append(a["text"].get("content", ""))
        if a.get("query"):
            out["sql"].append(a["query"].get("query", ""))
            res = C.api("get", f"/api/2.0/genie/spaces/{sid}/conversations/{cid}/messages/{mid}/attachments/{a['attachment_id']}/query-result", check=False)
            sr = res.get("statement_response", {})
            out["rows"] = (sr.get("result", {}) or {}).get("data_array", [])[:12]
            out["cols"] = [c["name"] for c in sr.get("manifest", {}).get("schema", {}).get("columns", [])]
    return out


if __name__ == "__main__":
    o = ask(sys.argv[1], sys.argv[2])
    print("STATUS", o["status"])
    for s in o["sql"]:
        print("SQL:", s[:900])
    if o.get("cols"):
        print("COLS", o["cols"])
    for r in o["rows"] or []:
        print("  ", r)
    for t in o["text"]:
        print("TEXT:", t[:900])
