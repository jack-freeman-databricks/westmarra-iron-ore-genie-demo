"""Assign each Westmarra dashboard to its Mining domain node (workspace entity tag assignment, Public Preview)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402

TAGS = {"Mine-to-Ship Overview": "Mining", "24h Plan Compliance": "Mining", "Geology & Grade Reconciliation": "Mining/Geology",
        "Mine & Fleet": "Mining/Mining Operations", "Processing & Train Load-Out": "Mining/Processing",
        "Rail Network": "Mining/Supply Chain", "Port, Blending & Shipping": "Mining/Supply Chain"}
reg = json.loads((ROOT / "output" / "registry_dashboards.json").read_text())["dashboards"]
for title, did in reg.items():
    key = TAGS[title.split(" · ", 1)[1]]
    r = C.cli("workspace-entity-tag-assignments", "create-tag-assignment", "dashboards", did, key, check=False)
    ok = r.returncode == 0 or "already" in (r.stderr or "").lower()
    got = C.cli("workspace-entity-tag-assignments", "list-tag-assignments", "dashboards", did, json_out=True, check=False)
    keys = [t.get("tag_key") for t in (got if isinstance(got, list) else got.get("tag_assignments", []))] if got else []
    print(f"  {'ok' if ok else 'FAIL'} {title:55s} <- {key:28s} now: {keys}" + ("" if ok else "  " + r.stderr.strip()[:150]))
