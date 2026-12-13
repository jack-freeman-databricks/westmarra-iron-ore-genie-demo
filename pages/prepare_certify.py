"""Prepare UI certification of the Pages (no API for Page certification): upload the Page list to the media volume and
write output/certify_pages.js with this deployment's catalog and workspace id. See the header of pages/certify_pages.js."""
import json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402

items = [[v, k] for k, v in sorted(json.loads((ROOT / "output" / "registry_pages.json").read_text()).items())]
tmp = ROOT / "output" / "_cert_items.json"
tmp.write_text(json.dumps(items))
subprocess.run(["databricks", "fs", "cp", "--overwrite", str(tmp), f"dbfs:{C.MEDIA}/diagrams/_cert_items.json", "--profile", C.PROFILE], check=True, capture_output=True)
js = (ROOT / "pages" / "certify_pages.js").read_text().replace("__CATALOG__", C.CATALOG).replace("__WORKSPACE_ID__", C.WORKSPACE_ID)
(ROOT / "output" / "certify_pages.js").write_text(js)
print(f"{len(items)} Pages; paste output/certify_pages.js into DevTools on any Page, then run __wmiRun in batches of 45")
