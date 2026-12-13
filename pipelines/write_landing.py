"""Write the conformed tables as source-system extracts into the landing volume.

Each table lands under <LANDING>/<system_slug>/<table>/ in the format its source system produces
(catalog.yaml `source_system` / `landing_format`, falling back to the defaults below). A few defect
rows (null keys, negative tonnes, exact duplicates) are injected into the big fact tables so the
silver-layer expectations and de-duplication have something real to do. Removing them restores
the conformed truth exactly.

Usage: python pipelines/write_landing.py [--no-upload]
"""
from __future__ import annotations

import datetime as dt
import shutil
import subprocess
import sys
from pathlib import Path

import polars as pl
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import config as C  # noqa: E402

TABLES = ROOT / "output" / "tables"
LOCAL = ROOT / "output" / "landing"

SYSTEM_SLUG = {
    "Fleet Management System": "fms", "Plant Historian": "historian", "Rail Traffic Management System": "rtms",
    "Port Control System": "pcs", "Marine & Commercial System": "marine", "Maintenance Management System (CMMS)": "cmms",
    "Crew Rostering System": "crew", "Geology Database": "geology", "Integrated Planning": "planning",
    "Weather Service": "weather", "Master Data": "masterdata",
}
SYSTEM_FORMAT = {"fms": "csv", "historian": "parquet", "rtms": "json", "pcs": "json", "marine": "csv", "cmms": "csv",
                 "crew": "csv", "geology": "csv", "planning": "json", "weather": "csv", "masterdata": "csv"}


def default_system(schema: str, table: str) -> str:
    if table.startswith(("dim_", "geo_ore_type", "mo_pit", "pr_plant", "sc_rail_section", "sc_rake", "sc_delay_cause")) and table not in ("pr_plant_hourly", "pr_plant_downtime", "sc_rake_availability_daily"):
        return "Master Data"
    if schema == "wmi_geology":
        return "Geology Database"
    if schema == "wmi_mining":
        return "Fleet Management System"
    if table in ("pr_plant_hourly", "pr_plant_downtime", "pr_mine_stockpile_daily", "pr_mine_stockpile_lot", "pr_lot_dig_block"):
        return "Plant Historian"
    if table in ("pr_train_loadout", "pr_tlo_lot") or table.startswith(("sc_train", "sc_rail", "sc_track", "sc_rake")):
        return "Rail Traffic Management System"
    if table.startswith(("sc_port", "sc_maintenance_plan")):
        return "Port Control System"
    if table.startswith(("sc_vessel", "sc_cargo", "sc_sales", "sc_market")):
        return "Marine & Commercial System"
    if table == "ref_maintenance_work_order":
        return "Maintenance Management System (CMMS)"
    if table == "ref_crew_roster":
        return "Crew Rostering System"
    if table == "ref_weather_daily":
        return "Weather Service"
    if table == "ref_cost_rate":
        return "Master Data"
    return "Integrated Planning"


def catalog() -> dict:
    p = ROOT / "model" / "catalog.yaml"
    return yaml.safe_load(p.read_text()).get("tables", {}) if p.exists() else {}


DEFECTS = {  # table -> (key column, tonnage column)
    "sc_train_trip": ("train_trip_id", "loaded_wet_t"),
    "pr_train_loadout": ("tlo_event_id", "loaded_wet_t"),
    "mo_shift_production": ("pit_id", "actual_rom_t"),
    "pr_plant_hourly": ("plant_id", "feed_t"),
    "sc_port_unload": ("unload_id", "unloaded_wet_t"),
    "sc_vessel_call": ("vessel_call_id", "cargo_t"),
}


def inject(df: pl.DataFrame, table: str) -> pl.DataFrame:
    if table not in DEFECTS or df.height < 50:
        return df
    key, ton = DEFECTS[table]
    n = max(2, df.height // 300)
    a = df.sample(n, seed=1).with_columns(pl.lit(None, dtype=df.schema[key]).alias(key))
    b = df.sample(n, seed=2).with_columns((-pl.col(ton).abs()).alias(ton))
    c = df.sample(n, seed=3)                                       # exact duplicates
    return pl.concat([df, a, b, c]).sample(fraction=1.0, shuffle=True, seed=4)


def main(upload: bool = True):
    cat = catalog()
    if LOCAL.exists():
        shutil.rmtree(LOCAL)
    manifest = []
    now = dt.datetime(2026, 12, 1, 2, 0)
    for f in sorted(TABLES.glob("*/*.parquet")):
        schema, table = f.parent.name, f.stem
        meta = cat.get(f"{schema}.{table}", {})
        system = meta.get("source_system") or default_system(schema, table)
        slug = SYSTEM_SLUG.get(system, "planning")
        fmt = meta.get("landing_format") or SYSTEM_FORMAT[slug]
        df = pl.read_parquet(f)
        df = inject(df, table).with_columns(pl.lit(system).alias("_source_system"), pl.lit(now).alias("_extract_ts"))
        out = LOCAL / slug / table
        out.mkdir(parents=True, exist_ok=True)
        if fmt == "csv":
            df.write_csv(out / f"{table}.csv", datetime_format="%Y-%m-%d %H:%M:%S", date_format="%Y-%m-%d")
        elif fmt == "json":
            df.with_columns([pl.col(c).dt.strftime("%Y-%m-%d %H:%M:%S") for c, t in df.schema.items() if t == pl.Datetime] +
                            [pl.col(c).dt.strftime("%Y-%m-%d") for c, t in df.schema.items() if t == pl.Date]).write_ndjson(out / f"{table}.json")
        else:   # tag naive datetimes as UTC so Spark reads TIMESTAMP (not TIMESTAMP_NTZ); values are AWST wall-clock
            df.with_columns([pl.col(c).dt.replace_time_zone("UTC") for c, t in df.schema.items() if isinstance(t, pl.Datetime)]).write_parquet(out / f"{table}.parquet")
        manifest.append(dict(schema=schema, table=table, system=system, slug=slug, format=fmt, rows=df.height))
    (LOCAL / "_manifest.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False))
    print(f"wrote {len(manifest)} extracts to {LOCAL}")
    if upload:
        C.cli("fs", "rm", "-r", f"dbfs:{C.LANDING}/", check=False)
        for attempt in range(4):        # transient network errors happen on big recursive copies; cp --overwrite is idempotent
            r = subprocess.run(["databricks", "fs", "cp", "-r", "--overwrite", str(LOCAL), f"dbfs:{C.LANDING}/", "--profile", C.PROFILE],
                               capture_output=True, text=True)
            if r.returncode == 0:
                break
            print(f"upload attempt {attempt + 1} failed: {r.stderr[:200]}")
        if r.returncode != 0:
            raise SystemExit("landing upload failed")
        n_local = sum(1 for p in LOCAL.rglob("*") if p.is_file())
        print(f"upload: ok ({n_local} files)")
    return manifest


if __name__ == "__main__":
    main(upload="--no-upload" not in sys.argv)
