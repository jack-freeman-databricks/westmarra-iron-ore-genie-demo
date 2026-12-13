"""Optimisation layer: forward rail-schedule scenarios, WMF blend candidate grid, product options.

Rail scenarios re-run the same simulator from the same history and continue the forward horizon
(14 days after AS_OF) under each scenario's dispatch policy, 3 replications each.
Writes output/tables/wmi_supply_chain/{rail_schedule_scenario, rail_scenario_kpi_daily,
rail_schedule_scenario_slot, blend_candidate_grid, product_option_evaluation}.parquet

Usage: python sim/optimise.py   (then: python sim/optimise.py --load  to write the tables to UC)
"""
from __future__ import annotations

import datetime as dt
import itertools
import statistics as stt
import sys
from collections import defaultdict
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sim.engine import ELEMS, HUBS, Sim, load_model  # noqa: E402

OUT = ROOT / "output" / "optim"
REPS = 3


def scenario_kpis(m, scn, rep):
    s = Sim(m, scenario=scn, run_forward=True, fwd_seed=rep).run(plans=False)
    rows = []
    trips = [t for t in s.out["_trips"] if t.get("load_start_h") is not None and t["load_start_h"] >= s.H_END]
    ves = [v for v in s.vessels if v.get("load_end_h") and s.H_END <= v["load_end_h"] < s.H_FWD_END]
    covers = defaultdict(list)
    for x in s.out["_port_stock"]:
        d = (x["production_date"] - s.as_of).days - 1
        if 0 <= d < s.fwd:
            covers[d].append(x)
    for d in range(s.fwd):
        date = s.as_of + dt.timedelta(days=d + 1)
        dt_ = [t for t in trips if s.pday(t["load_start_h"]) - s.ndays == d]
        vd = [v for v in ves if s.pday(v["load_end_h"]) - s.ndays == d]
        dem = 0.0
        for v in vd:
            lay = v["cargo_t"] / m["contracts"]["default"]["laytime_rate_t_per_day"] * 24
            used = v["load_end_h"] - (v["nor_h"] + 6)
            dem += max(0.0, used - lay) / 24 * v["demurrage_rate"]
        km = {h: sum(l for _, l in s.routes[h]) for h in HUBS}
        rail_var = sum(t["wet_t"] * km[t["hub"]] * m["costs"]["rail_usd_per_tkm"] for t in dt_)
        fixed = (m["costs"]["rake_lease_usd_per_day"] if scn == "RAKE7" and d >= 1 else 0.0) + \
                (m["costs"]["crew_backfill_usd_per_shift"] * m["rail_scenarios"]["DAYSPUR"]["crew_backfill_drivers"] if scn == "DAYSPUR" else 0.0)
        cv = {x["product_code"]: x["days_of_cover"] for x in covers.get(d, [])}
        rows.append(dict(scenario_code=scn, replication=rep, forecast_date=date, forward_day=d + 1,
                         trains_railed=len(dt_), railed_t=sum(t["wet_t"] for t in dt_),
                         avg_cycle_h=stt.mean([t["complete_h"] - t["dispatch_h"] for t in dt_ if t.get("complete_h")]) if any(t.get("complete_h") for t in dt_) else None,
                         crew_delay_h=sum(t["delays"].get("CRW", 0) for t in dt_), port_queue_h=sum(t["delays"].get("PRT", 0) for t in dt_),
                         possession_delay_h=sum(t["delays"].get("POS", 0) for t in dt_),
                         wmf_days_of_cover=cv.get("WMF"), bbf_days_of_cover=cv.get("BBF"), wml_days_of_cover=cv.get("WML"),
                         vessels_loaded=len(vd), shipped_t=sum(v["cargo_t"] for v in vd), demurrage_usd=dem,
                         rail_variable_cost_usd=rail_var, scenario_fixed_cost_usd=fixed))
    slots = [dict(scenario_code=scn, train_seq=i + 1, rake_id=t["rake_id"], origin_site_code=t["hub"], product_type=t["ptype"],
                  depart_port_ts=s.ts(t["dispatch_h"]), load_start_ts=s.ts(t["load_start_h"]), load_end_ts=s.ts(t["load_end_h"]),
                  port_arrive_ts=s.ts(t["port_arrive_h"]) if t.get("port_arrive_h") else None, planned_t=round(t["wet_t"]))
             for i, t in enumerate(sorted(trips, key=lambda t: t["dispatch_h"]))] if rep == 0 else []
    return rows, slots, s


