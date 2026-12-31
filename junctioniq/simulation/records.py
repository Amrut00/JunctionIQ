"""Step-level evaluation records. No controller imports or decisions."""
from collections import Counter, deque
from functools import lru_cache
from itertools import product

from typing import TYPE_CHECKING

import traci.constants as tc

from junctioniq.common.catalog import NAMES

if TYPE_CHECKING:
    from .analytics import Analytics, Settings

from .equity import Equity
from .four_way import SIDES


@lru_cache(maxsize=256)
def rollups(lane, turn, kind):
    # A lane already identifies its approach. Aggregate each occupied cell once.
    return tuple(product((None, lane.split("_")[0], lane), (None, turn), (None, kind)))


class Records:
    def __init__(self, dt: float, settings: "Settings"):
        self.dt = dt
        self.equity = Equity(settings)
        self.settings = settings
        self.peaks = {}
        self.queue_sum = Counter()
        self.window = deque([(0, {}, 0)], maxlen=1 + round(30 / dt))
        self.continuous = {}
        self.cumulative = {}
        self.longest = {}
        self.series = deque(maxlen=round(3600 / dt))
        self.open = {}
        self.incidents = []
        self.internal = set()
        self.previous_green = None
        self.sides = {s: dict(red_s=0, max_red_s=0, since_green_s=None, demand_red_s=0,
                              max_demand_red_s=0, waiting_green_s=0, greens=0, green_s=0,
                              unused_s=0, discharged=0) for s in SIDES}

    def track(self, key, now, **fields):
        """One record per threshold excursion. Open records are right-censored."""
        if key not in self.open:
            item = dict(start_s=now, end_s=None, **fields)
            self.open[key] = item
            self.incidents.append(item)

    def update(self, a: "Analytics") -> None:
        m, dt = a.m, self.dt
        now = m.time
        signal = a.r.observation.signal
        cells, queues = Counter(), Counter()
        longest = {}
        total_wait = 0
        live = set()
        for name, row in a.rows.items():
            meta = a.meta[name]
            side, lane = meta["approach"], row[tc.VAR_LANE_ID]
            wait = row[tc.VAR_WAITING_TIME]
            total_wait += wait
            if "_in_" in lane and row[tc.VAR_SPEED] < a.r.threshold:
                cells[lane, meta["movement"], meta["type"]] += 1
            if wait and wait > longest.get(side, {}).get("seconds", 0):
                longest[side] = dict(id=name, seconds=wait)
            for store, value in ((self.continuous, wait), (self.cumulative, m.wait[name])):
                if value > store.get(name, {}).get("seconds", -1):
                    store[name] = dict(id=name, seconds=value, time_s=now, **meta)
            if wait > self.settings.wait_limits_s[0]:
                for limit in self.settings.wait_limits_s:
                    if wait > limit:
                        key = ("wait", name, limit)
                        live.add(key)
                        self.track(key, now, kind="wait", threshold_s=limit,
                                   approach=side, vehicle=name)
        self.longest = longest
        for cell, count in cells.items():
            for key in rollups(*cell):
                queues[key] += count
        self.queue_sum.update(queues)
        for key, count in queues.items():
            if count > self.peaks.get(key, (0, 0))[0]:
                self.peaks[key] = count, now
        entering = Counter(m.origin[v] for v in m.internal - self.internal)
        self.internal = m.internal.copy()
        for side, rec in self.sides.items():
            color = signal.colors[side]
            demand = m.full[side].queue > 0
            rec["red_s"] = rec["red_s"] + dt if color == "red" else 0
            rec["max_red_s"] = max(rec["max_red_s"], rec["red_s"])
            rec["waiting_green_s"] = rec["waiting_green_s"] + dt if demand and color != "green" else 0
            rec["demand_red_s"] = rec["demand_red_s"] + dt if demand and color == "red" else 0
            rec["max_demand_red_s"] = max(rec["max_demand_red_s"], rec["demand_red_s"])
            if color == "green":
                rec["greens"] += int(self.previous_green != side)
                rec["green_s"] += dt
                rec["since_green_s"] = 0
                rec["discharged"] += entering[side]
                if not m.full[side].vehicles and not entering[side]:
                    rec["unused_s"] += dt
            elif rec["since_green_s"] is not None:
                rec["since_green_s"] += dt
            if rec["demand_red_s"] > self.settings.red_limit_s:
                key = ("red", side)
                live.add(key)
                self.track(key, now, kind="red", threshold_s=self.settings.red_limit_s,
                           approach=side, vehicle=None)
        self.equity.update(a, signal, self.sides)
        self.previous_green = signal.green
        for key in self.open.keys() - live:
            self.open.pop(key)["end_s"] = now
        self.window.append((now, queues, len(m.crossed)))
        start, _, previous = self.window[0]
        self.series.append(dict(time_s=now, stage=signal.stage,
            **{side: m.full[side].queue for side in SIDES},
            queue=sum(s.queue for s in m.full.values()),
            mean_s=total_wait / len(a.rows) if a.rows else None,
            max_s=max((v["seconds"] for v in longest.values()), default=0) if a.rows else None,
            crossed=len(m.crossed), arrivals_vph=sum(s.rate_vph for s in m.full.values()),
            discharge_vph=3600*(len(m.crossed)-previous)/(now-start),
            **{side+"_green": rec["green_s"] for side, rec in self.sides.items()}))

    def group(self, a: "Analytics", filters: dict, ids: list[str], queue: int) -> dict:
        key = (filters.get("lane") or filters.get("approach"), filters.get("movement"), filters.get("type"))
        peak, at = self.peaks.get(key, (0, 0))
        start, past, _ = self.window[0]
        elapsed = a.m.time - start
        arrivals = sum(a.m.inserted[v] >= start for v in ids)

        def maximum(store):
            return max((store[v] for v in ids if v in store),
                       key=lambda v: (v["seconds"], -v["time_s"]), default=None)

        whole_lane = "lane" in filters and not {"movement", "type"}.intersection(filters)
        return dict(time_s=a.m.time, peak_queue=peak, peak_at_s=at,
                    mean_queue=self.queue_sum[key]*self.dt/a.m.time if a.m.time else None,
                    max_continuous=maximum(self.continuous), max_cumulative=maximum(self.cumulative),
                    arrival_vph=3600*arrivals/elapsed if elapsed else None,
                    growth_vpm=60*(queue-past.get(key, 0))/elapsed if elapsed else None,
                    occupancy=a.lanes[filters["lane"]]["occupancy"] if whole_lane else None)

    def allocation(self) -> dict:
        allocated = sum(v["green_s"] for v in self.sides.values())
        return {side: dict(rec, longest=self.longest.get(side),
                           share_pct=100*rec["green_s"]/allocated if allocated else None,
                           per_green=rec["discharged"]/rec["greens"] if rec["greens"] else None,
                           utilization_pct=100*(1-rec["unused_s"]/rec["green_s"]) if rec["green_s"] else None)
                for side, rec in self.sides.items()}

    def view(self, a: "Analytics", dimension: str) -> dict:
        if dimension != "fairness":
            return dict(time_s=a.m.time, groups={dimension: a.groups(dimension)})
        return self.report(a, compact=True)

    def report(self, a: "Analytics", compact=False) -> dict:
        now = a.m.time
        dimensions = ("approach",) if compact else ("approach", "lane", "movement", "type")
        groups = {dim: a.groups(dim) for dim in dimensions}
        allocated = sum(v["green_s"] for v in self.sides.values())
        unused = sum(v["unused_s"] for v in self.sides.values())
        counts = Counter(f"{i['kind']}_{i['threshold_s']:g}" for i in self.incidents)
        full = {} if compact else dict(controller=NAMES["native"], config=a.r.cfg,
                    summary=a.m.summary(), intersection=a.group(), detection_m=a.r.distance,
                    halt_mps=a.r.threshold, events=a.r.runtime.log if a.r.runtime else [])
        if not compact and a.r.control:
            full.update(controller=a.r.control.engine.name, control=a.r.control.report())
        return dict(**full, version="2.2.3", time_s=now, step_s=self.dt, groups=groups,
                    equity=self.equity.brief(a.m) if compact else self.equity.report(a.m),
                    fairness=self.allocation(), disparity_s=a.fairness()["mean_gap_s"],
                    thresholds=dict(cumulative_s=self.settings.cumulative_s,
                                    missed=self.settings.missed_limit, pending=self.settings.pending_limit,
                                    storage_ratio=self.settings.storage_ratio,
                                    wait_s=self.settings.wait_limits_s, red_s=self.settings.red_limit_s),
                    incident_counts=counts,
                    incidents=[dict(i, duration_s=(i["end_s"] or now)-i["start_s"])
                               for i in (self.incidents[-50:] if compact else self.incidents)],
                    utilization_pct=100*(1-unused/allocated) if allocated else None)
