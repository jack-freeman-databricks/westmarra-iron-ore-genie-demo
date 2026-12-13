"""Remove everything this demo deployed into the configured workspace/catalog. Destructive.

Usage: python3 setup/teardown.py --yes [--drive] [--keep-pages]
Deletes: Genie Agents, dashboards, saved queries, Pages (unless --keep-pages), bundle resources (pipelines, job),
the wmi_* schemas (CASCADE), and with --drive the Google Drive root folder. Never deletes the Discover domain.
"""
import json
import subprocess
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402

if "--yes" not in sys.argv:
    sys.exit(f"Refusing to run without --yes. Target: {C.HOST} catalog {C.CATALOG}")


def reg(name):
    p = ROOT / "output" / name
    return json.loads(p.read_text()) if p.exists() else {}


for title, sid in reg("registry_agents.json").get("agents", {}).items():
    print("agent", title, C.api("delete", f"/api/2.0/genie/spaces/{sid}", check=False) or "deleted")
d = reg("registry_dashboards.json")
for title, did in d.get("dashboards", {}).items():
    print("dashboard", title, C.api("delete", f"/api/2.0/lakeview/dashboards/{did}", check=False) or "trashed")
for title, qid in d.get("queries", {}).items():
    C.api("delete", f"/api/2.0/sql/queries/{qid}", check=False)
print(f"queries: {len(d.get('queries', {}))} trashed")
if "--keep-pages" not in sys.argv:
    pages = reg("registry_pages.json")
    for title, pid in pages.items():
        C.api("delete", f"/api/2.0/knowledge/pages/{pid}", check=False)
    print(f"pages: {len(pages)} deleted")
v = f"--var catalog={C.CATALOG} --var extraction_model={C.EXTRACTION_MODEL}".split()
subprocess.run(["databricks", "bundle", "destroy", "--auto-approve", "--profile", C.PROFILE, *v], cwd=ROOT)
for s in ["wmi_admin", "wmi_value_chain", "wmi_planning", "wmi_supply_chain", "wmi_processing", "wmi_mining", "wmi_geology", "wmi_ref", "wmi_raw"]:
    r = C.sql(f"DROP SCHEMA IF EXISTS {C.CATALOG}.{s} CASCADE", check=False)
    print("schema", s, r.get("error", "dropped")[:120])
if "--drive" in sys.argv:
    sys.argv = [sys.argv[0]]
    from docs.publish import Drive
    dr = Drive()
    root = dr.find_root(C.GDRIVE.get("root_folder", "Westmarra Iron (demo)"))
    if root:
        dr._req("PATCH", f"{dr.API}/{root['id']}", params={"fields": "id"}, json={"trashed": True})
        print("drive folder trashed")
(ROOT / "output" / ".deploy_cache.json").unlink(missing_ok=True)
print("done. The Discover domain and subdomains were left in place.")
