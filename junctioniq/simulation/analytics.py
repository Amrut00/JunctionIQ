"""Optional evaluation data. All policy-visible fields live in common.observations."""

from collections import Counter, deque
from dataclasses import asdict, dataclass
import math
from statistics import fmean, median

import numpy as np
import traci.constants as tc

from .records import Records
from .four_way import SIDES, movement


@dataclass(frozen=True)
class Settings:
    sample_s: float = 1
    retain_s: float = 300
    resume_mps: float = 1
    stop_s: float = 1
    wait_limits_s: tuple = (60, 90, 120)
    red_limit_s: float = 90
    cumulative_s: tuple = (120, 180, 300)
    missed_limit: int = 2
    pending_limit: int = 5
    storage_ratio: float = .75
    excessive_s: tuple = (90, 120, 180)
    levels: tuple = (.05, .25, .55, .85)
    gap_m: float = 10
    persist_s: float = 5
    storage_m: float = 7

    def check(self, dt, threshold):
        for x in (*self.cumulative_s, self.missed_limit, self.pending_limit, self.storage_ratio,
                  self.red_limit_s, *self.wait_limits_s, self.sample_s, self.retain_s, self.resume_mps, self.stop_s, self.gap_m,
                  self.persist_s, self.storage_m, *self.excessive_s, *self.levels):
            if not math.isfinite(x) or x <= 0:
                raise ValueError("Expected finite positive analytics settings")
        if (not self.cumulative_s or self.storage_ratio > 1
                or sorted(set(self.cumulative_s)) != list(self.cumulative_s)
                or not self.wait_limits_s or sorted(set(self.wait_limits_s)) != list(self.wait_limits_s)
                or self.sample_s % dt or self.retain_s < self.sample_s or self.resume_mps <= threshold
                or len(self.levels) != 4 or self.levels[-1] > 1 or len(self.excessive_s) != 3
                or any(sorted(set(xs)) != list(xs) for xs in (self.levels, self.excessive_s))):
            raise ValueError("Invalid sampling, stop or classification thresholds")


def avg(xs):
    return fmean(xs) if xs else None


def p95(xs):
    return float(np.percentile(xs, 95)) if xs else None


def describe(v):
    a, b = (edge.split("_")[0] for edge in v[0].get("edges").split())
    return dict(approach=a, destination=b, movement=movement(a, b), type=v.get("type"),
                lane=f"{a}_in_{v.get('departLane')}")


class Monitor:
    """One retained counter record per trip, no trajectory retention."""

    def __init__(self, cfg, dt, threshold):
        self.cfg, self.dt, self.threshold = cfg, dt, threshold
        self.armed = set()
        self.slow = Counter()
        self.stops = Counter()
        self.incidents = {t: Counter() for t in cfg.excessive_s}
        self.exposure = {t: Counter() for t in cfg.excessive_s}
        self.previous = {}

    def update(self, name, speed, waiting):
        if speed >= self.cfg.resume_mps:
            self.armed.add(name)
        if speed >= self.threshold:
            self.slow[name] = 0
        elif name in self.armed:
            self.slow[name] += self.dt
            if self.slow[name] >= self.cfg.stop_s:
                self.stops[name] += 1
                self.armed.remove(name)
                self.slow[name] = 0
        previous = self.previous.get(name, 0)
        for level in self.incidents:
            if waiting >= level:
                if previous < level:
                    self.incidents[level][name] += 1
                self.exposure[level][name] += self.dt
        self.previous[name] = waiting


