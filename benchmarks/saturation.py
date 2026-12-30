"""Prespecified Phase 3.5 contrasts. Nothing here controls live signals."""
import argparse
import csv
from functools import partial
import xml.etree.ElementTree as ET

from benchmarks.actuated import comparison, differences, run, save
from benchmarks.adaptive import ABLATION
from benchmarks.congestion import Audit, BASE, OUT, experiment, verify
from junctioniq.controllers import Action
from junctioniq.controllers.adaptive import Adaptive, AdaptiveConfig, unit
from junctioniq.safety import Timing
from junctioniq.simulation.actuated import PROFILES, profile

CONTRASTS = ("adaptive", "long", "margin", "guard", "relative", "second", "lane50", "wide", "full")
REMOVALS = ("no_lane", "no_protection", "coarse")


class Probe(Adaptive):
    """Controlled alterations to proposals only. Never change execution."""
    def __init__(self, kind, at=None):
        super().__init__()
        self.kind = kind
        self.at = at

    def features(self, a, now, green_s):
        v = super().features(a, now, green_s)
        if self.kind == "lane50":
            p = .5*unit(a.queue/18) + .5*unit(max(a.lane_queues)/9)
            p += (1-p)*self.config.saturation*unit(a.flow.saturated_s/10)
            v["score"] += self.config.pressure*(p-v["pressure"])
            v["pressure"] = p
        return v

    def decide(self, observation):
        sig = observation.signal
        if self.kind == "relative" and (not sig.green or sig.green_s % 5):
            self.decision = None
            return Action.HOLD
        action = super().decide(observation)
        if not action.side:
            return action
        d = self.decision
        current = d["scores"][sig.green]
        lead = d["scores"][action.side]["score"] - current["score"]
        if self.kind == "replay" and observation.time_s == self.at:
            d["requested"] = Action.HOLD
            return Action.HOLD
        if current["vehicles"] and d["slack_s"] > self.timing.interval:
            if self.kind == "margin":
                d["penalty"] += .10
            if (self.kind == "guard" and sig.green_s < 18
                    and (current["state"] == "flowing" or current["near"])):
                d["penalty"] = 1.
            if self.kind in ("margin", "guard") and lead <= d["penalty"]:
                d["requested"] = Action.HOLD
                return Action.HOLD
        return action


def variant(label):
    if label == "long":
        return partial(Adaptive, AdaptiveConfig(recovery_cycles=3)), {}
    if label in ("wide", "full"):
        return Adaptive, dict(distance=180 if label == "wide" else 279.5)
    if label in ("second", "relative"):
        return partial(Probe, label), dict(timing=Timing(interval=1))
    if label in CONTRASTS:
        return partial(Probe, label), {}
    from junctioniq.controllers.saturation import SaturationAware
    if label not in (*REMOVALS, "saturation"):
        raise ValueError(label)
    interval = 5 if label == "coarse" else 1
    factory = partial(SaturationAware, lane=label != "no_lane", protect=label != "no_protection",
                      interval=interval)
    return factory, dict(timing=Timing(interval=interval))


def replays():
    cfg, routes = profile("heavy", 42, 900)
    xml = ET.tostring(routes)
    rows = []
    for at in (145, 815):
        reference = None
        for name, factory in (("original", Adaptive), ("hold", partial(Probe, "replay", at))):
            audit = Audit((at-.5, at, at+60, 900))
            result = run(cfg, xml, name, factory, extended=True, audit=audit)
            # Ending green books missed opportunities on the decision boundary itself.
            before = dict(audit.snapshots[at], missed=audit.snapshots[at-.5]["missed"])
            prefix = before, [v["time"] for v in audit.switches if v["time"] < at]
            if reference is None:
                reference = prefix
            assert reference == prefix, (reference, prefix)
            switch = next(v for v in audit.switches if v["time"] >= at)
            assert switch["time"] == at + (5 if name == "hold" else 0), (at, name, switch)
            for end in (at+60, 900):
                rows.append(dict(at=at, arm=name, end=end, switch=switch["time"],
                    sha256=result[0]["demand_sha256"], final_mean_s=result[0]["mean_inclusive_s"],
                    **{k: v-before[k] for k, v in audit.snapshots[end].items()}))
    save(OUT/"replays.csv", rows)


def primary(workers):
    cases = [(n, seed, (*BASE, "saturation", *(REMOVALS if n in ABLATION else ())))
             for n in PROFILES for seed in (42, 123)]
    rows = experiment(cases, "primary", workers)
    if (OUT.parent/"adaptive/metrics.csv").exists():
        with (OUT.parent/"adaptive/metrics.csv").open(encoding="utf8") as f:
            if sum(1 for _ in f) == 801:
                verify([r for r in rows if r["controller"] in BASE])
    for base in ("native", "actuated", "adaptive"):
        labels = (base, *(x for x in BASE if x != base), "saturation", *REMOVALS)
        save(OUT/f"comparison_{base}.csv", comparison(rows, labels))
        save(OUT/f"differences_{base}.csv", differences(rows, base))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--contrasts", action="store_true")
    args = parser.parse_args()
    if args.contrasts:
        experiment([(n, s, CONTRASTS) for n in ("heavy", "near_saturation")
                    for s in (42, 123)], "contrasts", args.workers)
        replays()
    else:
        primary(args.workers)
