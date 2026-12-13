"""Deployment config for the Westmarra Iron demo.

Values come from deploy.yaml (copy deploy.example.yaml) or WMI_* environment variables. Workspace facts
(host, workspace id, metastore id, current user, domain ids) are discovered from the target workspace through
the Databricks CLI profile and cached in output/.deploy_cache.json (delete it to re-discover).
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
_cfg_file = Path(os.environ.get("WMI_DEPLOY_FILE", ROOT / "deploy.yaml"))
_cfg = yaml.safe_load(_cfg_file.read_text()) if _cfg_file.exists() else {}


def _get(key, default=None):
    return os.environ.get(f"WMI_{key.upper()}") or _cfg.get(key) or default


PROFILE = os.environ.get("DATABRICKS_CONFIG_PROFILE") or _get("profile", "DEFAULT")
CATALOG = _get("catalog", "main")
ACCOUNT_ID = _get("account_id", "")
EXTRACTION_MODEL = _get("extraction_model", "databricks-claude-sonnet-4-5")
DOMAIN_NAME = (_cfg.get("domain") or {}).get("name", "Mining")
SUBDOMAIN_NAMES = (_cfg.get("domain") or {}).get("subdomains", ["Geology", "Mining Operations", "Processing", "Supply Chain"])
GDRIVE = _cfg.get("google_drive") or {"enabled": True, "root_folder": "Westmarra Iron (demo)", "quota_project": ""}
DEMO_DIR = _get("workspace_folder", "westmarra-iron-ore")          # folder under the user's home for agents/dashboards/queries

RAW_SCHEMA = "wmi_raw"
ADMIN_SCHEMA = "wmi_admin"
LANDING = f"/Volumes/{CATALOG}/wmi_ref/landing"
MEDIA = f"/Volumes/{CATALOG}/wmi_ref/media"
STAGING = f"/Volumes/{CATALOG}/wmi_ref/staging"
IOP_VOLUME = f"/Volumes/{CATALOG}/wmi_planning/iop_documents"
ENV = {**os.environ}

# canonical domain nodes used throughout the code -> actual tag keys in this account
CANON = {"Mining": None, "Mining/Geology": "Geology", "Mining/Mining Operations": "Mining Operations",
         "Mining/Processing": "Processing", "Mining/Supply Chain": "Supply Chain"}


def tag_key(node: str) -> str:
    """Canonical node ('Mining/Geology') -> governed tag key in this account ('<domain>/<subdomain>')."""
    sub = CANON.get(node, node.split("/", 1)[-1] if "/" in node else None)
    if sub is None:
        return DOMAIN_NAME
    names = dict(zip(["Geology", "Mining Operations", "Processing", "Supply Chain"], SUBDOMAIN_NAMES))
    return f"{DOMAIN_NAME}/{names.get(sub, sub)}"


SCHEMA_NODE = {
    "wmi_ref": "Mining", "wmi_planning": "Mining", "wmi_value_chain": "Mining",
    "wmi_geology": "Mining/Geology", "wmi_mining": "Mining/Mining Operations",
    "wmi_processing": "Mining/Processing", "wmi_supply_chain": "Mining/Supply Chain",
}
SCHEMA_TAG = {k: tag_key(v) for k, v in SCHEMA_NODE.items()}


# ----------------------------------------------------------------------------- CLI helpers
def cli(*args, check=True, json_out=False):
    cmd = ["databricks", *args, "--profile", PROFILE]
    if json_out:
        cmd += ["-o", "json"]
    r = subprocess.run(cmd, capture_output=True, text=True, env=ENV)
    if check and r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd[:6])}... failed: {r.stderr.strip()[:800]}")
    if json_out and r.stdout.strip():
        return json.loads(r.stdout)
    return r


def api(method: str, path: str, body: dict | None = None, check=True):
    args = ["api", method, path]
    if body is not None:
        args += ["--json", json.dumps(body)]
    r = cli(*args, check=False)
    if check and r.returncode != 0:
        raise RuntimeError(f"{method} {path} failed: {r.stderr.strip()[:800] or r.stdout[:800]}")
    out = r.stdout.strip()
    try:
        return json.loads(out) if out else {}
    except json.JSONDecodeError:
        return {"_raw": out, "_err": r.stderr}


# ----------------------------------------------------------------------------- discovery (cached)
_CACHE = ROOT / "output" / ".deploy_cache.json"


def _discover() -> dict:
    key = f"{PROFILE}|{CATALOG}|{DOMAIN_NAME}"
    if _CACHE.exists():
        c = json.loads(_CACHE.read_text())
        if c.get("key") == key:
            return c
    from databricks.sdk.core import Config
    host = Config(profile=PROFILE).host.rstrip("/")
    asg = api("get", "/api/2.1/unity-catalog/current-metastore-assignment")
    me = api("get", "/api/2.0/preview/scim/v2/Me")
    wh = _get("warehouse_id", "")
    if not wh:
        whs = cli("warehouses", "list", json_out=True) or []
        whs.sort(key=lambda w: (w.get("enable_serverless_compute") is not True, w.get("name", "")))
        wh = whs[0]["id"] if whs else ""
    domains, tok = [], None
    while True:
        r = api("get", "/api/2.0/domains?page_size=500" + (f"&page_token={tok}" if tok else ""), check=False)
        domains += r.get("domains", [])
        tok = r.get("next_page_token")
        if not tok:
            break
    ids = {}
    for node in CANON:
        d = next((x for x in domains if x.get("tag_key") == tag_key(node)), None)
        ids[node] = d["domain_id"] if d else None
    c = dict(key=key, host=host, workspace_id=str(asg.get("workspace_id", "")), metastore_id=asg.get("metastore_id", ""),
             user=me.get("userName", ""), warehouse_id=wh, domain_ids=ids)
    _CACHE.parent.mkdir(exist_ok=True)
    _CACHE.write_text(json.dumps(c, indent=1))
    return c


_d = _discover() if os.environ.get("WMI_NO_DISCOVERY") != "1" else {}
HOST = _d.get("host", "")
WORKSPACE_ID = _d.get("workspace_id", "")
METASTORE_ID = _d.get("metastore_id", "")
USER = _d.get("user", "")
WAREHOUSE_ID = _get("warehouse_id", "") or _d.get("warehouse_id", "")
SUBDOMAINS = _d.get("domain_ids", {})                 # canonical node -> domain id (None if missing)
DOMAIN_ID = SUBDOMAINS.get("Mining")
USER_DIR = f"/Users/{USER}/{DEMO_DIR}"


def sql(statement: str, wait="50s", check=True) -> dict:
    """Run one SQL statement on the warehouse and return {columns, rows}."""
    import time
    body = {"warehouse_id": WAREHOUSE_ID, "statement": statement, "wait_timeout": wait, "on_wait_timeout": "CONTINUE",
            "format": "JSON_ARRAY", "disposition": "INLINE"}
    res = api("post", "/api/2.0/sql/statements", body, check=check)
    sid = res.get("statement_id")
    while res.get("status", {}).get("state") in ("PENDING", "RUNNING"):
        time.sleep(2)
        res = api("get", f"/api/2.0/sql/statements/{sid}")
    st = res.get("status", {})
    if st.get("state") != "SUCCEEDED":
        msg = st.get("error", {}).get("message", str(res)[:600])
        if check:
            raise RuntimeError(f"SQL failed: {msg}\n--- {statement[:400]}")
        return {"error": msg}
    cols = [c["name"] for c in res.get("manifest", {}).get("schema", {}).get("columns", [])]
    rows = res.get("result", {}).get("data_array", []) or []
    return {"columns": cols, "rows": rows}


if __name__ == "__main__":
    print(json.dumps(dict(profile=PROFILE, catalog=CATALOG, host=HOST, workspace_id=WORKSPACE_ID, metastore_id=METASTORE_ID,
                          account_id=ACCOUNT_ID, user=USER, warehouse_id=WAREHOUSE_ID, domain=DOMAIN_NAME,
                          domain_ids=SUBDOMAINS, tag_keys={k: tag_key(k) for k in CANON}), indent=1))
