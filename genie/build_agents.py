"""Create or update the Westmarra Genie Agents (idempotent via output/registry_agents.json).

Usage: python genie/build_agents.py [--check-only] [key ...]
  --check-only   run every example SQL against the warehouse, don't touch agents
"""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402
from genie.agents import AGENTS  # noqa: E402

REG = ROOT / "output" / "registry_agents.json"
PARENT = f"{C.USER_DIR}/agents"


def uid() -> str:
    return uuid.uuid4().hex


def serialized(a: dict, with_volumes: bool) -> str:
    sp = {
        "version": 2,
        "config": {"sample_questions": sorted([{"id": uid(), "question": [q]} for q in a["samples"]], key=lambda x: x["id"])},
        "data_sources": {"tables": sorted([{"identifier": x} for x in a["tables"]], key=lambda x: x["identifier"])},
        "instructions": {
            "text_instructions": [{"id": uid(), "content": [a["instructions"]]}],
            "example_question_sqls": sorted([{"id": uid(), "question": [q], "sql": [s]} for q, s in a["examples"]], key=lambda x: x["id"]),
        },
    }
    if a.get("functions"):
        sp["instructions"]["sql_functions"] = sorted([{"id": uid(), "identifier": f} for f in a["functions"]], key=lambda x: x["id"])
    if with_volumes and a.get("volumes"):
        # format learned from a UI-attached volume: {"path": "/Volumes/<cat>/<schema>/<vol>/"}
        sp["data_sources"]["volumes"] = [{"path": "/Volumes/" + v.replace(".", "/") + "/"} for v in a["volumes"]]
    return json.dumps(sp)


def check(a: dict) -> list:
    bad = []
    for q, s in a["examples"]:
        r = C.sql(s, check=False)
        if "error" in r:
            bad.append((q, r["error"][:300]))
    for tname in a["tables"]:
        r = C.sql(f"DESCRIBE TABLE {tname}", check=False)
        if "error" in r:
            bad.append((tname, r["error"][:200]))
    return bad


def upsert(a: dict, reg: dict) -> str:
    body = {"title": a["title"], "description": a["description"], "warehouse_id": C.WAREHOUSE_ID, "parent_path": PARENT}
    sid = reg.get(a["key"])
    for with_vol in ([True, False] if a.get("volumes") else [False]):
        body["serialized_space"] = serialized(a, with_vol)
        if sid:
            r = C.api("patch", f"/api/2.0/genie/spaces/{sid}", body, check=False)
        else:
            r = C.api("post", "/api/2.0/genie/spaces", body, check=False)
        if r.get("space_id") or (sid and "_err" not in r and "error_code" not in r):
            sid = r.get("space_id", sid)
            a["_volumes_attached"] = with_vol and bool(a.get("volumes"))
            return sid
        print(f"    {'with' if with_vol else 'without'} volumes failed: {str(r)[:300]}")
    raise RuntimeError(f"could not create/update {a['title']}")


def main(argv):
    check_only = "--check-only" in argv
    keys = [x for x in argv if not x.startswith("--")]
    todo = [a for a in AGENTS if not keys or a["key"] in keys]
    reg = json.loads(REG.read_text()).get("agents_by_key", {}) if REG.exists() else {}
    C.cli("workspace", "mkdirs", PARENT, check=False)
    allbad = 0
    for a in todo:
        bad = check(a)
        allbad += len(bad)
        print(f"{a['title']}: {len(a['examples'])} examples, {len(a['tables'])} tables, {len(bad)} failing")
        for q, e in bad:
            print(f"   FAIL {q[:80]}: {e}")
    if check_only or allbad:
        print("check only" if check_only else f"{allbad} failures: fix before building")
        return
    for a in todo:
        sid = upsert(a, reg)
        reg[a["key"]] = sid
        print(f"  OK {a['title']} -> {sid}  volumes={'attached' if a.get('_volumes_attached') else ('UI step' if a.get('volumes') else 'n/a')}")
    out = {"agents_by_key": reg, "agents": {a["title"]: reg[a["key"]] for a in AGENTS if a["key"] in reg},
           "nodes": {a["title"]: a["node"] for a in AGENTS}}
    REG.parent.mkdir(exist_ok=True)
    REG.write_text(json.dumps(out, indent=1))
    # domain membership: workspace entity tag = the subdomain's governed tag key (the CLI help says '/' is not
    # allowed, but the API accepts it and the agent then shows under the subdomain in Discover)
    import subprocess
    for a in todo:
        subprocess.run(["databricks", "--profile", C.PROFILE, "workspace-entity-tag-assignments", "create-tag-assignment",
                        "geniespaces", reg[a["key"]], C.tag_key(a["node"])], capture_output=True, text=True)
    print(f"registry -> {REG}")


if __name__ == "__main__":
    main(sys.argv[1:])
