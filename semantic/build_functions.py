"""Create the UC SQL functions (semantic/functions.sql, {catalog} placeholder) and tag them to Supply Chain."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402

src = (ROOT / "semantic" / "functions.sql").read_text().replace("{catalog}", C.CATALOG)
for stmt in [s for s in src.split(";\n\nCREATE")]:
    stmt = stmt if stmt.startswith("CREATE") else "CREATE" + stmt
    C.sql(stmt.rstrip().rstrip(";"))
for fn in ("fn_blend_options", "fn_rail_capacity_whatif"):
    C.cli("entity-tag-assignments", "create", f"{C.CATALOG}.wmi_supply_chain.{fn}", C.tag_key("Mining/Supply Chain"), "functions", check=False)
print("functions ok")
