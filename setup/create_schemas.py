"""Create the Westmarra schemas and volumes in the configured catalog (idempotent)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config as C  # noqa: E402

SCHEMAS = {
    "wmi_ref": "Westmarra Iron reference data: sites, calendar, products, customers, costs, weather, maintenance, crew roster, and the landing zone for source-system extracts.",
    "wmi_geology": "Westmarra Iron geology: orebodies, ore types, block model, grade control samples, grade reconciliation (F1/F2/F3).",
    "wmi_mining": "Westmarra Iron mining operations: pits, dig blocks, fleet, shift production plan vs actual, equipment delays, ROM pads.",
    "wmi_processing": "Westmarra Iron processing: crushing, screening and beneficiation plants, mine product stockpiles, train load-out (TLO).",
    "wmi_supply_chain": "Westmarra Iron supply chain: rail network, trains, possessions, Port Calder stockyard and blending, shipping, cargo quality, contracts, prices, scenarios.",
    "wmi_planning": "Westmarra Iron 24h Integrated Operations Plans (IOP): plan PDFs, parsed plan tables, plan vs actual.",
    "wmi_value_chain": "Westmarra Iron end-to-end value chain: daily planned, actual and capacity tonnes by stage, and the binding constraint.",
    "wmi_raw": "Westmarra Iron bronze layer: raw, append-only source-system extracts ingested by the westmarra-ops-pipeline. Not curated; use the subdomain schemas instead.",
    "wmi_admin": "Westmarra Iron demo admin: demo guide and verification reports. Deliberately NOT part of the Mining domain (it contains the story and the answers).",
}
VOLUMES = {
    ("wmi_ref", "landing"): "Landing zone for synthetic source-system extracts (Auto Loader source of the bronze layer).",
    ("wmi_ref", "media"): "Diagrams and images embedded in Pages and wikis.",
    ("wmi_ref", "staging"): "Staging area for optimisation job outputs before they are written to UC tables.",
    ("wmi_planning", "iop_documents"): "24h Integrated Operations Plan PDFs (iop/YYYY-MM/IOP-YYYYMMDD-Rev<letter>.pdf) and weekly coordination minutes and incident reports (meetings/). Attached to the Integrated Planning Genie Agent.",
    ("wmi_admin", "demo_guide"): "DEMO_GUIDE.md and VERIFICATION.md for presenters.",
}

for s, com in SCHEMAS.items():
    r = C.cli("schemas", "create", s, C.CATALOG, "--comment", com, check=False)
    print(f"  schema {C.CATALOG}.{s}: {'created' if r.returncode == 0 else ('exists' if 'already exists' in r.stderr.lower() else r.stderr.strip()[:160])}")
for (s, v), com in VOLUMES.items():
    r = C.cli("volumes", "create", C.CATALOG, s, v, "MANAGED", "--comment", com, check=False)
    print(f"  volume {C.CATALOG}.{s}.{v}: {'created' if r.returncode == 0 else ('exists' if 'already exists' in r.stderr.lower() else r.stderr.strip()[:160])}")
