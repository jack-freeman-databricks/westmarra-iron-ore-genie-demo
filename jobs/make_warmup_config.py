"""Write jobs/warmup_config.json (agents + sample questions + saved query ids) for the warm-up job."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from genie.agents import AGENTS  # noqa: E402
import config as C  # noqa: E402
reg = json.loads((ROOT / "output" / "registry_agents.json").read_text())["agents_by_key"]
dash = ROOT / "output" / "registry_dashboards.json"
q = json.loads(dash.read_text()).get("queries", {}) if dash.exists() else {}
cfg = {"agents": [{"title": a["title"], "space_id": reg[a["key"]], "questions": a["samples"]} for a in AGENTS if a["key"] in reg],
       "query_ids": list(q.values()), "warehouse_id": C.WAREHOUSE_ID}
(ROOT / "jobs" / "warmup_config.json").write_text(json.dumps(cfg, indent=1))
print(f"{len(cfg['agents'])} agents, {sum(len(a['questions']) for a in cfg['agents'])} questions, {len(cfg['query_ids'])} saved queries")