def rail_scenarios(m):
    kp, sl = [], []
    for scn in m["rail_scenarios"]:
        for rep in range(REPS):
            rows, slots, s = scenario_kpis(m, scn, rep)
            kp += rows
            sl += slots
        print(f"  scenario {scn}: done")
    kdf = pl.DataFrame(kp)
    daily = kdf.group_by(["scenario_code", "forecast_date", "forward_day"]).agg(
        pl.col("trains_railed").mean().round(2), pl.col("railed_t").mean().round(0), pl.col("avg_cycle_h").mean().round(2),
        pl.col("crew_delay_h").mean().round(2), pl.col("port_queue_h").mean().round(2), pl.col("possession_delay_h").mean().round(2),
        pl.col("wmf_days_of_cover").mean().round(2), pl.col("bbf_days_of_cover").mean().round(2), pl.col("wml_days_of_cover").mean().round(2),
        pl.col("vessels_loaded").mean().round(2), pl.col("shipped_t").mean().round(0), pl.col("demurrage_usd").mean().round(0),
        pl.col("rail_variable_cost_usd").mean().round(0), pl.col("scenario_fixed_cost_usd").mean().round(0),
        pl.len().alias("replications")).sort(["scenario_code", "forecast_date"])
    margin = 55.0      # USD per wmt railed and shipped (FOB margin assumption for valuing extra tonnes)
    base = daily.filter(pl.col("scenario_code") == "BASE").select("forecast_date", pl.col("railed_t").alias("b_t"), pl.col("demurrage_usd").alias("b_dem"))
    daily = daily.join(base, on="forecast_date").with_columns(
        (pl.col("railed_t") - pl.col("b_t")).round(0).alias("railed_t_vs_base"),
        (pl.col("demurrage_usd") - pl.col("b_dem")).round(0).alias("demurrage_vs_base_usd"),
        pl.lit(margin).alias("margin_usd_per_t")).with_columns(
        (pl.col("railed_t_vs_base") * margin - pl.col("scenario_fixed_cost_usd") - pl.col("demurrage_vs_base_usd")).round(0).alias("net_benefit_vs_base_usd")).drop("b_t", "b_dem")
    scen = pl.DataFrame([dict(scenario_code=k, scenario_name=v["name"], description=v["description"], is_base=(k == "BASE"),
                              rakes=v.get("rakes", m["rail"]["rakes"]), horizon_days=m["time"]["forward_days"], replications=REPS)
                         for k, v in m["rail_scenarios"].items()])
    return scen, daily, pl.DataFrame(sl), s


def recent_grades(T_lots: pl.DataFrame, s: Sim, m):
    """Measured (train assay) and block-model grades of each hub's fines over the last 30 days."""
    trips = [t for t in s.out["_trips"] if t.get("load_start_h") and s.H_END - 30 * 24 <= t["load_start_h"] < s.H_END and t["ptype"] == "fines"]
    meas, model = {}, {}
    for hub in HUBS:
        ts = [t for t in trips if t["hub"] == hub]
        w = sum(t["wet_t"] for t in ts)
        meas[hub] = {e: sum(t["g"][e] * t["wet_t"] for t in ts) / w for e in ELEMS}
        model[hub] = {e: sum(t["gm"][e] * t["wet_t"] for t in ts) / w for e in ELEMS}
    return meas, model


