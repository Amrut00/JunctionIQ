"""Phase 3.5 independent SUMO diagnostics. Evaluation only."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path
from statistics import fmean
import xml.etree.ElementTree as ET

import traci.constants as tc

from benchmarks.actuated import run, save
from junctioniq.common.observations import DIRECTIONS
from junctioniq.controllers.registry import REGISTRY
from junctioniq.simulation.actuated import PROFILES, profile

OUT = Path("outputs/saturation")
BASE = ("native", "cyclic", "actuated", "adaptive")


class Audit:
    def __init__(self, checkpoints=()):
        self.previous = {}
        self.saturated = Counter()
        self.productive = Counter()
        self.fronts = Counter()
        self.switches = []
        self.forecasts = {}
        self.errors = []
        self.startup = self.first = 0
        self.checkpoints = checkpoints
        self.snapshots = {}

    def sample(self, r, trace):
        obs = r.observation
        t, s = r.time, obs.signal.green
        if t == .5:
            assert min(r.observer.lengths.values()) >= r.distance
        for k, a in obs.approaches.items():
            self.saturated[k] += r.dt * a.flow.saturated
        rows = r.analytics.rows
        crossed = Counter()
        for name, lane in self.previous.items():
            if name in rows and rows[name][tc.VAR_LANE_ID].startswith(":"):
                crossed[lane] += 1
        self.previous = {v: rows[v][tc.VAR_LANE_ID] for v in r.observer.fronts}
        self.fronts.update(crossed)
        for key, estimate in self.forecasts.pop(t, {}).items():
            # Each new event in the trailing ten seconds is a first zone entry.
            actual = sum(x > t-10 for x in r.observer.entries[key])
            self.errors.append(abs(estimate-actual))
        e = r.control.engine if r.control else None
        event = e.log[-1] if e and e.log and e.log[-1]["time_s"] == t else {}
        policy = event.get("policy", {})
        scores = policy.get("scores", {})
        if scores and t % 5 == 0:
            self.forecasts[t+10] = {k: v["arrivals"] for k, v in scores.items()}
        if t in self.checkpoints:
            m = r.metrics.summary()
            self.snapshots[t] = dict(delay=m["inclusive_delay_s"], crossed=m["crossed"],
                discharge=sum(self.fronts.values()), missed=trace.row(r, "total")["missed"],
                overrides=e.counts["fairness"], deadlines=sum(trace.misses.values()))
        if not s:
            return
        a = obs.approaches[s]
        elapsed = obs.signal.green_s
        if elapsed == r.dt:
            self.startup = self.first = 0
            self.started = False
        count = sum(crossed[f"{s}_in_{i}"] for i in range(3))
        if not self.started:
            self.startup = elapsed
            self.started = count > 0
        if elapsed <= 5:
            self.first += count
        self.productive[s] += r.dt * bool(a.flow.productive_s)
        if not r.green_ended:
            return
        rival = event.get("requested_next")
        lead = scores[rival]["score"] - scores[s]["score"] if scores and rival else None
        penalty = policy.get("penalty")
        self.switches.append(dict(time=t, side=s, green=elapsed, first5=self.first,
            startup=self.startup, no_discharge=not self.started, vehicles=a.vehicles, queue=a.queue,
            full_queue=r.metrics.full[s].queue, flowing=bool(a.flow.productive_s),
            discharge=a.flow.discharges, age=t-a.flow.last_discharge_s if a.flow.last_discharge_s else None,
            saturated=any(v.flow.saturated for v in obs.approaches.values()),
            cause=event.get("execution", "scheduled"), override=event.get("override"),
            rival=rival, slack=policy.get("slack_s"), lead=lead, penalty=penalty,
            margin=lead-penalty if lead is not None and penalty is not None else None))

    def finish(self, r, rows):
        meta = {k: rows[0][k] for k in ("scenario", "seed", "controller", "demand_sha256")}
        self.switches = [dict(**meta, **v) for v in self.switches]
        self.lanes = []
        for row in rows:
            sides = DIRECTIONS if row["side"] == "total" else (row["side"],)
            row.update(coverage_m=r.distance, saturated_s=sum(self.saturated[k] for k in sides),
                       productive_s=sum(self.productive[k] for k in sides),
                       productive_pct=100*sum(self.productive[k] for k in sides)/row["green_s"]
                       if row["green_s"] else None,
                       arrival_mae=fmean(self.errors) if self.errors and len(sides)>1 else None)
        for k in DIRECTIONS:
            for i in range(3):
                lane = f"{k}_in_{i}"
                group = r.analytics.group(lane=lane, detail=False)
                self.lanes.append(dict(**meta, lane=lane, discharge=self.fronts[lane],
                    inserted=group["inserted"], stopped=group["stopped_vehicle_s"],
                    mean=group["mean_stopped_s"]))


def evaluate(case):
    name, seed, labels = case
    cfg, routes = profile(name, seed, 900)
    xml = ET.tostring(routes)
    results = defaultdict(list)
    for label in labels:
        if label in BASE:
            factory, options = REGISTRY[label].factory, {}
        else:
            from benchmarks.saturation import variant
            factory, options = variant(label)
        audit = Audit()
        results["metrics"].extend(run(cfg, xml, label, factory, extended=True, audit=audit, **options))
        results["switches"].extend(audit.switches)
        results["lanes"].extend(audit.lanes)
    return results


def experiment(cases, prefix, workers=4):
    OUT.mkdir(parents=True, exist_ok=True)
    tables = defaultdict(list)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for batch in pool.map(evaluate, cases):
            for key, data in batch.items():
                tables[key].extend(data)
            r = batch["metrics"][0]
            print(prefix, r["scenario"], r["seed"], flush=True)
    for key, data in tables.items():
        save(OUT/f"{prefix}_{key}.csv", data)
    return tables["metrics"]


def verify(rows):
    def key(r):
        return r["scenario"], int(r["seed"]), r["controller"], r["side"]
    with Path("outputs/adaptive/metrics.csv").open(encoding="utf8") as f:
        old = {key(r): r for r in csv.DictReader(f)}
    for r in rows:
        for k, v in old[key(r)].items():
            if k not in ("policy_us", "engine_us", "controller_name", "controller_badges"):
                assert v == ("" if r.get(k) is None else str(r[k])), (key(r), k, v, r[k])


if __name__ == "__main__":
    focus = ["heavy", "near_saturation", "directional_imbalance", "uturn_heavy"]
    rows = experiment([(n, 42, ("native", "adaptive")) for n in focus], "diagnosis")
    if (OUT.parent / "adaptive/metrics.csv").exists():
        verify(rows)
    else:
        print("No archived baseline. Run benchmarks.adaptive for regression checking.")
