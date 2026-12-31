"""Paired offline evaluation. One immutable route XML per scenario and seed."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
from functools import partial
from hashlib import sha256
from pathlib import Path
from statistics import fmean
import xml.etree.ElementTree as ET

from junctioniq.common.observations import DIRECTIONS
from junctioniq.common.catalog import NAMES, badges, display
from junctioniq.controllers.registry import Cyclic
from junctioniq.controllers.actuated import VehicleActuated
from junctioniq.simulation.actuated import PROFILES, profile
from junctioniq.simulation.controlled import clearance
from junctioniq.simulation.runner import Runner

BASELINE = dict(balanced=259, heavy=649, directional_imbalance=265, uturn_heavy=309)
SENSITIVITY = ("low", "balanced", "heavy", "directional_imbalance")
KEYS = ("scenario", "seed", "controller", "side", "demand_sha256")


class Trace:
    """Common evaluation instrument. Counts executed samples, including partial phases."""
    def __init__(self, r):
        self.lanes = {l.get("id"): float(l.get("length")) for l in r.net.findall("edge/lane")}
        self.yellow = Counter()
        self.red = Counter()
        self.green = defaultdict(list)
        self.age = Counter()
        self.maximum = Counter()
        self.misses = Counter()
        self.uncleared = 0
        self.last = "north"
        self.present = set()
        self.previous_clear = True
        self.completed = None

    def sample(self, r):
        obs = r.observation
        sig = obs.signal
        if sig.green:
            if sig.green != self.last or self.completed:
                self.uncleared += int(self.previous_clear is not True)
                self.completed = None
            self.last = sig.green
            if r.green_ended:
                self.green[self.last].append(sig.green_s)
                self.completed = self.last
        elif sig.stage == "all_red":
            self.red[self.last] += r.dt
            self.previous_clear = clearance(r.analytics.rows, r.metrics.active, self.lanes)
        else:
            self.yellow[self.last] += r.dt
        for s in DIRECTIONS:
            if sig.colors[s] == "red" and s in self.present:
                self.age[s] += r.dt
                self.maximum[s] = max(self.maximum[s], self.age[s])
                self.misses[s] += int(self.age[s] == 90+r.dt)
            if sig.colors[s] != "red" or not obs.approaches[s].vehicles:
                self.age[s] = 0
        self.present = {s for s in DIRECTIONS if obs.approaches[s].vehicles}

    def row(self, r, side):
        m, rec = r.metrics, r.analytics.records
        e = r.control.engine if r.control else None
        eq = rec.equity
        total = side == "total"
        sides = DIRECTIONS if total else [side]
        ids = [v for v in m.inserted if total or m.origin[v] == side]
        summary = m.summary(side)
        fields = ("scheduled", "departed", "crossed", "throughput_vph", "unfinished", "pending",
                  "mean_wait_s", "median_wait_s", "p95_wait_s", "max_wait_s", "mean_queue",
                  "peak_queue", "stopped_vehicle_s", "mean_inclusive_s", "unaccounted")
        result = {k: summary[k] for k in fields}
        if not ids:
            for k in ("mean_wait_s", "median_wait_s", "p95_wait_s", "max_wait_s"):
                result[k] = None
        if not summary["due"]:
            result["mean_inclusive_s"] = None
        pending = eq.integral[side]
        if pending != summary["inserted_delay_s"]+summary["pending_delay_s"]:
            raise AssertionError("Insertion time mismatch")
        greens = [x for s in sides for x in self.green[s]]
        allocated = sum(rec.sides[s]["green_s"] for s in sides)
        unused = sum(rec.sides[s]["unused_s"] for s in sides)
        missed = eq.missed(m, None if total else side)
        result.update(max_continuous_s=max((rec.continuous[v]["seconds"] for v in ids), default=None),
                      queue_vehicle_s=m.queue_seconds[side], pending_vehicle_s=pending,
                      max_insertion_s=max((m.delay[v] for v in ids), default=None),
                      missed=missed["zone"]+missed["upstream"], zone_missed=missed["zone"],
                      missed_two=missed["two"], missed_three=missed["three"],
                      max_residence_s=max((eq.entered.get(v, r.time)-m.inserted[v] for v in ids), default=None),
                      max_demand_red_s=max(rec.sides[s]["max_demand_red_s"] for s in sides),
                      observed_red_s=max(self.maximum[s] for s in sides),
                      fairness_overrides=sum(e.service.history[s].overrides for s in sides) if e else None,
                      deadlines=sum(self.misses[s] for s in sides),
                      utilization_pct=100*(1-unused/allocated) if allocated else None,
                      unused_green_s=unused, green_s=allocated,
                      avg_green_s=fmean(greens) if greens else None, completed_greens=len(greens),
                      yellow_s=sum(self.yellow[s] for s in sides),
                      clearance_s=sum(self.red[s] for s in sides))
        for limit in (120, 180, 300):
            result[f"over_{limit}"] = sum(m.wait[v] > limit for v in ids)
        if total:
            result.update(changes=m.changes, collisions=m.collisions, teleports=m.teleports,
                          uncleared=self.uncleared, policy_us=e.policy_ns/1000/e.counts["calls"]
                          if e and e.counts["calls"] else None,
                          engine_us=e.processing_ns/1000/e.counts["ticks"] if e and e.counts["ticks"] else None)
        return result


def run(cfg, xml, label, factory, *, extended=False, audit=None, **runner_options):
    routes = ET.fromstring(xml)
    digest = sha256(xml).hexdigest()
    with Runner(scenario=cfg, routes=routes, controller_factory=factory, analytics=True, **runner_options) as r:
        trace = Trace(r)
        while r.time < cfg["duration"]:
            r.step()
            trace.sample(r)
            if audit is not None:
                audit.sample(r, trace)
        if ET.tostring(routes) != xml or len(routes) != len(r.metrics.schedule):
            raise AssertionError("Schedule changed")
        rows = [dict(scenario=cfg["name"], seed=cfg["seed"], side=s, controller=label,
                     demand_sha256=digest, **trace.row(r, s)) for s in ("total", *DIRECTIONS)]
        t = rows[0]
        if extended:
            t["safety_overrides"] = r.control.engine.counts["safety"] if r.control else None
            t["worst_direction_s"] = max((row["mean_inclusive_s"] for row in rows[1:]
                                          if row["mean_inclusive_s"] is not None), default=None)
            for row in rows:
                row["transition_s"] = row["yellow_s"] + row["clearance_s"]
                row.setdefault("safety_overrides", None)
                row.setdefault("worst_direction_s", None)
        if any(t[k] for k in ("collisions", "teleports", "uncleared", "unaccounted")):
            raise AssertionError(t)
        if r.control:
            e = r.control.engine
            if (e.fault or r.control.uncleared or e.counts["fallbacks"] or
                    any(h.avoidable for h in e.service.history.values())):
                raise AssertionError(t)
            if t["observed_red_s"] != e.service.maximum_red:
                raise AssertionError("Detector ledger mismatch")
        elif cfg["seed"] == 42 and cfg["duration"] == 900:
            assert t["crossed"] == BASELINE.get(cfg["name"], t["crossed"])
        if audit is not None:
            audit.finish(r, rows)
        return rows


def matched(case):
    name, seed, duration = case
    cfg, routes = profile(name, seed, duration)
    xml = ET.tostring(routes)
    arms = {"native": None, "cyclic": Cyclic, "actuated": VehicleActuated}
    if name in SENSITIVITY:
        arms.update({f"gap{gap}": partial(VehicleActuated, gap) for gap in (2, 4)})
    return [row for label, factory in arms.items() for row in run(cfg, xml, label, factory)]


def differences(rows, baseline="native"):
    native = {(r["scenario"], r["seed"], r["side"]): r for r in rows if r["controller"] == baseline}
    for row in rows:
        if row["controller"] == baseline:
            continue
        base = native[row["scenario"], row["seed"], row["side"]]
        assert base["demand_sha256"] == row["demand_sha256"]
        for k, v in row.items():
            if k in KEYS:
                continue
            b = base[k]
            delta = v-b if v is not None and b is not None else None
            yield dict(**{x: row[x] for x in KEYS}, metric=k, **{baseline: b}, measured=v,
                       delta=delta, pct=100*delta/b if b and delta is not None else None)


def comparison(rows, labels=("native", "cyclic", "actuated", "gap2", "gap4")):
    """Two-seed summaries. Do not average a metric over mismatched populations."""
    grouped = defaultdict(lambda: defaultdict(list))
    for row in rows:
        grouped[row["scenario"], row["side"]][row["controller"]].append(row)
    for (name, side), arms in grouped.items():
        for key in arms["native"][0]:
            if key in KEYS:
                continue
            item = dict(scenario=name, side=side, metric=key)
            for label in labels:
                values = [r[key] for r in arms.get(label, [])]
                mean = fmean(values) if values and None not in values else None
                item[label] = mean
                if label != labels[0]:
                    base = item[labels[0]]
                    delta = mean-base if mean is not None and base is not None else None
                    item[label+"_delta"] = delta
                    item[label+"_pct"] = 100*delta/base if base and delta is not None else None
            yield {k: round(v, 5) if isinstance(v, float) else v for k, v in item.items()}


def save(path, rows):
    rows = [dict(row) for row in rows]
    for row in rows:
        for field in ("controller", "reference", "arm"):
            if field in row:
                row[field+"_name"] = display(row[field])
                row[field+"_badges"] = " | ".join(badges(row[field]))
        if "metric" in row:
            for key in NAMES:
                if key not in row:
                    continue
                row[key+"_name"] = display(key)
    with path.open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--scenario", choices=PROFILES)
    args = parser.parse_args()
    out = Path("outputs/actuated")
    out.mkdir(parents=True, exist_ok=True)
    cases = [(s, seed, 900) for s in ([args.scenario] if args.scenario else PROFILES)
             for seed in (42, 123)]
    rows = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for batch in pool.map(matched, cases):
            rows.extend(batch)
            print(batch[0]["scenario"], batch[0]["seed"], len(batch)//5, "matched runs", flush=True)
    save(out/"metrics.csv", rows)
    save(out/"differences.csv", differences(rows))
    save(out/"comparison.csv", comparison(rows))


if __name__ == "__main__":
    main()
