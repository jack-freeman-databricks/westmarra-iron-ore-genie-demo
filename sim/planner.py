"""24h Integrated Operations Plan (IOP) builder.

Builds the plan for a production day from what the planners could know at issue time
(state at 05:00 plus scheduled possessions/maintenance and forecasts). Deliberately
optimistic in the way real short-term plans are: it assumes nominal cycle times and no
crew changeover delays at Wanbirri, so rail plans are routinely above what is achieved.
"""
from __future__ import annotations

import datetime as dt
import math
from collections import defaultdict

ELEMS = ["Fe", "SiO2", "Al2O3", "P", "LOI"]
HUBS = ["KUR", "TAL", "BIN", "YEL"]
LETTER = {"KUR": "K", "TAL": "T", "BIN": "B", "YEL": "Y"}


def _fmt(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%d %H:%M")


def _largest_remainder(weights: dict, total: int) -> dict:
    s = sum(weights.values())
    if total <= 0 or s <= 0:
        return {k: 0 for k in weights}
    raw = {k: v / s * total for k, v in weights.items()}
    out = {k: int(math.floor(v)) for k, v in raw.items()}
    rem = total - sum(out.values())
    for k in sorted(raw, key=lambda k: raw[k] - out[k], reverse=True)[:rem]:
        out[k] += 1
    return out


def build_plan(sim, d: int, h: float, rev: str, trigger: str | None) -> dict:
    m = sim.m
    day_start = sim.hour_at(d, 6.0)
    day_end = day_start + 24.0
    date = sim.wstart + dt.timedelta(days=d)
    rp = sim.rng["plan"]
    planners = m["people"]["planners"]
    plan_id = f"IOP-{date:%Y%m%d}-Rev{rev}"
    issued = sim.ts(h)
    risks = []

    def risk(cat, sev, note):
        risks.append({"category": cat, "severity": sev, "note": note})

    # ------------------------------------------------ known constraints
    known_poss = []
    for sec, a, b in sim.poss_planned:
        act = next((x for x in sim.poss_actual if x[0] == sec and x[1] == a), None)
        end = b
        if act and act[2] > b and h >= b:         # overrun is known once the planned end has passed
            end = act[2]
        if a < day_end and end > day_start:
            known_poss.append((sec, a, end, end > b))
    known_dumper_out = []
    for dmp, a, b, title, planned in sim.dumper_out:
        if a <= h < b or (planned and a < day_end and b > day_start):
            est_end = b if planned else max(h + 30.0, a + 36.0)   # optimistic return estimate
            if not planned and h > a + 48:
                est_end = b
            known_dumper_out.append((dmp, a, min(b, est_end) if not planned else b, title))
    rakes_out = []
    for r in sim.rakes:
        if r["oos_until"] > h or r["fault_pending"]:
            fp = r["fault_pending"]
            rakes_out.append((r["rake_id"], r["oos_until"] if not fp else fp[1], fp[2] if fp else "Workshop"))
    storm_fc = sim.storm and (sim.storm["s"] - 30 <= h < sim.storm["e"])

    # ------------------------------------------------ mine plan
    mine = []
    planned_rom = 0.0
    for pid, p in sim.pits.items():
        hub = p["site"]
        ramp = 1.0
        if "ramp" in sim.sites[hub]:
            rr = sim.sites[hub]["ramp"]
            f = min(1.0, max(0.0, (h / 24.0) / (sim.warm + sim.ndays)))
            ramp = rr["start_factor"] + (rr["end_factor"] - rr["start_factor"]) * f
        fleet = m["fleet"]["per_site"][hub]
        share = p["share"]
        blocks = list(sim.pit_queue[pid])[:2]
        for shift in ("Day", "Night"):
            f_storm = 0.85 if (storm_fc and hub == sim.storm["site"]) else 1.0
            t = p["rate_tph"] * ramp * 12 * 0.93 * f_storm
            planned_rom += t
            mine.append(dict(site_code=hub, pit_id=pid, pit_name=p["name"], shift=shift,
                             planned_rom_t=round(t, -2), planned_waste_t=round(t * m["fleet"]["strip_ratio"][hub], -2),
                             dig_blocks=", ".join(blocks), excavators=max(1, round(fleet["excavator"] * share)),
                             trucks=max(2, round(fleet["truck"] * share * 0.9))))

    # ------------------------------------------------ plant plan
    plant = []
    planned_product = defaultdict(float)
    for hub in HUBS:
        site = sim.sites[hub]
        pl = site["plant"]
        weekday_maint = {"KUR": 1, "TAL": 2, "BIN": 3, "YEL": 0}[hub]
        pm = 8.0 if date.weekday() == weekday_maint else 0.0
        run_h = 24.0 - pm - 1.5
        tph = pl["nameplate_tph"] * 0.92 * (0.88 if (storm_fc and hub == sim.storm["site"]) else 1.0)
        feed = min(run_h * tph, sim.rom_t[hub] + sum(x["planned_rom_t"] for x in mine if x["site_code"] == hub))
        prod_t = feed * pl["yield"]
        lump = prod_t * pl["lump_fraction"]
        planned_product[(hub, "fines")] = prod_t - lump
        planned_product[(hub, "lump")] = lump
        plant.append(dict(site_code=hub, plant_id=pl["id"], plant_name=pl["name"], planned_run_h=round(run_h, 1),
                          planned_feed_tph=round(tph, -1), planned_feed_t=round(feed, -2),
                          planned_fines_t=round(prod_t - lump, -2), planned_lump_t=round(lump, -2),
                          maintenance=("Planned weekly maintenance 06:00-14:00" if pm else "")))

    # ------------------------------------------------ rail plan
    avail_rakes = [r["rake_id"] for r in sim.rakes if r["rake_id"] not in {x[0] for x in rakes_out}]
    sp = m["rail"]["speed_kmh"]

    def cycle(hub):
        km = sum(l for _, l in sim.routes[hub])
        return km / sp["empty"] + km / sp["loaded"] + m["rail"]["tlo_load_hours"] + m["rail"]["port_dump_hours"] + 1.5

    closure = 0.0
    for sec, a, b, _ in known_poss:
        if sec in ("S1", "S2", "S3", "S4", "S5", "S6"):
            closure += max(0.0, min(b, day_end) - max(a, day_start))
    closure = min(24.0, closure)
    mix = {hub: m["rail"]["planned_trains_per_day"][hub] for hub in HUBS}
    avg_cycle = sum(cycle(hb) * w for hb, w in mix.items()) / sum(mix.values())
    cap_trains = len(avail_rakes) * max(0.0, 24.0 - closure) / avg_cycle
    demand = {}
    for hub in HUBS:
        site = sim.sites[hub]
        cap = sum(site["product_stockpile_kt"].values()) * 1000
        st = sum(sum(l.t for l in sim.stock[(hub, pt)]) for pt in site["product_stockpile_kt"])
        prod = planned_product[(hub, "fines")] + planned_product[(hub, "lump")]
        demand[hub] = max(0.0, (st + prod - 0.22 * cap) / sim.payload)
        for sec, a, b, _ in known_poss:
            if sec in ("SP1", "SP2") and hub in ("BIN", "YEL") or sec in ("S10", "S11", "S12", "S13") and hub == "KUR":
                demand[hub] *= max(0.0, 1 - (min(b, day_end) - max(a, day_start)) / 24.0)
    # short-term planners plan to assumed rail capacity (nominal cycle, no crew delays), not to stockpiles
    total = int(round(min(cap_trains, max(sum(demand.values()) * 1.04, 0.85 * cap_trains))))
    per_hub = _largest_remainder(demand, total)
    rail = []
    seq = defaultdict(int)
    slots = []
    for hub, n in per_hub.items():
        for i in range(n):
            slots.append((hub, (i + 0.5) / max(1, n)))
    slots.sort(key=lambda s: s[1])
    for i, (hub, frac) in enumerate(slots):
        seq[hub] += 1
        km = sum(l for _, l in sim.routes[hub])
        load_s = day_start + frac * 24.0
        dep = load_s - km / sp["empty"] - 0.5
        load_e = load_s + m["rail"]["tlo_load_hours"]
        arr = load_e + km / sp["loaded"] + 0.5
        site = sim.sites[hub]
        pt = "fines"
        if "lump" in site["product_stockpile_kt"] and seq[hub] % (3 if hub == "TAL" else 5) == 0:
            pt = "lump"
        rail.append(dict(train_no=f"{LETTER[hub]}{date:%m%d}{seq[hub]:02d}",
                         rake_id=avail_rakes[i % len(avail_rakes)] if avail_rakes else "TBA",
                         origin_site_code=hub, product_type=pt,
                         planned_depart_port=_fmt(sim.ts(dep)), planned_load_start=_fmt(sim.ts(load_s)),
                         planned_load_end=_fmt(sim.ts(load_e)), planned_port_arrive=_fmt(sim.ts(arr)),
                         planned_t=m["rail"]["tlo_target_t"]))
    constraints = [dict(section_id=sec, constraint_type="Track possession", start=_fmt(sim.ts(a)), end=_fmt(sim.ts(b)),
                        hours=round(b - a, 1), extended=ext) for sec, a, b, ext in known_poss]
    for rid, until, title in rakes_out:
        constraints.append(dict(section_id="", constraint_type=f"Rake {rid} out of service", start="",
                                end=_fmt(sim.ts(until)), hours=None, extended=False, detail=title))

    # ------------------------------------------------ port plan
    dumper_h = {}
    for dmp in ("CD1", "CD2"):
        out = 0.0
        for x, a, b, _ in known_dumper_out:
            if x == dmp:
                out += max(0.0, min(b, day_end) - max(a, day_start))
        dumper_h[dmp] = round(24.0 - min(24.0, out), 1)
    loaded_now = sum(1 for r in sim.rakes if r["state"] in ("IN", "PORT_Q", "LOADING"))
    exp_arr = loaded_now + sum(1 for x in rail if dt.datetime.strptime(x["planned_port_arrive"], "%Y-%m-%d %H:%M") < sim.ts(day_end))
    dump_cap = sum(v / m["rail"]["port_dump_hours"] for v in dumper_h.values())
    planned_dumps = int(min(dump_cap, exp_arr))
    dumpers = [dict(dumper=dmp, planned_hours_available=hrs,
                    planned_dumps=int(round(planned_dumps * hrs / max(1e-9, sum(dumper_h.values()))))) for dmp, hrs in dumper_h.items()]
    cover = sim._days_of_cover(h)
    vessels, planned_out = [], defaultdict(float)
    for v in sim.vessels:
        if v["state"] in ("ANCHORED", "LOADING", "LOADED") or (v["state"] == "EXPECTED" and v["eta_h"] < day_end + 24):
            st = v["stack"]
            status = {"ANCHORED": "At anchor", "LOADING": "Loading", "LOADED": "Loaded, awaiting tide",
                      "EXPECTED": "Expected"}[v["state"]]
            if v["state"] == "LOADING":
                pc = v["load_end_h"]
            elif st is not None and st.done:
                pc = max(h, v["eta_h"]) + 1.5 + v["cargo_t"] / (m["port"]["shiploader_tph"] * 0.86) + 2
            else:
                short = (st.target - st.t) if st else v["cargo_t"]
                pc = max(h, v["eta_h"]) + short / 4000.0 + 30
            if day_start <= pc < day_end:
                planned_out[v["product_code"]] += v["cargo_t"]
            wait_d = (h - v["nor_h"]) / 24 if v.get("nor_h") else 0.0
            vessels.append(dict(vessel_call_id=v["vessel_call_id"], vessel_name=v["vessel_name"], vessel_class=v["vessel_class"],
                                product_code=v["product_code"], customer_code=sim.customer_map.get(v["vessel_call_id"], ""),
                                cargo_t=v["cargo_t"], eta=_fmt(sim.ts(v["eta_h"])),
                                laycan=f"{sim.ts(v['laycan_start_h']):%d %b} - {sim.ts(v['laycan_end_h']):%d %b}",
                                status=status, port_stack_id=st.sid if st else "",
                                stack_progress_pct=round(100 * st.t / st.target) if st else 0,
                                planned_load_complete=_fmt(sim.ts(pc)), days_waiting=round(max(0.0, wait_d), 1)))
    # planned inflow by product from planned trains
    planned_in = defaultdict(float)
    for x in rail:
        hub, pt = x["origin_site_code"], x["product_type"]
        if pt == "lump":
            planned_in["WML"] += x["planned_t"] * 0.6
        elif hub in ("KUR", "TAL"):
            planned_in["WMF"] += x["planned_t"] * 0.6
        else:
            r = sim._recipe("WMF", h).get(hub, 0.06)
            planned_in["WMF"] += x["planned_t"] * 0.6 * min(1.0, r * 4)
            planned_in["BBF"] += x["planned_t"] * 0.6 * (1 - min(1.0, r * 4))
    stockyard = []
    for prod in ["WMF", "WML", "BBF"]:
        opening = sum(st.t for st in sim.stacks[prod] if st.reclaimed_h is None)
        closing = opening + planned_in[prod] - planned_out[prod]
        dem = sum(v["cargo_t"] for v in sim.vessels if v["product_code"] == prod and h <= v["eta_h"] < h + 14 * 24) / 14
        stockyard.append(dict(product_code=prod, opening_t=round(opening, -3), planned_in_t=round(planned_in[prod], -3),
                              planned_out_t=round(planned_out[prod], -3), planned_closing_t=round(closing, -3),
                              days_of_cover=round(closing / dem, 1) if dem else None))
    stacks = []
    for prod in ["WMF", "WML", "BBF"]:
        for st in sim.stacks[prod]:
            if st.reclaimed_h is not None or st.t <= 0 and st.vessel is None:
                continue
            pt = "lump" if prod == "WML" else "fines"
            pred = {}
            for e in ELEMS:
                num = 0.0
                for hub, sh in st.recipe.items():
                    g = m["product_grades"][hub].get(pt, m["product_grades"][hub]["fines"])[e]
                    num += sh * g / m["f1_bias"][hub][e]
                pred[e] = num
            stacks.append(dict(port_stack_id=st.sid, product_code=prod, vessel_call_id=st.vessel or "",
                               target_t=st.target, current_t=round(st.t, -2), status="Complete" if st.done else "Building",
                               recipe=" / ".join(f"{k} {v * 100:.0f}%" for k, v in st.recipe.items()),
                               predicted_Fe=round(pred["Fe"], 2), predicted_SiO2=round(pred["SiO2"], 2),
                               predicted_Al2O3=round(pred["Al2O3"], 2), predicted_P=round(pred["P"], 3)))
            if len([s for s in stacks if s["product_code"] == prod]) >= 3:
                break

    # ------------------------------------------------ risks and constraints notes
    night = sim.crew.get((d, "Night"), 7)
    if night < 7:
        variants = [
            f"Wanbirri night shift: {night} of 7 drivers rostered. Expect crew changeover delays on night trains through Wanbirri; spur trains most exposed.",
            f"Crew: only {night}/7 drivers on the Wanbirri night roster. Night crew changes likely to hold trains 2-4 h.",
            f"Wanbirri depot short {7 - night} driver(s) on nights. Train control to prioritise loaded trains for available crews.",
        ]
        risk("Crew", "High" if night <= 5 else "Medium", variants[int(rp.integers(0, len(variants)))])
    for sec, a, b, ext in known_poss:
        s = sim.sections[sec]
        risk("Track", "High" if sec in ("S1", "S2", "S3", "S4", "S5", "S6") else "Medium",
             f"{sec} possession {sim.ts(a):%d %b %H:%M} to {sim.ts(b):%d %b %H:%M} ({b - a:.0f} h), {s['from']} to {s['to']}."
             + (" EXTENDED beyond the planned window: ballast train failure and late replacement sleepers." if ext else "")
             + (" Line closed to all traffic between Port Calder and Wanbirri." if sec in ("S5", "S6") else ""))
    for rid, until, title in rakes_out:
        risk("Equipment", "High", f"{rid} out of service ({title}). {len(avail_rakes)} rakes available; expected return {sim.ts(until):%d %b %H:%M}.")
    for dmp, a, b, title in known_dumper_out:
        risk("Port", "High", f"{dmp} unavailable ({title}). Single-dumper operation; expect trains to queue at Port Calder. Estimated return {sim.ts(b):%d %b %H:%M}.")
    for hub in HUBS:
        site = sim.sites[hub]
        for pt, kt in site["product_stockpile_kt"].items():
            fill = sum(l.t for l in sim.stock[(hub, pt)]) / (kt * 1000)
            if fill > 0.85:
                risk("Stockpile", "High" if fill > 0.95 else "Medium",
                     f"{site['name']} {pt} stockpile at {fill * 100:.0f}% of capacity. Plant will throttle if trains are not lifted today.")
    for prod, c in cover.items():
        if c < m["port"]["min_days_of_cover"]:
            nxt = [v for v in vessels if v["product_code"] == prod][:2]
            names = ", ".join(f"{v['vessel_name']} ({v['laycan']})" for v in nxt) or "next nominated vessel"
            risk("Port", "High" if c < 2 else "Medium", f"{prod} port cover {c:.1f} days, below the {m['port']['min_days_of_cover']:.0f}-day minimum. At risk: {names}.")
    waiting = [v for v in vessels if v["status"] == "At anchor" and v["days_waiting"] > 0.8]
    if waiting:
        risk("Shipping", "High" if len(waiting) >= 2 else "Medium",
             f"{len(waiting)} vessel(s) at anchor waiting cargo or berth: " + ", ".join(f"{v['vessel_name']} {v['days_waiting']:.1f} d" for v in waiting) + ". Demurrage accruing.")
    if storm_fc:
        if h < sim.storm["s"]:
            risk("Weather", "Medium", f"BoM severe thunderstorm warning for {sim.sites[sim.storm['site']]['name']} from {sim.ts(sim.storm['s']):%d %b} afternoon. Plan wet-ore precautions; crusher rate reduced 12%.")
        else:
            risk("Weather", "High", f"{sim.sites[sim.storm['site']]['name']}: wet, sticky ore after {sim.storm['rain_mm']} mm rain. Crusher throughput down, chute blockages, TLO load times +1.5 h and underloads likely.")
    for ov in m["blend_overrides"]:
        if ov["start_day"] <= d <= ov["end_day"] and (d > ov["start_day"] or rev == "B" or h >= sim.hour_at(ov["start_day"], 9.0)):
            st = next((s for s in stacks if s["product_code"] == ov["product"] and s["status"] == "Building"), None)
            # predicted grade of the OVERRIDE recipe on block-model grades (the planning basis)
            pred_ov = sum(sh * m["product_grades"][hub]["fines"]["SiO2"] / m["f1_bias"][hub]["SiO2"] for hub, sh in ov["recipe"].items())
            cust = ""
            if st:
                cust = sim.customer_map.get(st["vessel_call_id"], "")
                cust = m["customers"].get(cust, {}).get("name", "")
            risk("Quality", "High",
                 f"{ov['product']} stacks being built at YEL {ov['recipe'].get('YEL', 0) * 100:.0f}% / BIN {ov['recipe'].get('BIN', 0) * 100:.0f}% "
                 f"(normal {sim.m['products'][ov['product']]['recipe']['YEL'] * 100:.0f}% / {sim.m['products'][ov['product']]['recipe']['BIN'] * 100:.0f}%) to complete "
                 f"{st['port_stack_id'] if st else 'the active stack'}{' for ' + cust if cust else ''} within laycan. Predicted SiO2 {pred_ov:.2f}% "
                 f"on block-model grades vs 4.50% limit. Quality risk accepted by {m['people']['integrated_ops_manager']} to avoid demurrage.")
    if trigger:
        risks.insert(0, {"category": "Revision", "severity": "High", "note": f"Rev {rev} issued {issued:%H:%M}: {trigger}."})

    planned_trains = len(rail)
    summary = dict(planned_rom_t=round(planned_rom, -3), planned_product_t=round(sum(planned_product.values()), -3),
                   planned_trains=planned_trains, planned_railed_t=planned_trains * m["rail"]["tlo_target_t"],
                   planned_dumps=planned_dumps, planned_shipped_t=round(sum(planned_out.values()), -3),
                   rakes_available=len(avail_rakes), open_risks=len(risks))
    return dict(plan_id=plan_id, production_date=date.isoformat(), revision=rev, issued_ts=_fmt(issued),
                prepared_by=planners[d % len(planners)], reviewed_by=m["people"]["train_control_superintendent"],
                approved_by=m["people"]["integrated_ops_manager"], trigger=trigger or "",
                summary=summary, mine=mine, plant=plant, rail=rail, rail_constraints=constraints,
                port=dict(dumpers=dumpers, stockyard=stockyard, stacks=stacks), vessels=vessels, risks=risks)