def blend_grid(m, s, daily):
    meas, model = recent_grades(None, s, m)
    base = daily.filter(pl.col("scenario_code") == "BASE")
    # 14-day forward fines supply by hub from the BASE scenario trips (approx: production rate x 14 days x fines share)
    supply = {}
    for hub in HUBS:
        site = m["sites"][hub]
        lf = site["plant"]["lump_fraction"]
        supply[hub] = s._prod_rate(hub, s.H_END) * 24 * 14 * (1 - lf)
    idx = 103.5
    spec = m["products"]["WMF"]["spec"]
    terms = m["contracts"]["SSW"]["penalties"]
    cost = {h: m["costs"]["mining_usd_per_t"][h] + m["costs"]["processing_usd_per_t"][h] + m["costs"]["rail_usd_per_tkm"] * sum(l for _, l in s.routes[h]) + m["costs"]["port_usd_per_t"] for h in HUBS}
    rows = []
    steps = range(0, 101, 5)
    rid = 0
    for k, t, b in itertools.product(steps, steps, steps):
        y = 100 - k - t - b
        if y < 0:
            continue
        sh = {"KUR": k / 100, "TAL": t / 100, "BIN": b / 100, "YEL": y / 100}
        gm = {e: sum(sh[h] * model[h][e] for h in HUBS) for e in ELEMS}
        gs = {e: sum(sh[h] * meas[h][e] for h in HUBS) for e in ELEMS}
        ok_meas = gs["SiO2"] <= spec["SiO2_max"] and gs["Al2O3"] <= spec["Al2O3_max"] and gs["P"] <= spec["P_max"] and gs["Fe"] >= spec["Fe_min"]
        ok_model = gm["SiO2"] <= spec["SiO2_max"] and gm["Al2O3"] <= spec["Al2O3_max"] and gm["P"] <= spec["P_max"] and gm["Fe"] >= spec["Fe_min"]
        pen = max(0, gs["SiO2"] - terms["SiO2"]["threshold"]) * terms["SiO2"]["usd_per_dmt_per_pct"] + \
              max(0, gs["Al2O3"] - terms["Al2O3"]["threshold"]) * terms["Al2O3"]["usd_per_dmt_per_pct"] + \
              max(0, (gs["P"] - terms["P"]["threshold"]) / 0.01) * terms["P"]["usd_per_dmt_per_0_01"]
        value = idx + (gs["Fe"] - 62) * m["market"]["fe_unit_adjust_usd_per_pct"] + m["products"]["WMF"]["premium_usd"] - pen
        c = sum(sh[h] * cost[h] for h in HUBS)
        max_t = min((supply[h] / sh[h] for h in HUBS if sh[h] > 0), default=0)
        rid += 1
        rows.append(dict(recipe_id=f"WMF-G{rid:04d}", product_code="WMF", kur_pct=k, tal_pct=t, bin_pct=b, yel_pct=y,
                         model_fe_pct=round(gm["Fe"], 2), model_sio2_pct=round(gm["SiO2"], 2), model_al2o3_pct=round(gm["Al2O3"], 2), model_p_pct=round(gm["P"], 3),
                         measured_fe_pct=round(gs["Fe"], 2), measured_sio2_pct=round(gs["SiO2"], 2), measured_al2o3_pct=round(gs["Al2O3"], 2), measured_p_pct=round(gs["P"], 3),
                         meets_spec_on_model=ok_model, meets_spec_on_measured=ok_meas,
                         expected_penalty_usd_per_dmt=round(pen, 2), value_usd_per_dmt=round(value, 2), cost_usd_per_wmt=round(c, 2),
                         margin_usd_per_wmt=round(value * (1 - spec["moisture_typ"] / 100) - c, 2), max_wmf_tonnes_14d=round(max_t, -3),
                         grade_basis_note="measured = last 30 days of train assays; model = block-model grades of the same trains"))
    return pl.DataFrame(rows), meas, model


