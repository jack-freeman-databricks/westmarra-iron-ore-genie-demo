"""Westmarra Iron supply-chain simulator.

Deterministic (seeded) 15-minute time-step simulation of the whole chain:
pits -> ROM pads -> plants -> mine product stockpiles -> train load-out -> single-track
railway (6 rakes, crossing loops, Wanbirri crew depot, Bindarra spur) -> Port Calder car
dumpers -> port stacks (blend recipes) -> berths/shiploaders -> vessels (laytime, demurrage).

The same engine runs the history (with the planted events in westmarra.yaml) and the
forward rail-schedule scenarios (different dispatch policies from the same starting state).
Every fact carries lineage keys so Genie can walk the chain:
cargo_id <- port_stack_id <- train_trip_id <- tlo_event_id <- mine_stockpile_lot_id <- dig_block_id.
"""
from __future__ import annotations

import datetime as dt
import math
import os
from collections import defaultdict, deque
from pathlib import Path

import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
MODEL_PATH = HERE.parent / "model" / "westmarra.yaml"
DT = 0.25                      # hours per step
ELEMS = ["Fe", "SiO2", "Al2O3", "P", "LOI"]
HUBS = ["KUR", "TAL", "BIN", "YEL"]


def load_model(path: Path = MODEL_PATH) -> dict:
    m = yaml.safe_load(Path(path).read_text())
    as_of = os.environ.get("WMI_AS_OF")
    if as_of:
        m["time"]["as_of"] = dt.date.fromisoformat(as_of)
    return m


# ----------------------------------------------------------------------------- helpers
def wavg(a: dict | None, ta: float, b: dict, tb: float) -> dict:
    if not a or ta <= 0:
        return dict(b)
    tot = ta + tb
    return {k: (a[k] * ta + b[k] * tb) / tot for k in b}


class Lot:
    __slots__ = ("lot_id", "site", "ptype", "t", "g", "gm", "moist", "sources")

    def __init__(self, lot_id, site, ptype):
        self.lot_id, self.site, self.ptype = lot_id, site, ptype
        self.t, self.g, self.gm, self.moist = 0.0, None, None, 0.0
        self.sources = defaultdict(float)          # dig_block_id -> t

    def add(self, t, g, gm, moist, sources):
        if t <= 0:
            return
        self.g = wavg(self.g, self.t, g, t)
        self.gm = wavg(self.gm, self.t, gm, t)
        self.moist = (self.moist * self.t + moist * t) / (self.t + t)
        for k, v in sources.items():
            self.sources[k] += v
        self.t += t


class Stack:
    def __init__(self, sid, product, target, vessel, start_h, recipe):
        self.sid, self.product, self.target, self.vessel = sid, product, target, vessel
        self.t, self.g, self.gm = 0.0, None, None
        self.comp = defaultdict(float)
        self.start_h, self.complete_h, self.reclaimed_h = start_h, None, None
        self.recipe = dict(recipe)

    @property
    def done(self):
        return self.t >= self.target - 1.0


