"""Optional rolling TraCI departures. Never submit a future vehicle to SUMO."""

from collections import defaultdict
from copy import deepcopy
import random
import xml.etree.ElementTree as ET

from .analytics import describe
from .demand import draw, number, periods
from .four_way import SIDES, vehicle


class Runtime:
    def __init__(self, runner, routes, events):
        self.r = runner
        self.base = list(routes)
        self.max_rate = None
        self.log = []
        self.scheduled = list(routes)
        self.route_ids = {}
        self.slots = defaultdict(list)
        for v in routes:
            self.slots[float(v.get("depart"))].append(v)
        for event in events:
            self.record(**event)

    def record(self, op, approach, value, time_s=None, duration_s=None):
        now = self.r.time
        t = now if time_s is None else time_s
        end = self.r.cfg["duration"]
        if (approach not in SIDES or op not in ("rate", "surge", "inject", "pause", "resume")
                or not number(value) or not number(t) or t < now or t >= end or t % self.r.dt):
            raise ValueError("Invalid demand event or timestamp")
        if op == "surge":
            if (not number(duration_s) or not duration_s or duration_s % self.r.dt
                    or t + duration_s > end):
                raise ValueError("Invalid surge duration")
        elif duration_s is not None:
            raise ValueError("Only a surge takes a duration")
        if op == "inject" and (type(value) is not int or value < 1):
            raise ValueError("Injection requires a positive integer")
        t = float(t)
        event = dict(op=op, approach=approach, value=value, time_s=t, duration_s=duration_s)
        # Preserve tie order. Rebuild out-of-order plans in canonical replay order,
        # including other approaches whose event-index-based IDs may have shifted.
        index = sum(e["time_s"] <= t for e in self.log)
        ordered = self.log[:index] + [event] + self.log[index:]
        append = index == len(self.log)
        plan = self.scheduled if append else self.base
        for end in range(index + 1 if append else 1, len(ordered) + 1):
            plan = self._replace(ordered[:end], plan)
        m, detail = self.r.metrics, self.r.analytics
        if m:
            for v in self.scheduled:
                if float(v.get("depart")) >= t:
                    name = v.get("id")
                    del m.schedule[name], m.origin[name]
                    if detail:
                        del detail.meta[name]
            for v in plan:
                if float(v.get("depart")) >= t:
                    name = v.get("id")
                    info = describe(v)
                    m.schedule[name], m.origin[name] = float(v.get("depart")), info["approach"]
                    if detail:
                        detail.meta[name] = info
        self.log, self.scheduled = ordered, plan
        self.slots.clear()
        for v in plan:
            if float(v.get("depart")) >= self.r.time:
                self.slots[float(v.get("depart"))].append(v)
        self.r.last_departure = max(self.slots, default=-1)
        self.r.done = not self.slots and self.r.conn.simulation.getMinExpectedNumber() == 0
        return deepcopy(event)

    def _replace(self, log, scheduled):
        side, start = log[-1]["approach"], log[-1]["time_s"]
        cfg = self.r.cfg
        def affected(v):
            return float(v.get("depart")) >= start and v[0].get("edges").startswith(side + "_in ")

        events = [(i, e) for i, e in enumerate(log) if e["approach"] == side]
        injecting = events[-1][1]["op"] == "inject"
        original = [v for v in self.base if affected(v)]
        keep = [v for v in scheduled if not affected(v)]
        replacements = [v for v in scheduled if affected(v)] if injecting else []
        intervals = periods(cfg, side)
        boundaries = {start, cfg["duration"]}
        for p in intervals:
            boundaries.add(p.end)
        for _, e in events:
            if e["op"] == "surge":
                boundaries.add(e["time_s"] + e["duration_s"])
        points = [] if injecting else sorted(x for x in boundaries if x >= start)
        for a, b in zip(points, points[1:]):
            base = next(p.rate for p in intervals if p.start <= a < p.end)
            rate = base
            scale = 1
            paused = False
            for _, e in events:
                if e["op"] == "rate":
                    rate = e["value"]
                    paused = False
                elif e["op"] in ("pause", "resume"):
                    paused = e["op"] == "pause"
                elif e["op"] == "surge" and a < e["time_s"] + e["duration_s"]:
                    scale *= e["value"]
            target = 0 if paused else rate * scale
            if self.max_rate is not None and target > self.max_rate:
                raise ValueError("Combined events exceed the approach rate limit")
            if not number(target):
                raise ValueError("Non-finite effective rate")
            rng = random.Random(f"{cfg['seed']}:{side}:{a}:{target}")
            for v in original:
                if a <= float(v.get("depart")) < b and (target >= base or rng.random() < target/base):
                    replacements.append(v)
            # Superpose an independent Poisson process for extra demand.
            if target > base:
                t = a
                while (t := t + rng.expovariate((target-base)/3600)) < b:
                    name = f"extra_{len(log)}_{side}_{len(replacements)}"
                    replacements.append(vehicle(*draw(cfg, side, rng, t, name)))
        for i, e in (events[-1:] if injecting else events):
            if e["op"] == "inject" and e["time_s"] >= start:
                rng = random.Random(f"{cfg['seed']}:inject:{i}")
                for j in range(e["value"]):
                    replacements.append(vehicle(*draw(cfg, side, rng, e["time_s"], f"inject_{i}_{j}")))
        updated = sorted(keep + replacements, key=lambda v: float(v.get("depart")))
        if len({v.get("id") for v in updated}) != len(updated):
            raise ValueError("Duplicate departure ID")
        return updated

    def submit(self):
        c = self.r.conn
        for v in self.slots.pop(self.r.time, []):
            edges = v[0].get("edges")
            if edges not in self.route_ids:
                rid = f"route_{len(self.route_ids)}"
                c.route.add(rid, edges.split())
                self.route_ids[edges] = rid
            c.vehicle.add(v.get("id"), self.route_ids[edges], typeID=v.get("type"),
                          depart=str(self.r.time), departLane=v.get("departLane"),
                          departSpeed=v.get("departSpeed", "avg"), departPos=v.get("departPos", "base"))

    def replay_routes(self):
        root = ET.Element("routes")
        root.extend(deepcopy(self.scheduled))
        return root
