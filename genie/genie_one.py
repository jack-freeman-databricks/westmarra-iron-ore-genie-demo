"""Ask Genie One (GA Genie One MCP server) a question, optionally continuing a conversation.
Usage: python genie/genie_one.py "question" [conversation_id] [--json out.json]
Prints progress steps (agents/tools Genie One used), SQL and the final answer."""
from __future__ import annotations
import json, os, re, subprocess, sys, time
import requests

from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config as C  # noqa: E402
PROFILE = C.PROFILE
URL = f"{C.HOST}/ai-gateway/mcp-services/system.ai.genie_one_mcp"


class GenieOne:
    def __init__(self):
        tok = json.loads(subprocess.check_output(["databricks", "auth", "token", "-p", PROFILE], env={**os.environ}))["access_token"]
        self.h = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        self.i = 0
        self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "westmarra-eval", "version": "1"}})
        requests.post(URL, headers=self.h, json={"jsonrpc": "2.0", "method": "notifications/initialized"}, timeout=60)

    def rpc(self, method, params=None):
        self.i += 1
        r = requests.post(URL, headers=self.h, json={"jsonrpc": "2.0", "id": self.i, "method": method, "params": params or {}}, timeout=180)
        if "mcp-session-id" in r.headers:
            self.h["mcp-session-id"] = r.headers["mcp-session-id"]
        txt = r.text
        if txt.startswith("event:") or "\ndata:" in txt:
            txt = [l[5:] for l in txt.splitlines() if l.startswith("data:")][-1]
        return json.loads(txt)

    def ask(self, question, conversation_id=None, timeout=420):
        args = {"question": question}
        if conversation_id:
            args["conversation_id"] = conversation_id
        a = self.rpc("tools/call", {"name": "genie_ask", "arguments": args})
        sc = a["result"].get("structuredContent") or json.loads(a["result"]["content"][0]["text"])
        t0, last = time.time(), {}
        while time.time() - t0 < timeout:
            time.sleep(5)
            p = self.rpc("tools/call", {"name": "genie_poll_response", "arguments": {"conversation_id": sc["conversation_id"], "response_id": sc["response_id"]}})
            last = p["result"].get("structuredContent") or {}
            if last.get("status") in ("completed", "failed", "incomplete"):
                break
        last["conversation_id"] = sc["conversation_id"]
        return last


def show(r):
    print("STATUS", r.get("status"), "| conversation", r.get("conversation_id"))
    for s in r.get("progress_steps") or []:
        print("  step:", (s if isinstance(s, str) else json.dumps(s))[:220])
    for q in r.get("query_items") or []:
        print("  SQL:", (q.get("sql") or "")[:400].replace("\n", " "))
    ans = r.get("final_answer") or ""
    print("ANSWER:\n", ans[:3500])
    links = re.findall(r"\((https?://[^)]+|/[^)]+)\)", ans)
    print("CITED:", sorted(set(l.split("?")[0] for l in links))[:20])


if __name__ == "__main__":
    q = sys.argv[1]
    cid = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else None
    r = GenieOne().ask(q, cid)
    show(r)
    if "--json" in sys.argv:
        json.dump(r, open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1)