class Sim:
    def __init__(self, m: dict, scenario: str = "BASE", run_forward: bool = False, fwd_seed: int = 0):
        self.m = m
        self.scn = scenario
        self.customer_map = {}
        self.run_forward = run_forward
        t = m["time"]
        self.as_of = t["as_of"] if isinstance(t["as_of"], dt.date) else dt.date.fromisoformat(str(t["as_of"]))
        self.ndays = t["history_days"]
        self.wstart = self.as_of - dt.timedelta(days=self.ndays - 1)
        self.warm = t["warmup_days"]
        self.fwd = t["forward_days"]
        self.T0 = dt.datetime.combine(self.wstart, dt.time(6)) - dt.timedelta(days=self.warm)
        self.H0 = self.warm * 24.0
        self.H_END = self.H0 + self.ndays * 24.0
        self.H_FWD_END = self.H_END + self.fwd * 24.0
        seed = t["seed"]
        self.rng = {k: np.random.default_rng([seed, i]) for i, k in enumerate(
            ["mine", "plant", "rail", "port", "ship", "geo", "grade", "crew", "wx", "plan", "misc"])}
        if run_forward:   # forward-period randomness, separate stream per replication
            self.rng_f = np.random.default_rng([seed, 99, fwd_seed])
        self._setup()

    # --------------------------------------------------------------- time helpers
    def ts(self, h: float) -> dt.datetime:
        return self.T0 + dt.timedelta(hours=h)

    def pday(self, h: float) -> int:
        return math.floor((h - self.H0) / 24.0)

    def pdate(self, h: float) -> dt.date:
        return self.wstart + dt.timedelta(days=self.pday(h))

    def clock(self, h: float) -> float:
        return (6.0 + h) % 24.0

    def is_night(self, h: float) -> bool:
        c = self.clock(h)
        return c >= 18.0 or c < 6.0

    def hour_at(self, day: int, clock_h: float) -> float:
        return self.H0 + day * 24.0 + (clock_h - 6.0)

    def R(self, name):
        if self.run_forward and self.t_h >= self.H_END and name in ("rail", "port", "plant", "mine", "crew", "ship"):
            return self.rng_f
        return self.rng[name]

    # --------------------------------------------------------------- setup
    def _setup(self):
        m = self.m
        self.t_h = 0.0
        self.sites = m["sites"]
        rail = m["rail"]
        self.payload = rail["tlo_target_t"]
        # routes: list of (section_id, length_km)
        secs = {s["id"]: s for s in rail["sections"]}
        main = [s for s in rail["sections"] if not s["id"].startswith("SP")]
        self.routes = {}
        for hub in HUBS:
            site = self.sites[hub]
            if site["rail"]["line"] == "mainline":
                r = [(s["id"], s["km"][1] - s["km"][0]) for s in main if s["km"][1] <= site["rail"]["km"]]
            else:
                r = [(s["id"], s["km"][1] - s["km"][0]) for s in main if s["km"][1] <= rail["wanbirri"]["km"]]
                r += [("SP1", 58)] + ([("SP2", 16)] if site["rail"]["km"] > 58 else [])
            self.routes[hub] = r
        self.sections = secs
        # possessions (actual windows) and the planned windows the planner knows about
        self.poss_actual, self.poss_planned = [], []
        for p in m["planned_possessions"]:
            s = self.hour_at(p["day"], p["hour"])
            self.poss_planned.append((p["section"], s, s + p["hours"]))
            hours = p["hours"]
            for ev in m["events"]:
                if ev["type"] == "possession" and ev["section"] == p["section"] and ev["planned_start"]["day"] == p["day"]:
                    hours = ev["actual_hours"]
            self.poss_actual.append((p["section"], s, s + hours))
        self.dumper_out = []          # (dumper, start, end, reason, planned)
        self.rake_faults = []         # (rake, start, hours)
        self.storm = None
        self.washout = None
        for ev in m["events"]:
            if ev["type"] == "dumper_outage":
                s = self.hour_at(ev["start"]["day"], ev["start"]["hour"])
                self.dumper_out.append((ev["asset"], s, s + ev["hours"], ev["title"], False))
            elif ev["type"] == "rake_fault":
                s = self.hour_at(ev["start"]["day"], ev["start"]["hour"])
                self.rake_faults.append((ev["rake"], s, ev["hours"], ev["title"]))
            elif ev["type"] == "weather":
                s = self.hour_at(ev["start"]["day"], ev["start"]["hour"])
                self.storm = dict(ev, s=s, e=s + ev["days"] * 24.0)
                if ev.get("washout"):
                    w = ev["washout"]
                    self.poss_actual.append((w["section"], s + w["start_offset_h"], s + w["start_offset_h"] + w["hours"]))
                    self.washout = (w["section"], s + w["start_offset_h"], s + w["start_offset_h"] + w["hours"])
        # forward maintenance (scenario horizon)
        for fm in m.get("forward_maintenance", []):
            s = self.H_END + fm["day"] * 24.0 + (fm["hour"] - 6.0)
            if fm["type"] == "dumper_maintenance":
                self.dumper_out.append((fm["asset"], s, s + fm["hours"], "CD1 planned maintenance (liner change)", True))
            elif fm["type"] == "possession":
                if self.scn == "SYNC":
                    s = self.H_END + 7 * 24.0
                self.poss_planned.append((fm["section"], s, s + fm["hours"]))
                self.poss_actual.append((fm["section"], s, s + fm["hours"]))

        self._setup_weather_crew()
        self._setup_geology()
        self._setup_state()
        self._setup_stem()
        self._init_outputs()

    def _setup_weather_crew(self):
        m, rw, rc = self.m, self.rng["wx"], self.rng["crew"]
        nd = self.warm + self.ndays + self.fwd + 2
        self.weather = {}
        for site in ["KUR", "TAL", "BIN", "YEL", "PCA"]:
            for i in range(nd):
                d = i - self.warm
                date = self.wstart + dt.timedelta(days=d)
                doy = date.timetuple().tm_yday
                tmax = 33 + 7 * math.sin((doy - 260) / 365 * 2 * math.pi) + rw.normal(0, 2.0) + (-2.5 if site == "PCA" else 0)
                rain = float(rw.gamma(0.6, 6.0)) if rw.random() < 0.05 else 0.0
                self.weather[(site, d)] = {"tmax": round(tmax, 1), "rain": round(rain, 1)}
        if self.storm:
            sd = self.storm["start"]["day"]
            self.weather[("KUR", sd)] = {"tmax": 31.5, "rain": 52.0}
            self.weather[("KUR", sd + 1)] = {"tmax": 29.8, "rain": 33.0}
            for k in range(2, self.storm["days"]):
                self.weather[("KUR", sd + k)]["rain"] = round(float(rw.uniform(0, 4)), 1)
                self.weather[("KUR", sd + k)]["tmax"] = min(self.weather[("KUR", sd + k)]["tmax"], 34.0)
        cr = m["crew"]
        self.crew = {}
        for i in range(nd):
            d = i - self.warm
            day_r = int(np.clip(round(rc.normal(cr["day_rostered_mean"], 0.4)), 4, 7))
            night_r = int(np.clip(round(rc.normal(cr["night_rostered_mean"], 0.7)), 3, 7))
            if self.scn == "DAYSPUR" and d >= self.ndays:
                night_r = min(7, night_r + self.m["rail_scenarios"]["DAYSPUR"]["crew_backfill_drivers"])
            self.crew[(d, "Day")] = day_r
            self.crew[(d, "Night")] = night_r

    def _setup_geology(self):
        m, rg = self.m, self.rng["geo"]
        self.base_rom = {}
        for hub in HUBS:
            fines = m["product_grades"][hub]["fines"]
            if hub == "BIN":
                up = m["beneficiation_upgrade"]
                self.base_rom[hub] = {e: fines[e] - up[e] for e in ELEMS}
            else:
                self.base_rom[hub] = dict(fines)
        self.lump_offset = {}
        for hub in HUBS:
            pg = m["product_grades"][hub]
            if "lump" in pg:
                self.lump_offset[hub] = {e: pg["lump"][e] - pg["fines"][e] for e in ELEMS}
        self.pits = {}
        self.dig_blocks = {}              # id -> dict
        self.pit_queue = {}
        block_sd = {"Fe": 0.45, "SiO2": 0.22, "Al2O3": 0.09, "P": 0.004, "LOI": 0.22}
        for hub in HUBS:
            site = self.sites[hub]
            for pid, p in site["pits"].items():
                rate = site["rom_mtpa"] * 1e6 * p["share"] / 8760.0
                self.pits[pid] = dict(p, site=hub, pit_id=pid, rate_tph=rate)
                q = deque()
                rl = 560 - int(rg.integers(0, 4)) * 10
                nblocks = int(1.15 * rate * 24 * (self.warm + self.ndays + self.fwd) / 150000) + 3
                for i in range(nblocks):
                    if i and i % 6 == 0:
                        rl -= 10
                    t_true = float(rg.uniform(110000, 230000)) * (0.6 if hub == "YEL" else 1.0)
                    f1 = m["f1_bias"][hub]
                    g = {e: self.base_rom[hub][e] + rg.normal(0, block_sd[e]) for e in ELEMS}
                    gm = {e: g[e] / f1[e] + rg.normal(0, block_sd[e] * 0.25) for e in ELEMS}
                    gc = {e: g[e] + rg.normal(0, block_sd[e] * 0.15) for e in ELEMS}
                    ore_type = p["ore_type"] if rg.random() > 0.15 else ("GOE" if p["ore_type"] == "HEM" else p["ore_type"])
                    bid = f"{pid}-{rl}-{i + 1:03d}"
                    blk = dict(dig_block_id=bid, pit_id=pid, site_code=hub, bench_rl=rl, ore_type_code=ore_type,
                               model_t=t_true / f1["tonnes"], true_t=t_true, g=g, gm=gm, gc=gc,
                               mined_t=0.0, start_h=None, end_h=None)
                    self.dig_blocks[bid] = blk
                    q.append(bid)
                self.pit_queue[pid] = q

    def _setup_state(self):
        m = self.m
        self.rom = {h: deque() for h in HUBS}           # (dig_block_id, t)
        self.rom_t = {h: 0.0 for h in HUBS}
        self.stock = {}                                 # (hub, ptype) -> deque[Lot]
        for hub in HUBS:
            for pt in self.sites[hub]["product_stockpile_kt"]:
                self.stock[(hub, pt)] = deque()
        self.cur_lot = {}
        # rakes
        n = m["rail"]["rakes"]
        self.rakes = []
        for i in range(n):
            self.rakes.append(self._new_rake(f"R{i + 1:02d}", ready_h=i * 3.5))
        self.tlo_busy_until = {h: 0.0 for h in HUBS}
        self.tlo_queue = {h: [] for h in HUBS}
        self.dumper_busy_until = {"CD1": 0.0, "CD2": 0.0}
        self.port_queue = []
        self.trip_seq = 0
        self.dispatched = defaultdict(int)
        self.stacks = {p: [] for p in ["WMF", "WML", "BBF"]}
        self.stack_seq = defaultdict(int)
        self.berth_free_at = {"B1": 0.0, "B2": 0.0}
        self.last_dispatch_h = -99.0

    def _new_rake(self, rid, ready_h):
        return dict(rake_id=rid, state="PORT_READY", ready_h=ready_h, route=None, sec=0, km=0.0, dirn=1,
                    hold=0.0, hold_cause=None, waiting=None, hub=None, ptype=None, trip=None, oos_until=-1,
                    fault_pending=None, arrived_h=None)

    def _setup_stem(self):
        m, rs = self.m, self.rng["ship"]
        # approximate product supply (wet kt/day) -> vessel inter-arrival
        supply = {"WMF": 88500.0, "BBF": 33500.0, "WML": 27800.0}
        classes = m["shipping"]["vessel_classes"]
        names = [f"{a} {b}" for b in m["shipping"]["name_suffixes"] for a in m["shipping"]["name_prefixes"]]
        rs.shuffle(names)
        self.vessels = []
        seq = 0
        for prod, rate in supply.items():
            h = float(rs.uniform(0, 30))
            while h < self.H_FWD_END + 48:
                cls = "Capesize" if rs.random() < classes["Capesize"]["share"] else "Newcastlemax"
                c = classes[cls]
                cargo = float(round(rs.uniform(*c["cargo_t"]) / 1000) * 1000)
                seq += 1
                eta = h
                lay_s = eta - float(rs.uniform(0, 3)) * 24
                self.vessels.append(dict(
                    vessel_call_id=f"VC{seq:04d}", vessel_name=names[seq % len(names)], vessel_class=cls,
                    dwt=int(rs.uniform(*c["dwt"])), product_code=prod, cargo_t=cargo, eta_h=eta,
                    laycan_start_h=lay_s, laycan_end_h=lay_s + 10 * 24, state="EXPECTED", stack=None,
                    nor_h=None, berth=None, berth_h=None, load_start_h=None, load_end_h=None, depart_h=None,
                    demurrage_rate=c["demurrage_usd_per_day"]))
                h += cargo / rate * 24 * float(rs.uniform(0.82, 1.18))
        self.vessels.sort(key=lambda v: v["eta_h"])
        # re-number in ETA order
        for i, v in enumerate(self.vessels):
            v["vessel_call_id"] = f"VC{i + 1:04d}"
        # pre-built stacks at start so the yard isn't empty
        for prod in ["WMF", "WML", "BBF"]:
            first = [v for v in self.vessels if v["product_code"] == prod][:2]
            for v in first:
                st = self._new_stack(prod, v, 0.0)
                hubmix = self._recipe(prod, 0.0)
                for hub, sh in hubmix.items():
                    pt = "lump" if prod == "WML" else "fines"
                    g = self.m["product_grades"][hub].get(pt, self.m["product_grades"][hub]["fines"])
                    gm = {e: g[e] / self.m["f1_bias"][hub][e] for e in ELEMS}
                    self._stack_add(st, hub, st.target * sh, g, gm)

    # --------------------------------------------------------------- outputs
    def _init_outputs(self):
        self.out = defaultdict(list)
        self.plant_hour_acc = {}

    # --------------------------------------------------------------- recipes and stacks
    def _recipe(self, prod, h):
        m = self.m
        r = dict(m["products"][prod]["recipe"])
        d = self.pday(h)
        if prod == "WMF":
            ramp = m["yel_ramp_in_wmf"]
            f = min(1.0, max(0.0, d / max(1, self.ndays - 1)))
            r["YEL"] = ramp["start_share"] + (ramp["end_share"] - ramp["start_share"]) * f
            for ov in m["blend_overrides"]:
                if ov["product"] == prod and ov["start_day"] <= d <= ov["end_day"]:
                    r = dict(ov["recipe"])
        return r

    def _new_stack(self, prod, vessel, h):
        self.stack_seq[prod] += 1
        sid = f"{prod}-ST{self.stack_seq[prod]:03d}"
        st = Stack(sid, prod, vessel["cargo_t"] if vessel else 185000.0, vessel["vessel_call_id"] if vessel else None,
                   h, self._recipe(prod, h))
        if vessel:
            vessel["stack"] = st
        self.stacks[prod].append(st)
        return st

    def _active_stack(self, prod, h):
        for st in self.stacks[prod]:
            if not st.done and st.reclaimed_h is None:
                return st
        assigned = {st.vessel for st in self.stacks[prod]}
        nxt = next((v for v in self.vessels if v["product_code"] == prod and v["vessel_call_id"] not in assigned
                    and v["state"] != "DEPARTED"), None)
        return self._new_stack(prod, nxt, h)

    def _stack_add(self, st, hub, t, g, gm):
        st.g = wavg(st.g, st.t, g, t)
        st.gm = wavg(st.gm, st.t, gm, t)
        st.comp[hub] += t
        st.t += t

    def _allocate_dump(self, trip, h):
        """Allocate a dumped train's tonnes to port stacks (blend recipe logic)."""
        hub, pt, t, g, gm = trip["hub"], trip["ptype"], trip["wet_t"], trip["g"], trip["gm"]
        rows = []
        remaining = t
        guard = 0
        while remaining > 1.0 and guard < 6:
            guard += 1
            if pt == "lump":
                prod = "WML"
            elif hub in ("KUR", "TAL"):
                prod = "WMF"
            else:
                st = self._active_stack("WMF", h)
                need = st.recipe.get(hub, 0.0) * st.target - st.comp[hub]
                prod = "WMF" if need > 1000 else "BBF"
            st = self._active_stack(prod, h)
            room = st.target - st.t
            alloc = min(remaining, room)
            if prod == "WMF" and hub in ("BIN", "YEL"):
                alloc = min(alloc, max(0.0, st.recipe.get(hub, 0.0) * st.target - st.comp[hub]))
            if alloc <= 1.0:
                if prod == "WMF" and hub in ("BIN", "YEL"):
                    prod = "BBF"
                    st = self._active_stack(prod, h)
                    alloc = min(remaining, st.target - st.t)
                else:
                    continue
            self._stack_add(st, hub, alloc, g, gm)
            rows.append(dict(train_trip_id=trip["train_trip_id"], port_stack_id=st.sid, product_code=prod,
                             source_site_code=hub, tonnes_wet=round(alloc, 1), stacked_ts=self.ts(h)))
            remaining -= alloc
            if st.done and st.complete_h is None:
                st.complete_h = h
        self.out["sc_port_stack_build"].extend(rows)

    # --------------------------------------------------------------- disruption predicates
    def in_possession(self, section, h):
        return any(s == section and a <= h < b for s, a, b in self.poss_actual)

    def dumper_available(self, d, h):
        return not any(x == d and a <= h < b for x, a, b, _, _ in self.dumper_out)

    def storm_active(self, hub, h):
        return self.storm is not None and hub == self.storm["site"] and self.storm["s"] <= h < self.storm["e"]

    # --------------------------------------------------------------- mining + plant
    def step_mine(self, h):
        rm = self.R("mine")
        d = self.pday(h)
        for pid, p in self.pits.items():
            hub = p["site"]
            key = (pid, d)
            if key not in self._mine_day:
                avail = float(np.clip(rm.normal(1.0, 0.05), 0.82, 1.08))
                delay = None
                if rm.random() < 0.3:
                    st = float(rm.uniform(0, 20))
                    delay = (st, st + float(rm.uniform(2, 6)), str(rm.choice(
                        ["Excavator breakdown", "Truck shortage", "Blast clearance", "Haul road maintenance",
                         "Shift change extended", "Dewatering pump fault"])))
                self._mine_day[key] = dict(avail=avail, delay=delay)
            md = self._mine_day[key]
            ramp = 1.0
            if "ramp" in self.sites[hub]:
                rr = self.sites[hub]["ramp"]
                f = min(1.0, max(0.0, (h / 24.0) / (self.warm + self.ndays)))
                ramp = rr["start_factor"] + (rr["end_factor"] - rr["start_factor"]) * f
            rate = p["rate_tph"] * ramp * md["avail"]
            c = (h - self.hour_at(d, 6.0))
            lost = 0.0
            if md["delay"] and md["delay"][0] <= c < md["delay"][1]:
                rate *= 0.6
                lost = DT * 0.4
            if self.storm_active(hub, h):
                rate *= self.storm["mining_factor"]
            if self.rom_t[hub] > self.sites[hub]["rom_pad_kt"] * 1000:
                rate *= 0.25                                       # ROM pad full: mining slowed
            t = rate * DT
            # dig blocks
            remaining = t
            while remaining > 0:
                bid = self.pit_queue[pid][0]
                blk = self.dig_blocks[bid]
                if blk["start_h"] is None:
                    blk["start_h"] = h
                take = min(remaining, blk["true_t"] - blk["mined_t"])
                blk["mined_t"] += take
                self.rom[hub].append((bid, take))
                self.rom_t[hub] += take
                remaining -= take
                if blk["mined_t"] >= blk["true_t"] - 1:
                    blk["end_h"] = h
                    self.pit_queue[pid].popleft()
            shift = "Day" if not self.is_night(h) else "Night"
            sk = (pid, d, shift)
            acc = self._mine_shift.setdefault(sk, dict(actual_t=0.0, delay_h=0.0, blocks=set(), avail=md["avail"],
                                                        delay_reason=md["delay"][2] if md["delay"] else None))
            acc["actual_t"] += t
            acc["delay_h"] += lost / 0.4 if lost else 0
            acc["blocks"].add(self.pit_queue[pid][0] if self.pit_queue[pid] else bid)

    def step_plant(self, h):
        rp = self.R("plant")
        d = self.pday(h)
        m = self.m
        for hub in HUBS:
            site = self.sites[hub]
            pl = site["plant"]
            key = (hub, d)
            if key not in self._plant_day:
                bd = None
                if rp.random() < 0.18:
                    st = float(rp.uniform(0, 22))
                    bd = (st, st + float(rp.uniform(1, 5)), str(rp.choice(
                        ["Primary crusher blockage", "Conveyor belt rip", "Screen deck change", "Feeder fault",
                         "Electrical trip", "Chute blockage"])))
                weekday_maint = {"KUR": 1, "TAL": 2, "BIN": 3, "YEL": 0}[hub]
                date = self.wstart + dt.timedelta(days=d)
                pm = (0.0, 8.0, "Planned weekly maintenance") if date.weekday() == weekday_maint else None
                self._plant_day[key] = dict(bd=bd, pm=pm)
            pd_ = self._plant_day[key]
            c = h - self.hour_at(d, 6.0)
            reason = None
            if pd_["pm"] and pd_["pm"][0] <= c < pd_["pm"][1]:
                reason = "Planned maintenance"
            elif pd_["bd"] and pd_["bd"][0] <= c < pd_["bd"][1]:
                reason = "Breakdown: " + pd_["bd"][2]
            cap = pl["nameplate_tph"] * DT * 0.93
            storm = self.storm_active(hub, h)
            if storm:
                cap *= self.storm["plant_tph_factor"]
            lf = pl["lump_fraction"]
            y = pl["yield"]
            # space limits (blocking)
            space = {}
            for pt, kt in site["product_stockpile_kt"].items():
                cur = sum(l.t for l in self.stock[(hub, pt)])
                space[pt] = max(0.0, kt * 1000 - cur)
            if lf > 0 and space["lump"] < cap * y * lf:
                lf = 0.0                                   # lump pad full: crush lump to fines
            lim_space = space["fines"] / max(1e-9, y * (1 - lf))
            if lf > 0:
                lim_space = min(lim_space, space["lump"] / (y * lf))
            feed = 0.0 if reason else min(cap, self.rom_t[hub], lim_space)
            if reason is None and feed < cap * 0.98:
                if lim_space < cap * 0.98 and lim_space <= self.rom_t[hub]:
                    reason = "Blocked: product stockpile full"
                elif self.rom_t[hub] < cap * 0.98:
                    reason = "Starved: no ROM feed"
            # consume ROM FIFO
            g, gm, srcs, taken = None, None, defaultdict(float), 0.0
            need = feed
            while need > 1e-6 and self.rom[hub]:
                bid, t = self.rom[hub][0]
                take = min(t, need)
                blk = self.dig_blocks[bid]
                g = wavg(g, taken, blk["g"], take)
                gm = wavg(gm, taken, blk["gm"], take)
                srcs[bid] += take
                taken += take
                need -= take
                if take >= t - 1e-6:
                    self.rom[hub].popleft()
                else:
                    self.rom[hub][0] = (bid, t - take)
            self.rom_t[hub] -= taken
            moist = site["moisture_pct"] + (self.storm["moisture_add_pct"] if storm else 0.0) + float(rp.normal(0, 0.25))
            out = {}
            if taken > 0:
                if hub == "BIN":
                    up = m["beneficiation_upgrade"]
                    gf = {e: g[e] + up[e] for e in ELEMS}
                    gmf = {e: gm[e] + up[e] for e in ELEMS}
                else:
                    gf, gmf = g, gm
                out["fines"] = (taken * y * (1 - lf), gf, gmf)
                if lf > 0:
                    off = self.lump_offset[hub]
                    out["lump"] = (taken * y * lf, {e: g[e] + off[e] for e in ELEMS}, {e: gm[e] + off[e] for e in ELEMS})
                date = self.pdate(h)
                for pt, (t, gg, ggm) in out.items():
                    lid = f"{hub}-{pt[0].upper()}-{date:%Y%m%d}"
                    lot = self.cur_lot.get((hub, pt))
                    if lot is None or lot.lot_id != lid:
                        lot = Lot(lid, hub, pt)
                        self.cur_lot[(hub, pt)] = lot
                        self.stock[(hub, pt)].append(lot)
                        self.out["_lots"].append(lot)
                    share = t / taken
                    lot.add(t, gg, ggm, moist, {k: v * share for k, v in srcs.items()})
            # hourly accumulation
            hk = (hub, math.floor(h))
            a = self.plant_hour_acc.setdefault(hk, dict(feed_t=0.0, fines_t=0.0, lump_t=0.0, run_h=0.0, down=defaultdict(float),
                                                         moist=0.0, cap_t=0.0, g=None, gt=0.0))
            a["feed_t"] += taken
            a["fines_t"] += out.get("fines", (0,))[0]
            a["lump_t"] += out.get("lump", (0,))[0]
            a["run_h"] += DT * (taken / cap if cap > 0 else 0)
            a["cap_t"] += cap if not (pd_["pm"] and pd_["pm"][0] <= c < pd_["pm"][1]) else 0.0
            if reason:
                a["down"][reason] += DT * (1 - (taken / cap if cap > 0 else 0))
            a["moist"] = moist
            if taken > 0:
                a["g"] = wavg(a["g"], a["gt"], g, taken)
                a["gt"] += taken

    # --------------------------------------------------------------- rail
    def _prod_rate(self, hub, h):
        site = self.sites[hub]
        ramp = 1.0
        if "ramp" in site:
            rr = site["ramp"]
            f = min(1.0, max(0.0, (h / 24.0) / (self.warm + self.ndays)))
            ramp = rr["start_factor"] + (rr["end_factor"] - rr["start_factor"]) * f
        return site["rom_mtpa"] * 1e6 / 8760.0 * ramp * site["plant"]["yield"]

    def _choose_hub(self, h, rake):
        """Dispatch rule: send the rake to the hub whose product pad will fill soonest, among hubs that
        will have a full train-load ready when the rake arrives (avoids plants blocking on full pads)."""
        fwd = h >= self.H_END
        sp = self.m["rail"]["speed_kmh"]["empty"]
        enroute = defaultdict(int)
        for r in self.rakes:
            if r["state"] in ("OUT", "TLO_Q", "LOADING") and r["hub"]:
                enroute[r["hub"]] += 1
        ttf, ready = {}, {}
        for hub in HUBS:
            site = self.sites[hub]
            cap = sum(site["product_stockpile_kt"].values()) * 1000
            st = sum(sum(l.t for l in self.stock[(hub, pt)]) for pt in site["product_stockpile_kt"])
            rate = self._prod_rate(hub, h)
            travel = sum(l for _, l in self.routes[hub]) / sp + 1.0
            at_arrival = st + rate * travel - enroute[hub] * self.payload
            ready[hub] = at_arrival
            ttf[hub] = (cap - at_arrival) / max(rate, 1.0)
            dest = ["WMF"] if hub in ("KUR", "TAL") else ["WMF", "BBF"]
            if min(self._yard_fill(p) for p in dest) > 0.9 and not (hub in ("KUR", "TAL") and self._yard_fill("WML") < 0.9):
                ttf[hub] += 200
        if fwd and self.scn == "DAYSPUR":
            c = self.clock(h)
            if not (3.0 <= c <= 11.0):
                ttf["BIN"] += 200
                ttf["YEL"] += 200
        if fwd and self.scn == "COVER":
            cover = self._days_of_cover(h)
            prod = min(cover, key=cover.get)
            boost = {"WMF": ["KUR", "TAL"], "BBF": ["BIN", "YEL"], "WML": ["TAL", "KUR"]}[prod]
            for hub in boost:
                ttf[hub] -= 24
        cands = [hb for hb in HUBS if ready[hb] >= self.payload * 0.95]
        hub = min(cands, key=ttf.get) if cands else max(ready, key=ready.get)
        site = self.sites[hub]
        pt = "fines"
        if "lump" in site["product_stockpile_kt"]:
            lst = sum(l.t for l in self.stock[(hub, "lump")])
            lf = lst / (site["product_stockpile_kt"]["lump"] * 1000)
            ff = sum(l.t for l in self.stock[(hub, "fines")]) / (site["product_stockpile_kt"]["fines"] * 1000)
            if fwd and self.scn == "COVER" and min(self._days_of_cover(h), key=self._days_of_cover(h).get) == "WML":
                lf += 0.5
            pt = "lump" if lf > ff + 0.05 and lst > self.payload * 0.6 else "fines"
            if pt == "lump" and self._yard_fill("WML") > 0.9:
                pt = "fines"
            elif pt == "fines" and self._yard_fill("WMF") > 0.9 and self._yard_fill("WML") < 0.9 and lst > self.payload:
                pt = "lump"
        return hub, pt

    def _dispatch(self, h):
        rr = self.R("rail")
        fwd = h >= self.H_END
        for r in self.rakes:
            if r["state"] != "PORT_READY" or h < r["ready_h"] or h < r["oos_until"]:
                continue
            if fwd and self.scn == "PULSE":
                hw = self.m["rail_scenarios"]["PULSE"]["headway_h"]
                if h - self.last_dispatch_h < hw - 1e-6:
                    continue
            hub, pt = self._choose_hub(h, r)
            self.trip_seq += 1
            date = self.pdate(h)
            self.dispatched[(hub, self.pday(h))] += 1
            tid = f"TT{date:%y%m%d}-{self.trip_seq % 1000:03d}"
            sig = None
            if rr.random() < 0.035:
                sig = (int(rr.integers(0, len(self.routes[hub]))), float(rr.uniform(1, 3)))
            r.update(state="OUT", route=self.routes[hub], sec=0, km=0.0, dirn=1, hub=hub, ptype=pt,
                     waiting=None, hold=0.0)
            r["trip"] = dict(train_trip_id=tid, rake_id=r["rake_id"], hub=hub, ptype=pt, dispatch_h=h,
                             delays=defaultdict(float), delay_events=[], sig=sig, plan_slot=None)
            self.last_dispatch_h = h

    def _boundary(self, r, h, at_wanbirri):
        """Delays drawn when a train reaches a section boundary."""
        rr = self.R("rail")
        trip = r["trip"]
        hold, cause, where = 0.0, None, None
        if at_wanbirri:
            shift = "Night" if self.is_night(h) else "Day"
            d = self.pday(h)
            rostered = self.crew.get((d, shift), 7)
            missing = max(0, self.m["crew"]["drivers_required_per_shift"] - rostered)
            p = min(0.9, missing * self.m["crew"]["night_delay_prob_per_missing"] * (1.0 if shift == "Night" else 0.35))
            if rr.random() < p:
                hold, cause, where = float(rr.uniform(*self.m["crew"]["delay_hours"])), "CRW", "Wanbirri Junction"
        elif rr.random() < 0.10:
            hold, cause, where = float(rr.uniform(0.25, 0.9)), "CRX", None
        if trip["sig"] and trip["sig"][0] == r["sec"] and r["dirn"] == 1:
            hold, cause = hold + trip["sig"][1], "SIG"
            trip["sig"] = None
        if hold > 0:
            r["hold"], r["hold_cause"] = hold, cause
            sec = r["route"][r["sec"]][0]
            trip["delay_events"].append(dict(cause=cause, section_id=sec, location=where or self.sections[sec]["to" if r["dirn"] == 1 else "from"],
                                             start_h=h, hours=hold))

    def _spur_busy(self, sec_id, me):
        for r in self.rakes:
            if r is me or r["state"] not in ("OUT", "IN") or r["route"] is None:
                continue
            if r["route"][r["sec"]][0] == sec_id and r["km"] > 0:
                return True
        return False

    def step_rail(self, h):
        m = self.m
        rr = self.R("rail")
        # faults
        for rid, s, hours, title in self.rake_faults:
            if s <= h < s + DT:
                for r in self.rakes:
                    if r["rake_id"] == rid:
                        r["fault_pending"] = (s, s + hours, title)
                        if r["state"] in ("OUT", "IN"):
                            r["hold"], r["hold_cause"] = max(r["hold"], 6.0), "LOC"
                            r["trip"]["delay_events"].append(dict(cause="LOC", section_id=r["route"][r["sec"]][0],
                                                                  location="in section", start_h=h, hours=6.0))
                        elif r["state"] == "PORT_READY":
                            r["oos_until"] = s + hours
                            r["fault_pending"] = None
                            self.out["_oos"].append((rid, s, s + hours, title))
        if self.scn == "RAKE7" and h >= self.H_END + 24 and len(self.rakes) < 7:
            self.rakes.append(self._new_rake("R07", ready_h=h))
        self._dispatch(h)
        hot = {hub: self.weather.get((hub, self.pday(h)), {"tmax": 30})["tmax"] > 43 for hub in HUBS}
        for r in self.rakes:
            st = r["state"]
            trip = r["trip"]
            if st in ("OUT", "IN"):
                if r["hold"] > 0:
                    r["hold"] -= DT
                    trip["delays"][r["hold_cause"]] += DT
                    continue
                sec_id, length = r["route"][r["sec"]]
                if r["waiting"] is not None:     # waiting to enter this section
                    if self.in_possession(sec_id, h):
                        trip["delays"]["POS"] += DT
                        trip["_pos_wait"] = trip.get("_pos_wait", 0) + DT
                        continue
                    if sec_id.startswith("SP") and self._spur_busy(sec_id, r):
                        trip["delays"]["SPR"] += DT
                        continue
                    if trip.get("_pos_wait"):
                        trip["delay_events"].append(dict(cause="POS", section_id=sec_id, location=self.sections[sec_id]["from"],
                                                         start_h=h - trip["_pos_wait"], hours=trip["_pos_wait"]))
                        trip["_pos_wait"] = 0
                    r["waiting"] = None
                speed = m["rail"]["speed_kmh"]["empty" if st == "OUT" else "loaded"]
                if hot[r["hub"]]:
                    speed *= 0.85
                    trip["delays"]["WX"] += DT * 0.15
                r["km"] += speed * DT
                if r["km"] >= length:
                    r["km"] = 0.0
                    if st == "OUT":
                        at_w = r["route"][r["sec"]][0] == "S6"
                        r["sec"] += 1
                        if r["sec"] >= len(r["route"]):
                            r["state"] = "TLO_Q"
                            r["arrived_h"] = h
                            trip["tlo_arrive_h"] = h
                            self.tlo_queue[r["hub"]].append(r)
                            continue
                        self._boundary(r, h, at_w)
                        r["waiting"] = True
                    else:
                        at_w = r["route"][r["sec"]][0] in ("S7", "SP1")
                        r["sec"] -= 1
                        if r["sec"] < 0:
                            r["state"] = "PORT_Q"
                            trip["port_arrive_h"] = h
                            self.port_queue.append(r)
                            continue
                        self._boundary(r, h, at_w)
                        r["waiting"] = True
            elif st == "LOADING":
                if h >= trip["load_end_h"]:
                    r["state"] = "IN"
                    r["sec"] = len(r["route"]) - 1
                    r["km"] = 0.0
                    r["waiting"] = None
                    self.tlo_busy_until[r["hub"]] = h
            elif st == "DUMPING":
                if h >= trip["dump_end_h"]:
                    self._finish_trip(r, h)
            elif st == "TURN":
                if h >= r["ready_h"]:
                    r["state"] = "PORT_READY"
        # TLO queues
        for hub in HUBS:
            q = self.tlo_queue[hub]
            if not q:
                continue
            for r in q:
                r["trip"]["delays"]["TLO"] += DT if r is not q[0] or self.tlo_busy_until[hub] > h else 0
            if self.tlo_busy_until[hub] > h or any(x["state"] == "LOADING" and x["hub"] == hub for x in self.rakes):
                continue
            need = self.payload * 0.98
            pts = list(self.sites[hub]["product_stockpile_kt"])
            chosen = None
            for r in q:
                pt = r["ptype"]
                if sum(l.t for l in self.stock[(hub, pt)]) >= need:
                    chosen = r
                    break
                other = [x for x in pts if x != pt]
                if other and h - r["arrived_h"] > 2.0 and sum(l.t for l in self.stock[(hub, other[0])]) >= need:
                    r["ptype"] = r["trip"]["ptype"] = other[0]
                    chosen = r
                    break
            if chosen is None:
                continue
            self._start_load(chosen, h)
            q.remove(chosen)
        # port queue / dumpers
        for dmp in ("CD1", "CD2"):
            if not self.port_queue:
                break
            if self.dumper_busy_until[dmp] > h or not self.dumper_available(dmp, h):
                continue
            idx = next((i for i, x in enumerate(self.port_queue) if not self._yard_full(x["trip"])), None)
            if idx is None:
                break
            r = self.port_queue.pop(idx)
            trip = r["trip"]
            dur = m["rail"]["port_dump_hours"] + (0.6 if trip["moist"] > self.sites[trip["hub"]]["moisture_pct"] + 1.5 else 0.0)
            trip.update(dumper=dmp, dump_start_h=h, dump_end_h=h + dur)
            self.dumper_busy_until[dmp] = h + dur
            r["state"] = "DUMPING"
        for r in self.port_queue:
            r["trip"]["delays"]["PRT"] += DT

    def _start_load(self, r, h):
        rr = self.R("rail")
        hub, pt = r["hub"], r["ptype"]
        trip = r["trip"]
        storm = self.storm_active(hub, h)
        under = (self.storm["tlo_underload"] if storm else 0.0) + abs(float(rr.normal(0, 0.006)))
        t_req = self.payload * (1 - under)
        dur = self.m["rail"]["tlo_load_hours"] + (self.storm["tlo_extra_hours"] if storm else 0.0) + float(rr.uniform(-0.2, 0.3))
        taken, g, gm, moist, lots = 0.0, None, None, 0.0, defaultdict(float)
        dq = self.stock[(hub, pt)]
        while taken < t_req - 1 and dq:
            lot = dq[0]
            take = min(lot.t, t_req - taken)
            g = wavg(g, taken, lot.g, take)
            gm = wavg(gm, taken, lot.gm, take)
            moist = (moist * taken + lot.moist * take) / (taken + take)
            lots[lot.lot_id] += take
            taken += take
            lot.t -= take
            if lot.t <= 1:
                dq.popleft()
        # train assay noise
        sd = self.m["grade_noise_sd"]
        gs = {e: g[e] + float(self.rng["grade"].normal(0, sd[e] * 0.5)) for e in ELEMS}
        trip.update(load_start_h=h, load_end_h=h + dur, wet_t=taken, g=gs, gm=gm, moist=moist, lots=dict(lots),
                    underload=under, ptype=pt, tlo_event_id=f"TLO-{hub}-{trip['train_trip_id'][2:]}")
        r["state"] = "LOADING"
        self.tlo_busy_until[hub] = h + dur

    def _finish_trip(self, r, h):
        trip = r["trip"]
        trip["complete_h"] = h
        self._allocate_dump(trip, h)
        self.out["_trips"].append(trip)
        fp = r["fault_pending"]
        if fp:
            r["oos_until"] = fp[1]
            r["fault_pending"] = None
            self.out["_oos"].append((r["rake_id"], h, fp[1], fp[2]))
            r["state"] = "PORT_READY"
            r["ready_h"] = fp[1]
        else:
            r["state"] = "TURN"
            r["ready_h"] = h + 0.5
        r["trip"] = None
        r["hub"] = None

    # --------------------------------------------------------------- port + shipping
    def _yard_t(self, prod):
        return sum(st.t for st in self.stacks[prod] if st.reclaimed_h is None)

    def _yard_full(self, trip):
        cap = self.m["port"]["stockyard_kt"]
        if trip["ptype"] == "lump":
            prods = ["WML"]
        elif trip["hub"] in ("KUR", "TAL"):
            prods = ["WMF"]
        else:
            prods = ["WMF", "BBF"]
        return all(self._yard_fill(p) >= 1.15 for p in prods)   # incl. 15% overflow pad

    def _yard_fill(self, prod):
        """Fill of the yard by COMPLETED stacks; the stack being built always accepts ore."""
        done = sum(st.t for st in self.stacks[prod] if st.reclaimed_h is None and st.done)
        return done / (self.m["port"]["stockyard_kt"][prod] * 1000)

    def _defer_etas(self, h):
        """Marketing re-nominates laycans when port cover is low (max 4 days per vessel)."""
        cover = self._days_of_cover(h)
        for v in self.vessels:
            if (v["state"] == "EXPECTED" and h + 120 <= v["eta_h"] <= h + 288
                    and cover[v["product_code"]] < 2.0 and v.get("deferral_h", 0) < 48):
                for k in ("eta_h", "laycan_start_h", "laycan_end_h"):
                    v[k] += 24.0
                v["deferral_h"] = v.get("deferral_h", 0) + 24.0

    def _days_of_cover(self, h):
        cover = {}
        for prod in ["WMF", "WML", "BBF"]:
            stock = sum(st.t for st in self.stacks[prod] if st.reclaimed_h is None)
            demand = sum(v["cargo_t"] for v in self.vessels if v["product_code"] == prod and h <= v["eta_h"] < h + 14 * 24) / 14.0
            cover[prod] = stock / demand if demand > 0 else 99.0
        return cover

    def step_ship(self, h):
        tide = self.m["port"]["tide"]
        for v in self.vessels:
            s = v["state"]
            if s == "EXPECTED" and h >= v["eta_h"]:
                v["state"] = "ANCHORED"
                v["nor_h"] = max(v["eta_h"], v["laycan_start_h"])
            elif s == "LOADING" and h >= v["load_end_h"]:
                v["state"] = "LOADED"
                st = v["stack"]
                st.reclaimed_h = h
            elif s == "LOADED":
                if v["vessel_class"] in tide["draft_limited_classes"]:
                    phase = (h - 3.1) % tide["period_h"]
                    if not (phase <= tide["window_h"] or phase >= tide["period_h"] - tide["window_h"]):
                        continue
                v["state"] = "DEPARTED"
                v["depart_h"] = h
                self.berth_free_at[v["berth"]] = h + 1.0
                self.out["_vessels"].append(v)
        # berth allocation: FIFO by NOR among anchored vessels whose stack is complete
        anchored = sorted([v for v in self.vessels if v["state"] == "ANCHORED"], key=lambda v: v["nor_h"])
        for v in anchored:
            st = v["stack"]
            if st is None:
                st = self._active_stack(v["product_code"], h) if not any(x.vessel == v["vessel_call_id"] for x in self.stacks[v["product_code"]]) else None
            if v["stack"] is None or not v["stack"].done:
                continue
            free = [b for b, t in self.berth_free_at.items() if t <= h and not any(x["state"] in ("LOADING", "LOADED") and x["berth"] == b for x in self.vessels)]
            if not free:
                break
            b = free[0]
            rate = self.m["port"]["shiploader_tph"] * 0.86
            v.update(state="LOADING", berth=b, berth_h=h, load_start_h=h + 1.5, load_end_h=h + 1.5 + v["cargo_t"] / rate)
            self.berth_free_at[b] = 1e18

    # --------------------------------------------------------------- planner (24h IOP)
    def make_plan(self, d: int, h: float, rev: str = "A", trigger: str | None = None) -> dict:
        from sim.planner import build_plan
        return build_plan(self, d, h, rev, trigger)

    # --------------------------------------------------------------- daily snapshots
    def snapshot_day(self, h):
        d = self.pday(h) - 1          # closing balance of the production day that just ended
        date = self.wstart + dt.timedelta(days=d)
        for hub in HUBS:
            site = self.sites[hub]
            self.out["_rom_pad"].append(dict(site_code=hub, production_date=date, closing_t=round(self.rom_t[hub], 0),
                                             capacity_t=site["rom_pad_kt"] * 1000))
            for pt, kt in site["product_stockpile_kt"].items():
                self.out["_mine_stock"].append(dict(site_code=hub, product_type=pt, production_date=date,
                                                    closing_t=round(sum(l.t for l in self.stock[(hub, pt)]), 0),
                                                    capacity_t=kt * 1000))
        cover = self._days_of_cover(h)
        for prod in ["WMF", "WML", "BBF"]:
            act = [st for st in self.stacks[prod] if st.reclaimed_h is None]
            self.out["_port_stock"].append(dict(product_code=prod, production_date=date,
                                                closing_t=round(sum(st.t for st in act), 0),
                                                stacks_complete=sum(1 for st in act if st.done),
                                                stacks_building=sum(1 for st in act if not st.done),
                                                capacity_t=self.m["port"]["stockyard_kt"][prod] * 1000,
                                                days_of_cover=round(cover[prod], 2)))
        self.out["_rakes_avail"].append(dict(production_date=date, rakes_total=len(self.rakes),
                                             rakes_available=sum(1 for r in self.rakes if r["oos_until"] < h)))

    # --------------------------------------------------------------- run
    def run(self, until_h: float | None = None, plans: bool = True):
        until_h = until_h or (self.H_FWD_END if self.run_forward else self.H_END)
        self._mine_day, self._plant_day, self._mine_shift = {}, {}, {}
        revb = self._rev_b_triggers() if plans else {}
        nsteps = int(round(until_h / DT))
        for k in range(nsteps):
            h = k * DT
            self.t_h = h
            if abs(((h - self.H0) % 24.0)) < 1e-9 and h >= self.H0:
                if h > self.H0:
                    self.snapshot_day(h)
                self._defer_etas(h)
                d = self.pday(h)
                if plans and d < self.ndays:
                    self.out["_plans"].append(self.make_plan(d, h - 1.0, "A"))
            if plans:
                for (rh, d, trig) in revb.get(round(h, 2), []):
                    n = sum(1 for p in self.out["_plans"] if p["production_date"] == (self.wstart + dt.timedelta(days=d)).isoformat())
                    self.out["_plans"].append(self.make_plan(d, h, chr(ord("A") + n), trig))
            self.step_mine(h)
            self.step_plant(h)
            self.step_rail(h)
            self.step_ship(h)
        self.snapshot_day(until_h)
        return self

    def _rev_b_triggers(self):
        """Mid-day plan re-issues (Rev B) after disruptions, plus a few routine re-issues."""
        trig = defaultdict(list)

        def add(h, title):
            d = self.pday(h)
            if 0 <= d < self.ndays:
                trig[round(math.ceil(h / DT) * DT, 2)].append((h, d, title))
        for rid, s, hours, title in self.rake_faults:
            add(s + 1.5, f"{rid} removed from service: {title}")
        for sec, a, b in self.poss_actual:
            pl = next((p for p in self.poss_planned if p[0] == sec and p[1] == a), None)
            if pl and b > pl[2] + 1:
                add(pl[2] + 1.0, f"{sec} possession overrun: expected return extended by {b - pl[2]:.0f} h")
        for dmp, a, b, title, planned in self.dumper_out:
            if not planned:
                add(a + 1.5, f"{dmp} out of service: {title}")
        if self.storm:
            add(self.storm["s"] + 1.5, f"Weather: {self.storm['title']}")
        for ov in self.m["blend_overrides"]:
            add(self.hour_at(ov["start_day"], 9.0), f"Port blend change: {ov['product']} recipe revised ({ov['reason']})")
        rp = self.rng["plan"]
        for _ in range(4):
            d = int(rp.integers(3, self.ndays - 3))
            add(self.hour_at(d, float(rp.uniform(9, 16))), str(rp.choice(
                ["Vessel ETA change from agent", "TLO conveyor fault at Mt Tallis cleared early",
                 "Train control re-sequenced crossings after signal fault", "Berth plan change for tide window"])))
        return trig
