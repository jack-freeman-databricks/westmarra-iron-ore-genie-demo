"""Share the Westmarra demo with everyone (view / run). Idempotent.

Workspace objects -> the workspace `users` group: Genie Agents CAN_RUN, dashboards CAN_RUN (also `account users`
CAN_READ, so people outside the workspace can open the published dashboards), saved queries CAN_RUN,
pipelines and job CAN_VIEW, warehouse CAN_USE, demo folder CAN_READ.
Unity Catalog -> `account users`: USE CATALOG + USE SCHEMA, SELECT, READ VOLUME, EXECUTE on the wmi_* schemas.
Published Pages are visible to all account users by default. People still need to be users of the workspace to
use the Genie Agents and Genie One against it.

Usage: python3 setup/grant_access.py [--group users] [--uc-principal "account users"] [--user someone@company.com]
       (--user grants the same view/run access to one person instead of the groups)
Google Drive: share the root folder in the Drive UI (Share -> General access) if you want everyone to find the documents.
"""
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


USER = arg("--user", None)
GROUP = arg("--group", "users")
UCP = arg("--uc-principal", "account users")
who = {"user_name": USER} if USER else {"group_name": GROUP}


def reg(n):
    p = ROOT / "output" / n
    return json.loads(p.read_text()) if p.exists() else {}


def grant(otype, oid, level, principal=None):
    r = C.api("patch", f"/api/2.0/permissions/{otype}/{oid}", {"access_control_list": [dict(principal or who, permission_level=level)]}, check=False)
    return "_err" not in r and "error_code" not in r


ag, db = reg("registry_agents.json").get("agents", {}), reg("registry_dashboards.json")
bs = json.loads(C.cli("bundle", "summary", "-o", "json", "--var", f"catalog={C.CATALOG}", "--var", f"extraction_model={C.EXTRACTION_MODEL}").stdout)
items = [("genie", i, "CAN_RUN") for i in ag.values()] + [("dashboards", i, "CAN_RUN") for i in db.get("dashboards", {}).values()] + \
        [("queries", i, "CAN_RUN") for i in db.get("queries", {}).values()] + \
        [("pipelines", v["id"], "CAN_VIEW") for v in bs["resources"].get("pipelines", {}).values()] + \
        [("jobs", v["id"], "CAN_VIEW") for v in bs["resources"].get("jobs", {}).values()] + [("sql/warehouses", C.WAREHOUSE_ID, "CAN_USE")]
st = C.api("get", f"/api/2.0/workspace/get-status?path={C.USER_DIR}", check=False)
if st.get("object_id"):
    items.append(("directories", st["object_id"], "CAN_READ"))
ok = sum(grant(*x) for x in items)
print(f"workspace objects: {ok}/{len(items)} granted to {USER or GROUP}")
if not USER:
    n = sum(grant("dashboards", i, "CAN_READ", {"group_name": "account users"}) for i in db.get("dashboards", {}).values())
    print(f"dashboards shared with all account users: {n}/{len(db.get('dashboards', {}))}")
principal = f"`{USER or UCP}`"
stm = [f"GRANT USE CATALOG ON CATALOG {C.CATALOG} TO {principal}"] + [
    f"GRANT USE SCHEMA, SELECT, READ VOLUME, EXECUTE ON SCHEMA {C.CATALOG}.{s} TO {principal}"
    for s in ["wmi_ref", "wmi_geology", "wmi_mining", "wmi_processing", "wmi_supply_chain", "wmi_planning", "wmi_value_chain", "wmi_raw", "wmi_admin"]]
bad = [s for s in stm if "error" in C.sql(s, check=False)]
print(f"Unity Catalog grants to {principal}: {len(stm) - len(bad)}/{len(stm)}")
