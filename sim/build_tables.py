"""Run the simulator and build every conformed table (Polars) + the 24h plan JSON documents.

Outputs (local):
  output/tables/<schema>/<table>.parquet   conformed tables (what the silver layer should equal)
  output/plans/IOP-YYYYMMDD-RevX.json      plan documents (render to xlsx/PDF; also extraction ground truth)
  output/scenarios/...                     forward-scenario inputs/outputs (see optimise.py)

Two passes: pass 1 finds the WMF cargoes built during the blend override; customers are assigned
(Setouchi gets the two highest-silica ones) and pass 2 re-runs identically with customers known to the
planners, so plans/documents show the right customer names.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import shutil
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import polars as pl

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sim.engine import ELEMS, HUBS, Sim, load_model  # noqa: E402

OUT = ROOT / "output"
EL = {"Fe": "fe_pct", "SiO2": "sio2_pct", "Al2O3": "al2o3_pct", "P": "p_pct", "LOI": "loi_pct"}
DELAY_NAMES = None


def r2(x, n=2):
    return None if x is None else round(float(x), n)


def grades(g: dict | None, prefix: str = "") -> dict:
    if not g:
        return {prefix + v: None for v in EL.values()}
    return {prefix + EL[e]: round(g[e], 3 if e == "P" else 2) for e in ELEMS}


# ----------------------------------------------------------------------------- customers
def assign_customers(m, s: Sim) -> dict:
    rng = np.random.default_rng([m["time"]["seed"], 777])
    weights = {"WMF": {"HCS": .30, "JIS": .25, "SSW": .17, "HBS": .10, "NMG": .18},
               "WML": {"HCS": .35, "SSW": .35, "HBS": .30},
               "BBF": {"JIS": .5, "NMG": .5}}
    cmap = {}
    for v in s.vessels:
        w = weights[v["product_code"]]
        cmap[v["vessel_call_id"]] = str(rng.choice(list(w), p=np.array(list(w.values())) / sum(w.values())))
    # Setouchi gets the two highest-silica WMF cargoes whose stacks were built in the override window
    ov = m["blend_overrides"][0]
    cands = []
    for st in s.stacks["WMF"]:
        if st.vessel and st.complete_h and ov["start_day"] <= s.pday(st.start_h) <= ov["end_day"] + 1 and st.g:
            cands.append((st.g["SiO2"], st.vessel))
    cands.sort(reverse=True)
    ssw = []
    for i, (_, vid) in enumerate(cands):
        if i < 2:
            cmap[vid] = "SSW"
            ssw.append(vid)
        elif cmap[vid] == "SSW":
            cmap[vid] = "HCS"
    # the two penalised cargoes must be Setouchi's LAST two before the claim letter: no other Setouchi vessel
    # loads between the first of them and the end of the history window
    first = min((v["load_start_h"] or 1e18) for v in s.vessels if v["vessel_call_id"] in ssw) if ssw else 1e18
    for v in s.vessels:
        if v["vessel_call_id"] not in ssw and cmap.get(v["vessel_call_id"]) == "SSW" and (v.get("load_start_h") or 1e18) >= first and v["eta_h"] < s.H_END:
            cmap[v["vessel_call_id"]] = "HBS" if v["product_code"] == "WML" else "HCS"
    return cmap


# ----------------------------------------------------------------------------- build
def build(m=None):
    m = m or load_model()
    s1 = Sim(m).run(plans=False)
    cmap = assign_customers(m, s1)
    s = Sim(m)
    s.customer_map = cmap
    s.run(plans=True)
    T = {}
    ts = s.ts
    in_win = lambda h: h is not None and s.H0 <= h < s.H_END
    wstart = s.wstart
    dates = [wstart + dt.timedelta(days=i) for i in range(s.ndays)]

    # ------------------------------------------------ reference
    T["wmi_ref.dim_site"] = pl.DataFrame([dict(
        site_code=k, site_name=v["name"], site_type=v["type"], rail_line=v["rail"]["line"], rail_km=v["rail"]["km"],
        rom_mtpa=v.get("rom_mtpa"), plant_id=v.get("plant", {}).get("id"), plant_name=v.get("plant", {}).get("name"),
        product_stockpile_capacity_t=(sum(v["product_stockpile_kt"].values()) * 1000 if "product_stockpile_kt" in v else None),
        rom_pad_capacity_t=(v["rom_pad_kt"] * 1000 if "rom_pad_kt" in v else None)) for k, v in m["sites"].items()])
    cal = []
    for d in dates + [s.as_of + dt.timedelta(days=i + 1) for i in range(s.fwd)]:
        wk = d - dt.timedelta(days=d.weekday())
        fy = d.year + 1 if d.month >= 7 else d.year
        cal.append(dict(production_date=d, week_start_date=wk, week_label=f"{d.isocalendar()[0]}-W{d.isocalendar()[1]:02d}",
                        month_start_date=d.replace(day=1), month_label=d.strftime("%Y-%m"), month_name=d.strftime("%b %Y"),
                        day_of_week=d.strftime("%a"), financial_year=f"FY{fy}", fy_quarter=f"FY{fy} Q{((d.month - 7) % 12) // 3 + 1}",
                        is_history=d <= s.as_of))
    T["wmi_ref.dim_calendar"] = pl.DataFrame(cal)
    T["wmi_ref.dim_product"] = pl.DataFrame([dict(
        product_code=k, product_name=v["name"], product_type=v["type"], status=v.get("status", "Active"),
        fe_target_pct=v["spec"]["Fe_target"], fe_min_pct=v["spec"]["Fe_min"], sio2_max_pct=v["spec"]["SiO2_max"],
        al2o3_max_pct=v["spec"]["Al2O3_max"], p_max_pct=v["spec"]["P_max"], loi_typical_pct=v["spec"]["LOI_typ"],
        moisture_typical_pct=v["spec"]["moisture_typ"], premium_usd_per_dmt=v["premium_usd"],
        standard_recipe=" / ".join(f"{a} {b * 100:.0f}%" for a, b in v["recipe"].items())) for k, v in m["products"].items()])
    T["wmi_ref.dim_customer"] = pl.DataFrame([dict(customer_code=k, customer_name=v["name"], country=v["country"],
                                                   mill_description=v["mill"], products=", ".join(v["products"]))
                                              for k, v in m["customers"].items()])
    costs = []
    for typ, key, unit in [("Mining", "mining_usd_per_t", "USD per wmt mined"), ("Processing", "processing_usd_per_t", "USD per wmt feed")]:
        for site, rate in m["costs"][key].items():
            costs.append(dict(cost_type=typ, site_code=site, unit=unit, rate_usd=rate))
    costs += [dict(cost_type="Rail", site_code=None, unit="USD per wmt-km", rate_usd=m["costs"]["rail_usd_per_tkm"]),
              dict(cost_type="Port", site_code="PCA", unit="USD per wmt shipped", rate_usd=m["costs"]["port_usd_per_t"]),
              dict(cost_type="Rake lease", site_code=None, unit="USD per day", rate_usd=m["costs"]["rake_lease_usd_per_day"]),
              dict(cost_type="Crew backfill", site_code="WAN", unit="USD per driver shift", rate_usd=m["costs"]["crew_backfill_usd_per_shift"])]
    for cls, c in m["shipping"]["vessel_classes"].items():
        costs.append(dict(cost_type="Demurrage", site_code="PCA", unit=f"USD per day ({cls})", rate_usd=c["demurrage_usd_per_day"]))
    T["wmi_ref.ref_cost_rate"] = pl.DataFrame(costs)
    wx = []
    for (site, d), w in s.weather.items():
        if 0 <= d < s.ndays + s.fwd:
            warn = s.storm is not None and site in ("KUR", "TAL") and s.storm["start"]["day"] - 1 <= d <= s.storm["start"]["day"] + 1
            wx.append(dict(site_code=site, weather_date=wstart + dt.timedelta(days=d), rainfall_mm=w["rain"], max_temp_c=w["tmax"],
                           severe_weather_warning=bool(warn or w["tmax"] > 43), is_forecast=d >= s.ndays))
    T["wmi_ref.ref_weather_daily"] = pl.DataFrame(wx).sort(["site_code", "weather_date"])
    crew = [dict(roster_date=wstart + dt.timedelta(days=d), shift=sh, depot="Wanbirri Junction", drivers_required=7, drivers_rostered=n,
                 coverage_pct=round(n / 7 * 100, 1)) for (d, sh), n in s.crew.items() if 0 <= d < s.ndays + s.fwd]
    T["wmi_ref.ref_crew_roster"] = pl.DataFrame(crew).sort(["roster_date", "shift"])

    # ------------------------------------------------ geology
    T["wmi_geology.geo_ore_type"] = pl.DataFrame([dict(ore_type_code=k, ore_type_name=v["name"], description=v["description"])
                                                  for k, v in m["ore_types"].items()])
    ob = []
    for hub in HUBS:
        site = m["sites"][hub]
        for pid, p in site["pits"].items():
            g = s.base_rom[hub]
            ob.append(dict(orebody_id=f"OB-{pid}", site_code=hub, pit_id=pid, orebody_name=f"{p['name'].replace(' Pit', '')} Deposit",
                           ore_type_code=p["ore_type"], mineral_resource_mt=round(site["rom_mtpa"] * p["share"] * 14, 0),
                           ore_reserve_mt=round(site["rom_mtpa"] * p["share"] * 9, 0),
                           **{"model_" + EL[e]: round(g[e] / m["f1_bias"][hub][e], 3 if e == "P" else 2) for e in ELEMS}))
    T["wmi_geology.geo_orebody"] = pl.DataFrame(ob)
    blocks = list(s.dig_blocks.values())
    bench = defaultdict(lambda: dict(t=0.0, g=None))
    for b in blocks:
        k = (b["pit_id"], b["bench_rl"])
        acc = bench[k]
        from sim.engine import wavg
        acc["g"] = wavg(acc["g"], acc["t"], b["gm"], b["model_t"])
        acc["t"] += b["model_t"]
        acc["site"] = b["site_code"]
    T["wmi_geology.geo_block_model_bench"] = pl.DataFrame([dict(
        block_model_id=f"BM-{pid}-{rl}", pit_id=pid, site_code=v["site"], bench_rl=rl, block_model_version="BM2026.2",
        model_tonnes=round(v["t"], -2), **grades(v["g"], "model_")) for (pid, rl), v in sorted(bench.items())])
    mined = [b for b in blocks if b["start_h"] is not None]
    gc_rows, smp = [], []
    rg = np.random.default_rng([m["time"]["seed"], 555])
    for b in mined:
        gc_rows.append(dict(dig_block_id=b["dig_block_id"], pit_id=b["pit_id"], site_code=b["site_code"], bench_rl=b["bench_rl"],
                            ore_type_code=b["ore_type_code"], model_tonnes=round(b["model_t"], -2),
                            grade_control_tonnes=round(b["true_t"], -2), **grades(b["gm"], "model_"), **grades(b["gc"], "gc_")))
        for i in range(8):
            sd = {"Fe": .6, "SiO2": .35, "Al2O3": .12, "P": .006, "LOI": .3}
            smp.append(dict(sample_id=f"GC-{b['dig_block_id']}-{i + 1:02d}", dig_block_id=b["dig_block_id"], site_code=b["site_code"],
                            sample_ts=ts(b["start_h"] - 72 + i), sample_type="Blast-hole (RC grade control)",
                            **{EL[e]: round(b["gc"][e] + rg.normal(0, sd[e]), 3 if e == "P" else 2) for e in ELEMS}))
    T["wmi_geology.geo_dig_block_grade"] = pl.DataFrame(gc_rows)
    T["wmi_geology.geo_grade_control_sample"] = pl.DataFrame(smp)

    # ------------------------------------------------ mining
    T["wmi_mining.mo_pit"] = pl.DataFrame([dict(pit_id=pid, pit_name=p["name"], site_code=p["site"], ore_type_code=p["ore_type"],
                                                planned_rom_tph=round(p["rate_tph"]), strip_ratio=m["fleet"]["strip_ratio"][p["site"]])
                                           for pid, p in s.pits.items()])
    T["wmi_mining.mo_dig_block"] = pl.DataFrame([dict(
        dig_block_id=b["dig_block_id"], pit_id=b["pit_id"], site_code=b["site_code"], bench_rl=b["bench_rl"], ore_type_code=b["ore_type_code"],
        model_tonnes=round(b["model_t"], -2), mined_tonnes=round(b["mined_t"], -2),
        mining_start_ts=ts(b["start_h"]) if b["start_h"] is not None else None,
        mining_end_ts=ts(b["end_h"]) if b["end_h"] is not None else None,
        status="Mined" if b["end_h"] is not None else ("Active" if b["start_h"] is not None else "Planned"))
        for b in blocks if b["start_h"] is None or b["end_h"] is None or b["end_h"] >= s.H0 - 24 * 30])
    fleet = []
    for site, n in m["fleet"]["per_site"].items():
        for i in range(n["excavator"]):
            fleet.append(dict(equipment_id=f"{site}-EX{i + 1:02d}", equipment_type="Excavator", equipment_class=m["fleet"]["excavator"]["class"], site_code=site))
        for i in range(n["truck"]):
            fleet.append(dict(equipment_id=f"{site}-HT{i + 1:03d}", equipment_type="Haul truck", equipment_class=m["fleet"]["truck"]["class"], site_code=site))
    T["wmi_mining.mo_fleet_equipment"] = pl.DataFrame(fleet)
    plans = s.out["_plans"]
    plan_a = {p["production_date"]: p for p in plans if p["revision"] == "A"}
    sp_rows = []
    for (pid, d, shift), a in s._mine_shift.items():
        if not (0 <= d < s.ndays):
            continue
        date = wstart + dt.timedelta(days=d)
        pa = plan_a.get(date.isoformat())
        planned = next((x["planned_rom_t"] for x in pa["mine"] if x["pit_id"] == pid and x["shift"] == shift), None) if pa else None
        hub = s.pits[pid]["site"]
        sp_rows.append(dict(production_date=date, shift=shift, site_code=hub, pit_id=pid, plan_id=pa["plan_id"] if pa else None,
                            planned_rom_t=planned, actual_rom_t=round(a["actual_t"], -1),
                            waste_t=round(a["actual_t"] * m["fleet"]["strip_ratio"][hub] * float(rg.uniform(0.92, 1.08)), -1),
                            dig_blocks_worked=", ".join(sorted(a["blocks"])), delay_hours=round(a["delay_h"], 1),
                            fleet_availability_pct=round(min(100, a["avail"] * m["fleet"]["physical_availability"] * 100), 1),
                            use_of_availability_pct=round(m["fleet"]["use_of_availability"] * 100 * float(rg.uniform(0.95, 1.03)), 1)))
    T["wmi_mining.mo_shift_production"] = pl.DataFrame(sp_rows).sort(["production_date", "pit_id", "shift"])
    delays = []
    for (pid, d), md in s._mine_day.items():
        if md["delay"] and 0 <= d < s.ndays:
            st = s.hour_at(d, 6.0) + md["delay"][0]
            delays.append(dict(delay_id=f"MD-{pid}-{d:03d}", site_code=s.pits[pid]["site"], pit_id=pid, production_date=wstart + dt.timedelta(days=d),
                               start_ts=ts(st), duration_h=round(md["delay"][1] - md["delay"][0], 1), delay_code=md["delay"][2]))
    T["wmi_mining.mo_equipment_delay"] = pl.DataFrame(delays).sort("start_ts")
    T["wmi_mining.mo_rom_pad_daily"] = pl.DataFrame([x for x in s.out["_rom_pad"] if 0 <= (x["production_date"] - wstart).days < s.ndays])

    # ------------------------------------------------ processing
    T["wmi_processing.pr_plant"] = pl.DataFrame([dict(plant_id=v["plant"]["id"], plant_name=v["plant"]["name"], site_code=k,
                                                      plant_type=v["plant"]["type"], nameplate_tph=v["plant"]["nameplate_tph"],
                                                      lump_fraction=v["plant"]["lump_fraction"], plant_yield=v["plant"]["yield"])
                                                 for k, v in m["sites"].items() if "plant" in v])
    ph, dts = [], []
    for (hub, hr), a in sorted(s.plant_hour_acc.items()):
        if not in_win(hr):
            continue
        down = sum(a["down"].values())
        cat = max(a["down"], key=a["down"].get) if a["down"] else None
        ph.append(dict(plant_id=m["sites"][hub]["plant"]["id"], site_code=hub, hour_ts=ts(hr), production_date=s.pdate(hr),
                       feed_t=round(a["feed_t"], 0), fines_t=round(a["fines_t"], 0), lump_t=round(a["lump_t"], 0),
                       run_hours=round(min(1.0, a["run_h"]), 3), available_capacity_t=round(a["cap_t"], 0),
                       moisture_pct=round(a["moisture"] if "moisture" in a else a["moist"], 2), downtime_hours=round(down, 3),
                       downtime_category=(cat.split(":")[0] if cat else None), downtime_reason=cat,
                       **grades(a["g"], "feed_")))
    T["wmi_processing.pr_plant_hourly"] = pl.DataFrame(ph)
    # downtime events: merge consecutive hours with same reason
    cur = {}
    for row in ph:
        key = row["plant_id"]
        rsn = row["downtime_reason"] if row["downtime_hours"] >= 0.25 else None
        c = cur.get(key)
        if c and (rsn != c["reason"] or (row["hour_ts"] - c["end"]).total_seconds() > 3600):
            dts.append(c)
            c = None
            cur[key] = None
        if rsn:
            if c is None:
                cur[key] = dict(plant_id=key, site_code=row["site_code"], reason=rsn, start=row["hour_ts"], end=row["hour_ts"] + dt.timedelta(hours=1), hours=row["downtime_hours"])
            else:
                c["end"] = row["hour_ts"] + dt.timedelta(hours=1)
                c["hours"] += row["downtime_hours"]
    dts += [c for c in cur.values() if c]
    T["wmi_processing.pr_plant_downtime"] = pl.DataFrame([dict(
        downtime_event_id=f"DT-{x['plant_id']}-{x['start']:%Y%m%d%H}", plant_id=x["plant_id"], site_code=x["site_code"],
        start_ts=x["start"], end_ts=x["end"], duration_h=round(x["hours"], 2), downtime_category=x["reason"].split(":")[0],
        downtime_reason=x["reason"]) for x in dts]).sort("start_ts")
    T["wmi_processing.pr_mine_stockpile_daily"] = pl.DataFrame([dict(x, fill_pct=round(x["closing_t"] / x["capacity_t"] * 100, 1))
                                                                for x in s.out["_mine_stock"] if 0 <= (x["production_date"] - wstart).days < s.ndays])
    lots = [l for l in s.out["_lots"] if wstart - dt.timedelta(days=10) <= dt.date(int(l.lot_id[-8:-4]), int(l.lot_id[-4:-2]), int(l.lot_id[-2:])) <= s.as_of]
    T["wmi_processing.pr_mine_stockpile_lot"] = pl.DataFrame([dict(
        mine_stockpile_lot_id=l.lot_id, site_code=l.site, product_type=l.ptype,
        production_date=dt.date(int(l.lot_id[-8:-4]), int(l.lot_id[-4:-2]), int(l.lot_id[-2:])),
        produced_t=round(sum(l.sources.values()), 0), moisture_pct=round(l.moist, 2), **grades(l.g)) for l in lots if l.g])
    T["wmi_processing.pr_lot_dig_block"] = pl.DataFrame([dict(mine_stockpile_lot_id=l.lot_id, dig_block_id=k, tonnes=round(v, 0))
                                                         for l in lots for k, v in l.sources.items() if v > 50])
    trips = [t for t in s.out["_trips"] if in_win(t.get("load_start_h"))]
    # trains loaded in the window but still travelling / queuing / dumping at the end of the last day
    for r in s.rakes:
        t = r.get("trip")
        if t and in_win(t.get("load_start_h")) and t.get("wet_t") is not None and t not in trips:
            t = dict(t, in_transit=True, port_arrive_h=t.get("port_arrive_h"), dump_start_h=t.get("dump_start_h"),
                     dump_end_h=t.get("dump_end_h") if t.get("dump_end_h") and t["dump_end_h"] <= s.H_END else None,
                     dumper=t.get("dumper"), complete_h=None)
            trips.append(t)
    tlo, tlolot = [], []
    for t in trips:
        dry = t["wet_t"] * (1 - t["moist"] / 100)
        tlo.append(dict(tlo_event_id=t["tlo_event_id"], train_trip_id=t["train_trip_id"], rake_id=t["rake_id"], site_code=t["hub"],
                        tlo_id=f"TLO-{t['hub']}", product_type=t["ptype"], production_date=s.pdate(t["load_start_h"]),
                        arrive_ts=ts(t["tlo_arrive_h"]), load_start_ts=ts(t["load_start_h"]), load_end_ts=ts(t["load_end_h"]),
                        load_hours=round(t["load_end_h"] - t["load_start_h"], 2), tlo_wait_hours=round(t["load_start_h"] - t["tlo_arrive_h"], 2),
                        target_t=m["rail"]["tlo_target_t"], loaded_wet_t=round(t["wet_t"], 0), moisture_pct=round(t["moist"], 2),
                        loaded_dry_t=round(dry, 0), underload_pct=round((1 - t["wet_t"] / m["rail"]["tlo_target_t"]) * 100, 2),
                        is_underload=t["wet_t"] < m["rail"]["tlo_target_t"] * 0.97, **grades(t["g"])))
        for lid, v in t["lots"].items():
            tlolot.append(dict(tlo_event_id=t["tlo_event_id"], mine_stockpile_lot_id=lid, tonnes=round(v, 0)))
    T["wmi_processing.pr_train_loadout"] = pl.DataFrame(tlo).sort("load_start_ts")
    T["wmi_processing.pr_tlo_lot"] = pl.DataFrame(tlolot)

    # ------------------------------------------------ rail
    T["wmi_supply_chain.sc_rail_section"] = pl.DataFrame([dict(
        section_id=x["id"], from_location=x["from"], to_location=x["to"], km_from=x["km"][0], km_to=x["km"][1],
        length_km=x["km"][1] - x["km"][0], line=x.get("line", "mainline"),
        serves_sites=", ".join(h for h in HUBS if any(sec == x["id"] for sec, _ in s.routes[h])))
        for x in m["rail"]["sections"]])
    T["wmi_supply_chain.sc_rake"] = pl.DataFrame([dict(rake_id=f"R{i + 1:02d}", cars=m["rail"]["cars_per_rake"], locomotives=m["rail"]["locos_per_rake"],
                                                       nominal_payload_t=m["rail"]["tlo_target_t"], ownership="Owned")
                                                  for i in range(m["rail"]["rakes"])])
    T["wmi_supply_chain.sc_delay_cause"] = pl.DataFrame([dict(cause_code=k, cause_name=v) for k, v in m["rail"]["delay_causes"].items()])
    # match trips to plan slots (plan of record) by hub + production date order
    slot_q = defaultdict(list)
    for p in plans:
        if p["revision"] == "A":
            for x in p["rail"]:
                slot_q[(p["production_date"], x["origin_site_code"])].append(x["train_no"])
    tr, de = [], []
    for t in sorted(trips, key=lambda t: t["load_start_h"]):
        key = (s.pdate(t["load_start_h"]).isoformat(), t["hub"])
        train_no = slot_q[key].pop(0) if slot_q[key] else f"X{s.pdate(t['load_start_h']):%m%d}{t['train_trip_id'][-3:]}"
        dl = t["delays"]
        tr.append(dict(train_trip_id=t["train_trip_id"], train_no=train_no, is_planned=not train_no.startswith("X"), rake_id=t["rake_id"],
                       origin_site_code=t["hub"], product_type=t["ptype"], production_date=s.pdate(t["load_start_h"]),
                       trip_status="In transit" if t.get("in_transit") else "Complete",
                       dispatch_ts=ts(t["dispatch_h"]), tlo_arrive_ts=ts(t["tlo_arrive_h"]), load_start_ts=ts(t["load_start_h"]),
                       load_end_ts=ts(t["load_end_h"]) if t["load_end_h"] <= s.H_END else None,
                       port_arrive_ts=ts(t["port_arrive_h"]) if t.get("port_arrive_h") and t["port_arrive_h"] <= s.H_END else None,
                       dump_start_ts=ts(t["dump_start_h"]) if t.get("dump_start_h") and t["dump_start_h"] <= s.H_END else None,
                       dump_end_ts=ts(t["dump_end_h"]) if t.get("dump_end_h") else None, dumper_id=t.get("dumper") if t.get("dump_end_h") else None,
                       cycle_hours=round(t["complete_h"] - t["dispatch_h"], 2) if t.get("complete_h") else None,
                       loaded_wet_t=round(t["wet_t"], 0), loaded_dry_t=round(t["wet_t"] * (1 - t["moist"] / 100), 0),
                       **{f"delay_{k.lower()}_h": round(dl.get(k, 0.0), 2) for k in m["rail"]["delay_causes"]},
                       total_delay_h=round(sum(dl.values()), 2)))
        for i, ev in enumerate(t["delay_events"]):
            de.append(dict(delay_event_id=f"{t['train_trip_id']}-D{i + 1}", train_trip_id=t["train_trip_id"], rake_id=t["rake_id"],
                           cause_code=ev["cause"], section_id=ev["section_id"], location=ev["location"], start_ts=ts(ev["start_h"]),
                           duration_h=round(ev["hours"], 2), production_date=s.pdate(ev["start_h"])))
        for k, nm in [("TLO", "TLO queue"), ("PRT", "Port queue"), ("SPR", "Spur occupied")]:
            if dl.get(k, 0) >= 0.5:
                st_h = t["tlo_arrive_h"] if k == "TLO" else (t["port_arrive_h"] if k == "PRT" else t["dispatch_h"])
                de.append(dict(delay_event_id=f"{t['train_trip_id']}-{k}", train_trip_id=t["train_trip_id"], rake_id=t["rake_id"], cause_code=k,
                               section_id=None, location={"TLO": f"TLO-{t['hub']}", "PRT": "Port Calder", "SPR": "Wanbirri Junction"}[k],
                               start_ts=ts(st_h), duration_h=round(dl[k], 2), production_date=s.pdate(st_h)))
    T["wmi_supply_chain.sc_train_trip"] = pl.DataFrame(tr)
    T["wmi_supply_chain.sc_rail_delay_event"] = pl.DataFrame(de).sort("start_ts")
    poss = []
    for i, (sec, a, b) in enumerate(s.poss_actual):
        if not (s.H0 - 24 <= a < s.H_FWD_END):
            continue
        pl_ = next((x for x in s.poss_planned if x[0] == sec and x[1] == a), None)
        wash = s.washout is not None and sec == s.washout[0] and a == s.washout[1]
        reason = ("Emergency closure: " + s.storm["washout"]["title"]) if wash else next(
            (ev.get("title", "") + (" (overrun: " + ev["overrun_reason"] + ")" if ev.get("overrun_reason") else "") for ev in m["events"]
             if ev["type"] == "possession" and ev["section"] == sec and s.hour_at(ev["planned_start"]["day"], ev["planned_start"]["hour"]) == a),
            "Routine maintenance possession (rail grinding / resleepering / signalling)")
        poss.append(dict(possession_id=f"POS-{sec}-{ts(a):%Y%m%d}", section_id=sec, possession_type="Emergency" if wash else "Planned",
                         planned_start_ts=ts(pl_[1]) if pl_ else None, planned_end_ts=ts(pl_[2]) if pl_ else None,
                         planned_hours=round(pl_[2] - pl_[1], 1) if pl_ else 0.0, actual_start_ts=ts(a), actual_end_ts=ts(b),
                         actual_hours=round(b - a, 1), overrun_hours=round((b - a) - ((pl_[2] - pl_[1]) if pl_ else 0), 1),
                         is_forward=a >= s.H_END, reason=reason))
    T["wmi_supply_chain.sc_track_possession"] = pl.DataFrame(poss).sort("actual_start_ts")
    T["wmi_supply_chain.sc_rake_availability_daily"] = pl.DataFrame([x for x in s.out["_rakes_avail"] if 0 <= (x["production_date"] - wstart).days < s.ndays])

    # ------------------------------------------------ port
    T["wmi_supply_chain.sc_port_unload"] = pl.DataFrame([dict(
        unload_id=f"UL-{t['train_trip_id']}", train_trip_id=t["train_trip_id"], rake_id=t["rake_id"], dumper_id=t["dumper"],
        origin_site_code=t["hub"], product_type=t["ptype"], production_date=s.pdate(t["dump_start_h"]), port_arrive_ts=ts(t["port_arrive_h"]),
        dump_start_ts=ts(t["dump_start_h"]), dump_end_ts=ts(t["dump_end_h"]), queue_hours=round(t["dump_start_h"] - t["port_arrive_h"], 2),
        dump_hours=round(t["dump_end_h"] - t["dump_start_h"], 2), unloaded_wet_t=round(t["wet_t"], 0)) for t in trips if t.get("dump_end_h") and in_win(t["dump_start_h"])])
    T["wmi_supply_chain.sc_port_equipment_outage"] = pl.DataFrame([dict(
        outage_id=f"OUT-{d}-{ts(a):%Y%m%d}", asset_id=d, asset_type="Car dumper", start_ts=ts(a), end_ts=ts(b), duration_h=round(b - a, 1),
        outage_type="Planned" if planned else "Unplanned", is_forward=a >= s.H_END, description=title) for d, a, b, title, planned in s.dumper_out])
    T["wmi_supply_chain.sc_port_stockpile_daily"] = pl.DataFrame([dict(x, fill_pct=round(x["closing_t"] / x["capacity_t"] * 100, 1))
                                                                  for x in s.out["_port_stock"] if 0 <= (x["production_date"] - wstart).days < s.ndays])
    stk, sb = [], []
    for prod, sts in s.stacks.items():
        for st in sts:
            if st.complete_h is None and st.t <= 0:
                continue
            if st.start_h < s.H0 - 24 * 7:
                continue
            comp = {h: st.comp.get(h, 0.0) / st.t * 100 if st.t else 0 for h in HUBS}
            stk.append(dict(port_stack_id=st.sid, product_code=prod, vessel_call_id=st.vessel, target_t=st.target, built_t=round(st.t, 0),
                            start_ts=ts(st.start_h), complete_ts=ts(st.complete_h) if st.complete_h else None,
                            reclaimed_ts=ts(st.reclaimed_h) if st.reclaimed_h else None,
                            status="Shipped" if st.reclaimed_h else ("Complete" if st.done else "Building"),
                            **{f"recipe_{h.lower()}_pct": round(st.recipe.get(h, 0) * 100, 1) for h in HUBS},
                            **{f"actual_{h.lower()}_pct": round(comp[h], 1) for h in HUBS},
                            **grades(st.gm, "predicted_"), **grades(st.g, "actual_")))
    T["wmi_supply_chain.sc_port_stack"] = pl.DataFrame(stk)
    keep = {x["train_trip_id"] for x in tr}
    T["wmi_supply_chain.sc_port_stack_build"] = pl.DataFrame([r for r in s.out["sc_port_stack_build"] if r["train_trip_id"] in keep])
    rec = []
    base = m["products"]["WMF"]["recipe"]
    ramp = m["yel_ramp_in_wmf"]
    ov = m["blend_overrides"][0]
    segs = [(0, ov["start_day"] - 1, None), (ov["start_day"], ov["end_day"], ov), (ov["end_day"] + 1, s.ndays - 1, None)]
    for i, (a, b, o) in enumerate(segs):
        if o:
            r = o["recipe"]
            why = o["reason"]
        else:
            f = (a + b) / 2 / (s.ndays - 1)
            y = ramp["start_share"] + (ramp["end_share"] - ramp["start_share"]) * f
            r = dict(base, YEL=round(y, 3))
            why = "Standard WMF recipe; Yelgan share stepping up with satellite ramp-up"
        rec.append(dict(recipe_id=f"WMF-R{i + 1}", product_code="WMF", effective_from=wstart + dt.timedelta(days=a),
                        effective_to=wstart + dt.timedelta(days=b), **{f"{h.lower()}_pct": round(r.get(h, 0) * 100, 1) for h in HUBS},
                        reason=why, approved_by=m["people"]["integrated_ops_manager"] if o else m["people"]["port_superintendent"],
                        grade_basis="Block-model grades"))
    for prod in ("WML", "BBF"):
        r = m["products"][prod]["recipe"]
        rec.append(dict(recipe_id=f"{prod}-R1", product_code=prod, effective_from=wstart, effective_to=s.as_of,
                        **{f"{h.lower()}_pct": round(r.get(h, 0) * 100, 1) for h in HUBS}, reason="Standard recipe",
                        approved_by=m["people"]["port_superintendent"], grade_basis="Block-model grades"))
    T["wmi_supply_chain.sc_port_blend_recipe"] = pl.DataFrame(rec)

    # ------------------------------------------------ shipping + commercial
    rp = np.random.default_rng([m["time"]["seed"], 888])
    nd = s.ndays + s.fwd
    idx = [m["market"]["index_start_usd"]]
    for i in range(1, nd + s.warm):
        idx.append(idx[-1] + rp.normal(0, m["market"]["index_daily_sd"]) - 0.02 * (idx[-1] - m["market"]["index_start_usd"]))
    idx = idx[s.warm:]
    T["wmi_supply_chain.sc_market_price_daily"] = pl.DataFrame([dict(
        price_date=wstart + dt.timedelta(days=i), index_name=m["market"]["index_name"], index_usd_per_dmt=round(idx[i], 2),
        freight_china_usd_per_wmt=round(m["market"]["freight_usd_per_wmt"]["China"] + rp.normal(0, .3), 2),
        freight_japan_usd_per_wmt=round(m["market"]["freight_usd_per_wmt"]["Japan"] + rp.normal(0, .3), 2),
        freight_korea_usd_per_wmt=round(m["market"]["freight_usd_per_wmt"]["South Korea"] + rp.normal(0, .3), 2)) for i in range(s.ndays)])
    con = []
    for c in m["customers"]:
        terms = m["contracts"].get(c, {}).get("penalties", m["contracts"]["default"]["penalties"])
        con.append(dict(contract_id=f"WMI-{c}-2026", customer_code=c, products=", ".join(m["customers"][c]["products"]),
                        annual_tonnes_mt={"HCS": 9.5, "JIS": 7.0, "NMG": 5.5, "SSW": 4.5, "HBS": 3.0}[c],
                        assay_basis=m["contracts"]["default"]["basis"], laytime_t_per_day=m["contracts"]["default"]["laytime_rate_t_per_day"],
                        nor_turn_time_h=m["contracts"]["default"]["nor_turn_time_h"],
                        sio2_threshold_pct=terms["SiO2"]["threshold"], sio2_penalty_usd_per_dmt_per_pct=terms["SiO2"]["usd_per_dmt_per_pct"], sio2_reject_pct=terms["SiO2"]["reject"],
                        al2o3_threshold_pct=terms["Al2O3"]["threshold"], al2o3_penalty_usd_per_dmt_per_pct=terms["Al2O3"]["usd_per_dmt_per_pct"], al2o3_reject_pct=terms["Al2O3"]["reject"],
                        p_threshold_pct=terms["P"]["threshold"], p_penalty_usd_per_dmt_per_001pct=terms["P"]["usd_per_dmt_per_0_01"], p_reject_pct=terms["P"]["reject"],
                        consequential_loss="Excluded. Seller's liability for quality is limited to the contract penalty schedule.",
                        note=m["contracts"].get(c, {}).get("note")))
    T["wmi_supply_chain.sc_sales_contract"] = pl.DataFrame(con)
    ves = [v for v in s.vessels if v.get("depart_h") is not None and in_win(v["load_end_h"]) or (v["state"] in ("ANCHORED", "LOADING", "LOADED") and v["eta_h"] < s.H_END)]
    vc, ca, cs = [], [], []
    ra = np.random.default_rng([m["time"]["seed"], 999])
    cterm = {c["customer_code"]: c for c in con}
    prod_thr = m["contracts"]["product_specific_thresholds"]
    for v in sorted(ves, key=lambda v: v["eta_h"]):
        cust = cmap[v["vessel_call_id"]]
        st = v["stack"]
        laytime = v["cargo_t"] / m["contracts"]["default"]["laytime_rate_t_per_day"] * 24
        used = (v["load_end_h"] - (v["nor_h"] + 6)) if v.get("load_end_h") and v["state"] in ("LOADED", "DEPARTED") else None
        dem_h = max(0.0, used - laytime) if used is not None else None
        rate = v["demurrage_rate"]
        cargo_id = f"CG-{v['vessel_call_id'][2:]}"
        orig_eta = v["eta_h"] - v.get("deferral_h", 0)
        vc.append(dict(vessel_call_id=v["vessel_call_id"], cargo_id=cargo_id, vessel_name=v["vessel_name"], vessel_class=v["vessel_class"],
                       dwt=v["dwt"], product_code=v["product_code"], customer_code=cust, cargo_t=v["cargo_t"],
                       original_eta_ts=ts(orig_eta), eta_ts=ts(v["eta_h"]), laycan_deferral_days=round(v.get("deferral_h", 0) / 24, 1),
                       laycan_start_date=ts(v["laycan_start_h"]).date(), laycan_end_date=ts(v["laycan_end_h"]).date(),
                       nor_ts=ts(v["nor_h"]) if v.get("nor_h") else None, berth_id=v["berth"], berth_ts=ts(v["berth_h"]) if v.get("berth_h") else None,
                       load_start_ts=ts(v["load_start_h"]) if v.get("load_start_h") else None, load_end_ts=ts(v["load_end_h"]) if v.get("load_end_h") else None,
                       depart_ts=ts(v["depart_h"]) if v.get("depart_h") else None, port_stack_id=st.sid if st else None,
                       status={"DEPARTED": "Departed", "LOADED": "Loaded", "LOADING": "Loading", "ANCHORED": "At anchor"}[v["state"]],
                       waiting_days=round(((v["berth_h"] or s.H_END) - v["nor_h"]) / 24, 2) if v.get("nor_h") else None,
                       laytime_allowed_h=round(laytime, 1), laytime_used_h=r2(used, 1), demurrage_h=r2(dem_h, 1),
                       demurrage_usd=round(dem_h / 24 * rate) if dem_h is not None else None,
                       despatch_usd=round(max(0.0, laytime - used) / 24 * rate * m["shipping"]["despatch_ratio"]) if used is not None else None,
                       demurrage_rate_usd_per_day=rate, production_date=s.pdate(v["load_end_h"]) if v.get("load_end_h") else None))
        if st is None or st.g is None or v["state"] not in ("LOADED", "DEPARTED"):
            continue
        moist = m["products"][v["product_code"]]["spec"]["moisture_typ"] + float(ra.normal(0, .3))
        dmt = v["cargo_t"] * (1 - moist / 100)
        lp = {e: st.g[e] + float(ra.normal(0, {"Fe": .05, "SiO2": .02, "Al2O3": .015, "P": .001, "LOI": .04}[e])) for e in ELEMS}
        dp = {e: lp[e] + {"Fe": -0.12, "SiO2": 0.07, "Al2O3": 0.03, "P": 0.001, "LOI": 0.05}[e] + float(ra.normal(0, .02)) for e in ELEMS}
        sample_d = s.pdate(v["load_end_h"])
        ca.append(dict(cargo_id=cargo_id, vessel_call_id=v["vessel_call_id"], assay_type="Load port (Port Calder, final)", assay_date=sample_d,
                       laboratory="Port Calder independent inspection lab", moisture_pct=round(moist, 2), **grades(lp)))
        ca.append(dict(cargo_id=cargo_id, vessel_call_id=v["vessel_call_id"], assay_type="Discharge port (buyer, information only)",
                       assay_date=sample_d + dt.timedelta(days=11 if cust == "SSW" else 13), laboratory=f"{m['customers'][cust]['name']} receiving lab",
                       moisture_pct=round(moist + 0.2, 2), **grades(dp)))
        terms = cterm[cust]
        thr = dict(SiO2=terms["sio2_threshold_pct"], Al2O3=terms["al2o3_threshold_pct"], P=terms["p_threshold_pct"])
        if v["product_code"] in prod_thr and cust != "SSW":
            thr = dict(prod_thr[v["product_code"]])
        pen_s = max(0.0, lp["SiO2"] - thr["SiO2"]) * terms["sio2_penalty_usd_per_dmt_per_pct"] * dmt
        pen_a = max(0.0, lp["Al2O3"] - thr["Al2O3"]) * terms["al2o3_penalty_usd_per_dmt_per_pct"] * dmt
        pen_p = max(0.0, (lp["P"] - thr["P"]) / 0.01) * terms["p_penalty_usd_per_dmt_per_001pct"] * dmt
        di = min(s.ndays - 1, max(0, (sample_d - wstart).days))
        index = idx[di]
        fe_adj = (lp["Fe"] - 62.0) * m["market"]["fe_unit_adjust_usd_per_pct"]
        prem = m["products"][v["product_code"]]["premium_usd"]
        price = index + fe_adj + prem
        pen = pen_s + pen_a + pen_p
        cs.append(dict(cargo_id=cargo_id, vessel_call_id=v["vessel_call_id"], customer_code=cust, product_code=v["product_code"],
                       settlement_date=sample_d, wet_t=v["cargo_t"], dry_t=round(dmt, 0), index_usd_per_dmt=round(index, 2),
                       fe_adjustment_usd_per_dmt=round(fe_adj, 2), product_premium_usd_per_dmt=prem,
                       sio2_threshold_pct=thr["SiO2"], al2o3_threshold_pct=thr["Al2O3"], p_threshold_pct=thr["P"],
                       penalty_sio2_usd=round(pen_s), penalty_al2o3_usd=round(pen_a), penalty_p_usd=round(pen_p), total_penalty_usd=round(pen),
                       is_penalised=pen > 0, gross_revenue_usd=round(price * dmt), net_revenue_usd=round(price * dmt - pen),
                       realised_price_usd_per_dmt=round(price - pen / dmt, 2)))
    T["wmi_supply_chain.sc_vessel_call"] = pl.DataFrame(vc)
    T["wmi_supply_chain.sc_cargo_assay"] = pl.DataFrame(ca)
    T["wmi_supply_chain.sc_cargo_settlement"] = pl.DataFrame(cs)
    fwdv = [v for v in s.vessels if s.H_END <= v["eta_h"] < s.H_FWD_END]
    T["wmi_supply_chain.sc_vessel_stem_forward"] = pl.DataFrame([dict(
        vessel_call_id=v["vessel_call_id"], vessel_name=v["vessel_name"], vessel_class=v["vessel_class"], product_code=v["product_code"],
        customer_code=cmap[v["vessel_call_id"]], cargo_t=v["cargo_t"], eta_ts=ts(v["eta_h"]),
        laycan_start_date=ts(v["laycan_start_h"]).date(), laycan_end_date=ts(v["laycan_end_h"]).date()) for v in fwdv])
    T["wmi_supply_chain.sc_maintenance_plan_forward"] = pl.DataFrame(
        [dict(item_id=f"FM-{i + 1}", asset_or_section=fm.get("asset", fm.get("section")), item_type=fm["type"],
              start_ts=ts(s.H_END + fm["day"] * 24 + fm["hour"] - 6), duration_h=fm["hours"]) for i, fm in enumerate(m["forward_maintenance"])])

    # ------------------------------------------------ maintenance work orders (CMMS)
    wo = []
    for row in T["wmi_processing.pr_plant_downtime"].iter_rows(named=True):
        if row["downtime_category"] in ("Planned maintenance", "Breakdown"):
            wo.append(dict(work_order_id=f"WO-{row['downtime_event_id'][3:]}", asset_id=row["plant_id"], asset_type="Processing plant",
                           area="Processing", site_code=row["site_code"], work_order_type="Planned" if row["downtime_category"] == "Planned maintenance" else "Breakdown",
                           description=row["downtime_reason"].replace("Breakdown: ", ""), start_ts=row["start_ts"], end_ts=row["end_ts"],
                           duration_h=row["duration_h"], status="Closed"))
    for row in T["wmi_supply_chain.sc_port_equipment_outage"].iter_rows(named=True):
        wo.append(dict(work_order_id=f"WO-{row['outage_id'][4:]}", asset_id=row["asset_id"], asset_type="Car dumper", area="Port",
                       site_code="PCA", work_order_type="Planned" if row["outage_type"] == "Planned" else "Breakdown", description=row["description"],
                       start_ts=row["start_ts"], end_ts=row["end_ts"], duration_h=row["duration_h"], status="Scheduled" if row["is_forward"] else "Closed"))
    for rid, a, b, title in s.out["_oos"]:
        if in_win(a):
            wo.append(dict(work_order_id=f"WO-{rid}-{ts(a):%Y%m%d}", asset_id=rid, asset_type="Rake (locomotive consist)", area="Rail",
                           site_code="PCA", work_order_type="Breakdown", description=title, start_ts=ts(a), end_ts=ts(b),
                           duration_h=round(b - a, 1), status="Closed"))
    T["wmi_ref.ref_maintenance_work_order"] = pl.DataFrame(wo).sort("start_ts")

    # ------------------------------------------------ stage capacity (for the value chain)
    cap = []
    for i, d in enumerate(dates):
        hd = s.hour_at(i, 6.0)
        for hub in HUBS:
            site = m["sites"][hub]
            pit_cap = sum(p["rate_tph"] for p in s.pits.values() if p["site"] == hub) * 24 * (s.storm["mining_factor"] if s.storm and hub == s.storm["site"] and s.storm["s"] <= hd + 12 < s.storm["e"] else 1.0)
            cap.append(dict(production_date=d, stage="1 Mining", site_code=hub, capacity_t=round(pit_cap * 1.02, -2), basis="Pit dig capacity at planned fleet availability"))
            pc = sum(r["available_capacity_t"] for r in ph if r["site_code"] == hub and r["production_date"] == d) * site["plant"]["yield"]
            cap.append(dict(production_date=d, stage="2 Processing", site_code=hub, capacity_t=round(pc, -2), basis="Plant available hours x rate (product t)"))
        ra_ = next((x["rakes_available"] for x in s.out["_rakes_avail"] if x["production_date"] == d), m["rail"]["rakes"])
        closure = sum(max(0.0, min(b, hd + 24) - max(a, hd)) for sec, a, b in s.poss_actual if sec in ("S1", "S2", "S3", "S4", "S5", "S6"))
        rail_cap = ra_ * (24 - min(24.0, closure)) / 25.0 * m["rail"]["tlo_target_t"]
        cap.append(dict(production_date=d, stage="3 Rail", site_code=None, capacity_t=round(rail_cap, -2), basis="Available rakes x hours open / standard cycle (25 h) x payload"))
        dh = sum(24 - min(24.0, sum(max(0.0, min(b, hd + 24) - max(a, hd)) for x, a, b, _, _ in s.dumper_out if x == dmp)) for dmp in ("CD1", "CD2"))
        cap.append(dict(production_date=d, stage="4 Port unload", site_code=None, capacity_t=round(dh / m["rail"]["port_dump_hours"] * m["rail"]["tlo_target_t"], -2),
                        basis="Car dumper available hours / dump time x payload"))
        cap.append(dict(production_date=d, stage="5 Shiploading", site_code=None, capacity_t=round(2 * 22 * m["port"]["shiploader_tph"] * 0.86, -2),
                        basis="2 berths x 22 h x shiploader effective rate"))
    T["wmi_value_chain.vc_stage_capacity_daily"] = pl.DataFrame(cap)

    # ------------------------------------------------ plans (documents + ground truth)
    plan_dir = OUT / "plans"
    if plan_dir.exists():
        shutil.rmtree(plan_dir)
    plan_dir.mkdir(parents=True)
    for p in plans:
        (plan_dir / f"{p['plan_id']}.json").write_text(json.dumps(p, indent=1, default=str))
    gt = []
    for p in plans:
        sm = p["summary"]
        gt.append(dict(plan_id=p["plan_id"], production_date=dt.date.fromisoformat(p["production_date"]), revision=p["revision"],
                       issued_ts=dt.datetime.strptime(p["issued_ts"], "%Y-%m-%d %H:%M"), prepared_by=p["prepared_by"],
                       planned_rom_t=sm["planned_rom_t"], planned_product_t=sm["planned_product_t"], planned_trains=sm["planned_trains"],
                       planned_railed_t=sm["planned_railed_t"], planned_dumps=sm["planned_dumps"], planned_shipped_t=sm["planned_shipped_t"],
                       rakes_available=sm["rakes_available"], risk_count=len(p["risks"])))
    T["wmi_planning.plan_iop_ground_truth"] = pl.DataFrame(gt)
    return s, T


def save(T: dict):
    tdir = OUT / "tables"
    if tdir.exists():
        shutil.rmtree(tdir)
    for name, df in T.items():
        schema, table = name.split(".")
        p = tdir / schema
        p.mkdir(parents=True, exist_ok=True)
        df.write_parquet(p / f"{table}.parquet")
    print(f"wrote {len(T)} tables to {tdir}")


if __name__ == "__main__":
    s, T = build()
    save(T)
    for k, v in sorted(T.items()):
        print(f"  {k:55s} {v.height:7d} rows  {len(v.columns):3d} cols")
