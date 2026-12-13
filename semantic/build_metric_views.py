"""Create/replace the Westmarra metric views, smoke-test every measure, certify and tag them.

Usage: python semantic/build_metric_views.py [name ...]     (no args = all)
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402
from semantic.metric_views import MVS  # noqa: E402

OUT = ROOT / "semantic" / "yaml"


def to_yaml(mv: dict) -> str:
    def item(t):
        name, expr, disp, com, syn, fmt = t
        d = {"name": name, "expr": expr, "display_name": disp, "comment": com}
        if syn:
            d["synonyms"] = syn[:10]
        if fmt:
            d["format"] = fmt
        return d
    doc = {"version": "1.1", "comment": mv["comment"], "source": mv["source"]}
    if mv.get("joins"):
        doc["joins"] = mv["joins"]
    doc["fields"] = [item(x) for x in mv["fields"]]
    doc["measures"] = [item(x) for x in mv["measures"]]

    class D(yaml.SafeDumper):
        def ignore_aliases(self, data):
            return True

    def str_rep(dumper, data):
        if "\n" in data:
            return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")
        return dumper.represent_scalar("tag:yaml.org,2002:str", data)
    D.add_representer(str, str_rep)
    return yaml.dump(doc, Dumper=D, sort_keys=False, width=10000, allow_unicode=True)


def build(mv: dict):
    fqn = f"{C.CATALOG}.{mv['schema']}.{mv['name']}"
    y = to_yaml(mv)
    OUT.mkdir(exist_ok=True)
    (OUT / f"{mv['name']}.yaml").write_text(y)
    C.sql(f"CREATE OR REPLACE VIEW {fqn}\nWITH METRICS\nLANGUAGE YAML\nAS $$\n{y}$$")
    # smoke test: every measure, grouped by the first non-date field
    gb = next((x[0] for x in mv["fields"] if not x[0].startswith("production_")), mv["fields"][0][0])
    ms = ", ".join(f"MEASURE({m[0]}) AS {m[0]}" for m in mv["measures"])
    r = C.sql(f"SELECT {gb}, {ms} FROM {fqn} GROUP BY {gb} ORDER BY {gb} LIMIT 8")
    C.sql(f"ALTER VIEW {fqn} SET TAGS ('system.certification_status' = 'certified')", check=False)
    t = C.cli("entity-tag-assignments", "create", fqn, C.tag_key(mv["tag"]), "tables", check=False)
    tag_ok = t.returncode == 0 or "already" in (t.stderr or "").lower()
    print(f"  OK {fqn}  ({len(mv['fields'])} fields, {len(mv['measures'])} measures, {len(r['rows'])} groups)  tag={'ok' if tag_ok else t.stderr.strip()[:80]}")
    return r


def main(names):
    todo = [m for m in MVS if not names or m["name"] in names]
    fails = []
    for mv in todo:
        try:
            build(mv)
        except Exception as e:  # noqa: BLE001
            fails.append(mv["name"])
            print(f"  FAIL {mv['name']}: {str(e)[:600]}")
    print(f"{len(todo) - len(fails)}/{len(todo)} metric views built" + (f"; failed: {fails}" if fails else ""))


if __name__ == "__main__":
    main(sys.argv[1:])
