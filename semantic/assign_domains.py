"""Tag every Westmarra schema, table, view and volume to its Mining domain node (governed tag = subdomain key).
Bronze (wmi_raw) is deliberately left out of the domain. Idempotent."""
from __future__ import annotations
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config as C  # noqa: E402


def tag(args):
    fqn, key, et = args
    r = C.cli("entity-tag-assignments", "create", fqn, key, et, check=False)
    return fqn, (r.returncode == 0 or "already" in (r.stderr or "").lower()), (r.stderr or "")[:120]


def main():
    jobs = []
    for schema, key in C.SCHEMA_TAG.items():
        jobs.append((f"{C.CATALOG}.{schema}", key, "schemas"))
        for (t,) in C.sql(f"SELECT table_name FROM {C.CATALOG}.information_schema.tables WHERE table_schema = '{schema}' AND table_name NOT LIKE '\\_\\_%'")["rows"]:
            jobs.append((f"{C.CATALOG}.{schema}.{t}", key, "tables"))
        for (v,) in C.sql(f"SELECT volume_name FROM {C.CATALOG}.information_schema.volumes WHERE volume_schema = '{schema}'")["rows"]:
            jobs.append((f"{C.CATALOG}.{schema}.{v}", key, "volumes"))
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(tag, jobs))
    bad = [r for r in res if not r[1]]
    print(f"tagged {len(res) - len(bad)}/{len(res)} assets")
    for b in bad[:10]:
        print("  FAIL", b[0], b[2])


if __name__ == "__main__":
    main()
