"""Episode-only diagnostics. No controller inputs or TraCI requests."""
from collections import Counter
from statistics import fmean

import numpy as np
import traci.constants as tc

from .four_way import SIDES


def distribution(values):
    return dict(count=len(values), mean_s=fmean(values) if values else None,
                p95_s=float(np.percentile(values, 95)) if values else None,
                max_s=max(values, default=None))


class Equity:
    def __init__(self, cfg):
        self.cfg = cfg
        self.crossings = []
        self.next_limit = Counter()
        self.zone = {}
        self.entered = {}
        self.last = {}
        self.candidates = {}
        self.green = None
        self.green_start = 0
        self.misses = Counter()
        self.near = Counter()
        self.peak = Counter()
        self.pending = Counter()
        self.integral = Counter()
        self.alerts = {}
        self.maximum = 0
        self.record_id = None

    def update(self, a, signal, sides):
        m = a.m
        now = m.time
        incoming = {}
        active = {}

        def warn(reason, side, vehicle=None):
            key = reason, side, vehicle
            active[key] = self.alerts.get(key) or dict(reason=reason, approach=side,
                                                       vehicle=vehicle, start_s=now)

        for v, row in a.rows.items():
            side = m.origin[v]
            lane = row[tc.VAR_LANE_ID]
            if lane in m.observer.lengths:
                distance = m.observer.lengths[lane] - row[tc.VAR_LANEPOSITION]
                incoming[v] = distance <= a.r.distance
                if incoming[v]:
                    self.zone.setdefault(v, now)
            elif v not in self.entered and (lane.startswith(":") or "_out_" in lane):
                self.entered[v] = now

            total = m.wait[v]
            if total > self.maximum:
                self.maximum, self.record_id = total, v
            if total > self.cfg.cumulative_s[0]:
                warn("Cumulative stopped time", side, v)
                while self.next_limit[v] < len(self.cfg.cumulative_s):
                    limit = self.cfg.cumulative_s[self.next_limit[v]]
                    if total <= limit:
                        break
                    self.next_limit[v] += 1
                    self.crossings.append(dict(id=v, **a.meta[v], threshold_s=limit, time_s=now))
            if row[tc.VAR_WAITING_TIME] > self.cfg.wait_limits_s[0]:
                warn("Continuous wait", side, v)

        # A fixed-time green covers [start, start + configured duration).
        # Freeze eligibility before its first interval. Count on the final
        # sample, even when the episode ends exactly at the green boundary.
        if signal.green != self.green:
            self.green = signal.green
            self.green_start = now - a.r.dt
            self.candidates = {v: near for v, near in self.last.items()
                               if m.origin[v] == self.green}
        for v in list(self.candidates):
            if v not in incoming:
                del self.candidates[v]
        if self.green and now - self.green_start >= a.r.cfg["green"]:
            for v, near in self.candidates.items():
                self.misses[v] += 1
                self.near[v] += int(near)
            self.candidates.clear()
        self.last = incoming
        for v in incoming:
            if self.misses[v] >= self.cfg.missed_limit:
                warn("Repeated missed greens", m.origin[v], v)

        counts = Counter(m.origin[v] for v in m.pending)
        counts["total"] = len(m.pending)
        for side in (*SIDES, "total"):
            self.peak[side] = max(self.peak[side], counts[side])
            self.integral[side] += counts[side] * a.r.dt
            if side == "total":
                continue
            if sides[side]["demand_red_s"] > self.cfg.red_limit_s:
                warn("Demand-bearing red", side)
            if counts[side] >= self.cfg.pending_limit and (
                    counts[side] > self.pending[side] or ("Pending backlog", side, None) in self.alerts):
                warn("Pending backlog", side)
            if any(l["occupancy"] >= self.cfg.storage_ratio for k, l in a.lanes.items()
                   if k.startswith(side + "_")):
                warn("Lane near capacity", side)
        self.pending = counts
        self.alerts = active

    def missed(self, m, side=None):
        ids = [v for v in self.misses if side is None or m.origin[v] == side]
        return dict(two=sum(self.misses[v] >= 2 for v in ids),
                    three=sum(self.misses[v] >= 3 for v in ids),
                    maximum=max((self.misses[v] for v in ids), default=0),
                    zone=sum(self.near[v] for v in ids),
                    upstream=sum(self.misses[v]-self.near[v] for v in ids))

    def brief(self, m):
        return dict(cumulative={str(n): sum(x["threshold_s"] == n for x in self.crossings)
                                for n in self.cfg.cumulative_s},
                    missed={s: self.missed(m, s) for s in SIDES} | {"total": self.missed(m)},
                    pending={s: dict(current=self.pending[s], peak=self.peak[s],
                                     vehicle_s=self.integral[s]) for s in (*SIDES, "total")},
                    warnings=list(self.alerts.values()))

    def report(self, m):
        trips = []
        for v, start in m.inserted.items():
            end = self.entered.get(v)
            zone = self.zone.get(v)
            trips.append(dict(id=v, approach=m.origin[v], inserted_s=start, zone_s=zone,
                              entry_s=end, incomplete=end is None, missed=self.misses[v],
                              missed_in_zone=self.near[v], residence_s=(end or m.time)-start,
                              zone_residence_s=(end or m.time)-zone if zone is not None else None))
        complete = [t for t in trips if not t["incomplete"]]
        return dict(**self.brief(m), trips=trips, first_exceedances=self.crossings,
                    residence=distribution([t["residence_s"] for t in trips]),
                    completed_residence=distribution([t["residence_s"] for t in complete]),
                    completed_zone=distribution([t["zone_residence_s"] for t in complete
                                                 if t["zone_residence_s"] is not None]),
                    insertion=distribution(list(m.delay.values())),
                    pending_trips=[dict(id=v, approach=m.origin[v], elapsed_s=m.time-m.schedule[v])
                                   for v in sorted(m.pending)])