def product_options(m, meas):
    """Quarterly comparison of what to do with Yelgan Creek ore."""
    q_days = 91
    sup = {"KUR": 52500, "TAL": 28500, "BIN": 35500, "YEL": 13500}       # fines t/day (approx, current run-rate)
    spec = {p: m["products"][p]["spec"] for p in m["products"]}
    prem = {p: m["products"][p]["premium_usd"] for p in m["products"]}
    terms = m["contracts"]["SSW"]["penalties"]
    idx = 103.5

    def grade(rec):
        return {e: sum(rec[h] * meas[h][e] for h in rec) for e in ELEMS}

    def value(prod, g):
        if prod == "WMG":     # sold under its own (mid-grade) specification
            thr = {"SiO2": spec["WMG"]["SiO2_max"], "Al2O3": spec["WMG"]["Al2O3_max"], "P": spec["WMG"]["P_max"]}
        else:
            thr = m["contracts"]["product_specific_thresholds"].get(prod, {"SiO2": terms["SiO2"]["threshold"], "Al2O3": terms["Al2O3"]["threshold"], "P": terms["P"]["threshold"]})
        pen = max(0, g["SiO2"] - thr["SiO2"]) * 1.5 + max(0, g["Al2O3"] - thr["Al2O3"]) * 2.0
        return idx + (g["Fe"] - 62) * 1.4 + prem[prod] - pen, pen
    opts = {
        "STATUS_QUO": ("Status quo", {"WMF": {"KUR": .64, "TAL": .24, "YEL": .07, "BIN": .05}}, "Current WMF recipe with Yelgan at about 7%; remaining Yelgan into BBF."),
        "STORM_RECIPE": ("Repeat the storm-period recipe", {"WMF": {"KUR": .44, "TAL": .18, "YEL": .22, "BIN": .16}}, "WMF built at Yelgan 22% / Bindarra 16% whenever Kurra Downs is short."),
        "CAP_YEL_WMG": ("Cap Yelgan at 5% in WMF and launch WMG", {"WMF": {"KUR": .66, "TAL": .25, "YEL": .05, "BIN": .04}, "WMG": {"YEL": .45, "KUR": .35, "BIN": .20}},
                        "Keep WMF clean and sell a new Westmarra Mid-Grade Fines product built around Yelgan Creek ore."),
        "TALLIS_SWEETENER": ("More Mt Tallis sweetener in WMF", {"WMF": {"KUR": .56, "TAL": .30, "YEL": .10, "BIN": .04}}, "Raise the Mt Tallis fines share to carry more Yelgan in WMF (reduces Mt Tallis fines available for other blends)."),
    }
    rows = []
    for code, (name, recipes, desc) in opts.items():
        for prod, rec in recipes.items():
            # tonnes limited by the scarcest source
            avail = dict(sup)
            if code == "CAP_YEL_WMG" and prod == "WMG":
                avail = {h: sup[h] * (0.62 if h == "YEL" else 0.12) for h in sup}
            t_day = min(avail[h] / rec[h] for h in rec if rec[h] > 0)
            if prod == "WMF":
                t_day = min(t_day, 88000)
            g = grade(rec)
            v, pen = value(prod, g)
            dmt = t_day * q_days * (1 - spec[prod]["moisture_typ"] / 100)
            rows.append(dict(option_code=code, option_name=name, description=desc, product_code=prod,
                             recipe=" / ".join(f"{h} {s * 100:.0f}%" for h, s in rec.items()),
                             quarter_wet_t=round(t_day * q_days, -3), quarter_dry_t=round(dmt, -3),
                             fe_pct=round(g["Fe"], 2), sio2_pct=round(g["SiO2"], 2), al2o3_pct=round(g["Al2O3"], 2), p_pct=round(g["P"], 3),
                             meets_spec=g["SiO2"] <= spec[prod]["SiO2_max"] and g["Fe"] >= spec[prod]["Fe_min"],
                             expected_penalty_usd=round(pen * dmt, -3), value_usd_per_dmt=round(v, 2),
                             quarter_revenue_usd=round(v * dmt, -3), grade_basis="Measured train assays, last 30 days",
                             is_recommended=code == "CAP_YEL_WMG"))
    return pl.DataFrame(rows)


