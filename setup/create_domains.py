"""Find or create the Discover domain and its four subdomains (Domains API, Public Preview).

Domains are account-scoped and governed-tag based; you need permission to create domains/tag policies.
Untested on the original build account (it was at the domain cap, so the domains were created in the UI).
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config as C  # noqa: E402

SUB = {"Mining/Geology": ("Orebodies, block model, grade control and reconciliation", "MICROSCOPE"),
       "Mining/Mining Operations": ("Pits, fleet, ROM production and delays", "CRANE_TOWER"),
       "Mining/Processing": ("Plants, product stockpiles and train load-out", "FADERS"),
       "Mining/Supply Chain": ("Rail, Port Calder, blending, shipping and customers", "SAILBOAT")}

ids = dict(C.SUBDOMAINS)
if not ids.get("Mining"):
    r = C.api("post", "/api/2.0/domains", {"tag_key": C.tag_key("Mining"), "subtitle": "Mining and Processing", "icon": {"name": "CUBE_TRANSPARENT"}}, check=False)
    ids["Mining"] = r.get("domain_id")
    print("  domain", C.tag_key("Mining"), "->", ids["Mining"] or r)
for node, (sub, icon) in SUB.items():
    if ids.get(node):
        print(f"  {C.tag_key(node)}: exists {ids[node]}")
        continue
    r = C.api("post", "/api/2.0/domains", {"tag_key": C.tag_key(node), "parent_domain_id": ids["Mining"], "subtitle": sub, "icon": {"name": icon}}, check=False)
    print(f"  {C.tag_key(node)} ->", r.get("domain_id") or r)
(C.ROOT / "output" / ".deploy_cache.json").unlink(missing_ok=True)      # re-discover domain ids next run
print("If creation failed: create the domain and subdomains in Discover (Create domain), then re-run.")
