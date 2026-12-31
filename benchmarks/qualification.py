"""Frozen AI V3.1-B timing comparison on a new matched development panel."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
import csv
from hashlib import sha256
import json
import multiprocessing as mp
from pathlib import Path
from statistics import fmean
from time import perf_counter
from xml.etree import ElementTree as ET

import numpy as np

from benchmarks import phase43
from benchmarks.actuated import Trace
from benchmarks.imitation import initialize, mask_for
from benchmarks.phase441_report import validate_case
from benchmarks.refinement import model
from benchmarks.refinement_panel import demand
from junctioniq.common.observations import DIRECTIONS
from junctioniq.environment import ACTIONS, Hold
from junctioniq.safety import Timing
from junctioniq.simulation.actuated import PROFILES
from junctioniq.simulation.runner import Runner
from training.student import StudentPolicy

ROOT = Path("outputs/qualification446")
SEEDS = tuple(range(20020, 20030))
HASHES = {"42": "a42c6d4d44d8738d8b6ae4019e2190127849793cd601ad4570ae41843dd4d7de",
          "123": "b01402a2c1fc8de274ccf68f94a610b2298bbdea8b6fd70ecd91877e1469412a"}
ARMS = ("native", "saturation", "S42", "S123", "I42", "I123")


def screen(root: Path):
    def scan(value):
        if isinstance(value, list):
            for v in value:
                scan(v)
        elif isinstance(value, dict):
            for k, v in value.items():
                if k.endswith("seed") and str(v).isdigit() and int(v) in SEEDS:
                    raise ValueError(f"Previously used seed {v}")
                if isinstance(v, (dict, list)):
                    scan(v)

    for file in root.rglob("*"):
        if ROOT in file.parents:
            continue
        if file.suffix == ".json":
            scan(json.loads(file.read_text(encoding="utf-8-sig")))
        if file.suffix == ".csv":
            with file.open(encoding="utf-8-sig") as stream:
                rows = csv.reader(stream)
                fields = next(rows, [])
                if "seed" in fields:
                    i = fields.index("seed")
                    if any(len(row) > i and row[i].isdigit() and int(row[i]) in SEEDS for row in rows):
                        raise ValueError(f"Previously used demand in {file}")


def inputs():
    for seed in SEEDS:
        for name in PROFILES if seed in SEEDS[:3] else PROFILES[:10]:
            yield demand(name, seed)


class Independent(StudentPolicy):
    """Use the base encoder only. Every eligible callback is a review."""
    def observe(self, obs):
        self.encoder.track(obs)
        self.vector = None
        self.review = True
        if not obs.time_s % 1 and obs.signal.green and obs.signal.green_s >= 10:
            x = self.encoder.encode(obs)
            if x[20:84:21].all():
                self.vector = x


def student_run(cfg, xml, arm):
    net, digest = model("new-B-"+arm[1:])
    if digest != HASHES[arm[1:]]:
        raise ValueError("Checkpoint mismatch")
    policy = (Independent if arm.startswith("I") else StudentPolicy)(net)
    counts = Counter()
    with ExitStack() as stack:
        with phase43.startup_lock:
            r = stack.enter_context(Runner(scenario=cfg, routes=ET.fromstring(xml),
                controller_factory=Hold, timing=Timing(interval=1), analytics=True))
        trace, engine = Trace(r), r.control.engine
        while r.time < 900:
            obs = r.step(external=True)
            policy.observe(obs)
            if r.awaiting_action:
                if r.time == 900:
                    r.resume()
                else:
                    mask = mask_for(engine, obs)
                    choice, kind = policy.propose(mask)
                    if choice is None or not mask[choice]:
                        raise ValueError("Invalid observation or proposal")
                    counts[kind] += 1
                    if kind == "review":
                        counts["neural_hold" if choice == 0 else "neural_switch"] += 1
                    elif kind == "single":
                        counts["single_hold" if choice == 0 else "single_switch"] += 1
                    r.resume(ACTIONS[choice])
            trace.sample(r)
        rows = [dict(controller=arm, scenario=cfg["name"], seed=cfg["seed"],
                     demand_sha256=sha256(xml).hexdigest(), side=s, **trace.row(r, s))
                for s in ("total", *DIRECTIONS)]
        t = rows[0]
        t.update(phase43.behavior(engine, 900, 1))
        t.update(worst_direction_s=max(v["mean_inclusive_s"] for v in rows[1:]
                                       if v["mean_inclusive_s"] is not None),
                 safety_overrides=engine.counts["safety"], transition_s=t["yellow_s"]+t["clearance_s"],
                 avoidable=sum(h.avoidable for h in engine.service.history.values()),
                 policy_us=fmean(policy.latencies) if policy.latencies else None)
        if (engine.fault or engine.counts["fallbacks"] or r.control.uncleared or t["avoidable"]
                or len(policy.latencies) != counts["review"]+counts["mandatory"]
                or t["opportunities"] != sum(counts[k] for k in ("review", "mandatory", "scheduled", "single"))
                or (arm.startswith("I") and counts["scheduled"])):
            raise ValueError(("Qualification failure", cfg["name"], cfg["seed"], arm))
        return dict(rows=rows, counts=dict(counts), latency=policy.latencies, model=digest)


def case(name, seed, arm):
    return ROOT/f"{name}-{seed}-{arm}.json"


def trial(job):
    cfg, xml, arm = job
    name, seed = cfg["name"], cfg["seed"]
    if arm in ARMS[:2]:
        data = dict(rows=phase43.measure(cfg, xml, arm, None, startup=phase43.startup_lock))
    else:
        data = student_run(cfg, xml, arm)
    validate_case(data["rows"], name, seed, arm, sha256(xml).hexdigest())
    target = case(name, seed, arm)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, allow_nan=False))
    tmp.replace(target)
    return target.name


def run(workers: int):
    start = perf_counter()
    screen(Path("outputs"))
    for learner, expected in HASHES.items():
        if model("new-B-"+learner)[1] != expected:
            raise ValueError("Unexpected model")
    panel = list(inputs())
    ROOT.mkdir(exist_ok=True)
    jobs = [(cfg, xml, arm) for cfg, xml in panel for arm in ARMS
            if not case(cfg["name"], cfg["seed"], arm).exists()]
    print("Verified inputs", len(panel), "pending", len(jobs), flush=True)
    ctx = mp.get_context("spawn")
    with ProcessPoolExecutor(workers, mp_context=ctx, initializer=initialize,
                             initargs=(ctx.Lock(),)) as pool:
        for i, result in enumerate(pool.map(trial, jobs), 1):
            if i % 30 == 0 or i == len(jobs):
                print(i, len(jobs), result, round(perf_counter()-start, 2), flush=True)
    print("Elapsed seconds", round(perf_counter()-start, 2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=8)
    run(parser.parse_args().workers)
