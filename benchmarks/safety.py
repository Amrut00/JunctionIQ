"""Offline Phase 3.1 validation. All policies here are test scripts."""
import json
from xml.etree.ElementTree import Element

from junctioniq.api.session import configuration
from junctioniq.common.observations import DIRECTIONS
from junctioniq.controllers import Action
from junctioniq.safety import Timing
from junctioniq.simulation.four_way import vehicle
from junctioniq.simulation.runner import Runner

CASES = ("balanced", "heavy", "directional_imbalance", "uturn_heavy", "empty",
         "single", "surge", "minor", "long", "rapid", "simultaneous")


class Script:
    def __init__(self, case):
        self.name = "script-" + case
        self.case = case

    def decide(self, observation):
        if self.case == "rapid":
            return Action.request(DIRECTIONS[int(observation.time_s*2) % 4])
        if self.case in ("minor", "directional_imbalance"):
            return Action.REQUEST_NORTH
        if self.case == "long":
            return Action.REQUEST_EAST
        return Action.HOLD


def inputs(case, seed, duration):
    cfg = configuration(case if case in CASES[:4] else "balanced", seed, duration)
    options = dict(scenario=cfg, controller_factory=lambda: Script(case))
    if case in ("empty", "long", "simultaneous"):
        routes = Element("routes")
        options["routes"] = routes
        if case == "long":
            v = vehicle("east", 1, "car", 0, "competitor")
            v.set("departPos", "-10")
            routes.append(v)
            for lane, kind, pos in [(0, "truck", "-17"), (1, "bus", "-22")]:
                v = vehicle("north", lane, kind, 9, kind)
                v.set("departPos", pos)
                v.set("departSpeed", "max")
                routes.append(v)
        if case == "simultaneous":
            for i in range(60):
                for s in DIRECTIONS:
                    v = vehicle(s, 1, "car", i, f"{s}_{i}")
                    v.set("departPos", "-95")
                    routes.append(v)
    if case in ("single", "minor"):
        cfg.update(rate_per_hour=0, rates={"north": 1500})
        if case == "minor":
            options["events"] = [dict(time_s=10, op="inject", approach="west", value=1)]
    if case == "surge":
        options["events"] = [dict(time_s=40, op="surge", approach="south", value=5, duration_s=60)]
    if case == "rapid":
        options["timing"] = Timing(interval=.5)
        options["scenario"] = configuration("heavy", seed, duration)
    return options


def measure(case, seed, duration=180):
    with Runner(**inputs(case, seed, duration), analytics=True) as r:
        e = r.control.engine
        yellow_entries = set()
        competing = streak = 0
        terminated = []
        for _ in range(duration*2):
            before = r.metrics.internal
            streak = streak+r.dt if e.stage == "green" and e.service.demand - {e.side} else 0
            competing = max(competing, streak)
            r.step()
            if r.green_ended:
                terminated.append(e.transitions[-1]["duration_s"])
            if r.observation.signal.stage.endswith("_yellow"):
                yellow_entries.update(r.metrics.internal - before)
        if case == "long":
            assert {"bus", "truck"} <= yellow_entries
        summary = r.metrics.summary()
        if case == "minor":
            assert r.metrics.full["west"].vehicles == 0 and any(
                r.metrics.origin[v] == "west" for v in r.metrics.crossed)
        spans = {stage: [t["duration_s"] for t in e.transitions if t["previous"] == stage]
                 for stage in ("green", "yellow", "all_red")}
        h = e.service.history.values()
        row = dict(case=case, seed=seed, **{k: e.counts[k] for k in
                   ("transitions", "handovers", "accepted", "rejected", "safety", "fairness")},
                   min_green=min(spans["green"], default=None),
                   max_competing=competing or None, max_green=max(terminated, default=None),
                   min_yellow=min(spans["yellow"], default=None),
                   min_red=min(spans["all_red"], default=None),
                   extra=e.extra_s, maximum_red=e.service.maximum_red,
                   avoidable=sum(v.avoidable for v in h), unavoidable=sum(v.unavoidable for v in h),
                   uncleared=r.control.uncleared, mean_us=round(e.processing_ns/e.counts["ticks"]/1000, 2),
                   **{k: summary[k] for k in ("collisions", "teleports", "unaccounted")})
        if competing > e.cfg.maximum or r.control.clearance_checks < e.counts["handovers"]:
            raise AssertionError(row)
        if e.fault or any(row[k] for k in ("uncleared", "collisions", "teleports", "unaccounted", "avoidable")):
            raise AssertionError(row)
        return row


if __name__ == "__main__":
    for seed in (42, 123):
        for case in CASES:
            print(json.dumps(measure(case, seed)), flush=True)
