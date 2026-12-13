"""Check the target workspace has what the Westmarra demo needs. Read-only."""
import shutil
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config as C  # noqa: E402

ok = True


def check(name, cond, hint=""):
    global ok
    ok &= bool(cond)
    print(f"  [{'ok' if cond else 'MISSING'}] {name}" + ("" if cond else f"  -> {hint}"))


check("Databricks CLI profile resolves", C.HOST, "databricks auth login --profile <name>; set profile in deploy.yaml")
check("SQL warehouse", C.WAREHOUSE_ID, "set warehouse_id in deploy.yaml (serverless recommended)")
r = C.sql(f"SELECT 1 FROM system.information_schema.catalogs WHERE catalog_name = '{C.CATALOG}'", check=False)
check(f"catalog {C.CATALOG} visible", r.get("rows"), "create the catalog or set catalog in deploy.yaml")
r = C.sql(f"SELECT ai_query('{C.EXTRACTION_MODEL}', 'Reply with OK') AS r", check=False)
check(f"ai_query with {C.EXTRACTION_MODEL}", r.get("rows"), "pick a FMAPI model that supports batch inference (extraction_model)")
check("account_id set (Page links to Drive docs)", C.ACCOUNT_ID, "set account_id in deploy.yaml")
check(f"domain '{C.DOMAIN_NAME}' and 4 subdomains exist", all(C.SUBDOMAINS.values()), "python3 setup/create_domains.py, or create them in Discover")
r = C.api("get", "/api/2.0/knowledge/pages?page_size=1", check=False)
check("Pages API enabled", "pages" in r or r == {}, "Pages REST API must be enabled for the account")
r = C.api("get", "/api/2.0/genie/spaces?page_size=1", check=False)
check("Genie Agents API", "_err" not in r, "Genie must be enabled")
check("gcloud (only for Google Drive publishing)", shutil.which("gcloud") or not C.GDRIVE.get("enabled"), "install gcloud and run application-default login, or set google_drive.enabled: false")
for m in ("polars", "numpy", "openpyxl", "reportlab", "matplotlib", "pypdf", "yaml", "requests"):
    try:
        __import__(m)
        good = True
    except ImportError:
        good = False
    check(f"python package {m}", good, "pip install -r requirements.txt")
print("\nall good" if ok else "\nfix the MISSING items, then run ./build_all.sh")
print("UI checks: Previews -> Genie One, Genie Ontology, Analyze Files in Volumes with Genie Agents, Agent mode.")