def main():
    m = load_model()
    print("rail scenarios ...")
    scen, daily, slots, s = rail_scenarios(m)
    print("blend grid ...")
    grid, meas, model = blend_grid(m, s, daily)
    opts = product_options(m, meas)
    OUT.mkdir(parents=True, exist_ok=True)
    scen.write_parquet(OUT / "rail_schedule_scenario.parquet")
    daily.write_parquet(OUT / "rail_scenario_kpi_daily.parquet")
    slots.write_parquet(OUT / "rail_schedule_scenario_slot.parquet")
    grid.write_parquet(OUT / "blend_candidate_grid.parquet")
    opts.write_parquet(OUT / "product_option_evaluation.parquet")
    summ = daily.group_by("scenario_code").agg(pl.col("trains_railed").sum().round(1), (pl.col("railed_t").sum() / 1000).round(0).alias("railed_kt"),
                                               (pl.col("demurrage_usd").sum() / 1000).round(0).alias("demurrage_k"), pl.col("wmf_days_of_cover").min(),
                                               ((pl.col("rail_variable_cost_usd").sum() + pl.col("scenario_fixed_cost_usd").sum()) / 1000).round(0).alias("cost_k")).sort("railed_kt", descending=True)
    print(summ)
    print("grid:", grid.height, "feasible on measured:", grid.filter(pl.col("meets_spec_on_measured")).height,
          "feasible on model only:", grid.filter(pl.col("meets_spec_on_model") & ~pl.col("meets_spec_on_measured")).height)
    print(opts.select("option_code", "product_code", "sio2_pct", "quarter_wet_t", "expected_penalty_usd", "quarter_revenue_usd"))


COMMENTS = {
    "rail_schedule_scenario": ("Rail Schedule Scenarios evaluated by the Westmarra rail simulator for the 14 days after the last actual day: Base Schedule, Leased 7th Rake, Day-Shift Spur Running, Synchronised Shutdown, Pulse Schedule and Cover-Priority Dispatch.", {}),
    "rail_scenario_kpi_daily": ("Daily KPIs of each Rail Schedule Scenario over the forward horizon (mean of the simulator replications): trains, railed tonnes, Train Cycle Time, crew and port delays, Stockyard Days of Cover, demurrage, costs and net benefit versus the Base Schedule.", {}),
    "rail_schedule_scenario_slot": ("Simulated train-by-train schedule for each Rail Schedule Scenario (first replication): the proposed Train Slots to compare with the 24h plan.", {}),
    "blend_candidate_grid": ("Blend Optimiser candidate grid for Westmarra Fines (WMF): every Blend Recipe in 5% steps across Kurra Downs, Mt Tallis, Bindarra and Yelgan Creek fines, with grades on block-model basis and on measured basis (last 30 days of train assays), spec checks, expected penalty under the strictest contract, value, cost and margin.", {}),
    "product_option_evaluation": ("Product Option Evaluation: quarterly comparison of what to do with Yelgan Creek ore (status quo, repeat the storm-period recipe, cap Yelgan in WMF and launch Westmarra Mid-Grade Fines (WMG), more Mt Tallis sweetener) on measured grades.", {}),
}


def load():
    import subprocess
    import config as C
    for name, (com, _) in COMMENTS.items():
        f = OUT / f"{name}.parquet"
        df = pl.read_parquet(f).with_columns([pl.col(c).dt.replace_time_zone("UTC") for c, t in pl.read_parquet(f).schema.items() if isinstance(t, pl.Datetime)])
        tmp = OUT / "_upload" / f"{name}.parquet"
        tmp.parent.mkdir(exist_ok=True)
        df.write_parquet(tmp)
        vol = f"/Volumes/{C.CATALOG}/wmi_ref/staging/optim/{name}/{name}.parquet"
        subprocess.run(["databricks", "fs", "mkdirs", f"dbfs:{vol.rsplit('/', 1)[0]}", "--profile", C.PROFILE], capture_output=True)
        subprocess.run(["databricks", "fs", "cp", "--overwrite", str(tmp), f"dbfs:{vol}", "--profile", C.PROFILE], check=True, capture_output=True)
        fqn = f"{C.CATALOG}.wmi_supply_chain.{name}"
        C.sql(f"CREATE OR REPLACE TABLE {fqn} COMMENT '{(com + ' Synthetic Westmarra Iron demo data.').replace(chr(39), chr(92) + chr(39))}' AS SELECT * FROM read_files('{vol}', format => 'parquet')")
        C.cli("entity-tag-assignments", "create", fqn, "Mining/Supply Chain", "tables", check=False)
        print("  loaded", fqn, df.height)


if __name__ == "__main__":
    if "--load" in sys.argv:
        load()
    else:
        main()
