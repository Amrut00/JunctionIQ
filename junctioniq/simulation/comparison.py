"""Executed signal, service and traffic measures for matched simulations."""
from collections import Counter, defaultdict
from statistics import fmean

from junctioniq.common.observations import DIRECTIONS
from .controlled import clearance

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


def comparison(rows, labels):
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
