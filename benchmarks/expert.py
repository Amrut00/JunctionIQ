"""Collect offline V5 demonstrations without replacing its control loop."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack, nullcontext
from dataclasses import asdict
from hashlib import sha256
import json
import multiprocessing as mp
from pathlib import Path
import subprocess
from time import perf_counter
from xml.etree import ElementTree as ET

import numpy as np
import psutil

from junctioniq.controllers.registry import REGISTRY
from junctioniq.environment import ACTIONS, Encoder
from junctioniq.environment.features import NAMES, SCALES
from junctioniq.environment.expert_features import EXTRA, DIVISORS, SensorHistory
from junctioniq.simulation.actuated import PROFILES, profile
from junctioniq.simulation.runner import Runner

ROOT = Path("outputs/expert443")
SCENARIOS = PROFILES[:10]
ENTRY = REGISTRY["saturation"]
ACTIONS_TEXT = [a.value for a in ACTIONS]
GENERATION = 443
VERSION = "v5-demo-1"
STARTUP = None


def plan() -> list[tuple[str, int, str]]:
    seeds = np.random.default_rng(GENERATION).permutation(10000) + 10000
    return [(name, int(seeds[i * 10 + j]), ("development", "audit")[i % 10]
             if i % 10 < 2 else "train")
            for i in range(59) for j, name in enumerate(SCENARIOS)]


def classify(mask, request: int, event: dict, valid: bool, review: bool) -> str:
    if not valid or request < 0 or event["fallback"]:
        return "invalid"
    if event["phase"] != "green" or event["elapsed_s"] < ENTRY.timing.minimum:
        return "locked"
    if event["override"] or not event["accepted"] or not mask[request] or ACTIONS[request] != event["applied"]:
        return "override"
    if sum(mask) == 1:
        return "single"
    if not mask[0]:
        return "mandatory_destination"
    if not review:
        return "scheduled_wait"
    return "switch" if request else "hold"


class Capture:
    def __init__(self, engine):
        self.engine = engine
        self.base = Encoder()
        self.history = SensorHistory()
        self.rows = []

    def before(self, obs, available: bool):
        self.base.track(obs)
        if obs.time_s % 1:
            return
        prior = self.base.clipped.copy()
        x = self.base.encode(obs)
        valid = available and bool(x[20:84:21].all())
        try:
            extra = self.history.update(obs) if valid else np.zeros(len(EXTRA), np.float32)
            valid = valid and bool(np.isfinite(extra).all())
        except (AttributeError, IndexError, TypeError, ValueError):
            valid = False
        if not valid:
            self.history = SensorHistory()
            extra = np.zeros(len(EXTRA), np.float32)
        legal = self.engine.legal_green(obs) if valid and obs.signal.green else (ACTIONS[0],)
        self.rows.append(dict(base=x, extra=extra, mask=[a in legal for a in ACTIONS],
                              clipped=self.base.clipped > prior, valid=valid, time=obs.time_s,
                              elapsed=obs.signal.elapsed_s, phase=self.engine.stage, side=self.engine.side))

    def after(self, event: dict, congested: bool):
        row = self.rows[-1]
        if (row["time"], row["phase"], row["side"], row["elapsed"]) != (
                event["time_s"], event["phase"], event["approach"], event["elapsed_s"]):
            raise ValueError("Misaligned decision")
        detail = event.get("policy") or {}
        request = ACTIONS_TEXT.index(event["requested"]) if event["requested"] in ACTIONS_TEXT else -1
        mask = row["mask"]
        review = "scores" in detail
        label = classify(mask, request, event, row["valid"], review)
        if row["time"] == 900 and label in ("hold", "switch"):
            label = "terminal"
        row.update(request=request, executed=ACTIONS.index(event["applied"]), review=review,
                   override=event["override"] or "", reason=event["reason"], label=label,
                   explanation=detail.get("explanation", "scheduled wait" if not event["fallback"] else "invalid"),
                   optional=mask[0] and any(mask[1:]), mandatory=not mask[0],
                   voluntary=label in ("hold", "switch"), congested=congested,
                   recovery=bool(detail.get("lane_recovery")), budget=detail.get("budget_s", -1),
                   slack=detail.get("slack_s") if detail.get("slack_s") is not None else -1)


def simulate(name: str, seed: int, record: bool):
    cfg, routes = profile(name, seed, 900)
    digest = sha256(ET.tostring(routes)).hexdigest()
    with ExitStack() as stack:
        with STARTUP if STARTUP is not None else nullcontext():
            r = stack.enter_context(Runner(scenario=cfg, routes=routes,
                                           controller_factory=ENTRY.factory, timing=ENTRY.timing))
        engine = r.control.engine
        capture = Capture(engine) if record else None
        if capture:
            advance = r.control.advance

            def observed(runner, rows, proposal):
                capture.before(runner.observation, rows is not None)
                result = advance(runner, rows, proposal)
                if not runner.time % 1:
                    capture.after(engine.log[-1], engine.controller.congested)
                return result

            r.control.advance = observed
        while r.time < 900:
            r.step()
        summary = r.metrics.summary()
        summary.update(demand_sha256=digest, counters=dict(engine.counts),
                       service={s: asdict(h) for s, h in engine.service.history.items()},
                       uncleared=r.control.uncleared, clearance_checks=r.control.clearance_checks)
        if (engine.fault or r.control.uncleared or any(summary[k] for k in
                ("collisions", "teleports", "unaccounted")) or engine.counts["ticks"] != 1800
                or sha256(ET.tostring(routes)).hexdigest() != digest):
            raise RuntimeError(summary)
        trace = [(e["time_s"], e["requested"], e["applied"], e["override"], e["reason"])
                 for e in engine.log]
        summary["trace_sha256"] = sha256(json.dumps([trace, list(engine.transitions)]).encode()).hexdigest()
        summary["between"] = [event for event in trace if event[0] % 1]
        return summary, capture.rows if capture else []


def collect(job):
    root, (name, seed, group), compare = job
    summary, rows = simulate(name, seed, True)
    if compare and summary != simulate(name, seed, False)[0]:
        raise RuntimeError(f"Instrumentation changed {name} {seed}")
    if len(rows) != 900 or any("label" not in row for row in rows):
        raise ValueError("Incomplete episode")
    arrays = {key: np.asarray([row[key] for row in rows]) for key in rows[0]}
    keep = arrays["voluntary"]
    episode = f"{name}-{seed}"
    path = root / (episode + ".npz")
    np.savez_compressed(path, **arrays, primary=np.flatnonzero(keep), excluded=np.flatnonzero(~keep))
    return dict(episode=episode, scenario=name, seed=seed, group=group, matched=compare,
                sha256=sha256(path.read_bytes()).hexdigest(), size=path.stat().st_size,
                counts=dict(Counter(arrays["label"].tolist())), **summary)


def initialize(lock):
    global STARTUP
    STARTUP = lock


def generate(root: Path, workers: int):
    git = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    root.mkdir(parents=True, exist_ok=False)
    meta = dict(version=VERSION, git=git, generation_seed=GENERATION, workers=workers,
                observation="95+sensor-v1", names=NAMES, extra=EXTRA, divisors=DIVISORS,
                base_divisors=SCALES.tolist()*4 + [1]*9 + [45, 10], actions=ACTIONS_TEXT,
                controller=ENTRY.public("saturation"), lane=True, protect=True,
                duration_s=900, episodes=[], source=sha256(Path(__file__).read_bytes()).hexdigest())
    jobs = plan()
    process = psutil.Process()
    start = perf_counter()
    counts = Counter()
    peak = 0
    ctx = mp.get_context("spawn")
    with ProcessPoolExecutor(workers, mp_context=ctx, initializer=initialize,
                             initargs=(ctx.Lock(),)) as pool:
        for offset in range(0, len(jobs), 20):
            batch = [(root, case, offset == 0 and case[2] == "development") for case in jobs[offset:offset+20]]
            futures = [pool.submit(collect, job) for job in batch]
            while futures:
                try:
                    item = futures[0].result(timeout=.5)
                except TimeoutError:
                    rss = 0
                    for p in [process, *process.children(recursive=True)]:
                        try:
                            rss += p.memory_info().rss
                        except psutil.Error:
                            pass
                    peak = max(peak, rss)
                    continue
                futures.pop(0)
                counts.update(item["counts"])
                meta["episodes"].append(item)
            meta.update(seconds=perf_counter()-start, peak_rss=peak, counts=dict(counts))
            (root/"progress.json").write_text(json.dumps(meta), encoding="utf8")
            print(len(meta["episodes"]), round(meta["seconds"], 1), counts, flush=True)
            if counts["hold"] + counts["switch"] >= 100000:
                break
    (root/"manifest.json").write_text(json.dumps(meta, indent=2), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    generate(args.output, args.workers)
