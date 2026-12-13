"""Validate model/catalog.yaml against the conformed tables in output/tables/.

Checks
  1. every parquet table is in the catalog and every catalog table has a parquet
  2. required table fields (domain_tag matches schema, source_system, landing_format, grain, comment, synthetic note)
  3. every column has a non-empty comment; no catalog columns missing from the data
  4. primary keys exist and are unique (nulls only allowed in nullable_key_columns)
  5. expectations: 1 to 6 per table; each one parses and passes on the conformed data (polars SQL;
     a row fails when the expression is false or null, so expressions must be null-safe)
  6. no em/en dashes; gold_tables proposals have comments for every column
Exit code 0 = pass.
"""
from __future__ import annotations

import sys
from pathlib import Path

import polars as pl
import yaml

ROOT = Path(__file__).resolve().parent.parent
CAT = ROOT / "model" / "catalog.yaml"
TABLES = ROOT / "output" / "tables"

DOMAIN = {"wmi_ref": "Mining", "wmi_planning": "Mining", "wmi_value_chain": "Mining", "wmi_geology": "Mining/Geology",
          "wmi_mining": "Mining/Mining Operations", "wmi_processing": "Mining/Processing", "wmi_supply_chain": "Mining/Supply Chain"}
SOURCES = {"Fleet Management System", "Plant Historian", "Rail Traffic Management System", "Port Control System",
           "Marine & Commercial System", "Maintenance Management System (CMMS)", "Crew Rostering System", "Geology Database",
           "Integrated Planning", "Weather Service", "Master Data"}
FORMATS = {"csv", "json", "parquet"}


def main() -> int:
    raw = CAT.read_text()
    cat = yaml.safe_load(raw)
    errors, warnings = [], []
    if "—" in raw or "–" in raw:
        errors.append("catalog contains em/en dashes")
    note = cat["conventions"]["synthetic_note"]
    files = {f"{p.parent.name}.{p.stem}": p for p in sorted(TABLES.glob("*/*.parquet"))}
    tabs = cat["tables"]
    for t in sorted(set(files) - set(tabs)):
        errors.append(f"{t}: parquet has no catalog entry")
    for t in sorted(set(tabs) - set(files)):
        errors.append(f"{t}: catalog entry has no parquet")
    ncols = nexp = 0
    for name in sorted(set(files) & set(tabs)):
        spec = tabs[name]
        df = pl.read_parquet(files[name])
        schema = name.split(".")[0]
        if spec.get("domain_tag") != DOMAIN[schema]:
            errors.append(f"{name}: domain_tag {spec.get('domain_tag')!r} != {DOMAIN[schema]!r}")
        if spec.get("source_system") not in SOURCES:
            errors.append(f"{name}: unknown source_system {spec.get('source_system')!r}")
        if spec.get("landing_format") not in FORMATS:
            errors.append(f"{name}: bad landing_format {spec.get('landing_format')!r}")
        for f in ("grain", "comment"):
            if not str(spec.get(f) or "").strip():
                errors.append(f"{name}: missing {f}")
        if not str(spec.get("comment", "")).rstrip().endswith(note):
            errors.append(f"{name}: table comment should end with the synthetic-data note")
        cols = spec.get("columns") or {}
        for c in df.columns:
            ncols += 1
            cs = cols.get(c)
            if not cs or not str(cs.get("comment") or "").strip():
                errors.append(f"{name}.{c}: missing column comment")
        for c in set(cols) - set(df.columns):
            errors.append(f"{name}.{c}: in catalog but not in data")
        pk = spec.get("primary_key") or []
        nullable = set(spec.get("nullable_key_columns") or [])
        if not pk:
            errors.append(f"{name}: no primary_key")
        elif any(k not in df.columns for k in pk):
            errors.append(f"{name}: primary key {pk} has columns not in data")
        else:
            dups = df.height - df.select(pk).unique().height
            if dups:
                errors.append(f"{name}: primary key {pk} not unique ({dups} duplicate rows)")
            for k in pk:
                if k not in nullable and df[k].null_count():
                    errors.append(f"{name}: primary key column {k} has {df[k].null_count()} nulls")
        exps = spec.get("expectations") or []
        if not 1 <= len(exps) <= 6:
            errors.append(f"{name}: {len(exps)} expectations (want 1 to 6)")
        ctx = pl.SQLContext(t=df)
        for e in exps:
            nexp += 1
            try:
                n = ctx.execute(f"SELECT COUNT(*) AS n FROM t WHERE NOT COALESCE(({e['expr']}), FALSE)", eager=True)["n"][0]
                if n:
                    errors.append(f"{name}: expectation {e['name']} fails on {n} conformed rows: {e['expr']}")
            except Exception as ex:  # parse or type error
                errors.append(f"{name}: expectation {e['name']} does not evaluate ({type(ex).__name__}: {str(ex)[:120]})")
    for name, spec in (cat.get("gold_tables") or {}).items():
        if not str(spec.get("comment") or "").strip():
            errors.append(f"gold {name}: missing comment")
        for c, cs in (spec.get("columns") or {}).items():
            if not str((cs or {}).get("comment") or "").strip():
                errors.append(f"gold {name}.{c}: missing column comment")
    print(f"catalog: {len(tabs)} tables, {ncols} columns, {nexp} expectations, {len(cat.get('gold_tables') or {})} gold proposals")
    for w in warnings:
        print("WARN ", w)
    for e in errors:
        print("ERROR", e)
    print("PASS" if not errors else f"FAIL ({len(errors)} errors)")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