class Analytics:
    def __init__(self, runner, routes, settings):
        self.r = runner
        self.m = runner.metrics
        self.cfg = settings
        settings.check(runner.dt, runner.threshold)
        self.records = Records(runner.dt, settings)
        self.monitor = Monitor(settings, runner.dt, runner.threshold)
        self.meta = {v.get("id"): describe(v) for v in routes}
        self.rows = {}
        self.completed = {}
        self.blocked = Counter()
        self.limits = {l.get("id"): float(l.get("speed")) for l in runner.net.findall("edge/lane")}
        self.history = deque(maxlen=int(settings.retain_s / settings.sample_s))
        self.previous_counts = (0, 0)
        self.changes = deque()
        self.stage = runner.observation.signal.stage
        self.lanes = self.heat()

    def update(self, rows):
        self.rows = rows
        m = self.m
        for name, row in rows.items():
            lane = row[tc.VAR_LANE_ID]
            info = self.meta[name]
            if "_in_" in lane:
                if lane.split("_")[0] != info["approach"]:
                    raise ValueError(f"Unexpected origin for {name}")
                info["lane"] = lane
            elif name in m.crossed and name not in self.completed:
                dest = lane.split("_")[0]
                if dest != info["destination"]:
                    raise ValueError(f"Wrong exit for {name}")
                self.completed[name] = (m.wait[name], self.monitor.stops[name])
            self.monitor.update(name, row[tc.VAR_SPEED], row[tc.VAR_WAITING_TIME])
        self.lanes = self.heat()
        self.records.update(self)
        stage = self.r.observation.signal.stage
        if stage != self.stage:
            self.changes.append((m.time, stage))
            self.stage = stage
        while self.changes and self.changes[0][0] <= m.time - self.cfg.retain_s:
            self.changes.popleft()
        if m.time % self.cfg.sample_s == 0:
            self.sample()

    def heat(self):
        lengths = self.m.observer.lengths
        grouped = {lane: [] for lane in lengths}
        for row in self.rows.values():
            lane = row[tc.VAR_LANE_ID]
            if lane in grouped:
                grouped[lane].append(row)
        pending = Counter(self.meta[v]["lane"] for v in self.m.pending)
        result = {}
        for lane, rows in grouped.items():
            length = lengths[lane]
            speeds = [v[tc.VAR_SPEED] for v in rows]
            used = sum(min(v[tc.VAR_LENGTH], v[tc.VAR_LANEPOSITION]) for v in rows)
            halted = sorted((length-v[tc.VAR_LANEPOSITION], v[tc.VAR_LENGTH])
                            for v in rows if v[tc.VAR_SPEED] < self.r.threshold)
            chain = extent = 0
            for front, size in halted:
                extent = min(length, front + size)
                if front <= chain + self.cfg.gap_m:
                    chain = extent
            ratio = chain / length
            near = ratio >= self.cfg.levels[-1] and len(halted) >= 2
            self.blocked[lane] = self.blocked[lane] + self.r.dt if near else 0
            occupancy = min(1, used / length)
            speed = avg(speeds)
            relative = speed / self.limits[lane] if speeds else None
            score = max(ratio, occupancy * (1 - min(1, relative or 0)))
            level = sum(score >= x for x in self.cfg.levels)
            result[lane] = dict(vehicles=len(rows), queue=len(halted), extent_m=extent,
                occupancy=occupancy, storage_estimate=max(0, int(length/self.cfg.storage_m)-len(rows)),
                queue_ratio=extent/length, connected_m=chain, speed_mps=speed,
                relative_speed=relative, pending=pending[lane], near_boundary=near,
                blocked_s=self.blocked[lane], spillback=self.blocked[lane] >= self.cfg.persist_s,
                congestion=("free", "light", "moderate", "heavy", "severe")[level])
        return result

    def select(self, **filters):
        if set(filters) - {"approach", "type", "movement", "lane"}:
            raise ValueError("Unknown grouping dimension")
        return [name for name in self.m.inserted
                if all(self.meta[name][k] == v for k, v in filters.items())]

    def group(self, *, detail=True, **filters):
        ids = self.select(**filters)
        rows = [self.rows[n] for n in ids if n in self.rows]
        incoming = [v for v in rows if "_in_" in v[tc.VAR_LANE_ID]]
        queued = [v for v in incoming if v[tc.VAR_SPEED] < self.r.threshold]
        halted = sum(v[tc.VAR_SPEED] < self.r.threshold for v in rows)
        lengths = self.m.observer.lengths
        extents = [min(lengths[v[tc.VAR_LANE_ID]], lengths[v[tc.VAR_LANE_ID]]
                       - v[tc.VAR_LANEPOSITION] + v[tc.VAR_LENGTH]) for v in queued]
        waits = [v[tc.VAR_WAITING_TIME] for v in rows]
        trips = [self.m.wait[n] for n in ids]
        finished = [self.completed[n] for n in ids if n in self.completed]
        cw = [item[0] for item in finished]
        stops = [self.monitor.stops[n] for n in ids]
        extra = self.records.group(self, filters, ids, len(queued)) if detail else {}
        return dict(**extra, mean_stopped_s=avg(trips), inserted=len(ids), active=len(rows), incoming=len(incoming),
                    moving=len(rows)-halted, halted=halted, queue=len(queued),
                    extent_m=max(extents, default=0), speed_mps=avg([v[tc.VAR_SPEED] for v in rows]),
                    current_wait_s=avg(waits), max_current_s=max(waits, default=None),
                    stopped_vehicle_s=sum(trips), median_wait_s=median(trips) if trips else None,
                    p95_wait_s=p95(trips), max_wait_s=max(trips, default=None),
                    crossed=len(cw), throughput_vph=3600*len(cw)/self.m.time if self.m.time else None,
                    crossing_wait_s=avg(cw), median_crossing_s=median(cw) if cw else None,
                    p95_crossing_s=p95(cw), stops=sum(stops), stops_per_vehicle=avg(stops),
                    multiple_stops=sum(x > 1 for x in stops),
                    stops_per_crossed=avg([item[1] for item in finished]),
                    congestion=self.lanes[filters["lane"]]["congestion"]
                    if set(filters) == {"lane"} else None)

    def groups(self, dimension, detail=True):
        choices = {"approach": SIDES, "movement": ("left","straight","right","uturn"),
                   "type": self.r.cfg["mix"], "lane": self.lanes}
        return {key: self.group(detail=detail, **{dimension: key}) for key in choices[dimension]}

    def fairness(self):
        result, means = {}, []
        for side in (*SIDES, "total"):
            ids = self.select(**({} if side == "total" else {"approach": side}))
            waits = [self.m.wait[v] for v in ids]
            if waits and side != "total":
                means.append(avg(waits))
            levels = {}
            for level, counter in self.monitor.incidents.items():
                unique = sum(counter[v] > 0 for v in ids)
                levels[str(level)] = dict(unique=unique, incidents=sum(counter[v] for v in ids),
                    percent=100*unique/len(ids) if ids else None,
                    vehicle_s=sum(self.monitor.exposure[level][v] for v in ids))
            result[side] = dict(n=len(ids), mean_s=avg(waits), max_s=max(waits, default=None),
                                p95_s=p95(waits), levels=levels)
        result["mean_gap_s"] = max(means)-min(means) if len(means) > 1 else None
        return result

    def sample(self):
        m = self.m
        arrivals, crossings = len(m.inserted), len(m.crossed)
        delta = crossings-self.previous_counts[1]
        by_side = {s: dict(queue=a.queue, wait_s=a.mean_wait_s, entries=a.entries,
                           rate_vph=a.rate_vph) for s, a in m.full.items()}
        for s in SIDES:
            by_side[s]["crossed"] = sum(m.origin[n] == s for n in m.crossed)
        self.history.append(dict(time_s=m.time, stage=self.stage, pending=len(m.pending),
            queue=sum(a.queue for a in m.full.values()), directions=by_side,
            wait_s=avg([v[tc.VAR_WAITING_TIME] for v in self.rows.values()]),
            arrivals=arrivals-self.previous_counts[0], crossings=delta, crossed=crossings,
            throughput_vph=3600*delta/self.cfg.sample_s,
            congestion=Counter(v["congestion"] for v in self.lanes.values()),
            types=Counter(self.meta[n]["type"] for n in self.rows),
            movements=Counter(self.meta[n]["movement"] for n in self.rows)))
        self.previous_counts = arrivals, crossings

    def charts(self):
        return dict(version="1.4", samples=list(self.history), phase_changes=list(self.changes))

    def inspect(self, name):
        m, c = self.m, self.r.conn.vehicle
        if name not in self.meta or m.schedule[name] >= m.time:
            return None
        info = dict(self.meta[name], id=name, scheduled_s=m.schedule[name],
                    inserted_s=m.inserted.get(name), delay_s=m.delay.get(name, m.time-m.schedule[name]),
                    stopped_s=m.wait.get(name, 0), stops=self.monitor.stops[name],
                    crossed=name in m.crossed, completed_movement=self.meta[name]["movement"]
                    if name in self.completed else None)
        if name not in self.rows:
            status = "pending" if name in m.pending else "arrived" if name in m.travel else "missing"
            return dict(info, status=status, travel_s=m.travel.get(name))
        row = self.rows[name]
        lane = row[tc.VAR_LANE_ID]
        status = ("crossing" if lane.startswith(":") else "departing" if "_out_" in lane else
                  "queued" if row[tc.VAR_SPEED] < self.r.threshold else "approaching")
        return dict(info, status=status, current_lane=lane, edge=lane.rsplit("_",1)[0],
                    position=c.getPosition(name), heading=c.getAngle(name), speed_mps=row[tc.VAR_SPEED],
                    length=row[tc.VAR_LENGTH], width=c.getWidth(name), distance_m=c.getDistance(name),
                    current_wait_s=row[tc.VAR_WAITING_TIME], travel_s=m.time-m.inserted[name])

    def dashboard(self, selected=None):
        return dict(version="1.4", time_s=self.m.time, signal=asdict(self.r.observation.signal),
                    **({"mandatory_remaining_s": self.r.control.engine.mandatory,
                        "next_interval_colors": self.r.control.engine.colors} if self.r.control else {}),
                    remaining_s=self.r.visual["remaining_s"] if self.r.visual else None,
                    vehicles=self.r.visual["vehicles"] if self.r.visual is not None else None,
                    lanes=self.lanes, approaches=self.groups("approach", False), movements=self.groups("movement", False),
                    types=self.groups("type", False), intersection=self.group(detail=False),
                    selected=self.inspect(selected) if selected else None)
