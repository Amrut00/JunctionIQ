"""Frozen Phase 5 panel. Run from the repository root."""
from bisect import bisect_left
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import ExitStack
from hashlib import sha256
import json
import multiprocessing as mp
from pathlib import Path
from time import perf_counter
from xml.etree import ElementTree as ET

from benchmarks.actuated import Trace
from junctioniq.api import qualified as ai
from junctioniq.common.observations import DIRECTIONS
from junctioniq.simulation.actuated import PROFILES, profile
from junctioniq.simulation.runner import Runner

ROOT = Path("outputs/final5")
ARMS = ("native", "cyclic", "actuated", "adaptive", "saturation", ai.KEY)
SEEDS = tuple(range(513701, 513721))
SIDES = ("total", *DIRECTIONS)
BINS = (30, 60, 120, 180, 300)
FLAGS = ("collisions", "teleports", "uncleared", "unaccounted", "faults", "fallbacks", "avoidable")


def panel():
    for seed in SEEDS:
        for name in PROFILES:
            cfg, routes = profile(name, seed, 900)
            yield cfg, ET.tostring(routes)


def path(cfg, key):
    return ROOT / f"{cfg['name']}-{cfg['seed']}-{key}.json"


def verify(data, cfg, xml, key):
    rows = data["rows"]
    t = rows[0]
    if (data["key"] != key or data["seed"] != cfg["seed"] or data["scenario"] != cfg["name"]
            or data["model"] != (ai.SHA if key == ai.KEY else None)
            or data["hash"] != sha256(xml).hexdigest() or data["seconds"] != 900
            or [r["side"] for r in rows] != list(SIDES)
            or t["scheduled"] != len(ET.fromstring(xml)) or t["green_s"] + t["transition_s"] != 900
            or sum(data["bins"]) != t["departed"] or (key != ai.KEY and data["us"])
            or any(x <= 0 for x in data["us"])):
        raise ValueError("Panel or schedule mismatch")
    for k in ("departed", "due", "pending", "crossed", "unfinished", "pending_vehicle_s",
              "stopped_vehicle_s", "over_120", "over_180", "over_300", "missed", "transition_s"):
        if t[k] != sum(r[k] for r in rows[1:]):
            raise ValueError(f"Inconsistent {k}")
    for r in rows:
        delay = r["pending_vehicle_s"] + r["stopped_vehicle_s"]
        if (r["mean_inclusive_s"] != (delay/r["due"] if r["due"] else None)
                or r["throughput_vph"] != 4*r["crossed"]
                or r["due"] != r["departed"] + r["pending"]):
            raise ValueError("Invalid metrics")


def initialize(lock):
    global startup
    startup = lock


def trial(cfg, xml, key):
    spec = ai.CONTROLLERS[key]
    routes = ET.fromstring(xml)
    with ExitStack() as stack:
        with startup:
            r = stack.enter_context(Runner(scenario=cfg, routes=routes, analytics=True,
                                           controller_factory=spec.factory, timing=spec.timing))
        trace = Trace(r)
        while r.time < 900:
            ai.advance(r)
            trace.sample(r)
        if ET.tostring(routes) != xml or r.metrics.schedule != {
                v.get("id"): float(v.get("depart")) for v in routes}:
            raise ValueError("Demand changed")
        rows = []
        for side in SIDES:
            row = trace.row(r, side)
            row.update(side=side, due=r.metrics.summary(side)["due"],
                       transition_s=row["yellow_s"] + row["clearance_s"])
            rows.append(row)
        engine = r.control.engine if r.control else None
        t = rows[0]
        t.update(worst_direction_s=max(v["mean_inclusive_s"] for v in rows[1:]
                                       if v["mean_inclusive_s"] is not None),
                 max_direction_queue=max(v["peak_queue"] for v in rows[1:]),
                 safety_overrides=engine.counts["safety"] if engine else None,
                 faults=int(bool(engine and (engine.fault or r.control.uncleared))),
                 fallbacks=engine.counts["fallbacks"] if engine else 0,
                 avoidable=sum(h.avoidable for h in engine.service.history.values()) if engine else 0)
        bins = [0]*6
        for vehicle in r.metrics.inserted:
            bins[bisect_left(BINS, r.metrics.wait[vehicle])] += 1
        data = dict(scenario=cfg["name"], seed=cfg["seed"], key=key, seconds=r.time,
                    hash=sha256(xml).hexdigest(), model=ai.SHA if key == ai.KEY else None,
                    rows=rows, bins=bins, us=engine.controller.policy.latencies if key == ai.KEY else [])
    verify(data, cfg, xml, key)
    target = path(cfg, key)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, allow_nan=False))
    tmp.replace(target)


def run():
    start = perf_counter()
    ROOT.mkdir(exist_ok=True)
    if sha256(ai.FILE.read_bytes()).hexdigest() != ai.SHA:
        raise ValueError("Wrong checkpoint")
    cases = list(panel())
    jobs = []
    for cfg, xml in cases:
        for key in ARMS:
            target = path(cfg, key)
            if target.exists():
                verify(json.loads(target.read_text()), cfg, xml, key)
            else:
                jobs.append((cfg, xml, key))
    print(len(cases), "cases,", len(jobs), "pending", flush=True)
    ctx = mp.get_context("spawn")
    lock = ctx.Lock()
    failures = 0
    with ExitStack() as stack:
        pools = [stack.enter_context(ProcessPoolExecutor(n, mp_context=ctx, initializer=initialize,
                                                        initargs=(lock,))) for n in (6, 2)]
        tasks = {pools[k == ai.KEY].submit(trial, c, x, k): path(c, k) for c, x, k in jobs}
        for i, task in enumerate(as_completed(tasks), 1):
            if task.exception():
                failures += 1
                print("FAILED", tasks[task], repr(task.exception()), flush=True)
            if i % 60 == 0:
                print(i, "attempted", failures, "failed", round(perf_counter()-start, 2), flush=True)
    with (ROOT/"runs.log").open("a") as f:
        print(len(jobs), failures, perf_counter()-start, file=f)
    if failures:
        raise RuntimeError("Review failed jobs before resuming")


if __name__ == "__main__":
    run()
